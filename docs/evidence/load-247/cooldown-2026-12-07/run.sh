#!/bin/bash
# 247 client như compose-default (4 process, API_MAX_INFLIGHT 20, --search 4), nhưng trước mỗi lượt
# chờ load 1 phút của máy xuống dưới 3,0 (tối đa 10 phút). Hỏi: lượt chậm có do máy còn bận từ lượt trước?
# DB=<URL Postgres trống> bash run.sh
set -u
: "${DB:?}"
OUT=$(cd "$(dirname "$0")" && pwd)
cd "$OUT/../../../../backend"
REL=$(realpath --relative-to=. "$OUT")
machine() {
  echo "load=$(cut -d' ' -f1-3 /proc/loadavg) ac=$(cat /sys/class/power_supply/AC/online 2>/dev/null)" \
    "profile=$(powerprofilesctl get 2>/dev/null) mhz=$(awk '/MHz/{s+=$4;n++}END{printf "%.0f",s/n}' /proc/cpuinfo)"
}
for i in 1 2 3 4; do
  v=cool-$i
  t0=$(date +%s)
  while awk '{exit !($1 >= 3.0)}' /proc/loadavg && [ $(( $(date +%s) - t0 )) -lt 600 ]; do sleep 5; done
  echo "$v $(date +%T) waited=$(( $(date +%s) - t0 ))s $(machine)" >> "$OUT/run-log.txt"
  API_MAX_INFLIGHT=20 uv run python scripts/load_vt018.py --db "$DB" --clients 247 --threshold 2.0 \
    --api-workers 4 --client-procs 4 --search 4 --out "$REL/$v" > /dev/null 2>&1
  echo "$v exit=$? $(date +%T) $(machine)" >> "$OUT/run-log.txt"
done
echo DONE >> "$OUT/run-log.txt"
