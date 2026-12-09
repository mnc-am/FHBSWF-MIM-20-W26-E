"""Gemeinsame Bausteine: Testdaten, die vier Abfragen und kleine Messhelfer.

make_doc(i) erzeugt das Produkt Nummer i. Das Ergebnis haengt nur vom
Startwert (Seed) und von i ab, nicht von der Gesamtzahl der Produkte. Darum
sind die ersten 10.000 Produkte des grossen Bestands genau der kleine Bestand.

Wichtig: make_doc nicht aendern. Sonst passen die Testdaten nicht mehr zu den
gespeicherten Messungen in results/ (und zum Beispiel in Abb. 4 der Arbeit).
"""

import csv
import json
import math
import random
import subprocess
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SIZES = [10_000, 100_000]

# ------------------------------------------------------------------ Testdaten

DOC_SEED = 20261025

CATEGORIES = [  # Kategorie und Anteil in Prozent
    ("tech", 30),
    ("household", 20),
    ("fashion", 15),
    ("sports", 10),
    ("auto", 8),
    ("medical", 7),
    ("garden", 6),
    ("other", 4),
]
BRANDS = [f"brand-{i:02d}" for i in range(1, 41)]
COLORS = [
    "black", "white", "grey", "blue", "red", "green",
    "yellow", "orange", "brown", "pink", "purple", "turquoise",
]
MATERIALS = ["steel", "aluminium", "plastic", "wood", "glass", "textile", "leather", "ceramic"]
TAGS = [
    "sustainable", "bestseller", "new", "reduced", "premium", "budget",
    "waterproof", "recyclable", "handmade", "imported", "local", "gift",
    "summer", "winter", "outdoor", "indoor", "smart", "analog", "compact",
    "large", "light", "heavy", "quiet", "loud", "fast", "slow", "wireless",
    "wired", "portable", "stationary", "energy-efficient", "classic",
    "modern", "retro", "kids", "adult", "professional", "beginner",
    "vegan", "organic", "fair", "limited", "exclusive", "refurbished",
    "original", "compatible", "spare-part", "accessory", "set", "single",
    "double", "small", "medium", "large-format", "matte", "glossy",
    "soft", "hard", "flexible", "rigid",
]
REVIEW_TEXTS = [
    "Good value for the price.",
    "Works as expected.",
    "Would buy again.",
    "Delivery was fast.",
    "Quality is acceptable.",
    "Not perfect, but useful.",
    "Exactly what I needed.",
    "Packaging was damaged.",
]


def _weighted(rng: random.Random, weighted: list[tuple[str, int]]) -> str:
    """Waehlt einen Wert passend zu seinem Anteil aus."""
    total = sum(w for _, w in weighted)
    pick = rng.randrange(total)
    for value, weight in weighted:
        if pick < weight:
            return value
        pick -= weight
    return weighted[-1][0]


