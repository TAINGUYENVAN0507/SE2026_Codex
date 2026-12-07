#!/bin/bash
# A/B max_connections của Postgres 16 cục bộ: 100 (như các ngày trước) và 300 (cluster tạo lại ngày 12-07),
# xen kẽ ABBA ABBA, 8 lượt 247 client như compose-default (4 process, API_MAX_INFLIGHT 20, --search 4).
# Khởi động lại Postgres trước mỗi lượt với giá trị của lượt đó.
# DB=<URL Postgres trống> PGDATA=<thư mục cluster> bash run.sh
set -u
: "${DB:?}" "${PGDATA:?}"
export PATH=/usr/lib/postgresql/16/bin:$PATH
OUT=$(cd "$(dirname "$0")" && pwd)
cd "$OUT/../../../../backend"
REL=$(realpath --relative-to=. "$OUT")
machine() {
  echo "load=$(cut -d' ' -f1-3 /proc/loadavg) ac=$(cat /sys/class/power_supply/AC/online 2>/dev/null)" \
    "profile=$(powerprofilesctl get 2>/dev/null) mhz=$(awk '/MHz/{s+=$4;n++}END{printf "%.0f",s/n}' /proc/cpuinfo)"
}
i=0
for m in 100 300 300 100 100 300 300 100; do
  i=$((i + 1))
  v=mc$m-$i
  pg_ctl -D "$PGDATA" -m fast stop > /dev/null
  setsid nohup pg_ctl -D "$PGDATA" -l "$PGDATA/../pg.log" \
    -o "-p 55432 -k '' -h '127.0.0.1,::1' -c max_connections=$m" start > /dev/null 2>&1 < /dev/null
  until pg_isready -h 127.0.0.1 -p 55432 -q; do sleep 0.5; done
  echo "$v $(date +%T) max_connections=$(psql -h 127.0.0.1 -p 55432 -U postgres -Atc 'show max_connections') $(machine)" >> "$OUT/run-log.txt"
  API_MAX_INFLIGHT=20 uv run python scripts/load_vt018.py --db "$DB" --clients 247 --threshold 2.0 \
    --api-workers 4 --client-procs 4 --search 4 --out "$REL/$v" > /dev/null 2>&1
  echo "$v exit=$? $(date +%T) $(machine)" >> "$OUT/run-log.txt"
  sleep 30
done
echo DONE >> "$OUT/run-log.txt"
