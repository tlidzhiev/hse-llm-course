#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

rpm="${1:?usage: bench_rpm.sh RPM OUTPUT}"
output="${2:?usage: bench_rpm.sh RPM OUTPUT}"
url="${URL:-http://localhost:8000}"
data="data/requests.jsonl"
count="${REQUEST_COUNT:-$(wc -l < "$data")}"
mkdir -p "$(dirname "$output")"
mkdir "$output"

trap 'curl -fsS -X POST "$url/reset_prefix_cache" >/dev/null' EXIT
curl -fsS -X POST "$url/reset_prefix_cache" >/dev/null

rps="$(awk -v rpm="$rpm" 'BEGIN { print rpm / 60 }')"

aiperf profile --url "$url" --model Qwen/Qwen3-8B \
  --endpoint-type chat --custom-dataset-type raw_payload \
  --input-file "$data" --dataset-sampling-strategy sequential \
  --warmup-request-count 40 --warmup-concurrency 8 \
  --request-count "$count" \
  --request-rate "$rps" --arrival-pattern constant \
  --streaming --request-timeout-seconds 120 \
  --export-outputs-json --output-artifact-dir "$output/profile"