def make_doc(i: int) -> dict:
    """Erzeugt Produkt i. Gleiches i ergibt immer dasselbe Produkt."""
    rng = random.Random(DOC_SEED * 1_000_003 + i)
    category = _weighted(rng, CATEGORIES)
    price = round(min(5000.0, max(5.0, math.exp(rng.gauss(4.0, 0.9)))), 2)
    color = COLORS[rng.randrange(len(COLORS))]
    material = MATERIALS[rng.randrange(len(MATERIALS))]
    attrs = {
        "color": color,
        "material": material,
        "weight_g": rng.randrange(50, 20_000),
        "stock": rng.randrange(0, 500),
        "dimensions": {
            "length_cm": round(rng.uniform(5.0, 120.0), 1),
            "width_cm": round(rng.uniform(5.0, 120.0), 1),
            "height_cm": round(rng.uniform(2.0, 80.0), 1),
        },
    }
    # Felder, die es nur bei einer Kategorie gibt
    if category == "tech":
        attrs["voltage"] = rng.choice([110, 230])
        attrs["warranty_months"] = rng.choice([12, 24, 36])
    elif category == "fashion":
        attrs["size"] = rng.choice(["XS", "S", "M", "L", "XL"])
    elif category == "auto":
        attrs["part_number"] = f"PN-{rng.randrange(100000, 999999)}"
    n_reviews = rng.randrange(0, 4)
    reviews = []
    for _ in range(n_reviews):
        reviews.append({
            "rating": rng.randrange(1, 6),
            "author": f"user-{rng.randrange(1, 5000):04d}",
            "text": rng.choice(REVIEW_TEXTS),
        })
    tags = sorted(rng.sample(TAGS, rng.randrange(4, 9)))
    created = date(2024, 1, 1) + timedelta(days=rng.randrange(0, 730))
    return {
        "_id": i,
        "sku": f"SKU-{i:08d}",
        "name": f"Product {i:07d}",
        "description": f"Catalog item {i:07d} in category {category}.",
        "category": category,
        "brand": BRANDS[rng.randrange(len(BRANDS))],
        "price": price,
        "attributes": attrs,
        "tags": tags,
        "reviews": reviews,
        "active": rng.random() < 0.9,
        "created_at": created.isoformat(),
    }


def read_docs(n: int):
    """Liest die Produkte aus data/docs_<n>.csv, eins nach dem anderen."""
    path = DATA / f"docs_{n}.csv"
    if not path.exists():
        raise SystemExit(f"{path} fehlt. Zuerst prepare_data.py ausfuehren.")
    with path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            yield json.loads(row["doc"])


# ------------------------------------------------------------------- Abfragen

# Die vier Abfragen (Workloads) aus Kapitel 3 der Projektarbeit
QUERY_NAMES = {
    "point": "W1 Primaerschluessel",
    "color_all": "W2 Feldfilter (Farbe black)",
    "multi_filter_top100": "W3 Mehrmerkmalsfilter",
    "nested_length": "W4 Verschachtelte Eigenschaft (Laenge > 30 cm)",
}
SYSTEM_NAMES = {"postgres": "PostgreSQL", "mongo": "MongoDB"}
MODE_NAMES = {"baseline": "ohne Indexierung", "optimized": "mit Indexierung"}

# Die Werte, nach denen W1 bis W4 filtern
DOC_QUERY = {
    "category": "tech",
    "color": "black",
    "price_min": 100.0,
    "price_max": 500.0,
    "length_min_cm": 30.0,
}


def ids_of(docs) -> list[int]:
    """Sortierte IDs einer Ergebnisliste - fuer den Vergleich beider Systeme."""
    return sorted(doc["_id"] for doc in docs)


def expected_results(n: int) -> dict:
    """Berechnet die richtigen Antworten auf W1 bis W4 direkt aus der CSV.

    Damit pruefen wir beide Datenbanken gegen dieselbe Quelle.
    """
    q = DOC_QUERY
    point = None
    colors = []
    nested = []
    matches = []
    for doc in read_docs(n):
        if doc["_id"] == n // 2:
            point = doc
        if doc["attributes"]["color"] == q["color"]:
            colors.append(doc["_id"])
        if doc["attributes"]["dimensions"]["length_cm"] > q["length_min_cm"]:
            nested.append(doc["_id"])
        if (doc["category"] == q["category"]
                and doc["attributes"]["color"] == q["color"]
                and q["price_min"] <= doc["price"] <= q["price_max"]):
            matches.append((-doc["price"], doc["_id"]))
    # Wie in W3: Preis absteigend, bei gleichem Preis die kleinere ID zuerst
    top100 = [doc_id for _, doc_id in sorted(matches)[:100]]
    return {
        "point": point,
        "color_all": sorted(colors),
        "multi_filter_top100": top100,
        "nested_length": sorted(nested),
    }


