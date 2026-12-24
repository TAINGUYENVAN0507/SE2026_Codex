#!/usr/bin/env bash
# Chạy phần còn lại của benchmark ở nền. Đóng VS Code hay terminal không làm nó dừng.
#
#   bash evaluation/benchmark/background.sh start    chạy tiếp từ clip cuối cùng
#   bash evaluation/benchmark/background.sh stop     dừng, không mất clip đã xong
#   bash evaluation/benchmark/background.sh status   đang chạy hay không, còn những gì
#
# Phần đo tốc độ chạy sau cùng và chỉ đúng khi máy không làm việc nặng khác.
set -euo pipefail

unit=asr-benchmark
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
pipeline="$here/../../pipeline"
log="$here/../datasets/raw/bench_runs/logs/background.log"
runner="$here/run_systems.py"

case "${1:-}" in
start)
  if systemctl --user is-active -q "$unit"; then
    echo "đang chạy rồi"
    exit 0
  fi
  mkdir -p "$(dirname "$log")"
  systemd-run --user --quiet --collect --unit="$unit" -p Nice=5 \
    -p WorkingDirectory="$(cd "$pipeline" && pwd)" -E HF_HUB_OFFLINE=1 -E PATH="$PATH" \
    /bin/bash -c '.venv/bin/python -u "$0" quality >>"$1" 2>&1
      .venv/bin/python -u "$0" speed >>"$1" 2>&1
      echo "KẾT THÚC" >>"$1"' "$runner" "$log"
  echo "đã chạy ở nền, log: $(realpath --relative-to="$PWD" "$log")"
  ;;
stop)
  systemctl --user stop "$unit" 2>/dev/null || true
  echo "đã dừng"
  ;;
status)
  systemctl --user is-active -q "$unit" && echo "ĐANG CHẠY" || echo "KHÔNG CHẠY"
  (cd "$pipeline" && .venv/bin/python "$runner" left)
  ;;
*)
  sed -n '2,8p' "${BASH_SOURCE[0]}"
  exit 2
  ;;
esac
