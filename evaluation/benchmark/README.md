# Benchmark ASR

Trả lời hai câu hỏi, dùng chung dữ liệu và cách chấm:

1. Ghép Gipformer vào Whisper làm WER giảm bao nhiêu?
2. Trong các model mã nguồn mở chạy được trên máy của nhóm, model nào phù hợp nhất để làm model chính?

| Cần xem | Ở đâu |
|---|---|
| **Báo cáo đầy đủ**: vì sao chọn turbo, ghép cải thiện điều gì | [BAO_CAO.md](BAO_CAO.md) |
| Notebook đã chạy trên Kaggle, notebook phân tích | [notebooks/](notebooks/README.md) |
| Audio, transcript, danh sách clip | [data/](data/README.md) |
| Dữ liệu, cách đo, tiêu chí, luật kết luận, chốt trước khi chạy | [PROTOCOL.md](PROTOCOL.md) |

## Kết quả (2026-12-25, GPU T4 trên Kaggle)

**1. Ghép Gipformer giảm khoảng 37–40 % số lỗi.** Bảng đầy đủ: [before_after.md](results/2026-12-25/before_after.md).

| Bộ chính | Trước (chỉ Whisper) | Sau (ghép) | Số lỗi giảm (khoảng tin cậy 95 %) |
|---|---|---|---|
| Giọng đọc, `fleurs` | 7.58 % | **4.58 %** | **39.6 %** (33.3 đến 45.8 %) |
| Nói tự nhiên, `vimd` | 11.92 % | **7.51 %** | **37.0 %** (28.2 đến 44.7 %) |

**2. Whisper `large-v3-turbo` là model chính phù hợp nhất, không phải model có WER thấp nhất.** Bảng đầy đủ: [models.md](results/2026-12-25/models.md).

- Bốn model đạt đủ tiêu chí K1–K5: Whisper large-v3, large-v3-turbo, medium, small. Trên `vimd`, large-v3 (11.10 %) và turbo (11.92 %) không khác biệt rõ; turbo nhanh gấp 2.8 lần và tốn 1303 MiB VRAM thay vì 2359 MiB.
- Gipformer, Zipformer, PhoWhisper-large và Qwen3-ASR-1.7B có WER thấp hơn turbo rõ ràng, nhưng mỗi model thiếu ít nhất một thứ sản phẩm cần: dấu câu và chữ hoa (Gipformer, Zipformer, PhoWhisper), mốc thời gian từng từ (Qwen), hoặc giấy phép mở (Gipformer, Zipformer).
- Đây là lý do nhóm giữ Whisper làm model chính và ghép thêm Gipformer.

![WER trước và sau khi ghép Gipformer](results/2026-12-25/before_after.svg)

![So 11 model trên giọng nói tự nhiên](results/2026-12-25/models.svg)

**Điều cần nói kèm khi báo cáo**

- Tốc độ đo trên T4, không phải máy demo. RTF của bản ghép (0.066) cao hơn Whisper một mình (0.028) vì Gipformer chạy trên CPU 4 luồng của Kaggle. Trên máy demo hai model chạy cùng lúc mất bằng Whisper một mình (ADR 0005).
- Trên `vimd`, Gipformer đứng một mình thấp hơn bản ghép 0.28 điểm (khoảng 0.06 đến 0.55). Trên `fleurs`, bản ghép thấp hơn Gipformer 1.44 điểm (khoảng 0.87 đến 2.07). So sánh này làm thêm sau khi xem kết quả. Bản ghép có dấu câu, chữ hoa, chữ số: WER nguyên văn 10.66 % so với 23.72 %.
- Luật ghép được sửa sau khi xem bộ `long` (PROTOCOL.md, mục 8), nên mức giảm 61.5 % trên bộ đó không phải số trên dữ liệu chưa thấy. `long` ghép từ chính các clip `vimd`, nhưng trên clip ngắn bản sửa chỉ đổi chữ ở một clip, bớt 3 lỗi.
- Chưa có cuộc họp thật kèm transcript do người gõ.

**Độ lặp lại.** Mười hệ thống được chạy hai lượt, trong hai notebook Kaggle. Trên hai bộ chính, transcript giống hệt ở chín hệ thống, chỉ Whisper small khác một clip trên 126. Lệch WER lớn nhất trên mọi bộ là 0.38 điểm (Whisper medium, `ggroup`). Số lỗi từng clip của cả hai lượt: [second_run.csv](results/2026-12-25/second_run.csv). Dùng lượt nào kết luận cũng như nhau.

## Chạy lại

```bash
cd evaluation
# Chỉ cần fleurs và noisy: trải audio có sẵn trong repo ra, bỏ qua hai lệnh tải bên dưới.
uv run python benchmark/published_data.py unpack

# Đủ năm bộ, dựng từ nguồn:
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
- Chạy cả benchmark trên Kaggle (cách tạo ra kết quả đang dùng): đẩy `kaggle_run.py` thành ba notebook riêng tư, khác nhau ở hằng `MODE`: `build` không GPU, rồi `quality` và `speed` với GPU T4 x2, gắn output của `build`. `ONLY` để chạy bù vài hệ thống. Tải output về rồi `python benchmark/kaggle_run.py import <speed> <quality> [<quality bù>]`. Không trộn với số đo trên máy khác: hai máy cho kết quả lệch nhau hơn 0.1 điểm WER (PROTOCOL.md, mục 8).

## Các file

| File | Nội dung |
|---|---|
| `PROTOCOL.md` | Dữ liệu, cách đo, tiêu chí, luật kết luận, giới hạn |
| `systems.yaml` | Các hệ thống được so, phiên bản ghim, giấy phép |
| `asr_suites.py`, `checksums.csv` | Chọn clip có seed, dựng dữ liệu, sha256 |
| `run_systems.py` | Chạy từng hệ thống, đo tốc độ và bộ nhớ |
| `background.sh` | Chạy tiếp, dừng, xem tiến độ ở nền |
| `kaggle_run.py` | Chạy cả benchmark trên Kaggle, kiểm đủ lượt đo, chép kết quả về |
| `asr_stats.py`, `asr_text.py`, `asr_criteria.py` | Bootstrap ghép cặp, WER nguyên văn, tiêu chí |
| `compare.py`, `asr_report.py` | Chấm và sinh báo cáo vào `results/<ngày>/` |
| `charts.py` | Vẽ hai biểu đồ từ `summary.json` |
| `word_analysis.py` | Ghép sửa từ nào, làm hỏng từ nào: `words.json` |
| `repeatability.py` | So hai lượt chạy độc lập: `second_run.csv` |
| `published_data.py`, `data/` | Đóng gói, kiểm, trải audio CC BY 4.0 trong repo |
| `build_notebooks.py`, `notebooks/` | Dựng notebook từ script và log của Kaggle; notebook phân tích |
| `runs/` | Output của các hệ thống trên `fleurs` và `noisy`, tốc độ, môi trường |
