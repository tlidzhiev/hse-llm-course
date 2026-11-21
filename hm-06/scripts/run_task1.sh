#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/common.sh

REPEATS="${REPEATS:-2}"
if (( $# )); then cfgs=("$@"); else cfgs=($(ls configs/*.sh | xargs -n1 basename | sed 's/\.sh$//')); fi

for cfg in "${cfgs[@]}"; do
  for i in $(seq 1 "$REPEATS"); do
    out="results/task1/$cfg/run$i"
    if [[ -d "$out" ]]; then echo "skip $out (exists)"; continue; fi
    start_server "configs/$cfg.sh" "$out.server.log" || { echo "FAILED $cfg"; continue; }
    bash benchmark.sh "$out" || echo "benchmark failed: $out"
    dump_metrics "$out/metrics.prom"
    stop_server
  done
done
