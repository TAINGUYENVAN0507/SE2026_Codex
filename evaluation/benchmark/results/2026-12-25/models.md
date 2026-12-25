# So sánh các model nhận dạng mã nguồn mở

Mọi model nghe cùng các clip, chấm cùng một cách, trên Kaggle (GPU Tesla T4). Tiêu chí và luật kết luận đã chốt trước khi chạy: [PROTOCOL.md](../../PROTOCOL.md).

## Kết luận theo luật đã chốt

- **WER thấp nhất trên bộ nói tự nhiên:** Gipformer 1.5.
- **Tốt nhất về WER** (đứng đầu rõ ràng trên cả hai bộ chính): không model nào.
- **Phù hợp nhất làm model chính** (đạt đủ K1–K5, WER thấp nhất trên `vimd`): **Whisper large-v3-turbo**.
- Nhóm hòa, chọn theo tốc độ: Whisper large-v3-turbo, Whisper large-v3.

## WER

Xếp theo bộ `vimd`. Dòng cuối là sản phẩm hiện tại, không xếp hạng.

| Model | Tham số | `vimd` | `fleurs` | `noisy` | `long` | `ggroup` |
|---|---|---|---|---|---|---|
| Gipformer 1.5 | 68M | 7.23 % | 6.02 % | 9.62 % | 7.42 % | 24.19 % |
| Zipformer-30M (hynt) | 30M | 7.94 % | 6.34 % | 11.00 % | 8.11 % | 28.83 % |
| PhoWhisper-large | 1550M | 9.50 % | 5.73 % | 9.84 % | 10.27 % | 38.69 % |
| Qwen3-ASR-1.7B | 2349M | 9.65 % | 5.13 % | 10.93 % | — | 33.04 % |
| PhoWhisper-medium | 769M | 10.42 % | 7.21 % | 10.93 % | 10.28 % | 40.94 % |
| Whisper large-v3 | 1550M | 11.10 % | 6.64 % | 11.95 % | 22.91 % | 39.29 % |
| Qwen3-ASR-0.6B | 938M | 11.42 % | 8.30 % | 14.56 % | — | 40.39 % |
| **Whisper large-v3-turbo** | 809M | 11.92 % | 7.58 % | 12.89 % | 20.58 % | 38.27 % |
| PhoWhisper-small | 244M | 12.30 % | 9.04 % | 14.63 % | 13.18 % | 49.79 % |
| Whisper medium | 769M | 15.61 % | 11.08 % | 18.88 % | 16.72 % | 50.64 % |
| Whisper small | 244M | 21.88 % | 18.73 % | 30.97 % | 24.93 % | 58.29 % |
| **Whisper large-v3-turbo + Gipformer** | 809M + 68M | 7.51 % | 4.58 % | 8.32 % | 7.93 % | 24.36 % |

`vimd`: nói tự nhiên. `fleurs`: giọng đọc. `noisy`: micro xa, ồn, vang. `long`: file dài. `ggroup`: do nhóm làm ra Gipformer công bố, chỉ tham khảo.

## So với Whisper large-v3-turbo

