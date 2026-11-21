#!/usr/bin/env bash
set -euo pipefail
exec bash "$(dirname "$0")/../serve.sh" \
  --gpu-memory-utilization 0.95 \
  "$@"
