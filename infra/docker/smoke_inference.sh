#!/usr/bin/env bash
# Smoke test image suy luận trên máy không có GPU (CI, máy dev), trước khi đẩy image lên registry.
#
#   infra/docker/smoke_inference.sh <image>
#
# Kiểm:
#   1. Thiếu INFERENCE_TOKEN: container dừng, báo cách sửa.
#   2. Không có GPU mà ASR_DEVICE=cuda: container dừng, báo cách sửa.
#   3. Chạy Whisper trên CPU, không mạng (--network none): model có sẵn trong image.
#      /health ok, POST /v1/asr có token trả 200, không token trả 401.
#      Gipformer không tải được vì không có mạng: vẫn trả kết quả của Whisper.
#   4. Chạy bằng user không phải root, không có pyannote (model gated) và Gipformer (CC BY-NC)
#      trong image.
#   5. Token không xuất hiện trong log.
set -euo pipefail

image=${1:?Cách dùng: infra/docker/smoke_inference.sh <image>}
name="inference-smoke-$$"
token=$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')
out=$(mktemp)
cleanup() {
    docker rm -f "$name" >/dev/null 2>&1 || true
    rm -f "$out"
}
trap cleanup EXIT

fail() {
    echo "FAIL: $*" >&2
    exit 1
}

expect_refusal() {
    local label=$1 hint=$2
    shift 2
    if timeout 120 docker run --rm --network none "$@" "$image" >"$out" 2>&1; then
        fail "$label: container lẽ ra phải dừng với lỗi"
    fi
    grep -q -- "$hint" "$out" || {
        cat "$out" >&2
        fail "$label: thiếu hướng dẫn '$hint'"
    }
    echo "ok   $label"
}

expect_refusal "thiếu token" "openssl rand -hex 32" -e ASR_DEVICE=cpu -e TUNNEL=0
expect_refusal "không có GPU" "--gpus all" -e INFERENCE_TOKEN="$token" -e TUNNEL=0

docker run -d --name "$name" --network none \
    -e INFERENCE_TOKEN="$token" \
    -e ASR_DEVICE=cpu -e ASR_COMPUTE_TYPE=int8 \
    -e INFERENCE_STAGES=asr -e TUNNEL=0 \
    "$image" >/dev/null

# Chạy trong container: --network none nên chỉ gọi được qua loopback của nó.
probe() {
    docker exec -i "$name" python - <<'PY'
import io, json, math, os, struct, sys, time, urllib.error, urllib.request, wave

base = "http://127.0.0.1:8100"
deadline = time.monotonic() + 600
while True:
    try:
        health = json.load(urllib.request.urlopen(base + "/health", timeout=5))
        if health["status"] == "ok":
            break
        if health["status"] == "error":
            sys.exit(f"health error: {health}")
    except (OSError, ValueError):
        pass
    if time.monotonic() > deadline:
        sys.exit("server không sẵn sàng sau 600 giây")
    time.sleep(2)
print("ok   /health", health["engines"])

buf = io.BytesIO()
with wave.open(buf, "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(16000)
    w.writeframes(b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / 16000)))
        for i in range(16000 * 5)
    ))
audio = buf.getvalue()

def post(headers):
    req = urllib.request.Request(base + "/v1/asr", data=audio, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None

status, body = post({"Authorization": "Bearer " + os.environ["INFERENCE_TOKEN"]})
if status != 200 or "segments" not in body or "model" not in body:
    sys.exit(f"ASR có token: {status} {body}")
if "gipformer" in body["model"]:
    sys.exit(f"không có mạng mà vẫn báo dùng Gipformer: {body['model']}")
print("ok   POST /v1/asr 200,", body["model"])
status, _ = post({})
if status != 401:
    sys.exit(f"ASR không token trả {status}, cần 401")
print("ok   POST /v1/asr không token 401")
PY
}

if ! probe; then
    docker logs "$name" 2>&1 | tail -40 >&2
    fail "server trong container"
fi

uid=$(docker exec "$name" id -u)
[ "$uid" != 0 ] || fail "container chạy bằng root"
echo "ok   chạy bằng uid $uid"

if docker exec "$name" sh -c 'ls -d /models/huggingface/hub/models--pyannote--* 2>/dev/null' | grep -q .; then
    fail "image chứa model pyannote (gated, không được phát hành công khai)"
fi
echo "ok   không có pyannote trong image"

found=$(docker run --rm --network none --entrypoint find "$image" /models -iname '*gipformer*')
[ -z "$found" ] || fail "image chứa model Gipformer (CC BY-NC 4.0, không phát hành kèm image)"
echo "ok   không có Gipformer trong image"

docker logs "$name" >"$out" 2>&1
if grep -qF "$token" "$out"; then
    fail "token xuất hiện trong log"
fi
echo "ok   token không có trong log"
echo "Smoke test image suy luận: đạt"
