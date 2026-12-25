# Notebook của benchmark ASR

Đọc nhanh nhất: [`05_phan_tich.ipynb`](05_phan_tich.ipynb), có đủ bảng và biểu đồ.

| Notebook | Làm gì | Chạy ở đâu | Thời gian |
|---|---|---|---|
| [`01_dung_du_lieu`](01_dung_du_lieu.ipynb) | Tải nguồn, chọn 603 clip, tạo bộ ồn và file dài, kiểm sha256 | Kaggle, CPU | 3 phút |
| [`02_do_toc_do`](02_do_toc_do.ipynb) | Tốc độ, VRAM, RAM của 12 hệ thống | Kaggle, GPU T4 | 13 phút |
| [`03_do_do_chinh_xac`](03_do_do_chinh_xac.ipynb) | Chạy nhận dạng: 10 hệ thống xong, 2 bản Qwen hỏng | Kaggle, 2 GPU T4 | 90 phút |
| [`04_do_do_chinh_xac_qwen`](04_do_do_chinh_xac_qwen.ipynb) | Đo bù 2 bản Qwen, kèm lượt thứ hai của 10 hệ thống kia | Kaggle, 2 GPU T4 | 101 phút |
| [`05_phan_tich`](05_phan_tich.ipynb) | Tính lại mọi bảng, vẽ biểu đồ, thử độ nhạy của kết luận | Máy thường, không GPU | 15 giây |

## Notebook 1 đến 4 được tạo thế nào

Trên Kaggle, cả bốn là notebook kiểu "script": nhóm đẩy lên một file `kaggle_run.py`, Kaggle tự bọc thành notebook một ô rồi chạy. [`build_notebooks.py`](../build_notebooks.py) dựng bản ở đây từ đúng file đó và log Kaggle trả về:

- Code giữ nguyên văn, chỉ cắt thành nhiều ô cho dễ đọc. Test kiểm rằng ghép các ô lại là đúng script gốc.
- Log thật nằm ở ô cuối. Chỉ bỏ các dòng thanh tiến độ tải model; log đầy đủ ở `kaggle/<tên>/run.log`.
- Không chạy lại, không sửa tay.

Script gốc, cấu hình và log: [`kaggle/`](kaggle/). Bốn script hơi khác nhau vì đã sửa lỗi giữa các lượt; bản mới nhất là [`kaggle_run.py`](../kaggle_run.py). Bản trên Kaggle để riêng tư vì output có audio ViMD và G-Group, hai bộ không được đăng lại.

## Chạy lại

Notebook 5:

```bash
cd evaluation
uv run --with matplotlib==3.11.2 --with nbclient==0.11.0 --with ipykernel==7.4.0 \
  jupyter execute --inplace benchmark/notebooks/05_phan_tich.ipynb
```

Bốn notebook Kaggle: đẩy [`kaggle_run.py`](../kaggle_run.py) lên bằng Kaggle CLI, theo thứ tự `MODE = "build"`, rồi `"quality"` và `"speed"` với output của notebook đầu làm đầu vào. Sửa `id` trong `kernel-metadata.json` thành tài khoản của mình, và `BRANCH` thành `main`. Chi tiết: [README](../README.md#chạy-lại).