def check_results(queries: dict, expected: dict) -> None:
    """Bricht ab, wenn eine Datenbank eine falsche Antwort liefert."""
    for name, run_query in queries.items():
        result = run_query()
        if name in ("color_all", "nested_length"):
            result = ids_of(result)
        if result != expected[name]:
            raise SystemExit(f"Falsches Ergebnis bei {QUERY_NAMES[name]}")
    print("Ergebnisse von W1 bis W4 stimmen mit der CSV ueberein")


# ---------------------------------------------------------------- Zeitmessung

WARMUP = 20         # Aufwaerm-Durchlaeufe, sie zaehlen nicht mit
MEASUREMENTS = 10   # Messungen je Abfrage und Indexmodus (10 + 10 = 20 je Workload)


def warm_up(queries: dict) -> None:
    """Fuehrt jede Abfrage 20 Mal aus, damit die Daten im Speicher liegen."""
    for _ in range(WARMUP):
        for run_query in queries.values():
            run_query()


def percentile(values: list[float], p: float) -> float:
    """p-Perzentil: p = 50 ist der Median, p = 95 der 95-%-Wert."""
    values = sorted(values)
    pos = (len(values) - 1) * p / 100
    lower = int(pos)
    upper = min(lower + 1, len(values) - 1)
    return values[lower] + (values[upper] - values[lower]) * (pos - lower)


def measure(run_query) -> dict:
    """Misst eine Abfrage 10 Mal und liefert p50, p95 und alle Zeiten in ms."""
    times = []
    for _ in range(MEASUREMENTS):
        start = time.perf_counter()
        run_query()
        times.append((time.perf_counter() - start) * 1000)
    return {
        "p50": round(percentile(times, 50), 3),
        "p95": round(percentile(times, 95), 3),
        "n": len(times),
        "raw": [round(t, 3) for t in times],
    }


# --------------------------------------------------------------- RAM und CPU

def to_mb(text: str) -> float:
    """Wandelt eine Angabe von docker stats, z. B. '368.2MiB', in MB um."""
    text = text.strip()
    for unit, factor in (("GiB", 1024), ("MiB", 1), ("KiB", 1 / 1024), ("B", 1 / 1024 / 1024)):
        if text.endswith(unit):
            return float(text[:-len(unit)]) * factor
    return 0.0


def resource_probe(container: str, queries: dict, samples: int = 5):
    """Misst RAM und CPU des Datenbank-Containers, waehrend die Abfragen laufen.

    `docker stats` braucht fuer einen Messpunkt etwa 1 bis 2 Sekunden. So lange
    laufen die Abfragen in einer Schleife. Das passiert vor der Zeitmessung,
    damit docker stats die Antwortzeiten nicht verfaelscht.
    """
    mem_mb = []
    cpu_pct = []
    probes = []
    for _ in range(samples):
        try:
            proc = subprocess.Popen(
                ["docker", "stats", "--no-stream", "--format",
                 "{{.MemUsage}}|{{.CPUPerc}}", container],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        except FileNotFoundError:
            print("Hinweis: docker fehlt, RAM und CPU werden nicht gemessen")
            return None
        while proc.poll() is None:
            for run_query in queries.values():
                run_query()
        line = proc.stdout.read().strip()
        if proc.returncode != 0 or "|" not in line:
            print("Hinweis: docker stats liefert nichts, RAM und CPU fehlen")
            return None
        mem, cpu = line.split("|")
        memory = to_mb(mem.split("/")[0])          # "368.2MiB / 2GiB"
        cpu_share = float(cpu.strip().rstrip("%"))
        mem_mb.append(memory)
        cpu_pct.append(cpu_share)
        probes.append({"probe": len(probes) + 1, "mem_mb": round(memory, 1),
                       "cpu_pct": cpu_share})
    return {
        "mem_mb_max": round(max(mem_mb), 1),
        "cpu_pct_mean": round(sum(cpu_pct) / len(cpu_pct), 1),
        "samples": probes,
    }


def save_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
