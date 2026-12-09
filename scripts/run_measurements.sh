#!/usr/bin/env bash
# Misst eine oder mehrere Datenmengen: je Groesse 2 Systeme x 2 Indexmodi.
# Jeder Lauf importiert die CSV, baut die Indexe, waermt auf und misst jeden
# Workload 10 Mal. Mit Indexierung (optimized) und ohne (baseline) sind das
# 20 Messungen je Workload und Datensatz.
#
#   docker compose run --rm runner bash scripts/run_measurements.sh 10000
#   docker compose run --rm runner bash scripts/run_measurements.sh 10000 100000
set -euo pipefail
cd "$(dirname "$0")/.."

SIZES=("$@")
if [ ${#SIZES[@]} -eq 0 ]; then
  SIZES=(10000 100000)
fi

for size in "${SIZES[@]}"; do
  for system in mongo postgres; do
    for mode in baseline optimized; do
      echo "=== ${size} Produkte: ${system} ${mode} ==="
      python "bench/bench_${system}.py" --size "$size" --index-mode "$mode" \
        --output "results/${size}/${system}_${mode}.json"
    done
  done
done
