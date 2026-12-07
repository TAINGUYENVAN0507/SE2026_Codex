#!/bin/bash
# 40 client, --search 4, thư mục lưu trống, trên main 13a8c8e (sau #100, #101) cộng các commit test/tài liệu của C.
# 1 process (như mọi ngày từ 11-10) và 4 process (mặc định Compose, API_MAX_INFLIGHT 20) xen kẽ ABBA ABBA ABBA, 12 lượt.
# DB=<URL Postgres trống> bash run.sh
set -u
: "${DB:?đặt DB=postgresql+psycopg://...}"
OUT=$(cd "$(dirname "$0")" && pwd)
cd "$OUT/../../../../backend"
REL=$(realpath --relative-to=. "$OUT")  # env.json ghi đường dẫn tương đối, không lộ thư mục máy đo
i=0
for p in 1 4 4 1 1 4 4 1 1 4 4 1; do
  i=$((i + 1))
  v=p$p-$i
  if [ "$p" = 4 ]; then inflight=20; else inflight=40; fi
  echo "$v $(date +%T) load=$(cut -d' ' -f1-3 /proc/loadavg)" >> "$OUT/run-log.txt"
  API_MAX_INFLIGHT=$inflight uv run python scripts/load_vt018.py --db "$DB" --clients 40 --threshold 1.5 \
    --api-workers "$p" --search 4 --out "$REL/$v" > /dev/null 2>&1
  echo "$v exit=$? $(date +%T) load=$(cut -d' ' -f1-3 /proc/loadavg)" >> "$OUT/run-log.txt"
  sleep 15
done
echo DONE >> "$OUT/run-log.txt"
