# WER trước và sau khi ghép Gipformer

Trước: Whisper `large-v3-turbo` chạy một mình (`ASR_SECOND=none`). Sau: cấu hình mặc định hiện tại, ghép thêm Gipformer. Cả hai chạy qua đúng engine của sản phẩm trên cùng các clip. Cách đo: [PROTOCOL.md](../../PROTOCOL.md).

## Kết quả chính

| Bộ dữ liệu | Clip | Từ | Trước | Sau | Số lỗi thay đổi (khoảng tin cậy 95 %) |
|---|---|---|---|---|---|
| Giọng đọc (`fleurs`) | 187 | 5965 | 7.58 % | **4.58 %** | **giảm 39.6 % (33.3 đến 45.8 %)** |
| Nói tự nhiên, 63 tỉnh (`vimd`) | 126 | 8425 | 11.92 % | **7.51 %** | **giảm 37.0 % (28.2 đến 44.7 %)** |

WER là trung bình 3 lượt chạy. Các ngưỡng của luật ghép được chọn trên tập câu khác. Bản sửa ngày 2026-12-25 được tìm ra khi xem bộ `long` (ghép từ chính các clip `vimd`); trên clip ngắn nó chỉ đổi chữ ở một clip, bớt 3 lỗi (ADR 0005).

## Các điều kiện khác

| Bộ dữ liệu | Clip | Trước | Sau | Số lỗi thay đổi (khoảng tin cậy 95 %) |
|---|---|---|---|---|
| Micro xa, ồn, vang (`noisy`) | 90 | 12.89 % | 8.32 % | giảm 35.5 % (25.6 đến 44.7 %) |
| File dài gần 10 phút (`long`) | 126 | 20.58 % | 7.93 % | giảm 61.5 % (51.1 đến 69.4 %) |
| Clip ngắn của G-Group (`ggroup`) | 200 | 38.27 % | 24.36 % | giảm 36.3 % (30.5 đến 41.7 %) |

Bộ `ggroup` do nhóm làm ra Gipformer công bố nên chỉ để tham khảo.

## Chi tiết

| Bộ | Điểm WER giảm (95 %) | Clip tốt hơn / bằng / kém | Trước | Sau |
|---|---|---|---|---|
| `fleurs` | +3.00 (+2.38 đến +3.66) | 96 / 81 / 10 | 7.58 / 7.58 / 7.58 | 4.58 / 4.58 / 4.58 |
| `vimd` | +4.40 (+3.08 đến +5.86) | 88 / 16 / 22 | 11.92 / 11.92 / 11.92 | 7.51 / 7.51 / 7.51 |
| `noisy` | +4.58 (+2.76 đến +6.39) | 56 / 23 / 11 | 12.89 | 8.32 |
| `long` | +12.65 (+8.43 đến +17.51) | 91 / 19 / 16 | 20.58 | 7.93 |
| `ggroup` | +13.90 (+10.95 đến +16.93) | 117 / 59 / 24 | 38.27 | 24.36 |

Hai cột cuối là WER (%) của từng lượt chạy.

| Bộ | Cấu hình | Sai từ | Thiếu từ | Thừa từ | CER | WER không dấu |
|---|---|---|---|---|---|---|
| `fleurs` | Trước | 386 | 31 | 35 | 3.66 % | 6.76 % |
| `fleurs` | Sau | 201 | 36 | 36 | 2.37 % | 4.27 % |
| `vimd` | Trước | 474 | 423 | 107 | 8.47 % | 11.15 % |
| `vimd` | Sau | 216 | 87 | 330 | 5.64 % | 7.30 % |
| `noisy` | Trước | 310 | 19 | 26 | 6.42 % | 12.13 % |
| `noisy` | Sau | 180 | 12 | 37 | 4.93 % | 8.10 % |
| `long` | Trước | 436 | 1187 | 111 | 17.37 % | 19.96 % |
| `long` | Sau | 218 | 108 | 342 | 6.13 % | 7.74 % |
| `ggroup` | Trước | 421 | 391 | 88 | 28.87 % | 36.48 % |
| `ggroup` | Sau | 304 | 159 | 110 | 18.26 % | 23.81 % |

Bảng này lấy lượt chạy thứ nhất.

## Theo nhóm

| Bộ | Nhóm | Clip | Trước | Sau | Số lỗi thay đổi |
|---|---|---|---|---|---|
| `vimd` | Miền Trung | 38 | 16.44 % | 9.79 % | giảm 40.5 % (22.2 đến 53.9 %) |
| `vimd` | Miền Bắc | 50 | 8.97 % | 6.13 % | giảm 31.7 % (19.2 đến 44.4 %) |
| `vimd` | Miền Nam | 38 | 11.80 % | 7.33 % | giảm 37.9 % (25.0 đến 49.4 %) |
| `vimd` | Giọng nữ | 39 | 9.43 % | 7.31 % | giảm 22.5 % (7.7 đến 36.9 %) |
| `vimd` | Giọng nam | 87 | 13.02 % | 7.61 % | giảm 41.6 % (31.6 đến 50.1 %) |
| `noisy` | 4 người nói chen, SNR 10 dB | 30 | 10.02 % | 7.41 % | giảm 26.1 % (2.1 đến 43.5 %) |
| `noisy` | Micro đặt xa | 30 | 15.90 % | 10.57 % | giảm 33.6 % (18.7 đến 46.1 %) |
| `noisy` | Phòng vang, RT60 0.8 giây | 30 | 12.75 % | 6.97 % | giảm 45.3 % (32.9 đến 56.5 %) |
| `long` | Miền Trung | 38 | 24.73 % | 10.35 % | giảm 58.2 % (40.4 đến 71.0 %) |
| `long` | Miền Bắc | 50 | 16.39 % | 6.76 % | giảm 58.8 % (31.4 đến 73.8 %) |
| `long` | Miền Nam | 38 | 22.45 % | 7.33 % | giảm 67.3 % (53.2 đến 76.4 %) |
| `long` | Giọng nữ | 39 | 12.87 % | 7.69 % | giảm 40.2 % (17.9 đến 54.5 %) |
| `long` | Giọng nam | 87 | 24.00 % | 8.03 % | giảm 66.5 % (55.2 đến 74.5 %) |
| `ggroup` | Giáo dục | 50 | 38.46 % | 24.80 % | giảm 35.5 % (25.5 đến 45.1 %) |
| `ggroup` | Tài chính | 50 | 38.34 % | 23.65 % | giảm 38.3 % (26.6 đến 48.1 %) |
| `ggroup` | Hành chính | 50 | 36.71 % | 20.60 % | giảm 43.9 % (29.6 đến 55.6 %) |
| `ggroup` | Công nghệ | 50 | 39.73 % | 28.98 % | giảm 27.1 % (14.8 đến 37.7 %) |

## Chi phí của việc ghép

| Cấu hình | RTF | VRAM đỉnh | RAM đỉnh |
|---|---|---|---|
| Trước | 0.028 | 1303 MiB | 1925 MB |
| Sau | 0.066 | 1303 MiB | 1926 MB |

Số clip phải lùi về riêng Whisper vì Gipformer lỗi: 0.
