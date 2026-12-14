#!/usr/bin/env bash
# Smoke test một bản đã deploy (job staging của cd.yml, hoặc sau `scripts/deploy.sh up`).
#
#   scripts/deploy_smoke.sh [BASE_URL]     # mặc định http://127.0.0.1:8080
#
# Audio thử: SMOKE_AUDIO=đường/dẫn.wav, mặc định tự sinh 5 giây sóng sin (repo không chứa audio).
# Sóng sin đủ cho pipeline giả (job staging); với pipeline thật nên đưa file có tiếng nói.
#
# Đi đúng đường người dùng qua Nginx: trang web, /health, tạo tài khoản thử, đăng nhập, tải
# file mẫu lên, chờ xử lý xong, đọc transcript, xuất biên bản. Cuối cùng xóa cuộc họp thử.
# Tài khoản thử (smoke-<số ngẫu nhiên>@example.com) không bị xóa: API chưa có lệnh xóa user.
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
BASE=${1:-http://127.0.0.1:8080}
WAIT_SEC=${SMOKE_WAIT_SEC:-600}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
SAMPLE=${SMOKE_AUDIO:-$WORK/smoke.wav}
if [ -z "${SMOKE_AUDIO:-}" ]; then
    python3 - "$SAMPLE" <<'PY'
import math, struct, sys, wave
rate = 16000
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate)))
        for i in range(rate * 5)
    ))
PY
fi

fail() { echo "SMOKE FAIL: $*" >&2; exit 1; }
step() { echo "== $*"; }

expect_status() {  # expect_status CODE METHOD PATH [curl args...]
    local want=$1 method=$2 path=$3 got
    shift 3
    got=$(curl -s -o "$WORK/body" -w '%{http_code}' -X "$method" -b "$WORK/cj" -c "$WORK/cj" \
        "$@" "$BASE$path")
    [ "$got" = "$want" ] || fail "$method $path trả $got, cần $want: $(head -c 300 "$WORK/body")"
}

json() { python3 -c "import json,sys; d=json.load(open('$WORK/body')); print($1)"; }

step "Trang web và /health"
expect_status 200 GET /
grep -qi '<div id="root"' "$WORK/body" || fail "trang chủ không phải SPA"
expect_status 200 GET /health

step "Tạo tài khoản thử và đăng nhập"
email="smoke-$RANDOM$RANDOM@example.com"
password=$(openssl rand -hex 12)
echo "$password" | "$ROOT/scripts/deploy.sh" user "$email" "Smoke test" >/dev/null
expect_status 200 POST /api/v1/auth/login -H 'content-type: application/json' \
    -d "{\"email\":\"$email\",\"password\":\"$password\"}"
expect_status 200 GET /api/v1/auth/me

step "Tải file mẫu lên"
expect_status 201 POST /api/v1/meetings -H "Idempotency-Key: smoke-$RANDOM$RANDOM" \
    -F "file=@$SAMPLE;type=audio/wav" -F "title=Smoke test deploy" -F "consent_confirmed=true"
meeting=$(json "d['meeting']['id']")

step "Chờ xử lý (tối đa ${WAIT_SEC} giây)"
status=""
for ((i = 0; i < WAIT_SEC; i += 3)); do
    expect_status 200 GET "/api/v1/meetings/$meeting"
    status=$(json "d['status']")
    case "$status" in ready | partial | failed) break ;; esac
    sleep 3
done
[ "$status" = ready ] || fail "cuộc họp ở trạng thái '$status': $(json "d['artifacts']")"

step "Transcript, tóm tắt, xuất biên bản"
expect_status 200 GET "/api/v1/meetings/$meeting/transcript"
segments=$(json "len(d['segments'])")
[ "$segments" -gt 0 ] || fail "transcript rỗng"
expect_status 200 GET "/api/v1/meetings/$meeting/export?format=md"

step "Xóa cuộc họp thử"
expect_status 204 DELETE "/api/v1/meetings/$meeting"

echo "SMOKE OK: $BASE, $segments đoạn transcript"
