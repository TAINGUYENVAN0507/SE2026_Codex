#!/usr/bin/env bash
# Chạy toàn bộ hệ thống trên máy để demo, pipeline AI thật trên GPU (docs/demo/demo-plan.md).
#
#   scripts/demo_local.sh check    # kiểm điều kiện: GPU, ffmpeg, venv pipeline, model, key LLM
#   scripts/demo_local.sh start    # Postgres (Docker), API, worker, giao diện
#   scripts/demo_local.sh start --lan   # như trên, thêm: điện thoại cùng Wi-Fi mở được (app, docs/mobile.md)
#   scripts/demo_local.sh start --public   # mở thêm địa chỉ https ra Internet, dùng được ở mọi mạng
#   scripts/demo_local.sh user EMAIL "TÊN"   # tạo tài khoản, mật khẩu nhập từ bàn phím
#   scripts/demo_local.sh status   # tiến trình nào đang chạy, dòng log cuối
#   scripts/demo_local.sh stop     # dừng API, worker, giao diện, địa chỉ công khai (giữ dữ liệu)
#   scripts/demo_local.sh tunnel-stop   # chỉ đóng địa chỉ công khai, hệ thống vẫn chạy
#   scripts/demo_local.sh down     # dừng cả Postgres (dữ liệu vẫn trong volume pgdata)
#
# Đọc .env ở gốc repo (LLM_PROVIDER, GEMINI_API_KEY, HF_TOKEN, POSTGRES_PORT, ...). Postgres
# chạy bằng service `db` của docker-compose.yml; API, worker, Vite chạy trực tiếp trên máy để
# worker dùng được GPU (Docker trên máy này không có nvidia-container-toolkit).
# Log, PID và file upload nằm trong .demo/ (không commit).
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
STATE="$ROOT/.demo"
mkdir -p "$STATE"

if [ -f "$ROOT/.env" ]; then
    set -a
    # shellcheck disable=SC1091
    . "$ROOT/.env"
    set +a
fi

API_PORT=${API_PORT:-8000}
WEB_PORT=${WEB_PORT:-5173}
POSTGRES_PORT=${POSTGRES_PORT:-5432}

# Ghi đè các giá trị của .env.example dành cho Docker hoặc pipeline giả.
export DATABASE_URL="postgresql+psycopg://postgres:postgrespassword@127.0.0.1:${POSTGRES_PORT}/meeting_assistant"
export STORAGE_DIR="$STATE/storage"
export PROMETHEUS_MULTIPROC_DIR="$STATE/prometheus"
export ENVIRONMENT=development
export PIPELINE_BACKEND=real
export PIPELINE_PYTHON="$ROOT/pipeline/.venv/bin/python"
export ASR_DEVICE=${DEMO_ASR_DEVICE:-cuda}
export ASR_COMPUTE_TYPE=${DEMO_ASR_COMPUTE_TYPE:-int8_float16}
export LLM_PROVIDER=${LLM_PROVIDER:-disabled}
# Worker nạp model ngay khi bật, để bản ghi đầu tiên không phải chờ đọc model từ đĩa.
export PIPELINE_WARM_UP=${PIPELINE_WARM_UP:-1}
# Model đã có trong cache thì không gọi mạng tới Hugging Face lúc chạy.
export HF_HUB_OFFLINE=${HF_HUB_OFFLINE:-1}

ensure_node() {
    if ! command -v npm >/dev/null 2>&1 && [ -s "$HOME/.nvm/nvm.sh" ]; then
        # shellcheck disable=SC1091
        . "$HOME/.nvm/nvm.sh" >/dev/null
    fi
    command -v npm >/dev/null 2>&1 || { echo "Không tìm thấy npm (Node.js 24+)." >&2; exit 1; }
}

running() { [ -f "$STATE/$1.pid" ] && kill -0 "$(cat "$STATE/$1.pid")" 2>/dev/null; }

