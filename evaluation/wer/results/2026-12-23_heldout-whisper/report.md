# Kết quả WER: heldout-whisper

> Sinh tự động bởi `wer/make_report.py` từ `summary.json`, `per_sample.csv` và `env.json` trong cùng thư mục. Không sửa tay.

## Kết quả theo loại dữ liệu

| Loại | Sample | Thiếu hyp | Token ref | S | D | I | WER | WER TB mỗi sample | CER | WER không dấu |
|---|---|---|---|---|---|---|---|---|---|---|
| `read_speech` | 120 | 0 | 3671 | 261 | 19 | 45 | 8.85 % | 9.32 % | 4.43 % | 7.93 % |

- WER cấp corpus: tổng số lỗi chia cho tổng số token của reference. WER TB mỗi sample chỉ để tham khảo.
- WER không dấu chỉ dùng để chẩn đoán lỗi thanh điệu, không thay cho WER.
- Quy tắc chuẩn hóa: `normalizer/RULES.md`.
- `read_speech` là giọng đọc (FLEURS, Common Voice, VIVOS), không đại diện cho hội thoại cuộc họp. Các loại dữ liệu được báo cáo riêng, không cộng gộp.

## Lưu ý

- Lần chạy dùng code có thay đổi chưa commit: git SHA ở mục Môi trường không đủ để tái tạo kết quả.

## 10 sample nhiều lỗi nhất

| id | Loại | Token ref | Lỗi | WER |
|---|---|---|---|---|
| `fleurs-1682-2304128416406872616` | `read_speech` | 43 | 16 | 37.21 % |
| `fleurs-1716-8180761900974663168` | `read_speech` | 70 | 12 | 17.14 % |
| `fleurs-1872-1373727221235000306` | `read_speech` | 36 | 10 | 27.78 % |
| `fleurs-1891-15207612342643622159` | `read_speech` | 15 | 10 | 66.67 % |
| `fleurs-1730-7891017784103763965` | `read_speech` | 46 | 8 | 17.39 % |
| `fleurs-1836-13424941252519646082` | `read_speech` | 53 | 8 | 15.09 % |
| `fleurs-1822-1064415134029413807` | `read_speech` | 42 | 7 | 16.67 % |
| `fleurs-1893-4594315480525990540` | `read_speech` | 34 | 7 | 20.59 % |
| `fleurs-1951-15301330572903993790` | `read_speech` | 39 | 7 | 17.95 % |
| `fleurs-1662-13518464900579241028` | `read_speech` | 25 | 6 | 24.00 % |

## Môi trường

| | |
|---|---|
| Thời điểm chạy | 2026-12-23T06:20:31Z |
| Git | `2a6342d16a81` (có thay đổi chưa commit) |
| Normalizer | `b5db08c5fab9` |
| jiwer | 4.0.0 |
| Input `manifest` | `evaluation/datasets/manifest-fleurs-heldout.csv` (sha256 `bd45c75087cc`) |
| Input `hyp` | `evaluation/spikes/dual_asr/runs/heldout-whisper/hyp.jsonl` (sha256 `5a401d4826f2`) |
| ASR `model` | faster-whisper:large-v3-turbo:int8_float16 |
| ASR `gipformer_revision` | null |
| ASR `manifest` | manifest-fleurs-heldout.csv |
| ASR `clips` | 120 |
| ASR `audio_sec` | 1486.1 |
| ASR `proc_sec` | 219.1 |
| ASR `rtf` | 0.147 |
| ASR `platform` | Linux-7.0.0-44-generic-x86_64-with-glibc2.39 |
| ASR `python` | 3.12.3 |
| ASR `faster-whisper` | 1.2.1 |
| ASR `ctranslate2` | 4.8.3 |
| ASR `sherpa-onnx` | 2.0.4 |
| ASR `onnxruntime` | 1.31.0 |

## Chạy lại

```bash
cd evaluation
uv run python wer/run_wer.py --hyp spikes/dual_asr/runs/heldout-whisper/hyp.jsonl --tag heldout-whisper --manifest datasets/manifest-fleurs-heldout.csv --source fleurs
```

Bảng Môi trường ghi đường dẫn tính từ gốc repo, lệnh trên tính từ `evaluation/`. File nằm ngoài repo chỉ được ghi tên. Kiểm tra sha256 trước khi so sánh hai lần chạy.
