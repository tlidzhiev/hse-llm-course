#!/usr/bin/env bash
set -euo pipefail
exec bash "$(dirname "$0")/../serve.sh" \
  --max-num-batched-tokens 8192 \
  --speculative-config '{"method": "eagle3", "model": "AngelSlim/Qwen3-8B_eagle3", "num_speculative_tokens": 3}' \
  "$@"
