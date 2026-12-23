# Kết quả WER: tuning-whisper

> Sinh tự động bởi `wer/make_report.py` từ `summary.json`, `per_sample.csv` và `env.json` trong cùng thư mục. Không sửa tay.

## Kết quả theo loại dữ liệu

| Loại | Sample | Thiếu hyp | Token ref | S | D | I | WER | WER TB mỗi sample | CER | WER không dấu |
|---|---|---|---|---|---|---|---|---|---|---|
| `read_speech` | 40 | 0 | 1322 | 89 | 4 | 5 | 7.41 % | 7.63 % | 3.48 % | 6.13 % |

- WER cấp corpus: tổng số lỗi chia cho tổng số token của reference. WER TB mỗi sample chỉ để tham khảo.
- WER không dấu chỉ dùng để chẩn đoán lỗi thanh điệu, không thay cho WER.
- Quy tắc chuẩn hóa: `normalizer/RULES.md`.
- `read_speech` là giọng đọc (FLEURS, Common Voice, VIVOS), không đại diện cho hội thoại cuộc họp. Các loại dữ liệu được báo cáo riêng, không cộng gộp.

## Lưu ý

- Lần chạy dùng code có thay đổi chưa commit: git SHA ở mục Môi trường không đủ để tái tạo kết quả.

## 10 sample nhiều lỗi nhất

| id | Loại | Token ref | Lỗi | WER |
|---|---|---|---|---|
| `fleurs-1835-12248278775709569896` | `read_speech` | 39 | 12 | 30.77 % |
| `fleurs-1824-5714031489489416595` | `read_speech` | 45 | 11 | 24.44 % |
| `fleurs-1865-10684685439757401963` | `read_speech` | 29 | 9 | 31.03 % |
| `fleurs-1924-4982844084427427570` | `read_speech` | 45 | 6 | 13.33 % |
| `fleurs-1877-13530171061020944210` | `read_speech` | 42 | 4 | 9.52 % |
| `fleurs-1993-4866221185440118393` | `read_speech` | 24 | 4 | 16.67 % |
| `fleurs-1661-13695736044714235367` | `read_speech` | 29 | 3 | 10.34 % |
| `fleurs-1721-12740622559749389835` | `read_speech` | 32 | 3 | 9.38 % |
| `fleurs-1810-1620655904537315737` | `read_speech` | 23 | 3 | 13.04 % |
| `fleurs-1853-4608094309958540492` | `read_speech` | 20 | 3 | 15.00 % |

## Môi trường

| | |
|---|---|
| Thời điểm chạy | 2026-12-23T06:22:17Z |
| Git | `2a6342d16a81` (có thay đổi chưa commit) |
| Normalizer | `b5db08c5fab9` |
| jiwer | 4.0.0 |
| Input `manifest` | `evaluation/datasets/manifest.csv` (sha256 `d6dc0d4b65e0`) |
| Input `hyp` | `evaluation/spikes/dual_asr/runs/tuning-whisper/hyp.jsonl` (sha256 `fc25ad7cb017`) |
| ASR `model` | faster-whisper:large-v3-turbo:int8_float16 |
| ASR `gipformer_revision` | null |
| ASR `manifest` | manifest.csv |
| ASR `clips` | 40 |
| ASR `audio_sec` | 537.4 |
| ASR `proc_sec` | 73.6 |
| ASR `rtf` | 0.137 |
| ASR `platform` | Linux-7.0.0-44-generic-x86_64-with-glibc2.39 |
| ASR `python` | 3.12.3 |
| ASR `faster-whisper` | 1.2.1 |
| ASR `ctranslate2` | 4.8.3 |
| ASR `sherpa-onnx` | 2.0.4 |
| ASR `onnxruntime` | 1.31.0 |

## Chạy lại

```bash
cd evaluation
uv run python wer/run_wer.py --hyp spikes/dual_asr/runs/tuning-whisper/hyp.jsonl --tag tuning-whisper --source fleurs
```

Bảng Môi trường ghi đường dẫn tính từ gốc repo, lệnh trên tính từ `evaluation/`. File nằm ngoài repo chỉ được ghi tên. Kiểm tra sha256 trước khi so sánh hai lần chạy.