| Model | Số lỗi trên `vimd` | Số lỗi trên `fleurs` |
|---|---|---|
| Gipformer 1.5 | giảm 39.3 % (30.5 đến 47.1 %) | giảm 20.6 % (9.5 đến 30.6 %) |
| Zipformer-30M (hynt) | giảm 33.4 % (25.1 đến 41.0 %) | giảm 16.4 % (4.9 đến 26.5 %) |
| PhoWhisper-large | giảm 20.3 % (9.4 đến 30.3 %) | giảm 24.3 % (12.6 đến 35.1 %) |
| Qwen3-ASR-1.7B | giảm 19.0 % (8.1 đến 29.0 %) | giảm 32.3 % (23.3 đến 40.6 %) |
| PhoWhisper-medium | giảm 12.5 % (1.6 đến 22.5 %) | chưa rõ khác biệt (giảm 4.9 %, khoảng -7.4 đến 16.0 %) |
| Whisper large-v3 | chưa rõ khác biệt (giảm 6.9 %, khoảng -3.6 đến 16.4 %) | giảm 12.4 % (6.8 đến 18.1 %) |
| Qwen3-ASR-0.6B | chưa rõ khác biệt (giảm 4.2 %, khoảng -7.5 đến 14.9 %) | chưa rõ khác biệt (tăng 9.5 %, khoảng -21.2 đến 0.9 %) |
| PhoWhisper-small | chưa rõ khác biệt (tăng 3.2 %, khoảng -15.5 đến 8.0 %) | tăng 19.2 % (5.2 đến 34.4 %) |
| Whisper medium | tăng 31.0 % (19.1 đến 44.0 %) | tăng 46.2 % (33.1 đến 61.8 %) |
| Whisper small | tăng 83.6 % (64.7 đến 104.8 %) | tăng 147.1 % (123.5 đến 175.3 %) |
| Whisper large-v3-turbo + Gipformer | giảm 37.0 % (28.2 đến 44.7 %) | giảm 39.6 % (33.3 đến 45.8 %) |

Trong ngoặc là khoảng tin cậy 95 %.

## Tiêu chí phù hợp

| Model | RTF | VRAM | RAM | Mốc từng từ | Dấu câu so với bản gốc | Chữ hoa | WER nguyên văn | Giấy phép | Kết quả |
|---|---|---|---|---|---|---|---|---|---|
| Gipformer 1.5 | 0.056 | 0 MiB | 613 MB | có | 0 % | không | 23.72 % | CC BY-NC 4.0 | Không đạt K4, K5 |
| Zipformer-30M (hynt) | 0.051 | 0 MiB | 564 MB | có | 0 % | không | 24.03 % | CC BY-NC-ND 4.0 | Không đạt K4, K5 |
| PhoWhisper-large | 0.098 | 2263 MiB | 3322 MB | có | 46 % | không | 20.80 % | BSD-3-Clause | Không đạt K4 |
| Qwen3-ASR-1.7B | 0.035 | 3099 MiB | 2648 MB | không | 89 % | có | 14.96 % | Apache-2.0 | Không đạt K3 |
| PhoWhisper-medium | 0.060 | 1271 MiB | 1876 MB | có | 45 % | không | 21.97 % | BSD-3-Clause | Không đạt K4 |
| Whisper large-v3 | 0.078 | 2359 MiB | 3323 MB | có | 106 % | có | 12.20 % | MIT | Đạt |
| Qwen3-ASR-0.6B | 0.020 | 1791 MiB | 1811 MB | không | 55 % | có | 18.37 % | Apache-2.0 | Không đạt K3 |
| Whisper large-v3-turbo | 0.028 | 1303 MiB | 1925 MB | có | 103 % | có | 13.39 % | MIT | Đạt |
| PhoWhisper-small | 0.029 | 535 MiB | 892 MB | có | 45 % | không | 23.23 % | BSD-3-Clause | Không đạt K4 |
| Whisper medium | 0.054 | 1271 MiB | 1871 MB | có | 97 % | có | 17.56 % | MIT | Đạt |
| Whisper small | 0.025 | 535 MiB | 893 MB | có | 104 % | có | 26.30 % | MIT | Đạt |
| Whisper large-v3-turbo + Gipformer | 0.066 | 1303 MiB | 1926 MB | có | 103 % | có | 10.66 % | MIT + CC BY-NC 4.0 | Không đạt K5 |

- **K1**: chạy hết mọi clip, không lỗi, VRAM đỉnh ≤ 3800 MiB (GPU demo có 4 GB).
- **K2**: RTF không quá 0.43 trên máy đo: audio 60 phút xử lý xong trong 30 phút.
- **K3**: có mốc thời gian từng từ, để gán người nói và bấm vào câu để nghe lại.
- **K4**: transcript có dấu câu, chữ hoa đầu câu, đọc được ngay.
- **K5**: giấy phép mở, dùng làm model chính không bị giới hạn phi thương mại.

