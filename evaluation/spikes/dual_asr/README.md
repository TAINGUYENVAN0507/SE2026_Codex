# Ghép Gipformer với Whisper (ADR-0005)

So Whisper, Gipformer và bản ghép trên cùng các clip, dùng đúng engine và luật ghép của `pipeline/`. Quyết định và phân tích ở [`docs/adr/0005-dual-asr.md`](../../../docs/adr/0005-dual-asr.md).

## Chạy

```bash
cd evaluation && uv run python datasets/download.py fleurs_vi_test_audio
cd ../pipeline && uv sync --extra asr
uv run python ../evaluation/spikes/dual_asr/run_dual.py --manifest manifest-fleurs-heldout.csv --tag heldout

cd ../evaluation
uv run python wer/run_wer.py --manifest datasets/manifest-fleurs-heldout.csv --source fleurs \
  --hyp spikes/dual_asr/runs/heldout-dual/hyp.jsonl --tag heldout-dual \
  --asr-meta spikes/dual_asr/runs/heldout-dual/meta.json
```

Đổi `heldout-dual` thành `heldout-whisper` hoặc `heldout-gipformer` để chấm hai model riêng.

## Hai tập

| Tập | Manifest | Dùng để |
|---|---|---|
| `tuning`, 40 câu | `manifest.csv` | Chỉnh luật ghép. Kết quả ở đây lạc quan hơn thực tế |
| `heldout`, 120 câu | `manifest-fleurs-heldout.csv` | Chấm sau khi đã khóa luật. Không câu nào trùng tập `tuning` |

| Cách nhận dạng | WER, 40 câu cũ (1322 từ) | WER, 120 câu mới (3671 từ) | CER, 120 câu mới | RTF |
|---|---|---|---|---|
| Whisper `large-v3-turbo` | 7.41 % | 8.85 % | 4.43 % | 0.147 |
| Gipformer 1.5 int8 | 5.14 % | 6.54 % | 3.60 % | 0.031 |
| **Ghép hai model** | 2.87 % | **5.39 %** | 3.23 % | 0.148 |

RTF của bản ghép tính theo engine chậm hơn, vì trong pipeline hai engine chạy song song.
