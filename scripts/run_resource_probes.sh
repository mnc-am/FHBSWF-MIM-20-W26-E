#!/usr/bin/env bash
# Misst RAM und CPU je Datensatz, System und Indexmodus: 10 Proben je Lauf
# (alle vier Workloads zusammen), gespeichert in
# results/<Dokumente>/<system>_<indexmodus>_resources.json.
#
#   docker compose run --rm runner bash scripts/run_resource_probes.sh
set -euo pipefail
cd "$(dirname "$0")/.."

SIZES=("$@")
if [ ${#SIZES[@]} -eq 0 ]; then
  SIZES=(10000 100000)
fi

for size in "${SIZES[@]}"; do
  for system in mongo postgres; do
    for mode in baseline optimized; do
      echo "=== ${size} Produkte: ${system} ${mode} (RAM/CPU) ==="
      python "bench/probe_resources.py" --size "$size" --system "$system" \
        --index-mode "$mode" --output "results/${size}/${system}_${mode}_resources.json"
    done
  done
done
