#!/usr/bin/env bash
set -euo pipefail
exec bash "$(dirname "$0")/../serve.sh" \
  --speculative-config '{"method": "eagle3", "model": "RedHatAI/Qwen3-8B-speculator.eagle3", "num_speculative_tokens": 3}' \
  "$@"
