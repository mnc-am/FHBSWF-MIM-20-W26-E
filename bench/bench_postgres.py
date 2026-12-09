"""Messlauf fuer PostgreSQL mit JSONB.

Ablauf wie in Kapitel 3 der Projektarbeit: Tabelle neu anlegen -> CSV
importieren -> Indexe bauen -> 20 Aufwaerm-Abfragen je Workload ->
W1 bis W4 je 10 Mal messen -> Ausfuehrungsplaene speichern. RAM/CPU wird
nicht hier gemessen, sondern nur in getrennten Proben
(bench/probe_resources.py), nie waehrend der Zeitmessung.

Aufruf im Runner-Container:
    python bench/bench_postgres.py --size 10000 --index-mode optimized \
        --output results/10000/postgres_optimized.json
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import (DOC_QUERY, check_results, expected_results, measure,  # noqa: E402
                    read_docs, save_json, warm_up)

PG_DSN = os.environ.get("PG_DSN", "postgresql://postgres:bench@postgres:5432/bench")
CONTAINER = os.environ.get("PG_CONTAINER", "pds-code-postgres")

# Zusaetzliche Indexe im Modus "optimized". Im Modus "baseline" gibt es nur
# den Primaerschluessel auf id.
INDEXES = {
    # Ausdrucks-Index auf genau ein Feld (attributes > color), hilft bei W2.
    # Bewusst ein Btree und kein GIN ueber das ganze Dokument: so hat jedes
    # System einen Index auf einem einzelnen Selektorfeld, mit demselben
    # Index-Typ und derselben Maechtigkeit wie der MongoDB-Index.
    "products_color":
        "CREATE INDEX products_color ON products ((doc->'attributes'->>'color'))",
    # Gemischter Index ueber Kategorie, Farbe, Preis und id (W3)
    "products_category_color_price_id":
        "CREATE INDEX products_category_color_price_id ON products ("
        "(doc->>'category'), (doc->'attributes'->>'color'), "
        "((doc->>'price')::numeric) DESC, id ASC)",
}

# W1: ein Produkt ueber die id lesen
SQL_POINT = "SELECT doc FROM products WHERE id = %s"
# W2: alle Produkte mit der Farbe black holen. Bewusst ein Vergleich auf
# Gleichheit eines Feldes (kein @>, also kein "enthaelt"): so ist es dieselbe
# Abfrage wie in MongoDB und der Btree-Ausdrucks-Index kann sie bedienen.
SQL_COLOR = "SELECT doc FROM products WHERE doc->'attributes'->>'color' = %s"
COLOR_PARAMS = (DOC_QUERY["color"],)
# W3: Kategorie + Farbe + Preisbereich, teuerste 100 zuerst
SQL_MULTI = """SELECT id FROM products
WHERE doc->>'category' = %s
  AND doc->'attributes'->>'color' = %s
  AND (doc->>'price')::numeric BETWEEN %s AND %s
ORDER BY (doc->>'price')::numeric DESC, id ASC
LIMIT 100"""
MULTI_PARAMS = (DOC_QUERY["category"], DOC_QUERY["color"],
                DOC_QUERY["price_min"], DOC_QUERY["price_max"])
# W4: alle Produkte, deren Laenge (attributes > dimensions > length_cm) > 30 cm ist
SQL_NESTED = """SELECT doc FROM products
WHERE ((doc->'attributes'->'dimensions'->>'length_cm')::numeric) > %s"""
NESTED_PARAMS = (DOC_QUERY["length_min_cm"],)


def import_csv(conn, n: int) -> None:
    """Legt die Tabelle neu an und importiert die CSV."""
    conn.execute("DROP TABLE IF EXISTS products")
    conn.execute("CREATE TABLE products (id bigint PRIMARY KEY, doc jsonb NOT NULL)")
    with conn.cursor().copy("COPY products (id, doc) FROM STDIN") as copy:
        for doc in read_docs(n):
            copy.write_row((doc["_id"],
                            json.dumps(doc, separators=(",", ":"), ensure_ascii=False)))


def build_indexes(conn, index_mode: str) -> None:
    """Baut die zusaetzlichen Indexe (nur im Modus "optimized")."""
    if index_mode == "optimized":
        for sql in INDEXES.values():
            conn.execute(sql)


def plan(conn, sql: str, params=()) -> str:
    """Zeigt, wie PostgreSQL die Abfrage ausfuehrt (EXPLAIN), z. B.
    'Bitmap Heap Scan -> Bitmap Index Scan (products_color)'."""
    node = conn.execute("EXPLAIN (FORMAT JSON) " + sql, params).fetchone()[0][0]["Plan"]
    steps = []
    while node:
        step = node["Node Type"]
        if "Index Name" in node:
            step += f" ({node['Index Name']})"
        steps.append(step)
        node = node.get("Plans", [None])[0]
    return " -> ".join(steps)


def build_queries(conn, n: int) -> dict:
    """Die vier Workloads als aufrufbare Funktionen."""
    return {
        "point": lambda: conn.execute(SQL_POINT, (n // 2,)).fetchone()[0],
        "color_all": lambda: [row[0] for row in conn.execute(SQL_COLOR,
                                                             COLOR_PARAMS)],
        "multi_filter_top100": lambda: [row[0] for row in
                                        conn.execute(SQL_MULTI, MULTI_PARAMS)],
        "nested_length": lambda: [row[0] for row in conn.execute(SQL_NESTED,
                                                                NESTED_PARAMS)],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Messlauf PostgreSQL mit JSONB")
    parser.add_argument("--size", type=int, required=True, help="Anzahl Produkte")
    parser.add_argument("--index-mode", choices=["baseline", "optimized"], required=True)
    parser.add_argument("--output", required=True, help="Ziel-Datei (JSON)")
    args = parser.parse_args()
    n = args.size

    print(f"PostgreSQL, {n} Produkte, {args.index_mode}")
    expected = expected_results(n)

    with psycopg.connect(PG_DSN, autocommit=True) as conn:
        version = conn.execute("SHOW server_version").fetchone()[0]
        import_csv(conn, n)
        build_indexes(conn, args.index_mode)

        # Statistiken fuer den Planer sammeln, damit die EXPLAIN-Plaene stimmen
        conn.execute("ANALYZE products")

        queries = build_queries(conn, n)
        check_results(queries, expected)
        warm_up(queries)

        results = {}
        for name, run_query in queries.items():
            results[name] = measure(run_query)
            print(f"{name}: p50 {results[name]['p50']} ms, p95 {results[name]['p95']} ms")

        plans = {
            "point": plan(conn, SQL_POINT, (n // 2,)),
            "color_all": plan(conn, SQL_COLOR, COLOR_PARAMS),
            "multi_filter_top100": plan(conn, SQL_MULTI, MULTI_PARAMS),
            "nested_length": plan(conn, SQL_NESTED, NESTED_PARAMS),
        }

    save_json(Path(args.output), {
        "meta": {
            "system": "postgres",
            "postgres_version": version,
            "index_mode": args.index_mode,
            "date": datetime.now().astimezone().isoformat(timespec="seconds"),
        },
        "sizes": {str(n): {
            "n": n,
            "index_mode": args.index_mode,
            "queries": results,
            "plans": plans,
        }},
    })
    print(f"Gespeichert: {args.output}")


if __name__ == "__main__":
    main()
