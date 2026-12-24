# Benchmark ASR

Trả lời hai câu hỏi, dùng chung dữ liệu và cách chấm:

1. Ghép Gipformer vào Whisper làm WER giảm bao nhiêu?
2. Trong các model mã nguồn mở chạy được trên máy của nhóm, model nào phù hợp nhất để làm model chính?

Dữ liệu, cách đo, tiêu chí và luật kết luận ở [PROTOCOL.md](PROTOCOL.md), chốt trước khi chạy.

## Chạy lại

```bash
cd evaluation
uv run python datasets/download.py fleurs_vi_test_tsv fleurs_vi_test_audio
# Bộ vimd: tải 14 file gốc (6.2 GB), lệnh đầy đủ in ra khi thiếu file.
uv run --group bench-data python benchmark/asr_suites.py fleurs vimd ggroup noisy long speed

cd ../pipeline   # môi trường của pipeline, cần extra asr
uv run python ../evaluation/benchmark/run_systems.py quality   # mọi hệ thống, mọi bộ
uv run python ../evaluation/benchmark/run_systems.py speed     # chạy riêng, không chạy cùng việc khác

cd ../evaluation
uv run python benchmark/compare.py
```

- Dựng dữ liệu bằng ffmpeg 4.4.0 (conda-forge, `ffmpeg=4.4.0=hca11adc_0`). Bản khác đổi tần số ra mẫu hơi khác và script dừng vì sai sha256.
- Model phải có sẵn trong cache Hugging Face, đúng `repo` và `revision` ở `systems.yaml`.
- Qwen3-ASR cần llama.cpp b13681 bản Vulkan (`llama-b13681-bin-ubuntu-vulkan-x64.tar.gz`), giải nén vào `datasets/raw/bench_tools/llama-b13681-vulkan/`. Bản CUDA bị treo ở yêu cầu đầu tiên trên GTX 1650 Ti.
- Chỉ chạy một phần: `--systems before after --suites fleurs vimd`. Bị ngắt thì chạy lại cùng lệnh.
- Chạy ở nền, đóng terminal không làm dừng: `bash evaluation/benchmark/background.sh start` (hoặc `speed`, `stop`, `status`). Lúc đo tốc độ đừng dùng máy làm việc nặng.
- Đo WER trên Kaggle: đẩy `kaggle_run.py` thành notebook riêng tư, lượt đầu không GPU để dựng dữ liệu, lượt hai GPU T4 x2; tải output về rồi `python benchmark/kaggle_run.py import <thư mục>`. Lần chạy ngày 2026-12-24 không đạt đối chứng nên không được dùng (PROTOCOL.md, mục 8).

## Các file

| File | Nội dung |
|---|---|
| `PROTOCOL.md` | Dữ liệu, cách đo, tiêu chí, luật kết luận, giới hạn |
| `systems.yaml` | Các hệ thống được so, phiên bản ghim, giấy phép |
| `asr_suites.py`, `checksums.csv` | Chọn clip có seed, dựng dữ liệu, sha256 |
| `run_systems.py` | Chạy từng hệ thống, đo tốc độ và bộ nhớ |
| `background.sh` | Chạy tiếp, dừng, xem tiến độ ở nền |
| `kaggle_run.py` | Chạy phần đo WER trên Kaggle, kiểm đối chứng, chép kết quả về |
| `asr_stats.py`, `asr_text.py`, `asr_criteria.py` | Bootstrap ghép cặp, WER nguyên văn, tiêu chí |
| `compare.py`, `asr_report.py` | Chấm và sinh báo cáo vào `results/<ngày>/` |
| `runs/` | Output của các hệ thống trên `fleurs` và `noisy`, tốc độ, môi trường |
