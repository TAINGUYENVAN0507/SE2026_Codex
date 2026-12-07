#!/bin/bash
# 247 client trên main 13a8c8e (sau #100: worker khóa hàng tóm tắt, xóa công việc bằng một câu DELETE; #101) cộng các commit test/tài liệu của C.
# Mặc định Compose: 4 process, API_MAX_INFLIGHT 20 (4 × 20 + 20 = 100 kết nối); --search 4, thư mục lưu trống; 6 lượt.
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
for i in 1 2 3 4 5 6; do
  v=p4-$i
  echo "$v $(date +%T) $(machine)" >> "$OUT/run-log.txt"
  API_MAX_INFLIGHT=20 uv run python scripts/load_vt018.py --db "$DB" --clients 247 --threshold 2.0 \
    --api-workers 4 --client-procs 4 --search 4 --out "$REL/$v" > /dev/null 2>&1
  echo "$v exit=$? $(date +%T) $(machine)" >> "$OUT/run-log.txt"
  sleep 30
done
echo DONE >> "$OUT/run-log.txt"
