# Messungen aus Kapitel 3 und 4

Umgebung: `compose.yaml` mit MongoDB 7.0.45, PostgreSQL 16.4 und einem
Python-Runner (je Datenbank 2 CPU-Kerne, 2 GB RAM). Aufbau, Datenmodell und
Workloads wie in Kapitel 2 und 3 der Projektarbeit (`../Projekt_w2fix.md`).

## Workloads

| Nr. | Abfrage | PostgreSQL (JSONB) | MongoDB |
|---|---|---|---|
| W1 | Ein Produkt über die ID lesen | `WHERE id = %s` | `find_one({_id})` |
| W2 | Alle Produkte mit Farbe „black" holen | `doc->'attributes'->>'color' = %s` | `find({"attributes.color": "black"})` |
| W3 | Kategorie + Farbe + Preis 100–500, nach Preis sortiert, Top-100 | `ORDER BY price DESC LIMIT 100` | `sort({price:-1}).limit(100)` |
| W4 | Alle Produkte mit Länge über 30 cm holen | `doc->'attributes'->'dimensions'->>'length_cm' > 30` | `find({"attributes.dimensions.length_cm": {"$gt": 30}})` |

Indexe: Baseline = nur der Primärschlüssel. Optimiert = PostgreSQL
Ausdrucksindex auf `attributes.color` (`products_color`) plus gemischter Index
(Kategorie, Farbe, Preis); MongoDB Index auf `attributes.color` plus
gemischter Index (Kategorie, Farbe, Preis). Damit hat jedes System genau
einen Index je Workload.

Messprozedur je Lauf wie in Kapitel 3: Datenbank neu anlegen, CSV importieren,
Indexe bauen, 20 Aufwärm-Abfragen je Workload, dann jeder Workload 10 Mal.
Mit und ohne Indexierung sind das 20 Messungen je Workload und Datensatz;
mit beiden Datensätzen sind es 160 Durchläufe insgesamt. Berichtet werden
p50 und p95, zusätzlich die EXPLAIN-Pläne. RAM/CPU wird nur in getrennten
Proben (`docker stats`, 10 Proben je Lauf) gemessen, nie während der
Zeitmessung.

## Ausführen

```bash
docker compose build
docker compose run --rm runner python prepare_data.py          # data/docs_10000.csv, data/docs_100000.csv
docker compose run --rm runner bash scripts/run_measurements.sh 10000 100000
docker compose run --rm runner bash scripts/run_resource_probes.sh          # 80 RAM/CPU-Proben
```

Auswertung (uv venv mit `tabulate` und `matplotlib`, da nur für die
Ausgabe nötig):

```bash
uv venv .venv
uv pip install --python .venv/Scripts/python.exe tabulate matplotlib
.venv/Scripts/python.exe scripts/report.py
.venv/Scripts/python.exe scripts/make_plots.py    # schreibt results/charts/*.png
```

`scripts/report.py` gibt die Tabellen der Arbeit aus: die p50/p95-Tabellen
aus Kapitel 4 (je Workload), RAM/CPU je Lauf (Mittel der Proben, zu Abb. 3)
und die EXPLAIN-Index-Tabelle aus Kapitel 3 (benutzter Index je Workload
und Indexmodus, aus den Plänen der Messläufe, ohne neue Abfragen).
`scripts/make_plots.py` erzeugt die vier Abbildungen der Arbeit in
`results/charts/`: Antwortzeiten p50/p95 bei 100.000 (01, Abb. 6) und bei
10.000 Dokumenten (02, Abb. 5), Indexnutzen als Faktor (04, Abb. 2) und
Ressourcenverbrauch (05, Abb. 3). Farben sind über alle Abbildungen gleich:
PostgreSQL blau, MongoDB grün, „ohne Indexierung“ hell und schraffiert.

## Dateien

```text
compose.yaml                       MongoDB, PostgreSQL, Runner mit Limits
docker/runner.Dockerfile           Python 3.12 mit pymongo, psycopg, Docker-CLI
common.py                          Testdaten (make_doc) und Messhelfer
prepare_data.py                    schreibt die Testdaten-CSV
bench/bench_postgres.py            ein Messlauf PostgreSQL (JSONB)
bench/bench_mongo.py               ein Messlauf MongoDB
bench/probe_resources.py           RAM/CPU-Proben eines Laufs (10 Proben, getrennt von der Zeitmessung)
scripts/run_measurements.sh        alle Läufe je Datenmenge
scripts/run_resource_probes.sh     alle RAM/CPU-Proben je Datenmenge
scripts/make_plots.py              die vier Abbildungen der Arbeit in results/charts/
scripts/report.py                  Tabellen aus Kapitel 3 (EXPLAIN) und Kapitel 4 (p50/p95, RAM/CPU)
data/                              Testdaten (erzeugt, nicht im Git)
results/                           Messergebnisse je Lauf und charts/
                                   charts/ enthält die vier Abbildungen der Arbeit (01, 02, 04, 05)
                                   beispieldokument.png (Abb. 4) und
                                   beispieldokument_verschachtelt.png (Abb. 1, Ausschnitt)
```
