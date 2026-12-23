# Kết quả WER: tuning-dual

> Sinh tự động bởi `wer/make_report.py` từ `summary.json`, `per_sample.csv` và `env.json` trong cùng thư mục. Không sửa tay.

## Kết quả theo loại dữ liệu

| Loại | Sample | Thiếu hyp | Token ref | S | D | I | WER | WER TB mỗi sample | CER | WER không dấu |
|---|---|---|---|---|---|---|---|---|---|---|
| `read_speech` | 40 | 0 | 1322 | 30 | 5 | 3 | 2.87 % | 3.14 % | 1.97 % | 2.72 % |

- WER cấp corpus: tổng số lỗi chia cho tổng số token của reference. WER TB mỗi sample chỉ để tham khảo.
- WER không dấu chỉ dùng để chẩn đoán lỗi thanh điệu, không thay cho WER.
- Quy tắc chuẩn hóa: `normalizer/RULES.md`.
- `read_speech` là giọng đọc (FLEURS, Common Voice, VIVOS), không đại diện cho hội thoại cuộc họp. Các loại dữ liệu được báo cáo riêng, không cộng gộp.

## Lưu ý

- Lần chạy dùng code có thay đổi chưa commit: git SHA ở mục Môi trường không đủ để tái tạo kết quả.

## 10 sample nhiều lỗi nhất

| id | Loại | Token ref | Lỗi | WER |
|---|---|---|---|---|
| `fleurs-1835-12248278775709569896` | `read_speech` | 39 | 6 | 15.38 % |
| `fleurs-1853-4608094309958540492` | `read_speech` | 20 | 3 | 15.00 % |
| `fleurs-1946-3770458745111860265` | `read_speech` | 48 | 3 | 6.25 % |
| `fleurs-1865-10684685439757401963` | `read_speech` | 29 | 2 | 6.90 % |
| `fleurs-1877-13530171061020944210` | `read_speech` | 42 | 2 | 4.76 % |
| `fleurs-1896-16804968178539575670` | `read_speech` | 57 | 2 | 3.51 % |
| `fleurs-1919-8482216785041033031` | `read_speech` | 28 | 2 | 7.14 % |
| `fleurs-1924-4982844084427427570` | `read_speech` | 45 | 2 | 4.44 % |
| `fleurs-1976-960136088077084171` | `read_speech` | 26 | 2 | 7.69 % |
| `fleurs-1993-4866221185440118393` | `read_speech` | 24 | 2 | 8.33 % |

## Môi trường

| | |
|---|---|
| Thời điểm chạy | 2026-12-23T06:22:17Z |
| Git | `2a6342d16a81` (có thay đổi chưa commit) |
| Normalizer | `b5db08c5fab9` |
| jiwer | 4.0.0 |
| Input `manifest` | `evaluation/datasets/manifest.csv` (sha256 `d6dc0d4b65e0`) |
| Input `hyp` | `evaluation/spikes/dual_asr/runs/tuning-dual/hyp.jsonl` (sha256 `148021297c92`) |
| ASR `model` | faster-whisper:large-v3-turbo:int8_float16+gipformer1.5-68M-rnnt:int8 |
| ASR `gipformer_revision` | c9afce3d7b1920daf60b32685e7aa3dca2c6fe52 |
| ASR `manifest` | manifest.csv |
| ASR `clips` | 40 |
| ASR `audio_sec` | 537.4 |
| ASR `proc_sec` | 73.7 |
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
uv run python wer/run_wer.py --hyp spikes/dual_asr/runs/tuning-dual/hyp.jsonl --tag tuning-dual --source fleurs
```

Bảng Môi trường ghi đường dẫn tính từ gốc repo, lệnh trên tính từ `evaluation/`. File nằm ngoài repo chỉ được ghi tên. Kiểm tra sha256 trước khi so sánh hai lần chạy.
