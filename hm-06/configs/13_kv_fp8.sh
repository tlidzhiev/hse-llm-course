#!/usr/bin/env bash
set -euo pipefail
exec bash "$(dirname "$0")/../serve.sh" \
  --kv-cache-dtype fp8 \
  "$@"
