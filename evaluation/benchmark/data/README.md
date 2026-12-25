# Dữ liệu của benchmark ASR

[`clips.csv`](clips.csv) liệt kê đủ 603 clip đã dùng. GitHub hiện file này thành bảng, có ô tìm kiếm.

| Bộ | Clip | Giấy phép | Trong repo |
|---|---|---|---|
| `fleurs`: giọng đọc | 187 | CC BY 4.0 | Audio ([`fleurs/`](fleurs/)) và transcript |
| `noisy`: micro xa, ồn, vang, tạo từ `fleurs` | 90 | CC BY 4.0 | Audio ([`noisy/`](noisy/)) và transcript |
| `vimd`: nói tự nhiên, 63 tỉnh | 126 | CC BY-NC-ND 4.0 | Id, thời lượng, vùng miền, sha256. **Không có audio và transcript** |
| `ggroup`: clip ngắn, tham khảo | 200 | CC BY-NC 4.0 | Id, thời lượng, lĩnh vực, sha256. **Không có audio và transcript** |

Bộ `long` là 126 clip `vimd` nối thành 5 file, nên không có dòng riêng.

## Vì sao thiếu audio của ViMD và G-Group

Repo này công khai, còn hai bộ đó chỉ cho dùng phi thương mại; ViMD còn cấm phân phối bản đã sửa, mà clip dùng ở đây đã đổi định dạng và tần số lấy mẫu. Nhóm không đăng lại. Ai cũng tải được từ nguồn, và script dưới đây dựng lại **đúng** các clip đã dùng: cùng phiên bản, cùng seed, sai sha256 thì dừng. Notebook [`01_dung_du_lieu`](../notebooks/01_dung_du_lieu.ipynb) là bằng chứng việc này chạy được từ đầu trên một máy trắng, trong khoảng 3 phút.

```bash
cd evaluation
uvx --from huggingface_hub hf download nguyendv02/ViMD_Dataset --repo-type dataset \
  --revision 3a5b30157034e7eadd5c75fae1a820c6f9383398 --include 'data/test-*.parquet' \
  --local-dir datasets/raw/vimd_test/source        # 6,2 GB
uv run --group bench-data python benchmark/asr_suites.py vimd ggroup long
```

Số lỗi của từng clip ở cả hai bộ vẫn có đủ trong [`per_sample.csv`](../results/2026-12-25/per_sample.csv).

## Dùng audio trong repo

```bash
cd evaluation
uv run python benchmark/published_data.py check    # kiểm từng mẫu âm thanh với clips.csv
uv run python benchmark/published_data.py unpack   # trải ra WAV đúng chỗ run_systems.py đọc
```

Sau `unpack` là chạy lại được benchmark trên `fleurs` và `noisy`, không phải tải gì từ FLEURS:

```bash
cd ../pipeline && uv run python ../evaluation/benchmark/run_systems.py quality --suites fleurs noisy
```

Script bỏ qua lượt đã có trong `runs/`; muốn chạy lại thì xóa thư mục của hệ thống đó trước.

**Chạy trên máy khác thì chữ sẽ lệch chút ít.** Nhóm đã thử trên một bản clone sạch, bằng laptop: Gipformer trên `noisy` cho chữ giống hệt bản Kaggle ở 75/90 clip, WER 9,95 % so với 9,62 %. Cùng code và cùng audio, chỉ khác bộ xử lý. Vì vậy mọi số trong báo cáo đều đo trên cùng một loại máy.

## `clips.csv`

| Cột | Ý nghĩa |
|---|---|
| `suite`, `id` | Bộ và mã clip, giống trong `per_sample.csv` và `runs/` |
| `duration_sec` | Thời lượng (giây) |
| `licence` | Giấy phép của clip |
| `condition`, `notes` | Điều kiện ồn; giới tính, vùng miền, tỉnh hoặc lĩnh vực. `fleurs` và `noisy` toàn giọng nam; ở `vimd`, `gender=0` là nữ, `gender=1` là nam |
| `file` | File audio trong thư mục này, rỗng nếu không đăng lại |
| `pcm_sha256` | sha256 của mẫu âm thanh 16 kHz, mono, 16-bit: đúng thứ mọi model nhận được |
| `transcript` | Transcript gốc, rỗng nếu không đăng lại |

FLAC là định dạng nén không mất dữ liệu. File gốc của FLEURS lưu số thực 32-bit, còn sản phẩm chuyển mọi file về 16-bit trước khi nhận dạng, nên bản ở đây trùng từng mẫu với thứ model đã nghe, không trùng từng byte với file gốc.

## Ghi nguồn

> FLEURS: Few-shot Learning Evaluation of Universal Representations of Speech. Conneau và cộng sự, 2022. <https://arxiv.org/abs/2205.12446>. CC BY 4.0, <https://creativecommons.org/licenses/by/4.0/>. Thay đổi: chuyển sang FLAC 16-bit; bộ `noisy` thêm tiếng ồn, giọng nói chen và độ vang.

> Multi-Dialect Vietnamese: Task, Dataset, Baseline Models and Challenges (ViMD). Dinh và cộng sự, EMNLP 2024. <https://aclanthology.org/2024.emnlp-main.426>. CC BY-NC-ND 4.0.

> vi-asr-edu-test, vi-asr-tech-test, vi-asr-finance-test, vi-asr-pubadmin-test © G-Group AI Lab, <https://huggingface.co/g-group-ai-lab>. CC BY-NC 4.0.
