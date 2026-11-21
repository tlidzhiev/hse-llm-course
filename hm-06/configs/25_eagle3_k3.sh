#!/usr/bin/env bash
set -euo pipefail
exec bash "$(dirname "$0")/../serve.sh" \
  --speculative-config "{\"method\": \"eagle3\", \"model\": \"${EAGLE3_MODEL:-AngelSlim/Qwen3-8B_eagle3}\", \"num_speculative_tokens\": 3}" \
  "$@"
