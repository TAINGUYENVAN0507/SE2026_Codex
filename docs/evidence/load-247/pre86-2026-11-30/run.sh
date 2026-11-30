#!/bin/bash
# 247 client, 2 process API (`API_MAX_INFLIGHT` 40), --search 4, thư mục lưu trống; xen kẽ ABBA ABBA, 8 lượt:
#   pre86 = main 14e7637 (sau #85; trước #86, #87)
#   main  = main sau #86, #87 (e9e8816; working tree có thêm commit test của C, backend/app như e9e8816)
# Thêm sau khi 8 lượt 1 và 2 process trên main đều trượt mốc (../default-2026-11-30/), để xem phần chậm do #86 hay do máy.
# Harness (backend/scripts) giống hệt ở hai bản; uv.lock của main có thêm httpx2 (nhóm dev).
# WOLD=<worktree 14e7637> DB=<URL Postgres trống> bash run.sh
# Lượt của worktree chạy với --out tương đối trong worktree rồi chép về đây, để env.json không ghi
# đường dẫn của máy đo. stdout không giữ vì trùng với summary.md của mỗi lượt.
set -u
: "${DB:?}" "${WOLD:?}"
OUT=$(cd "$(dirname "$0")" && pwd)
NEW="$OUT/../../../../backend"
REL=$(cd "$NEW" && realpath --relative-to=. "$OUT")
i=0
for app in pre86 main main pre86 pre86 main main pre86; do
  i=$((i + 1))
  v=$app-$i
  echo "$v $(date +%T) load=$(cut -d' ' -f1-3 /proc/loadavg)" >> "$OUT/run-log.txt"
  ARGS=(--db "$DB" --clients 247 --threshold 2.0 --api-workers 2 --client-procs 4 --search 4)
  if [ "$app" = pre86 ]; then
    (cd "$WOLD/backend" && rm -rf "run-$v" && uv run python scripts/load_vt018.py "${ARGS[@]}" \
      --out "run-$v" > /dev/null 2>&1); rc=$?
    cp -r "$WOLD/backend/run-$v" "$OUT/$v"
  else
    (cd "$NEW" && uv run python scripts/load_vt018.py "${ARGS[@]}" --out "$REL/$v" > /dev/null 2>&1); rc=$?
  fi
  echo "$v exit=$rc $(date +%T) load=$(cut -d' ' -f1-3 /proc/loadavg)" >> "$OUT/run-log.txt"
  sleep 30
done
echo DONE >> "$OUT/run-log.txt"
