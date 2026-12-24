#!/usr/bin/env bash
# Chạy app đã cài trong máy ảo với máy chủ thật của repo (pipeline giả), rồi tắt máy chủ để thử mất kết nối.
#   E2E_DATABASE_URL=... SEED_DEMO_PASSWORD=... mobile/e2e/run.sh http://10.0.2.2:14173
set -euo pipefail

server=$1
cd "$(dirname "$0")"
out="$PWD/out"
mkdir -p "$out"

(cd ../../frontend && exec node e2e/stack.mjs) >"$out/stack.log" 2>&1 &
stack=$!
trap 'kill "$stack" 2>/dev/null || true; wait "$stack" 2>/dev/null || true' EXIT

for _ in $(seq 180); do
    curl -fsS -o /dev/null http://127.0.0.1:14173/api/v1/config 2>/dev/null && break
    kill -0 "$stack" || { tail -50 "$out/stack.log"; exit 1; }
    sleep 1
done

flow() {
    maestro test --env SERVER="$server" --env PASSWORD="$SEED_DEMO_PASSWORD" \
        --test-output-dir "$out/$1" --format junit --output "$out/$1.xml" "$1.yaml"
}

flow online
kill "$stack"
wait "$stack" || true
flow offline
