"""Erzeugt die Testdaten: data/docs_10000.csv und data/docs_100000.csv.

Jede Zeile enthält die id und das Produkt als JSON (Spalten: id,doc).
Gleicher Startwert bedeutet: Jeder Aufruf erzeugt genau dieselben Dateien.

Aufruf im Runner-Container:
    python prepare_data.py
    python prepare_data.py --sizes 10000
"""

import argparse
import csv
import json

from common import DATA, SIZES, make_doc


def write_csv(n: int) -> None:
    path = DATA / f"docs_{n}.csv"
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["id", "doc"])
        for i in range(n):
            doc = make_doc(i)
            writer.writerow([i, json.dumps(doc, ensure_ascii=False, separators=(",", ":"))])
    print(f"{path.name}: {n} Produkte, {path.stat().st_size / 1024 / 1024:.1f} MB")


def main() -> None:
    parser = argparse.ArgumentParser(description="Testdaten (Produktkatalog) erzeugen")
    parser.add_argument("--sizes", default=",".join(str(n) for n in SIZES),
                        help="Anzahl Produkte, mit Komma getrennt")
    args = parser.parse_args()
    DATA.mkdir(exist_ok=True)
    for n in args.sizes.split(","):
        write_csv(int(n))


if __name__ == "__main__":
    main()
