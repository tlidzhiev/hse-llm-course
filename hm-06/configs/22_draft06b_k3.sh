#!/usr/bin/env bash
set -euo pipefail
exec bash "$(dirname "$0")/../serve.sh" \
  --speculative-config '{"model": "Qwen/Qwen3-0.6B", "num_speculative_tokens": 3}' \
  "$@"
