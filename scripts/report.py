"""Wertet die Laeufe unter results/ aus und gibt die Tabellen der Arbeit aus.

- Antwortzeiten (p50/p95 je Workload, Datensatz, System und Indexmodus):
  die Tabellen in Kapitel 4 der Projektarbeit.
- Ressourcenverbrauch (RAM/CPU je Datensatz, System und Indexmodus):
  die Werte zu Abb. 3. RAM ist das Mittel der 10 Einzelproben, CPU das
  Mittel der CPU-Prozentwerte.
- EXPLAIN: je Workload und Indexmodus der tatsaechlich benutzte Index,
  wie in der Tabelle am Ende von Kapitel 3. Er muss bei 10.000 und bei
  100.000 Dokumenten gleich sein.

Es wird nichts geschrieben; die Ausgabe ist nur fuer die Uebernahme in
die Projektarbeit gedacht.

Aufruf (uv venv, siehe README):
    .venv/Scripts/python.exe scripts/report.py
"""

import json
import re
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from tabulate import tabulate

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
SIZES = [10_000, 100_000]
SYSTEMS = ["postgres", "mongo"]
MODES = ["optimized", "baseline"]
MODE_LABELS = {"optimized": "mit Indexierung", "baseline": "ohne Indexierung"}
WORKLOADS = {
    "W1": "point",
    "W2": "color_all",
    "W3": "multi_filter_top100",
    "W4": "nested_length",
}
SYSTEM_LABELS = {"postgres": "PostgreSQL", "mongo": "MongoDB"}


def load(size: int, system: str, mode: str) -> dict:
    path = RESULTS / str(size) / f"{system}_{mode}.json"
    if not path.exists():
        raise SystemExit(f"{path} fehlt. Zuerst scripts/run_measurements.sh ausfuehren.")
    return json.loads(path.read_text(encoding="utf-8"))["sizes"][str(size)]


def load_resources(size: int, system: str, mode: str) -> dict:
    path = RESULTS / str(size) / f"{system}_{mode}_resources.json"
    if not path.exists():
        raise SystemExit(f"{path} fehlt. Zuerst scripts/run_resource_probes.sh ausfuehren.")
    return json.loads(path.read_text(encoding="utf-8"))["sizes"][str(size)]["resources"]


def de(value: float) -> str:
    """Zahl mit deutschem Dezimalkomma, zwei Nachkommastellen, kaufmaennisch
    gerundet (wie in den Tabellen der Projektarbeit): 0,54 bzw. 275,23."""
    return str(Decimal(str(value)).quantize(Decimal("0.01"),
                                             rounding=ROUND_HALF_UP)).replace(".", ",")


def used_index(plan: str) -> str:
    """Name des Index im Plan, oder der Hinweis, dass keiner benutzt wurde."""
    match = re.search(r"\(([^()]+)\)", plan)
    if match:
        return match.group(1)
    if "IDHACK" in plan:
        return "_id (IDHACK)"
    if "Seq Scan" in plan:
        return "keiner (Seq Scan)"
    if "COLLSCAN" in plan:
        return "keiner (COLLSCAN)"
    return "unklar"


def latency_tables() -> None:
    """Eine Tabelle je Workload, wie in Kapitel 4 der Projektarbeit."""
    print("## Antwortzeiten (Kapitel 4, p50 / p95 in ms)\n")
    for label, workload in WORKLOADS.items():
        print(f"### {label}\n")
        rows = []
        for system in ("mongo", "postgres"):
            for size in SIZES:
                for mode in MODES:
                    query = load(size, system, mode)["queries"][workload]
                    rows.append([size, SYSTEM_LABELS[system], MODE_LABELS[mode],
                                 de(query["p50"]), de(query["p95"])])
        print(tabulate(rows, headers=["Datensatz", "System", "Indexierung", "p50", "p95"],
                       tablefmt="github"))
        print()


def resource_table() -> None:
    """RAM (Mittel der Proben) und CPU (Mittel) je Lauf, wie zu Abb. 3."""
    print("## Ressourcenverbrauch (zu Abb. 3, getrennte Proben)\n")
    rows = []
    for size in SIZES:
        for system in SYSTEMS:
            for mode in MODES:
                probe = load_resources(size, system, mode)
                ram_mean = (sum(s["mem_mb"] for s in probe["samples"])
                            / len(probe["samples"]))
                rows.append([size, SYSTEM_LABELS[system], MODE_LABELS[mode],
                             f"{de(ram_mean)} MB", f"{de(probe['cpu_pct_mean'])} %"])
    print(tabulate(rows, headers=["Dokumente", "System", "Indexmodus", "RAM Mittel",
                                  "CPU Mittel"], tablefmt="github"))
    print()


def explain_table() -> None:
    """Benutzter Index je Workload und Indexmodus, wie am Ende von Kapitel 3."""
    print("## EXPLAIN: benutzter Index (Kapitel 3)\n")
    rows = []
    for label, workload in WORKLOADS.items():
        for mode in ("baseline", "optimized"):
            cells = []
            for system in SYSTEMS:
                indexes = {used_index(load(size, system, mode)["plans"][workload])
                           for size in SIZES}
                if len(indexes) != 1:
                    raise SystemExit(f"{label} {system} {mode}: {indexes}")
                cells.append(indexes.pop())
            rows.append([label, MODE_LABELS[mode], *cells])
    print(tabulate(rows, headers=["Workload", "Indexierung", "Index PostgreSQL",
                                  "Index MongoDB"], tablefmt="github"))


def main() -> None:
    latency_tables()
    resource_table()
    explain_table()


if __name__ == "__main__":
    main()
