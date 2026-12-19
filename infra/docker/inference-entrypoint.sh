#!/bin/bash
# Chạy server suy luận và (TUNNEL=1) Cloudflare quick tunnel. Server dừng thì container dừng;
# tunnel chết thì mở lại, URL mới được in ra log và ghi vào /tmp/public_url.
set -euo pipefail

PORT=8100
URL_FILE=/tmp/public_url

open_tunnel() {
    local line url
    while true; do
        rm -f "$URL_FILE"
        cloudflared tunnel --no-autoupdate --url "http://127.0.0.1:$PORT" 2>&1 | while IFS= read -r line; do
            if [[ $line =~ https://[a-z0-9-]+\.trycloudflare\.com ]]; then
                url=${BASH_REMATCH[0]}
                # api.trycloudflare.com là địa chỉ của Cloudflare, có trong thông báo lỗi.
                [ "$url" = https://api.trycloudflare.com ] && continue
                echo "$url" >"$URL_FILE"
                echo "=============================================================="
                echo "INFERENCE_URL=$url"
                echo "Chép dòng trên vào .env ở máy nhà. URL đổi mỗi lần khởi động lại."
                echo "=============================================================="
            elif [[ $line == *" ERR "* ]]; then
                echo "cloudflared: $line"
            fi
        done || true
        echo "Tunnel đã đóng, mở lại sau 5 giây"
        sleep 5
    done
}

# GPU không thấy thì dừng sớm kèm cách sửa, thay vì lỗi khi nạp model.
if [ "${ASR_DEVICE:-cuda}" = cuda ] && ! python -c "import torch, sys; sys.exit(not torch.cuda.is_available())"; then
    echo "Không thấy GPU NVIDIA: chạy container với --gpus all, hoặc đặt ASR_DEVICE=cpu ASR_COMPUTE_TYPE=int8" >&2
    exit 1
fi

python -m meeting_pipeline serve-inference --host 0.0.0.0 --port "$PORT" &
server=$!
# Script là PID 1: nó thoát thì container dừng và mọi tiến trình còn lại bị kill.
trap 'kill "$server" 2>/dev/null || true' TERM INT

# Server sai cấu hình (thiếu INFERENCE_TOKEN) thì thoát ngay: đừng mở tunnel cho nó.
for _ in $(seq 60); do
    kill -0 "$server" 2>/dev/null || break
    python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:$PORT/health', timeout=2)" 2>/dev/null && break
    sleep 1
done

if kill -0 "$server" 2>/dev/null && [ "${TUNNEL:-1}" = 1 ]; then
    open_tunnel &
fi

wait "$server"
