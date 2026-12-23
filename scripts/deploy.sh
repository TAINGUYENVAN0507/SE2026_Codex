#!/usr/bin/env bash
# Deploy bản production từ image trên GHCR (docker-compose.prod.yml, docs/deploy/README.md).
#
#   scripts/deploy.sh init                  # sinh .env.deploy (JWT_SECRET, POSTGRES_PASSWORD)
#   scripts/deploy.sh up [TAG]              # kéo image TAG (latest, v1.2.0, sha-abc1234) và chạy
#   scripts/deploy.sh user EMAIL "TÊN"      # tạo tài khoản, mật khẩu nhập từ bàn phím/stdin
#   scripts/deploy.sh tunnel                # mở URL https công khai (Cloudflare quick tunnel)
#   scripts/deploy.sh tunnel-stop           # đóng URL công khai, hệ thống vẫn chạy
#   scripts/deploy.sh status | logs [SVC]   # trạng thái container, log
#   scripts/deploy.sh down                  # dừng tất cả (dữ liệu giữ trong volume)
#
# Đọc .env (LLM_PROVIDER, GEMINI_API_KEY, HF_TOKEN, ...) rồi .env.deploy ở gốc repo; cả hai
# không commit. Biến hay dùng: WORKER_VARIANT=cuda (cần nvidia-container-toolkit),
# HF_HUB_DIR=~/.cache/huggingface/hub (dùng lại model đã tải), DEPLOY_PULL=0 (dùng image có sẵn
# trên máy, CI dùng khi build tại chỗ).
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
DEPLOY_ENV="$ROOT/.env.deploy"

load_env() {  # biến đã export từ shell (CI, dòng lệnh) được ưu tiên hơn giá trị trong file
    local saved
    saved=$(export -p)
    set -a
    # shellcheck disable=SC1091
    [ -f "$ROOT/.env" ] && . "$ROOT/.env"
    # shellcheck disable=SC1090
    [ -f "$DEPLOY_ENV" ] && . "$DEPLOY_ENV"
    set +a
    eval "${saved//declare -x /declare -gx }"
}

compose() {
    local files=(-f "$ROOT/docker-compose.prod.yml")
    if [ "${WORKER_VARIANT:-cpu}" = cuda ]; then
        files+=(-f "$ROOT/docker-compose.gpu.yml")
    fi
    docker compose --project-directory "$ROOT" "${files[@]}" "$@"
}

set_deploy_var() {  # set_deploy_var NAME VALUE: ghi hoặc thay dòng NAME=... trong .env.deploy
    local tmp
    tmp=$(mktemp)
    grep -v "^$1=" "$DEPLOY_ENV" >"$tmp" || true
    echo "$1=$2" >>"$tmp"
    cat "$tmp" >"$DEPLOY_ENV"
    rm -f "$tmp"
}

init() {
    if [ -f "$DEPLOY_ENV" ]; then
        echo ".env.deploy đã có, giữ nguyên (xóa file nếu muốn sinh lại secret)."
        return
    fi
    umask 077
    {
        echo "# Sinh bởi scripts/deploy.sh init. Không commit, không chia sẻ."
        echo "JWT_SECRET=$(openssl rand -hex 32)"
        echo "POSTGRES_PASSWORD=$(openssl rand -hex 16)"
        echo "IMAGE_TAG=latest"
    } >"$DEPLOY_ENV"
    echo "Đã tạo .env.deploy (quyền 600)."
}

up() {
    [ -f "$DEPLOY_ENV" ] || { echo "Chưa có .env.deploy: chạy '$0 init' trước." >&2; exit 1; }
    load_env
    if [ $# -ge 1 ]; then
        set_deploy_var IMAGE_TAG "$1"
        export IMAGE_TAG=$1
    fi
    echo "== Deploy ${IMAGE_PREFIX:-ghcr.io/tainguyenvan0507/se2026_codex}-*:${IMAGE_TAG}" \
        "(worker ${WORKER_VARIANT:-cpu}, LLM ${LLM_PROVIDER:-disabled})"
    if [ "${DEPLOY_PULL:-1}" != 0 ]; then
        compose pull db api worker web
    fi
    compose up -d --wait --wait-timeout "${DEPLOY_WAIT_SEC:-300}" db api worker web
    echo "== Đang chạy: http://127.0.0.1:${WEB_PORT:-8080}"
}

tunnel() {
    load_env
    # Tạo lại container: log chỉ còn URL mới (quick tunnel đổi URL mỗi lần chạy).
    compose --profile tunnel up -d --force-recreate tunnel
    local i url=""
    for ((i = 0; i < 60; i++)); do
        url=$(compose --profile tunnel logs tunnel 2>/dev/null \
            | grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' | tail -1 || true)
        [ -n "$url" ] && break
        sleep 1
    done
    if [ -z "$url" ]; then
        echo "Chưa lấy được URL tunnel, xem: $0 logs tunnel" >&2
        exit 1
    fi
    # URL mới cần vài giây để DNS nhận. Hỏi quá sớm thì máy có thể nhớ kết quả "không có tên
    # miền" một lúc, nên đợi trước rồi mới kiểm /health qua tunnel.
    local code=000
    sleep 10
    for ((i = 0; i < 180; i += 3)); do
        code=$(curl -s -o /dev/null -w '%{http_code}' "$url/health" || true)
        [ "$code" = 200 ] && break
        sleep 3
    done
    echo "== URL công khai: $url"
    if [ "$code" != 200 ]; then
        echo "   Máy này chưa truy cập được URL (mã $code); thường do DNS chậm, thử lại sau vài phút."
    fi
    echo "   Ai có URL đều tự đăng ký được (trừ khi ALLOW_REGISTRATION=false). Đóng bằng: $0 tunnel-stop"
}

case "${1:-}" in
    init) init ;;
    up)
        shift
        up "$@"
        ;;
    user)
        [ $# -eq 3 ] || { echo "Dùng: $0 user EMAIL \"TÊN HIỂN THỊ\"" >&2; exit 2; }
        load_env
        tty_flag=-T
        [ -t 0 ] && tty_flag=
        # shellcheck disable=SC2086
        compose exec $tty_flag api python -m app.scripts.create_user --email "$2" --name "$3"
        ;;
    tunnel) tunnel ;;
    tunnel-stop)
        load_env
        compose --profile tunnel rm -sf tunnel
        ;;
    status)
        load_env
        compose --profile tunnel ps
        ;;
    logs)
        load_env
        shift
        compose --profile tunnel logs --tail 100 "$@"
        ;;
    down)
        load_env
        compose --profile tunnel down
        ;;
    *)
        sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'
        exit 2
        ;;
esac