# Khi máy nghẽn bộ nhớ, Ubuntu (systemd-oomd) tắt cả nhóm tiến trình đang mở. Mỗi tiến trình demo vì
# vậy nằm trong một nhóm riêng, xin được chọn sau cùng. Nhóm riêng cũng giữ demo sống khi terminal đã
# mở nó bị tắt. Máy không có systemd cho người dùng thì chạy thẳng.
GUARD=(systemd-run --user --scope --quiet --collect -p ManagedOOMPreference=avoid --)

launch() {  # launch NAME CMD...: chạy nền trong process group riêng, log vào .demo/NAME.log
    local name=$1
    shift
    if running "$name"; then
        echo "$name đang chạy (pid $(cat "$STATE/$name.pid"))"
        return
    fi
    setsid "${GUARD[@]}" "$@" >"$STATE/$name.log" 2>&1 < /dev/null &
    echo $! >"$STATE/$name.pid"
    echo "$name: pid $!, log .demo/$name.log"
}

wait_http() {  # wait_http URL TÊN GIÂY
    local i
    for ((i = 0; i < $3; i++)); do
        if curl -fsS -o /dev/null "$1" 2>/dev/null; then
            echo "$2 sẵn sàng: $1"
            return 0
        fi
        sleep 1
    done
    echo "$2 chưa sẵn sàng sau $3 giây, xem log trong .demo/" >&2
    return 1
}

# Server suy luận từ xa (docs/deploy/vast.md). Không dùng được cũng không chặn demo: worker tự
# chạy model tại chỗ. Trả lời có token sai hay đúng bằng cách gọi một endpoint cần token.
check_inference() {
    if can_watch_vast; then
        echo "Suy luận: tự nối GPU thuê trên vast.ai khi có, không thì chạy trên máy này"
        return 0
    fi
    [ -n "${INFERENCE_URL:-}" ] || { echo "Suy luận: model chạy trên máy này"; return 0; }
    local url=${INFERENCE_URL%/} health state code problem
    # Cùng luật cấu hình với worker (thiếu token, http ra Internet, URL sai dạng).
    problem=$("$PIPELINE_PYTHON" -c '
from meeting_pipeline.engines.remote import RemoteConfig
from meeting_pipeline.errors import PipelineError
try:
    RemoteConfig.from_env()
except PipelineError as e:
    print(e.message)' 2>/dev/null || true)
    if [ -n "$problem" ]; then
        echo "Server suy luận: cấu hình sai, worker sẽ chạy model trên máy này. $problem"
        return 0
    fi
    if ! health=$(curl -fsS --max-time 15 "$url/health" 2>/dev/null); then
        echo "Server suy luận: không kết nối được, worker sẽ chạy model trên máy này"
        return 0
    fi
    state=$(printf '%s' "$health" | sed -n 's/.*"status":"\([a-z]*\)".*/\1/p')
    # Token qua stdin, không để lộ trong danh sách tiến trình. Body rỗng: token đúng thì nhận 400.
    code=$(printf 'header = "Authorization: Bearer %s"\n' "${INFERENCE_TOKEN:-}" \
        | curl -sS -o /dev/null -w '%{http_code}' --max-time 15 -K - -X POST "$url/v1/asr" 2>/dev/null || true)
    if [ "$code" = 401 ]; then
        echo "Server suy luận: INFERENCE_TOKEN trong .env không khớp với server, worker sẽ chạy model trên máy này"
    else
        case "$state" in
            ok) echo "Server suy luận: sẵn sàng" ;;
            loading) echo "Server suy luận: đang nạp model, chờ rồi chạy check lại" ;;
            *) echo "Server suy luận: có model không nạp được (xem log của server): $health" ;;
        esac
    fi
}

