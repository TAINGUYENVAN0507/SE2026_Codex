#!/bin/bash
# 247 client trên main abe90c8 (sau #90: Compose mặc định 4 process, API_MAX_INFLIGHT 20); --search 4, thư mục lưu trống.
# 4 process và 2 process xen kẽ ABBA ABBA, 8 lượt:
#   p4 = 4 process, API_MAX_INFLIGHT 20: 4 × 20 + 20 = 100 kết nối (cấu hình mặc định mới của Compose)
#   p2 = 2 process, API_MAX_INFLIGHT 40: 2 × 40 + 20 = 100 kết nối
# DB=<URL Postgres trống> bash run.sh
set -u
: "${DB:?}"
OUT=$(cd "$(dirname "$0")" && pwd)
cd "$OUT/../../../../backend"
REL=$(realpath --relative-to=. "$OUT")  # env.json ghi đường dẫn tương đối, không lộ thư mục máy đo
machine() {
  echo "load=$(cut -d' ' -f1-3 /proc/loadavg) ac=$(cat /sys/class/power_supply/AC/online 2>/dev/null)" \
    "profile=$(powerprofilesctl get 2>/dev/null) mhz=$(awk '/MHz/{s+=$4;n++}END{printf "%.0f",s/n}' /proc/cpuinfo)"
}
i=0
for p in 4 2 2 4 4 2 2 4; do
  i=$((i + 1))
  v=p$p-$i
  if [ "$p" = 4 ]; then inflight=20; else inflight=40; fi
  echo "$v $(date +%T) $(machine)" >> "$OUT/run-log.txt"
  API_MAX_INFLIGHT=$inflight uv run python scripts/load_vt018.py --db "$DB" --clients 247 --threshold 2.0 \
    --api-workers "$p" --client-procs 4 --search 4 --out "$REL/$v" > /dev/null 2>&1
  echo "$v exit=$? $(date +%T) $(machine)" >> "$OUT/run-log.txt"
  sleep 30
done
echo DONE >> "$OUT/run-log.txt"