RTF là thời gian xử lý chia thời lượng audio, càng thấp càng nhanh. Đo trên Kaggle, nên không phải tốc độ trên máy demo (GTX 1650 Ti). Gipformer và Zipformer chạy bằng CPU nên không chiếm VRAM. WER nguyên văn tính cả chữ hoa, dấu câu và chữ số trên bộ `fleurs`.

## Chi tiết lỗi

| Bộ | Model | Sai từ | Thiếu từ | Thừa từ | CER | WER không dấu | Số chưa đọc |
|---|---|---|---|---|---|---|---|
| `fleurs` | Gipformer 1.5 | 255 | 40 | 64 | 3.26 % | 5.77 % | 0 |
| `fleurs` | Zipformer-30M (hynt) | 256 | 56 | 66 | 3.62 % | 6.15 % | 0 |
| `fleurs` | PhoWhisper-large | 239 | 28 | 75 | 3.36 % | 5.52 % | 1 |
| `fleurs` | Qwen3-ASR-1.7B | 239 | 33 | 34 | 2.81 % | 4.81 % | 7 |
| `fleurs` | PhoWhisper-medium | 305 | 31 | 94 | 3.94 % | 6.82 % | 2 |
| `fleurs` | Whisper large-v3 | 327 | 28 | 41 | 3.22 % | 5.97 % | 9 |
| `fleurs` | Qwen3-ASR-0.6B | 411 | 32 | 52 | 4.28 % | 7.59 % | 6 |
| `fleurs` | Whisper large-v3-turbo | 386 | 31 | 35 | 3.66 % | 6.76 % | 9 |
| `fleurs` | PhoWhisper-small | 381 | 22 | 136 | 4.65 % | 8.37 % | 0 |
| `fleurs` | Whisper medium | 567 | 51 | 43 | 5.28 % | 9.87 % | 12 |
| `fleurs` | Whisper small | 964 | 73 | 80 | 8.78 % | 16.31 % | 11 |
| `fleurs` | Whisper large-v3-turbo + Gipformer | 201 | 36 | 36 | 2.37 % | 4.27 % | 9 |
| `vimd` | Gipformer 1.5 | 208 | 71 | 330 | 5.41 % | 7.03 % | 0 |
| `vimd` | Zipformer-30M (hynt) | 183 | 363 | 123 | 6.14 % | 7.72 % | 0 |
| `vimd` | PhoWhisper-large | 342 | 107 | 351 | 6.69 % | 9.12 % | 0 |
| `vimd` | Qwen3-ASR-1.7B | 394 | 81 | 338 | 6.61 % | 9.12 % | 2 |
| `vimd` | PhoWhisper-medium | 378 | 169 | 331 | 7.31 % | 9.95 % | 0 |
| `vimd` | Whisper large-v3 | 425 | 405 | 105 | 7.86 % | 10.36 % | 6 |
| `vimd` | Qwen3-ASR-0.6B | 549 | 95 | 318 | 7.53 % | 10.40 % | 0 |
| `vimd` | Whisper large-v3-turbo | 474 | 423 | 107 | 8.47 % | 11.15 % | 6 |
| `vimd` | PhoWhisper-small | 538 | 142 | 356 | 8.28 % | 11.54 % | 0 |
| `vimd` | Whisper medium | 791 | 401 | 123 | 9.95 % | 13.96 % | 6 |
| `vimd` | Whisper small | 1324 | 334 | 185 | 12.89 % | 19.26 % | 6 |
| `vimd` | Whisper large-v3-turbo + Gipformer | 216 | 87 | 330 | 5.64 % | 7.30 % | 6 |

Cột cuối là số token còn chữ số sau chuẩn hóa (như "5km"). Reference viết bằng chữ nên các token này bị tính là lỗi.