check() {
    local ok=1
    echo "== Kiểm điều kiện chạy demo"
    if command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1; then
        echo "GPU: $(nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader)"
    else
        echo "Không thấy GPU NVIDIA: đặt DEMO_ASR_DEVICE=cpu DEMO_ASR_COMPUTE_TYPE=int8 (chậm hơn khoảng 6 lần)."
        ok=0
    fi
    command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null && echo "ffmpeg: có" \
        || { echo "Thiếu ffmpeg/ffprobe trong PATH."; ok=0; }
    command -v docker >/dev/null && docker info >/dev/null 2>&1 && echo "Docker: chạy được" \
        || { echo "Docker không chạy được (cần cho Postgres)."; ok=0; }
    if [ -x "$PIPELINE_PYTHON" ] && "$PIPELINE_PYTHON" -c "import faster_whisper, pyannote.audio" 2>/dev/null; then
        echo "Venv pipeline: có faster-whisper và pyannote"
        "$PIPELINE_PYTHON" -c "import sherpa_onnx" 2>/dev/null \
            || echo "Thiếu sherpa-onnx (vẫn chạy được, chỉ dùng Whisper): chạy lại uv sync với các extra trên"
    else
        echo "Venv pipeline thiếu model runtime: cd pipeline && uv sync --extra asr --extra diarize-gpu --extra gemini"
        ok=0
    fi
    if (cd "$ROOT/pipeline" && HF_HUB_OFFLINE=0 "$PIPELINE_PYTHON" -m meeting_pipeline download-models --check >/dev/null 2>&1); then
        echo "Model ASR và diarization: đã có trong cache"
    else
        echo "Chưa có model trong cache: cd pipeline && uv run python -m meeting_pipeline download-models (cần HF_TOKEN)"
        ok=0
    fi
    case "$LLM_PROVIDER" in
        gemini)
            if [ -n "${GEMINI_API_KEY:-}${GOOGLE_API_KEY:-}" ]; then echo "LLM: gemini, có key"
            else echo "LLM_PROVIDER=gemini nhưng thiếu GEMINI_API_KEY trong .env: tóm tắt sẽ tắt"; ok=0; fi
            "$PIPELINE_PYTHON" -c "import google.genai" 2>/dev/null \
                || { echo "Venv pipeline thiếu google-genai: uv sync --inexact --extra gemini"; ok=0; } ;;
        anthropic)
            [ -n "${ANTHROPIC_API_KEY:-}" ] && echo "LLM: anthropic, có key" \
                || { echo "LLM_PROVIDER=anthropic nhưng thiếu ANTHROPIC_API_KEY"; ok=0; } ;;
        *) echo "LLM: $LLM_PROVIDER (tóm tắt không gọi LLM thật)" ;;
    esac
    check_inference
    [ "$ok" = 1 ] && echo "== Đủ điều kiện" || { echo "== Còn thiếu, xem các dòng trên"; return 1; }
}

# JWT_SECRET mặc định và trong .env.example nằm ở repo công khai: ai cũng tự ký được phiên đăng nhập
# của người khác. Mỗi máy sinh khóa riêng một lần, giữ lại để không phải đăng nhập lại sau mỗi lần bật.
use_private_jwt_secret() {
    local file="$STATE/jwt_secret"
    [ -s "$file" ] || (umask 077 && openssl rand -hex 32 >"$file")
    JWT_SECRET=$(cat "$file")
    export JWT_SECRET
    # API bật từ trước khi có khóa thì vẫn dùng khóa mặc định: bật lại.
    [ "$file" -ot "$STATE/api.pid" ] || stop_one api
}

TUNNEL=bien-ban-tunnel
TUNNEL_IMAGE=cloudflare/cloudflared:2026.12.0  # cùng bản với docker-compose.prod.yml

tunnel_url() {
    docker logs "$TUNNEL" 2>&1 | grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' | tail -n 1 || true
}

# Cloudflare quick tunnel (docs/deploy/README.md). Đang mở thì dùng tiếp, địa chỉ không đổi. Không đặt
# --restart: bật lại máy thì địa chỉ đóng hẳn, không âm thầm mở lại.
open_tunnel() {
    local i url=""
    if [ -z "$(docker ps -q --filter "name=^$TUNNEL\$")" ]; then
        # Vite từ chối tên miền lạ, nên gửi cho nó tên localhost.
        docker run -d --rm --name "$TUNNEL" --network host "$TUNNEL_IMAGE" tunnel --no-autoupdate \
            --url "http://127.0.0.1:$WEB_PORT" --http-host-header localhost >/dev/null
        for ((i = 0; i < 60; i++)); do
            url=$(tunnel_url)
            [ -n "$url" ] && break
            sleep 1
        done
        # Hỏi quá sớm thì máy có thể nhớ kết quả "không có tên miền" một lúc.
        sleep "${TUNNEL_DNS_WAIT:-10}"
    fi
    url=$(tunnel_url)
    [ -n "$url" ] || { echo "Chưa lấy được địa chỉ công khai, xem: docker logs $TUNNEL" >&2; return 1; }
    wait_http "$url/" "Địa chỉ công khai" 90 || echo "   Thường do DNS chậm, thử mở lại sau vài phút."
    echo "== Địa chỉ công khai (web và app, mọi mạng): $url"
    echo "   Máy này phải bật và có mạng. Ai có địa chỉ đều đăng ký được: chỉ gửi trong nhóm, dùng xong"
    echo "   thì đóng bằng '$0 tunnel-stop'."
}

