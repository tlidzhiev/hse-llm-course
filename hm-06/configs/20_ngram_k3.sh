#!/usr/bin/env bash
set -euo pipefail
exec bash "$(dirname "$0")/../serve.sh" \
  --speculative-config '{"method": "ngram", "num_speculative_tokens": 3, "prompt_lookup_min": 2, "prompt_lookup_max": 4}' \
  "$@"
