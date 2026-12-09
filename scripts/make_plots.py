"""Erzeugt die vier Abbildungen der Projektarbeit aus den Messlaeufen.

01/02: Antwortzeiten (p50/p95) bei 100.000 / 10.000 Dokumenten (Abb. 6 / 5),
04: Indexnutzen als Faktor (Abb. 2), 05: Ressourcenverbrauch (Abb. 3).
Sonst gibt es keine weiteren Abbildungen.

Farben bleiben ueber alle Abbildungen gleich: PostgreSQL blau, MongoDB gruen;
"ohne Indexierung" ist dieselbe Farbe hell und schraffiert, "mit Indexierung"
dieselbe Farbe kraeftig und gefuellt.

Aufruf im uv venv (siehe README):
    .venv/Scripts/python.exe scripts/make_plots.py
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
CHARTS = RESULTS / "charts"

SIZES = [10_000, 100_000]
SYSTEMS = [("postgres", "PostgreSQL", "#336791"), ("mongo", "MongoDB", "#13AA52")]
MODES = [("baseline", "ohne Indexierung", 0.40, "//"),
         ("optimized", "mit Indexierung", 1.00, None)]
WORKLOADS = [("W1", "point", "Punktabfrage"), ("W2", "color_all", "Farbe black"),
             ("W3", "multi_filter_top100", "Mehrmerkmale Top-100"),
             ("W4", "nested_length", "Länge > 30 cm")]
SERIES = [(system, label, mode, mode_label, color, alpha, hatch)
          for system, label, color in SYSTEMS
          for mode, mode_label, alpha, hatch in MODES]
DPI = 150


def load(size: int, system: str, mode: str) -> dict:
    path = RESULTS / str(size) / f"{system}_{mode}.json"
    return json.loads(path.read_text(encoding="utf-8"))["sizes"][str(size)]


def load_resources(size: int, system: str, mode: str) -> dict:
    path = RESULTS / str(size) / f"{system}_{mode}_resources.json"
    if not path.exists():
        raise SystemExit(f"{path} fehlt. Zuerst scripts/run_resource_probes.sh ausfuehren.")
    return json.loads(path.read_text(encoding="utf-8"))["sizes"][str(size)]


def series_label(label: str, mode_label: str) -> str:
    return f"{label} {mode_label}"


def bars(ax, categories, values, colors, alphas, hatches, width_group=0.8):
    """Gruppierte Balken: je Kategorie ein Balken pro Serie."""
    x = np.arange(len(categories))
    count = len(values)
    width = width_group / count
    for index, (series_values, color, alpha, hatch) in enumerate(zip(values, colors, alphas, hatches)):
        position = x + (index - (count - 1) / 2) * width
        ax.bar(position, series_values, width, color=color, alpha=alpha, hatch=hatch,
               edgecolor=color, linewidth=0.6)
    ax.set_xticks(x)
    ax.set_xticklabels(categories)


def latency_figure(size: int, filename: str, title: str) -> None:
    """Gruppierte Balken: p50 oben, p95 unten (je Workload, System, Indexmodus)."""
    figure, axes = plt.subplots(2, 1, figsize=(11, 10), sharex=True)
    labels = [f"{code}\n{name}" for code, _, name in WORKLOADS]
    for ax, (column, subtitle) in zip(axes, (("p50", "p50 (Median)"), ("p95", "p95"))):
        values = [[load(size, system, mode)["queries"][key][column]
                   for _, key, _ in WORKLOADS] for system, _, mode, *_ in SERIES]
        bars(ax, labels, values, [color for *_, color, alpha, hatch in SERIES],
             [alpha for *_, alpha, hatch in SERIES], [hatch for *_, hatch in SERIES])
        ax.set_yscale("log")
        ax.set_ylim(top=max(max(row) for row in values) * 2.2)
        ax.set_title(f"{subtitle}")
        ax.set_ylabel("Antwortzeit in ms (logarithmisch)")
        ax.grid(axis="y", which="both", color="0.85", linewidth=0.7)
        ax.set_axisbelow(True)
    figure.suptitle(title, fontsize=13)
    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=color, alpha=alpha, hatch=hatch,
                             edgecolor=color) for *_, color, alpha, hatch in SERIES]
    names = [series_label(label, mode_label) for _, label, _, mode_label, *_ in SERIES]
    figure.legend(handles, names, ncol=4, loc="lower center", frameon=False)
    figure.tight_layout(rect=(0, 0.05, 1, 0.95))
    figure.savefig(CHARTS / filename, dpi=DPI)
    plt.close(figure)


def index_benefit_figure() -> None:
    """Indexnutzen als Faktor je Workload (p50 ohne / p50 mit Indexierung).

    Faktor 1 heisst kein Nutzen, ein Faktor ueber 1 heisst schneller mit Index.
    Entspricht Abb. 2 der Projektarbeit.
    """
    figure, axes = plt.subplots(1, 2, figsize=(12, 5.2), sharey=True)
    # Beide Teilbilder bekommen dieselbe y-Achse, wie in Abb. 2 der Arbeit.
    all_values = {size: [[load(size, system, "baseline")["queries"][key]["p50"]
                           / load(size, system, "optimized")["queries"][key]["p50"]
                          for _, key, _ in WORKLOADS]
                         for system, label, color in SYSTEMS]
                  for size in SIZES}
    top = max(max(row) for values in all_values.values() for row in values) * 1.08
    for ax, size in zip(axes, SIZES):
        values = all_values[size]
        bars(ax, [code for code, _, _ in WORKLOADS], values,
             [color for _, _, color in SYSTEMS], [1.0, 1.0], [None, None])
        for series_index, (values_row, (_, label, color)) in enumerate(zip(values, SYSTEMS)):
            for index, value in enumerate(values_row):
                ax.annotate(f"\u00d7{value:.1f}",
                            (index + (-0.2 if series_index == 0 else 0.2), value),
                            ha="center", va="bottom", fontsize=8, color=color)
        ax.set_ylim(0, top)
        ax.axhline(1, color="0.4", linewidth=1.0, linestyle=":")
        ax.set_title(f"{size:,} Dokumente".replace(",", "."))
        ax.set_ylabel("p50 ohne Indexierung / p50 mit Indexierung")
        ax.grid(axis="y", color="0.85", linewidth=0.7)
        ax.set_axisbelow(True)
    handles = [plt.Rectangle((0, 0), 1, 1, color=color) for _, _, color in SYSTEMS]
    figure.suptitle("Indexnutzen: Faktor von Baseline zu optimiert "
                    "(p50, Faktor 1 = kein Nutzen)",
                    fontsize=12)
    figure.legend(handles, [label for _, label, _ in SYSTEMS], ncol=2,
                  loc="lower center", frameon=False)
    figure.tight_layout(rect=(0, 0.08, 1, 0.93))
    figure.savefig(CHARTS / "04_indexnutzen.png", dpi=DPI)
    plt.close(figure)


def resources_figure() -> None:
    """RAM und CPU je Datensatz, System und Indexmodus mit allen Einzelproben."""
    figure, axes = plt.subplots(1, 2, figsize=(13, 5.6))
    labels = [f"{size:,}".replace(",", ".") + " Dokumente" for size in SIZES]
    for ax, (field, unit, subtitle) in zip(
            axes, (("mem_mb", "MB", "RAM (Mittel der Proben, Punkte = Einzelproben)"),
                   ("cpu_pct", "%", "CPU (Mittel der Proben, Punkte = Einzelproben)"))):
        values = [[np.mean([sample[field] for sample in
                            load_resources(size, system, mode)["resources"]["samples"]])
                   for size in SIZES] for system, _, mode, *_ in SERIES]
        bars(ax, labels, values, [color for *_, color, alpha, hatch in SERIES],
             [alpha for *_, alpha, hatch in SERIES], [hatch for *_, hatch in SERIES])
        count = len(SERIES)
        width = 0.8 / count
        for index, (system, _, mode, *_rest) in enumerate(SERIES):
            for size_index, size in enumerate(SIZES):
                samples = load_resources(size, system, mode)["resources"]["samples"]
                offsets = np.linspace(-width * 0.28, width * 0.28, len(samples))
                ax.scatter(size_index + (index - (count - 1) / 2) * width + offsets,
                           [sample[field] for sample in samples], s=9,
                           color="black", alpha=0.55, linewidths=0)
        ax.set_ylabel(f"{subtitle.split(' (')[0]} in {unit}" +
                      (" (Summe über alle Kerne)" if field == "cpu_pct" else ""))
        ax.set_title(subtitle)
        ax.grid(axis="y", color="0.85", linewidth=0.7)
        ax.set_axisbelow(True)
    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=color, alpha=alpha, hatch=hatch,
                             edgecolor=color) for *_, color, alpha, hatch in SERIES]
    names = [series_label(label, mode_label) for _, label, _, mode_label, *_ in SERIES]
    figure.suptitle("Ressourcenverbrauch der Datenbank-Container (10 Proben je Lauf)", fontsize=13)
    figure.legend(handles, names, ncol=4, loc="lower center", frameon=False)
    figure.tight_layout(rect=(0, 0.06, 1, 0.94))
    figure.savefig(CHARTS / "05_ressourcen_ram_cpu.png", dpi=DPI)
    plt.close(figure)


def main() -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)
    latency_figure(100_000, "01_latenz_p50_p95_100k.png",
                   "Antwortzeiten bei 100.000 Dokumenten, p50 und p95")
    latency_figure(10_000, "02_latenz_p50_p95_10k.png",
                   "Antwortzeiten bei 10.000 Dokumenten, p50 und p95")
    index_benefit_figure()
    resources_figure()
    print("Abbildungen in", CHARTS)
    for path in sorted(CHARTS.glob("*.png")):
        print(" ", path.name, f"{path.stat().st_size / 1024:.0f} kB")


if __name__ == "__main__":
    main()