close_tunnel() {
    if docker stop "$TUNNEL" >/dev/null 2>&1; then echo "Đã đóng địa chỉ công khai"; fi
}

# Máy GPU thuê trên vast.ai (docs/deploy/vast.md): vastai đã đăng nhập và có INFERENCE_TOKEN thì một
# tiến trình nền tự tìm máy đang thuê và nối, máy tắt thì về lại máy này. Địa chỉ đặt tay trong
# INFERENCE_URL được ưu tiên.
GPU_URL_FILE="$STATE/inference_url"

can_watch_vast() {
    [ -z "${INFERENCE_URL:-}" ] && [ -n "${INFERENCE_TOKEN:-}" ] \
        && command -v vastai >/dev/null && [ -s "$HOME/.config/vastai/vast_api_key" ]
}

gpu_state() {
    if ! running gpu; then return 0; fi
    if [ -s "$GPU_URL_FILE" ]; then echo "GPU thuê: đã nối, AI chạy trên máy thuê"
    else echo "GPU thuê: chưa có máy nào sẵn sàng, AI chạy trên máy này (tự nối khi có)"; fi
}

lan_ip() {  # IP của máy này trên mạng đang dùng để ra ngoài
    ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p'
}

start() {
    local lan=0 public=0 host=127.0.0.1
    while [ $# -gt 0 ]; do
        case "$1" in
            --lan) lan=1 host=0.0.0.0 ;;
            --public) public=1 ;;
            *) echo "Tùy chọn không hợp lệ: $1 (có --lan, --public)" >&2; exit 2 ;;
        esac
        shift
    done
    ensure_node
    echo "== Postgres (docker compose, cổng $POSTGRES_PORT)"
    (cd "$ROOT" && POSTGRES_PORT=$POSTGRES_PORT docker compose up -d db)
    local i
    for ((i = 0; i < 60; i++)); do
        (cd "$ROOT" && docker compose exec -T db pg_isready -U postgres -d meeting_assistant >/dev/null 2>&1) && break
        sleep 1
    done
    mkdir -p "$STORAGE_DIR" "$PROMETHEUS_MULTIPROC_DIR"
    echo "== Migration"
    uv --directory "$ROOT/backend" run alembic upgrade head
    echo "== API, giao diện, worker"
    "${GUARD[@]}" true 2>/dev/null || GUARD=()
    use_private_jwt_secret
    launch api uv --directory "$ROOT/backend" run uvicorn app.main:create_app --factory \
        --host 127.0.0.1 --port "$API_PORT"
    export VITE_API_MOCK=0 VITE_API_PROXY_TARGET="http://127.0.0.1:$API_PORT"
    if [ "$lan" = 1 ] || [ "$public" = 1 ]; then
        # Bản build, không phải dev server: dev server cho đọc mã nguồn trên máy. API vẫn chỉ nghe ở
        # 127.0.0.1, máy khác đi qua cổng giao diện.
        stop_one web
        npm --prefix "$ROOT/frontend" run build >"$STATE/build.log" 2>&1 \
            || { tail -n 20 "$STATE/build.log" >&2; exit 1; }
        launch web npm --prefix "$ROOT/frontend" run preview -- --host "$host" --port "$WEB_PORT" --strictPort
    else
        close_tunnel  # Địa chỉ công khai còn mở thì sẽ trỏ vào dev server.
        launch web npm --prefix "$ROOT/frontend" run dev -- --host 127.0.0.1 --port "$WEB_PORT" --strictPort
    fi
    wait_http "http://127.0.0.1:$API_PORT/ready" API 60
    wait_http "http://127.0.0.1:$WEB_PORT/" "Giao diện" 60
    if can_watch_vast; then
        export INFERENCE_URL_FILE="$GPU_URL_FILE"
        launch gpu python3 "$ROOT/scripts/vast_watch.py" "$GPU_URL_FILE"
    fi
    # Sau cùng: nạp model đọc vài GB từ đĩa, chạy chồng lên lúc build giao diện là máy nghẽn bộ nhớ.
    launch worker uv --directory "$ROOT/backend" run python -m app.worker.runner
    echo "== Mở http://localhost:$WEB_PORT (LLM_PROVIDER=$LLM_PROVIDER, ASR trên $ASR_DEVICE)"
    if [ "$lan" = 1 ]; then
        echo "== Trong app điện thoại (cùng Wi-Fi), nhập máy chủ: $(lan_ip):$WEB_PORT"
        echo "   Điện thoại không mở được: tường lửa của máy này phải cho cổng $WEB_PORT, và Wi-Fi không chặn máy trong mạng gọi nhau."
    fi
    if [ "$public" = 1 ]; then open_tunnel; fi
    if [ "$PIPELINE_WARM_UP" = 1 ]; then
        echo "== Model đang được nạp ở nền, lần đầu sau khi bật máy có thể mất vài phút."
        echo "   Chờ '$0 status' báo \"model: sẵn sàng\" rồi hãy demo."
    fi
}

