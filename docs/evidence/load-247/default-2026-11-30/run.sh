#!/bin/bash
# 247 client trên main sau #86, #87; --search 4, thư mục lưu trống; 1 process (mặc định `API_WORKERS: 1`) và 2 process xen kẽ ABBA ABBA, 8 lượt:
#   p1 = 1 process, API_MAX_INFLIGHT 40 (mặc định): 1 × 40 + 20 = 60 kết nối
#   p2 = 2 process, API_MAX_INFLIGHT 40 (mặc định): 2 × 40 + 20 = 100 kết nối = max_connections
# Cùng code; p1 là cấu hình mặc định của compose, chưa đạt từ 11-11. DB=<URL Postgres trống> bash run.sh
set -u
: "${DB:?}"
OUT=$(cd "$(dirname "$0")" && pwd)
cd "$OUT/../../../../backend"
REL=$(realpath --relative-to=. "$OUT")  # env.json ghi đường dẫn tương đối, không lộ thư mục máy đo
i=0
for p in 1 2 2 1 1 2 2 1; do
  i=$((i + 1))
  v=p$p-$i
  inflight=40
  echo "$v $(date +%T) load=$(cut -d' ' -f1-3 /proc/loadavg)" >> "$OUT/run-log.txt"
  API_MAX_INFLIGHT=$inflight uv run python scripts/load_vt018.py --db "$DB" --clients 247 --threshold 2.0 \
    --api-workers "$p" --client-procs 4 --search 4 --out "$REL/$v" > /dev/null 2>&1
  echo "$v exit=$? $(date +%T) load=$(cut -d' ' -f1-3 /proc/loadavg)" >> "$OUT/run-log.txt"
  sleep 30
done
echo DONE >> "$OUT/run-log.txt"
