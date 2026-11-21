#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/common.sh

NOSPEC="${1:-14_tuned}"
SPEC="${2:-27_tuned_eagle3}"
RPMS="${RPMS:-30 60 120 180 240 300 360 480 600 720 900 1200}"

for cfg in "$NOSPEC" "$SPEC"; do
  for rpm in $RPMS; do
    out="results/task2/$cfg/rpm$rpm"
    if [[ -d "$out" ]]; then echo "skip $out (exists)"; continue; fi
    start_server "configs/$cfg.sh" "$out.server.log" || { echo "FAILED $cfg"; continue 2; }
    bash scripts/bench_rpm.sh "$rpm" "$out" || echo "benchmark failed: $out"
    dump_metrics "$out/metrics.prom"
    stop_server
  done
done
