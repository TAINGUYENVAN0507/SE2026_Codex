#!/bin/bash
# 247 client trên main 176d1c0 (backend/app như 11-30); --search 4, thư mục lưu trống; 1 và 2 process xen kẽ ABBA ABBA, 8 lượt.
# Giống hệt run.sh ngày 11-30, thêm nguồn điện, power profile và tần số CPU trung bình mỗi lượt.
#   p1 = 1 process, API_MAX_INFLIGHT 40: 1 × 40 + 20 = 60 kết nối
#   p2 = 2 process, API_MAX_INFLIGHT 40: 2 × 40 + 20 = 100 kết nối = max_connections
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
for p in 1 2 2 1 1 2 2 1; do
  i=$((i + 1))
  v=p$p-$i
  echo "$v $(date +%T) $(machine)" >> "$OUT/run-log.txt"
  API_MAX_INFLIGHT=40 uv run python scripts/load_vt018.py --db "$DB" --clients 247 --threshold 2.0 \
    --api-workers "$p" --client-procs 4 --search 4 --out "$REL/$v" > /dev/null 2>&1
  echo "$v exit=$? $(date +%T) $(machine)" >> "$OUT/run-log.txt"
  sleep 30
done
echo DONE >> "$OUT/run-log.txt"
