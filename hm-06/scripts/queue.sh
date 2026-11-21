#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")/.."

name="${1:?usage: queue.sh NAME   (файл queues/NAME.txt)}"
q="queues/$name.txt"
done_log="queues/$name.done"
lock="queues/.$name.lock"
mkdir -p queues
touch "$q" "$done_log"
chmod a+rw "$q" "$done_log" 2>/dev/null || true  # раннер работает от root в контейнере

pop() {  # атомарно снимает первую непустую строку из очереди
  (
    flock 9
    line="$(grep -m1 -vE '^\s*(#|$)' "$q" || true)"
    [[ -z "$line" ]] && exit 0
    # удаляем первое вхождение этой строки, остальное сохраняем
    # перезаписываем на месте (а не mv), чтобы файл сохранил владельца и права хоста
    awk -v l="$line" '!d && $0 == l { d = 1; next } { print }' "$q" > "$q.tmp" && cat "$q.tmp" > "$q" && rm -f "$q.tmp"
    printf '%s\n' "$line"
  ) 9>"$lock"
}

echo "[queue $name] watching $q"
while true; do
  cmd="$(pop)"
  if [[ -z "$cmd" ]]; then
    [[ "${EXIT_WHEN_EMPTY:-0}" == 1 ]] && { echo "[queue $name] empty, exit"; break; }
    sleep 30
    continue
  fi
  echo "[queue $name] $(date '+%F %T') START: $cmd"
  start=$(date +%s)
  bash -c "$cmd"
  rc=$?
  echo "$(date '+%F %T') rc=$rc $(( $(date +%s) - start ))s  $cmd" >> "$done_log"
  echo "[queue $name] $(date '+%F %T') DONE rc=$rc: $cmd"
done
