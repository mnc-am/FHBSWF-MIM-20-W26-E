"""Messlauf fuer MongoDB.

Ablauf wie in Kapitel 3 der Projektarbeit: Collection neu anlegen -> CSV
importieren -> Indexe bauen -> 20 Aufwaerm-Abfragen je Workload ->
W1 bis W4 je 10 Mal messen -> Ausfuehrungsplaene speichern. RAM/CPU wird
nicht hier gemessen, sondern nur in getrennten Proben
(bench/probe_resources.py), nie waehrend der Zeitmessung.

Aufruf im Runner-Container:
    python bench/bench_mongo.py --size 10000 --index-mode optimized \
        --output results/10000/mongo_optimized.json
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from pymongo import ASCENDING, DESCENDING, MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import (DOC_QUERY, check_results, expected_results, measure,  # noqa: E402
                    read_docs, save_json, warm_up)

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://mongo:27017")
CONTAINER = os.environ.get("MONGO_CONTAINER", "pds-code-mongo")

# Zusaetzliche Indexe im Modus "optimized". Im Modus "baseline" gibt es nur
# den Index auf _id, den MongoDB immer anlegt.
INDEXES = {
    # Ein Index je Workload, wie in PostgreSQL: ein Feldindex fuer W2 und der
    # Compound-Index fuer W3. Der frueher zusaetzliche Index auf category war
    # Praefix des Compound-Index und damit immer redundant; ein Index auf tags
    # hat keine Abfrage genutzt und nur Aufbauzeit und Groesse erhoeht.
    "attributes.color": [("attributes.color", ASCENDING)],                 # W2
    "category_color_price_id": [("category", ASCENDING),                   # W3
                                ("attributes.color", ASCENDING),
                                ("price", DESCENDING), ("_id", ASCENDING)],
}

COLOR_FILTER = {"attributes.color": DOC_QUERY["color"]}                    # W2
MULTI_FILTER = {                                                           # W3
    "category": DOC_QUERY["category"],
    "attributes.color": DOC_QUERY["color"],
    "price": {"$gte": DOC_QUERY["price_min"], "$lte": DOC_QUERY["price_max"]},
}
NESTED_FILTER = {                                                          # W4
    "attributes.dimensions.length_cm": {"$gt": DOC_QUERY["length_min_cm"]},
}


def import_csv(db, n: int) -> None:
    """Legt die Collection neu an und importiert die CSV in Paketen zu
    5.000 Produkten."""
    db.drop_collection("products")
    batch = []
    for doc in read_docs(n):
        batch.append(doc)
        if len(batch) == 5_000:
            db.products.insert_many(batch)
            batch = []
    if batch:
        db.products.insert_many(batch)


def build_indexes(db, index_mode: str) -> None:
    """Baut die zusaetzlichen Indexe (nur im Modus "optimized")."""
    if index_mode == "optimized":
        for name, keys in INDEXES.items():
            db.products.create_index(keys, name=name)


def plan(db, command: dict) -> str:
    """Zeigt, wie MongoDB die Abfrage ausfuehrt (explain), z. B.
    'COLLSCAN' oder 'FETCH -> IXSCAN (attributes.color)'."""
    explain = db.command("explain", command, verbosity="queryPlanner")
    node = explain["queryPlanner"]["winningPlan"]
    node = node.get("queryPlan", node)  # manche Abfragen verpacken den Plan
    steps = []
    while node:
        step = node["stage"]
        if "indexName" in node:
            step += f" ({node['indexName']})"
        steps.append(step)
        node = node.get("inputStage")
    return " -> ".join(steps)


def build_queries(db, n: int) -> dict:
    """Die vier Workloads als aufrufbare Funktionen."""
    return {
        "point": lambda: db.products.find_one({"_id": n // 2}),
        "color_all": lambda: list(db.products.find(COLOR_FILTER)),
        "multi_filter_top100": lambda: [
            doc["_id"] for doc in db.products.find(MULTI_FILTER, {"_id": 1})
            .sort([("price", DESCENDING), ("_id", ASCENDING)]).limit(100)],
        "nested_length": lambda: list(db.products.find(NESTED_FILTER)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Messlauf MongoDB")
    parser.add_argument("--size", type=int, required=True, help="Anzahl Produkte")
    parser.add_argument("--index-mode", choices=["baseline", "optimized"], required=True)
    parser.add_argument("--output", required=True, help="Ziel-Datei (JSON)")
    args = parser.parse_args()
    n = args.size

    print(f"MongoDB, {n} Produkte, {args.index_mode}")
    expected = expected_results(n)

    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=15_000)
    db = client["poc_docs"]
    version = client.server_info()["version"]
    import_csv(db, n)
    build_indexes(db, args.index_mode)

    queries = build_queries(db, n)
    check_results(queries, expected)
    warm_up(queries)

    results = {}
    for name, run_query in queries.items():
        results[name] = measure(run_query)
        print(f"{name}: p50 {results[name]['p50']} ms, p95 {results[name]['p95']} ms")

    plans = {
        "point": plan(db, {"find": "products", "filter": {"_id": n // 2}}),
        "color_all": plan(db, {"find": "products", "filter": COLOR_FILTER}),
        "multi_filter_top100": plan(db, {
            "find": "products", "filter": MULTI_FILTER, "projection": {"_id": 1},
            "sort": {"price": -1, "_id": 1}, "limit": 100}),
        "nested_length": plan(db, {"find": "products", "filter": NESTED_FILTER}),
    }
    client.close()

    save_json(Path(args.output), {
        "meta": {
            "system": "mongo",
            "mongodb_version": version,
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
