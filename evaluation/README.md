# evaluation

Dữ liệu và công cụ đánh giá chất lượng AI. Owner: member C. A và B cùng gõ transcript tham chiếu, gán nhãn speaker và chấm rubric.

> Mọi số liệu trong thư mục này phải đến từ một lần chạy thật, kèm script để chạy lại và `env.json` ghi model, tham số, phần cứng, git SHA. Không ghi số ước lượng.

## Cài đặt và chạy test

```bash
cd evaluation
uv sync
uv run pytest
```

## Chuẩn hóa text cho WER

```python
import sys

sys.path.insert(0, "evaluation/normalizer")
from vi_normalize import normalize, strip_diacritics

normalize("Hoà chốt 25% lúc 9h30, ờ, ngày 15/10.")
# 'hòa chốt hai mươi lăm phần trăm lúc chín giờ ba mươi ngày mười lăm tháng mười'
```

Quy tắc đầy đủ và các giới hạn đã biết nằm ở `normalizer/RULES.md`.

## Chấm WER cho một lần chạy ASR

```bash
uv run python wer/run_wer.py --hyp hyp.jsonl --tag whisper-small-int8 --asr-meta meta.json
```

`hyp.jsonl` có mỗi dòng `{"id": "<id trong manifest>", "text": "..."}`. Kết quả (`per_sample.csv`, `summary.json`, `env.json`, `report.md`) nằm ở `wer/results/<ngày>_<tag>/`. Định nghĩa metric và quy tắc báo cáo ở `wer/README.md`.

## Chấm DER cho diarization

```bash
uv run python diarization/run_der.py --hyp-dir <thư mục chứa <id>.rttm> --tag pyannote-community-1
```

Reference là các dòng manifest có purpose `der` và `rttm_path` (dữ liệu họp nội bộ nằm trong `datasets/private/`, không commit). Kết quả ở `diarization/results/<ngày>_<tag>/`, cùng quy tắc với WER: tách theo `kind`, thiếu hypothesis là lỗi, không chứa text.

## Benchmark hiệu năng

```bash
cd pipeline   # chạy bằng môi trường của pipeline, cần extra asr và diarize
uv run python ../evaluation/performance/bench.py --minutes 1 5 --tag gtx1650ti
```

Ghép clip FLEURS cho đủ thời lượng, chạy `run_job(backend="real")`, ghi thời gian từng stage, RTF, RAM và VRAM đỉnh vào `performance/results/<ngày>_<tag>/`. `env.json` ghi cả mức tải của máy (PSI) trước và sau mỗi lần chạy. Chi tiết ở `performance/README.md`.

## Bộ ồn

```bash
cd pipeline && uv run python ../evaluation/noisy_audio/run_noisy.py transcribe --clips 10 --tag <tag>
cd ../evaluation && uv run python noisy_audio/run_noisy.py score noisy_audio/runs/<tag>
```

Sinh audio theo `noisy_audio/conditions.yaml` (ồn màu theo SNR, babble, vọng, micro đặt xa, nén Opus), chạy VAD và ASR như pipeline, ghi WER theo từng điều kiện vào `noisy_audio/results/<ngày>_<tag>/`. Chi tiết và kết quả: `noisy_audio/README.md`.

## Rubric chấm tóm tắt

A và B chấm theo `summary_rubric/rubric.md`, ghi vào `summary_rubric/ratings.csv`. Tính độ đồng thuận:

```bash
uv run python summary_rubric/agreement.py summary_rubric/ratings.csv --tag summary-v1
```

## Cấu trúc

| Thư mục | Nội dung | Task |
|---|---|---|
| `datasets/` | Manifest, license, quy ước gán nhãn, mẫu consent, script tải dữ liệu | AI-10, SH-01, SH-02 |
| `normalizer/` | Chuẩn hóa text tiếng Việt trước khi tính WER | AI-11 |
| `wer/` | Chấm WER, CER, WER không dấu cho một lần chạy ASR, sinh report | AI-11 |
| `benchmark/` | So 12 hệ thống ASR trên 5 bộ dữ liệu, trước và sau khi ghép Gipformer; tiêu chí chốt trước khi chạy. [Báo cáo](benchmark/BAO_CAO.md), [notebook](benchmark/notebooks/README.md), [dữ liệu](benchmark/data/README.md) | AI-11 |
| `spikes/asr/` | Spike chọn cấu hình ASR: chạy faster-whisper trên manifest, đo RTF và VRAM | AI-01 |
| `spikes/dual_asr/` | Whisper, Gipformer và bản ghép trên cùng các clip (ADR-0005) | — |
| `spikes/diarization/` | Spike diarization (chưa có) | AI-02 |
| `diarization/` | Chấm DER (pyannote.metrics, collar 0.25 s, có và không tính nói chồng) so với RTTM tham chiếu: `run_der.py` | AI-13 |
| `wer/edge_wer.py` | WER của các case edge trong `pipeline/tests/edge/` (một clip, nhiều cách làm hỏng audio) | AI-15 |
| `performance/` | Benchmark pipeline thật: thời gian từng stage, RTF, RAM và VRAM đỉnh: `bench.py` | AI-13 |
| `summary_rubric/` | Rubric thang 1–5 cho tóm tắt, mẫu `ratings.csv`, độ đồng thuận giữa 2 người chấm: `agreement.py` | AI-14 |
| `noisy_audio/` | Bộ ồn synthetic có seed (`conditions.yaml`, `make_noisy.py`), chạy VAD và ASR, WER theo điều kiện (`run_noisy.py`). Phần thu thật chờ SH-01 | AI-12 |

Thư mục nào chưa có nghĩa là task đó chưa bắt đầu.
