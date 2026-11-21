#!/usr/bin/env bash
URL="${URL:-http://localhost:8000}"
READY_TIMEOUT="${READY_TIMEOUT:-1800}"   # загрузка весов + torch.compile + захват CUDA-графов
SERVER_PID=""

start_server() {  # $1 = путь к configs/XX.sh, $2 = файл лога
  local cfg="$1" log="$2"
  mkdir -p "$(dirname "$log")"
  echo "[$(date +%T)] start $(basename "$cfg") -> $log"
  # setsid: свой process group, чтобы убить vLLM вместе со всеми воркерами
  setsid bash "$cfg" >"$log" 2>&1 &
  SERVER_PID=$!
  local t=0
  until curl -fsS "$URL/health" >/dev/null 2>&1; do
    if ! kill -0 "$SERVER_PID" 2>/dev/null; then
      echo "server died, see $log"; tail -n 50 "$log"; return 1
    fi
    sleep 5; t=$((t + 5))
    if (( t >= READY_TIMEOUT )); then echo "server not ready in ${READY_TIMEOUT}s"; stop_server; return 1; fi
  done
  echo "[$(date +%T)] ready after ${t}s"
}

dump_metrics() {  # $1 = файл; Prometheus-метрики vLLM (в т.ч. acceptance спекдека)
  curl -fsS "$URL/metrics" >"$1" 2>/dev/null || echo "WARN: /metrics unavailable"
}

stop_server() {
  [[ -z "$SERVER_PID" ]] && return 0
  echo "[$(date +%T)] stop server"
  kill -TERM -- "-$SERVER_PID" 2>/dev/null || true
  for _ in $(seq 1 60); do kill -0 "$SERVER_PID" 2>/dev/null || break; sleep 1; done
  kill -KILL -- "-$SERVER_PID" 2>/dev/null || true
  wait "$SERVER_PID" 2>/dev/null || true
  SERVER_PID=""
  # ждём, пока порт освободится
  for _ in $(seq 1 30); do curl -fsS "$URL/health" >/dev/null 2>&1 || break; sleep 1; done
}

trap stop_server EXIT INT TERM
