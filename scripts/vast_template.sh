#!/usr/bin/env bash
# Tạo template vast.ai riêng tư cho image suy luận (docs/deploy/vast.md).
#
#   scripts/vast_template.sh [--dry-run] <image>
#   scripts/vast_template.sh docker.io/<user>/meeting-inference:latest
#
# Cần CLI của vast.ai đã đăng nhập trên máy bạn: `pip install vastai` rồi
# `vastai set api-key <key>`. Script không đọc, nhận hay in API key.
# Template không chứa secret: INFERENCE_TOKEN và HF_TOKEN đặt ở mục Environment Variables
# của tài khoản (https://cloud.vast.ai/account/), vast đưa vào mọi instance.
#
# Biến tùy chọn:
#   VAST_TEMPLATE_NAME    tên template (mặc định meeting-inference)
#   VAST_DISK_GB          dung lượng ổ đĩa, GB (mặc định 40, không đổi được sau khi thuê)
#   VAST_DATACENTER_ONLY  1 (mặc định): chỉ gợi ý máy ở trung tâm dữ liệu; 0: cả máy cá nhân
set -euo pipefail

usage() {
    echo "Cách dùng: scripts/vast_template.sh [--dry-run] <image>" >&2
    exit 2
}

dry_run=0
if [ "${1:-}" = --dry-run ]; then
    dry_run=1
    shift
fi
[ $# -eq 1 ] || usage
image=$1
# Tên image hợp lệ: không khoảng trắng, không bắt đầu bằng dấu gạch (bị hiểu nhầm là tùy chọn).
[[ $image =~ ^[A-Za-z0-9][A-Za-z0-9._/:@-]*$ ]] || usage

name=${VAST_TEMPLATE_NAME:-meeting-inference}
[[ $name =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || usage
disk=${VAST_DISK_GB:-40}
[[ $disk =~ ^[0-9]+$ ]] || usage

# 1 GPU NVIDIA từ 8 GB, driver hỗ trợ CUDA 12.6 (torch trong image dùng cu126). Bỏ RTX 50xx:
# torch cu126 không có kernel cho kiến trúc của chúng.
search="num_gpus=1 gpu_ram>=8 cuda_vers>=12.6 rented=False"
search+=" gpu_name notin [RTX_5090,RTX_5080,RTX_5070_Ti,RTX_5070,RTX_5060_Ti,RTX_5060]"
if [ "${VAST_DATACENTER_ONLY:-1}" != 0 ]; then
    search+=" datacenter=True"
fi

# Không --ssh, --jupyter: vast chạy ENTRYPOINT của image (server + tunnel). Không --public.
command=(
    vastai create template
    --name "$name"
    --image "$image"
    --env "-e TUNNEL=1"
    --disk_space "$disk"
    --search_params "$search"
    --desc "Whisper + pyannote inference server, prints INFERENCE_URL in the logs"
)

if [ "$dry_run" = 1 ]; then
    printf '%q ' "${command[@]}"
    echo
    exit 0
fi

if ! command -v vastai >/dev/null 2>&1; then
    echo "Chưa có CLI vastai: pip install vastai, rồi vastai set api-key <key>" >&2
    exit 1
fi

"${command[@]}"
cat <<EOF

Đã tạo template "$name". Mở https://cloud.vast.ai/templates/ và kiểm tra:
  - Launch mode là "docker ENTRYPOINT" (SSH hay Jupyter sẽ bỏ qua server trong image).
  - Template ở chế độ riêng tư.
Tiếp theo: docs/deploy/vast.md, mục 2.
EOF
