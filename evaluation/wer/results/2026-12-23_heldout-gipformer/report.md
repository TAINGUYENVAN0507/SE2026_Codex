# Kết quả WER: heldout-gipformer

> Sinh tự động bởi `wer/make_report.py` từ `summary.json`, `per_sample.csv` và `env.json` trong cùng thư mục. Không sửa tay.

## Kết quả theo loại dữ liệu

| Loại | Sample | Thiếu hyp | Token ref | S | D | I | WER | WER TB mỗi sample | CER | WER không dấu |
|---|---|---|---|---|---|---|---|---|---|---|
| `read_speech` | 120 | 0 | 3671 | 164 | 24 | 52 | 6.54 % | 6.90 % | 3.60 % | 6.37 % |

- WER cấp corpus: tổng số lỗi chia cho tổng số token của reference. WER TB mỗi sample chỉ để tham khảo.
- WER không dấu chỉ dùng để chẩn đoán lỗi thanh điệu, không thay cho WER.
- Quy tắc chuẩn hóa: `normalizer/RULES.md`.
- `read_speech` là giọng đọc (FLEURS, Common Voice, VIVOS), không đại diện cho hội thoại cuộc họp. Các loại dữ liệu được báo cáo riêng, không cộng gộp.

## Lưu ý

- Lần chạy dùng code có thay đổi chưa commit: git SHA ở mục Môi trường không đủ để tái tạo kết quả.

## 10 sample nhiều lỗi nhất

| id | Loại | Token ref | Lỗi | WER |
|---|---|---|---|---|
| `fleurs-1682-2304128416406872616` | `read_speech` | 43 | 14 | 32.56 % |
| `fleurs-1891-15207612342643622159` | `read_speech` | 15 | 11 | 73.33 % |
| `fleurs-1996-14413014896850487502` | `read_speech` | 45 | 11 | 24.44 % |
| `fleurs-1872-1373727221235000306` | `read_speech` | 36 | 8 | 22.22 % |
| `fleurs-1670-5732900245807707573` | `read_speech` | 63 | 7 | 11.11 % |
| `fleurs-1716-8180761900974663168` | `read_speech` | 70 | 7 | 10.00 % |
| `fleurs-1814-16020693231344091246` | `read_speech` | 20 | 7 | 35.00 % |
| `fleurs-1936-9950252775141773908` | `read_speech` | 69 | 7 | 10.14 % |
| `fleurs-1685-4878288597309579137` | `read_speech` | 28 | 6 | 21.43 % |
| `fleurs-1724-17878927980614338359` | `read_speech` | 30 | 6 | 20.00 % |

## Môi trường

| | |
|---|---|
| Thời điểm chạy | 2026-12-23T06:20:31Z |
| Git | `2a6342d16a81` (có thay đổi chưa commit) |
| Normalizer | `b5db08c5fab9` |
| jiwer | 4.0.0 |
| Input `manifest` | `evaluation/datasets/manifest-fleurs-heldout.csv` (sha256 `bd45c75087cc`) |
| Input `hyp` | `evaluation/spikes/dual_asr/runs/heldout-gipformer/hyp.jsonl` (sha256 `09690e7c5048`) |
| ASR `model` | gipformer1.5-68M-rnnt:int8 |
| ASR `gipformer_revision` | c9afce3d7b1920daf60b32685e7aa3dca2c6fe52 |
| ASR `manifest` | manifest-fleurs-heldout.csv |
| ASR `clips` | 120 |
| ASR `audio_sec` | 1486.1 |
| ASR `proc_sec` | 46.5 |
| ASR `rtf` | 0.031 |
| ASR `platform` | Linux-7.0.0-44-generic-x86_64-with-glibc2.39 |
| ASR `python` | 3.12.3 |
| ASR `faster-whisper` | 1.2.1 |
| ASR `ctranslate2` | 4.8.3 |
| ASR `sherpa-onnx` | 2.0.4 |
| ASR `onnxruntime` | 1.31.0 |

## Chạy lại

```bash
cd evaluation
uv run python wer/run_wer.py --hyp spikes/dual_asr/runs/heldout-gipformer/hyp.jsonl --tag heldout-gipformer --manifest datasets/manifest-fleurs-heldout.csv --source fleurs
```

Bảng Môi trường ghi đường dẫn tính từ gốc repo, lệnh trên tính từ `evaluation/`. File nằm ngoài repo chỉ được ghi tên. Kiểm tra sha256 trước khi so sánh hai lần chạy.
