#!/bin/bash
# Chạy lại 20 lượt 5 test hai kết nối của B (danh sách trong docs/backend/measurements-2026-12-03/lock-repeat.json)
# trên Linux, PostgreSQL 16, không retry. backend/appdata cần tạm cất đi trước khi chạy.
# DATABASE_URL=<URL Postgres kiểm thử> bash run.sh
set -u
: "${DATABASE_URL:?}"
OUT=$(cd "$(dirname "$0")" && pwd)
cd "$OUT/../../../../backend"
TESTS=(
  "tests/integration/test_rerun_in_progress_postgres.py::test_transcript_edit_and_rerun_are_serialized_by_the_meeting_lock"
  "tests/integration/test_rerun_in_progress_postgres.py::test_a_keyed_rerun_keeps_the_meeting_lock_until_its_job_is_committed"
  "tests/integration/test_rerun_in_progress_postgres.py::test_busy_meeting_lock_returns_503_with_a_bounded_wait"
  "tests/integration/test_rerun_in_progress_postgres.py::test_key_is_released_if_relocking_after_idempotency_commit_times_out"
  "tests/integration/test_idempotency_payload_postgres.py::test_concurrent_same_key_with_different_titles_returns_201_and_422"
)
: > "$OUT/runs.txt"
for i in $(seq -w 1 20); do
  start=$(date +%s.%N)
  line=$(uv run pytest -q -p no:cacheprovider "${TESTS[@]}" 2>&1 | tail -1)
  end=$(date +%s.%N)
  printf 'r%s %.1fs load=%s | %s\n' "$i" "$(echo "$end - $start" | bc)" "$(cut -d' ' -f1 /proc/loadavg)" "$line" >> "$OUT/runs.txt"
done
echo DONE >> "$OUT/runs.txt"
