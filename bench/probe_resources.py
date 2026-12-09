"""Messwerte fuer RAM und CPU je Aufbau (Datensatz, System, Indexmodus).

Misst mit `docker stats` in getrennten Proben, waehrend alle vier Abfragen
nacheinander laufen - nie waehrend der Zeitmessung (Kapitel 3 der
Projektarbeit). Je Lauf 10 Proben; mit beiden Datensaetzen, beiden Systemen
und beiden Indexmodi sind das 80 Proben insgesamt. Gespeichert werden alle
Einzelproben unter "resources".

Ergebnis: results/<Dokumente>/<system>_<indexmodus>_resources.json

Aufruf im Runner-Container:
    python bench/probe_resources.py --size 10000 --system postgres \
        --index-mode optimized --output results/10000/postgres_optimized_resources.json
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bench import bench_mongo, bench_postgres  # noqa: E402
from common import resource_probe, save_json, warm_up  # noqa: E402

SAMPLES = 10   # Proben je Lauf, wie in Abb. 3 der Projektarbeit


def setup_postgres(n: int, index_mode: str) -> dict:
    import psycopg

    conn = psycopg.connect(bench_postgres.PG_DSN, autocommit=True)
    version = conn.execute("SHOW server_version").fetchone()[0]
    bench_postgres.import_csv(conn, n)
    bench_postgres.build_indexes(conn, index_mode)
    conn.execute("ANALYZE products")
    return {"conn": conn, "version": version,
            "container": bench_postgres.CONTAINER,
            "queries": bench_postgres.build_queries(conn, n)}


def setup_mongo(n: int, index_mode: str) -> dict:
    from pymongo import MongoClient

    client = MongoClient(bench_mongo.MONGO_URI, serverSelectionTimeoutMS=15_000)
    db = client["poc_docs"]
    version = client.server_info()["version"]
    bench_mongo.import_csv(db, n)
    bench_mongo.build_indexes(db, index_mode)
    return {"conn": client, "version": version,
            "container": bench_mongo.CONTAINER, "queries": bench_mongo.build_queries(db, n)}


def probe(container: str, queries: dict) -> dict:
    warm_up(queries)
    result = resource_probe(container, queries, samples=SAMPLES)
    if result is None:
        raise SystemExit("Keine RAM/CPU-Proben - laeuft der Docker-Socket im Runner?")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="RAM- und CPU-Proben je Workload")
    parser.add_argument("--size", type=int, required=True, help="Anzahl Produkte")
    parser.add_argument("--system", choices=["postgres", "mongo"], required=True)
    parser.add_argument("--index-mode", choices=["baseline", "optimized"], required=True)
    parser.add_argument("--output", required=True, help="Ziel-Datei (JSON)")
    args = parser.parse_args()
    n = args.size

    print(f"{args.system}, {n} Produkte, {args.index_mode}: {SAMPLES} Proben "
          f"mit allen vier Workloads zusammen")
    setup = setup_postgres(n, args.index_mode) if args.system == "postgres" \
        else setup_mongo(n, args.index_mode)
    queries = setup["queries"]

    overall = probe(setup["container"], queries)
    ram_mean = sum(s["mem_mb"] for s in overall["samples"]) / len(overall["samples"])
    print(f"  RAM Mittel {ram_mean:.1f} MB, CPU Mittel {overall['cpu_pct_mean']} %")
    setup["conn"].close()

    save_json(Path(args.output), {
        "meta": {
            "system": args.system,
            "version": setup["version"],
            "index_mode": args.index_mode,
            "samples": SAMPLES,
            "date": datetime.now().astimezone().isoformat(timespec="seconds"),
        },
        "sizes": {str(n): {
            "n": n,
            "index_mode": args.index_mode,
            "resources": overall,
        }},
    })
    print(f"Gespeichert: {args.output}")


if __name__ == "__main__":
    main()