model_state() {  # Worker đã nạp xong model chưa, theo dòng model_warm_up cuối trong log
    case "$(grep -a '"event": "model_warm_up"' "$STATE/worker.log" 2>/dev/null | tail -n 1)" in
        *'"status": "ready"'*) echo "model: sẵn sàng" ;;
        *'"status": "loading"'*) echo "model: đang nạp" ;;
        *'"status": "failed"'*) echo "model: chưa nạp sẵn được, sẽ nạp khi có cuộc họp đầu tiên" ;;
    esac
}

stop_one() {
    local i
    if running "$1"; then
        kill -- "-$(cat "$STATE/$1.pid")" 2>/dev/null || kill "$(cat "$STATE/$1.pid")"
        # Chờ nhả cổng, để bật lại ngay không bị "cổng đã dùng".
        for ((i = 0; i < 50; i++)); do
            running "$1" || break
            sleep 0.2
        done
        echo "Đã dừng $1"
    fi
    rm -f "$STATE/$1.pid"
}

status() {
    local name
    for name in api worker web gpu; do
        # gpu chỉ chạy trên máy có dùng vast.ai.
        if [ "$name" = gpu ] && ! running gpu; then continue; fi
        if running "$name"; then echo "$name: chạy (pid $(cat "$STATE/$name.pid"))"; else echo "$name: dừng"; fi
        [ -f "$STATE/$name.log" ] && tail -n 3 "$STATE/$name.log" | sed 's/^/    /'
    done
    if running worker; then model_state; fi
    gpu_state
    if [ -n "$(docker ps -q --filter "name=^$TUNNEL\$" 2>/dev/null)" ]; then
        echo "địa chỉ công khai: $(tunnel_url)"
    fi
}

case "${1:-}" in
    check) check ;;
    start) start "${@:2}" ;;
    stop)
        close_tunnel
        for n in web gpu worker api; do stop_one "$n"; done
        ;;
    tunnel-stop) close_tunnel ;;
    down)
        close_tunnel
        for n in web gpu worker api; do stop_one "$n"; done
        (cd "$ROOT" && docker compose stop db)
        ;;
    status) status ;;
    user)
        [ $# -eq 3 ] || { echo "Dùng: $0 user EMAIL \"TÊN HIỂN THỊ\"" >&2; exit 2; }
        uv --directory "$ROOT/backend" run python -m app.scripts.create_user --email "$2" --name "$3"
        ;;
    *)
        sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'
        exit 2
        ;;
esac
