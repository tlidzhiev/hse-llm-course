#!/usr/bin/env bash
set -euo pipefail
exec bash "$(dirname "$0")/../serve.sh" \
  --max-num-batched-tokens 16384 \
  "$@"
