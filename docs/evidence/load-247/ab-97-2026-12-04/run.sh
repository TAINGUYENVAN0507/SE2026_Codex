#!/bin/bash
# A/B 247 client: pre = main 0dd3158 (trước #97), post = main a704f48 (sau #97, #98). Mỗi bản chạy từ worktree riêng
# của chính nó (harness và app cùng bản). 4 process, API_MAX_INFLIGHT 20, --search 4, thư mục lưu trống.
# Thứ tự pre post post pre pre post post pre, nghỉ 30 s. Kết quả ghi trong worktree rồi chép vào thư mục này.
# PRE=<worktree 0dd3158> POST=<worktree a704f48> DB=<URL Postgres trống> bash run.sh
set -u
: "${PRE:?}" "${POST:?}" "${DB:?}"
OUT=$(cd "$(dirname "$0")" && pwd)
REL=../docs/evidence/load-247/ab-97-2026-12-04  # tương đối với backend/ của từng worktree
machine() {
  echo "load=$(cut -d' ' -f1-3 /proc/loadavg) ac=$(cat /sys/class/power_supply/AC/online 2>/dev/null)" \
    "profile=$(powerprofilesctl get 2>/dev/null) mhz=$(awk '/MHz/{s+=$4;n++}END{printf "%.0f",s/n}' /proc/cpuinfo)"
}
i=0
for v in pre post post pre pre post post pre; do
  i=$((i + 1))
  if [ "$v" = pre ]; then W=$PRE; else W=$POST; fi
  echo "$v-$i $(date +%T) $(machine)" >> "$OUT/run-log.txt"
  (cd "$W/backend" && API_MAX_INFLIGHT=20 uv run python scripts/load_vt018.py --db "$DB" --clients 247 --threshold 2.0 \
    --api-workers 4 --client-procs 4 --search 4 --out "$REL/$v-$i" > /dev/null 2>&1)
  echo "$v-$i exit=$? $(date +%T) $(machine)" >> "$OUT/run-log.txt"
  mkdir -p "$OUT/$v-$i" && cp -r "$W/docs/evidence/load-247/ab-97-2026-12-04/$v-$i/." "$OUT/$v-$i/"
  sleep 30
done
echo DONE >> "$OUT/run-log.txt"
