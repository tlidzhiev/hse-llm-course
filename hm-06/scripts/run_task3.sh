#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/common.sh

CFG="${1:-27_tuned_eagle3}"
RPMS="${RPMS:-120 240 480 720 960 1200 1500}"

for rpm in $RPMS; do
  out="results/task3/$CFG/rpm$rpm"
  if [[ -d "$out" ]]; then echo "skip $out (exists)"; continue; fi
  start_server "configs/$CFG.sh" "$out.server.log" || { echo "FAILED $CFG"; exit 1; }
  bash load_test.sh "$rpm" "$out" || echo "load test failed: $out"
  dump_metrics "$out/metrics.prom"
  stop_server
done
