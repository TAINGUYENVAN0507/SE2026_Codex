#!/bin/bash
# 20 PATCH song song trên 20 đoạn của cùng một cuộc họp, 4 process API (script của B, #100 việc 6),
# chạy lại 5 lượt trên Linux, mỗi lượt một database PostgreSQL 16 mới (script từ chối DB đã có bảng).
# PG=<URL Postgres, không kèm tên DB, ví dụ postgresql+psycopg://postgres@127.0.0.1:55432> bash run.sh
set -u
: "${PG:?}"
OUT=$(cd "$(dirname "$0")" && pwd)
cd "$OUT/../../../../backend"
REL=$(realpath --relative-to=. "$OUT")
PSQL="psql -h 127.0.0.1 -p 55432 -U postgres -q"
for i in 1 2 3 4 5; do
  $PSQL -c "drop database if exists contention$i" -c "create database contention$i"
  echo "run-$i $(date +%T) load=$(cut -d' ' -f1-3 /proc/loadavg)" >> "$OUT/run-log.txt"
  JWT_SECRET=$(openssl rand -hex 32) DATABASE_URL="$PG/contention$i" uv run python -m scripts.measure_segment_contention --out "$REL/run-$i" > /dev/null 2>&1
  echo "run-$i exit=$? $(date +%T)" >> "$OUT/run-log.txt"
  sleep 10
done
echo DONE >> "$OUT/run-log.txt"
