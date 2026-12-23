# Kết quả WER: tuning-gipformer

> Sinh tự động bởi `wer/make_report.py` từ `summary.json`, `per_sample.csv` và `env.json` trong cùng thư mục. Không sửa tay.

## Kết quả theo loại dữ liệu

| Loại | Sample | Thiếu hyp | Token ref | S | D | I | WER | WER TB mỗi sample | CER | WER không dấu |
|---|---|---|---|---|---|---|---|---|---|---|
| `read_speech` | 40 | 0 | 1322 | 45 | 15 | 8 | 5.14 % | 5.34 % | 3.53 % | 4.99 % |

- WER cấp corpus: tổng số lỗi chia cho tổng số token của reference. WER TB mỗi sample chỉ để tham khảo.
- WER không dấu chỉ dùng để chẩn đoán lỗi thanh điệu, không thay cho WER.
- Quy tắc chuẩn hóa: `normalizer/RULES.md`.
- `read_speech` là giọng đọc (FLEURS, Common Voice, VIVOS), không đại diện cho hội thoại cuộc họp. Các loại dữ liệu được báo cáo riêng, không cộng gộp.

## Lưu ý

- Lần chạy dùng code có thay đổi chưa commit: git SHA ở mục Môi trường không đủ để tái tạo kết quả.

## 10 sample nhiều lỗi nhất

| id | Loại | Token ref | Lỗi | WER |
|---|---|---|---|---|
| `fleurs-1835-12248278775709569896` | `read_speech` | 39 | 8 | 20.51 % |
| `fleurs-1877-13530171061020944210` | `read_speech` | 42 | 8 | 19.05 % |
| `fleurs-1665-13379028942642129694` | `read_speech` | 34 | 5 | 14.71 % |
| `fleurs-1843-5488349485416385499` | `read_speech` | 39 | 4 | 10.26 % |
| `fleurs-1919-8482216785041033031` | `read_speech` | 28 | 4 | 14.29 % |
| `fleurs-1946-3770458745111860265` | `read_speech` | 48 | 4 | 8.33 % |
| `fleurs-1976-960136088077084171` | `read_speech` | 26 | 4 | 15.38 % |
| `fleurs-1810-1620655904537315737` | `read_speech` | 23 | 3 | 13.04 % |
| `fleurs-1853-4608094309958540492` | `read_speech` | 20 | 3 | 15.00 % |
| `fleurs-1713-4644125398152819931` | `read_speech` | 45 | 2 | 4.44 % |

## Môi trường

| | |
|---|---|
| Thời điểm chạy | 2026-12-23T06:22:17Z |
| Git | `2a6342d16a81` (có thay đổi chưa commit) |
| Normalizer | `b5db08c5fab9` |
| jiwer | 4.0.0 |
| Input `manifest` | `evaluation/datasets/manifest.csv` (sha256 `d6dc0d4b65e0`) |
| Input `hyp` | `evaluation/spikes/dual_asr/runs/tuning-gipformer/hyp.jsonl` (sha256 `af8d9f70aa13`) |
| ASR `model` | gipformer1.5-68M-rnnt:int8 |
| ASR `gipformer_revision` | c9afce3d7b1920daf60b32685e7aa3dca2c6fe52 |
| ASR `manifest` | manifest.csv |
| ASR `clips` | 40 |
| ASR `audio_sec` | 537.4 |
| ASR `proc_sec` | 19.4 |
| ASR `rtf` | 0.036 |
| ASR `platform` | Linux-7.0.0-44-generic-x86_64-with-glibc2.39 |
| ASR `python` | 3.12.3 |
| ASR `faster-whisper` | 1.2.1 |
| ASR `ctranslate2` | 4.8.3 |
| ASR `sherpa-onnx` | 2.0.4 |
| ASR `onnxruntime` | 1.31.0 |

## Chạy lại

```bash
cd evaluation
uv run python wer/run_wer.py --hyp spikes/dual_asr/runs/tuning-gipformer/hyp.jsonl --tag tuning-gipformer --source fleurs
```

Bảng Môi trường ghi đường dẫn tính từ gốc repo, lệnh trên tính từ `evaluation/`. File nằm ngoài repo chỉ được ghi tên. Kiểm tra sha256 trước khi so sánh hai lần chạy.
