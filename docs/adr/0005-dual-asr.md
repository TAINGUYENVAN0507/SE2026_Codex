# ADR 0005: Ghép Gipformer với Whisper ở bước nhận dạng

- **Trạng thái:** Chấp nhận (2026-12-23). Nhóm trưởng đồng ý hướng ghép; bật mặc định vì tập câu mới xác nhận tốt hơn.
- **Người đề xuất:** C.
- **Liên quan:** [ADR 0001](0001-asr.md) (chọn Whisper), [ADR 0002](0002-adapter-boundary-and-erasure.md) (ranh giới adapter).

## Bối cảnh

Whisper `large-v3-turbo` hay sai từ tiếng Việt thường gặp trong cuộc họp: "cuộc họp" thành "của học", "rà soát" thành "giả xuất". Gipformer 1.5 (Zipformer RNN-T, 68M tham số) nghe tiếng Việt đúng hơn, nhưng chỉ sinh chữ in hoa không dấu câu, đọc số thành chữ và hay sai tên nước ngoài. Hai đội ở Zalo AI Challenge 2026 đã dùng Gipformer, trong đó TrustedAI ghép nó với Whisper.

## Quyết định

- Stage `asr` chạy Whisper (GPU) và Gipformer int8 (CPU, sherpa-onnx) cùng lúc, rồi ghép từng từ bằng luật cố định trong `engines/fusion.py`. Mặc định bật; `ASR_SECOND=none` để tắt.
- Whisper giữ mốc thời gian, dấu câu, chữ hoa, chữ số và từ nước ngoài. Gipformer sửa các từ còn lại.
- Đoạn Whisper bịa ra ("Hãy subscribe cho kênh…") mà bộ lọc sẽ bỏ, hoặc quãng Whisper bỏ hẳn không sinh chữ: dùng lời Gipformer nghe được ở đó, nếu nó đủ chắc.
- Gipformer lỗi, chưa tải được hoặc quá hạn: dùng riêng kết quả Whisper, cuộc họp không hỏng. Tên model lưu cùng transcript cho biết lần đó có ghép hay không.

## Số liệu

FLEURS `vi_vn` test, giọng đọc. Luật ghép được chỉnh trên 40 câu cũ, khóa lại bằng commit `28fa578`, rồi mới chấm 120 câu mới không trùng câu nào. Sau đó chỉ sửa dấu câu, mốc thời gian và cách xử lý đoạn bịa; WER của cả hai tập không đổi.

| Cách nhận dạng | WER, 40 câu cũ (1322 từ) | WER, 120 câu mới (3671 từ) | CER, 120 câu mới | RTF |
|---|---|---|---|---|
| Whisper `large-v3-turbo` | 7.41 % | 8.85 % | 4.43 % | 0.147 |
| Gipformer 1.5 int8 | 5.14 % | 6.54 % | 3.60 % | 0.031 |
| **Ghép hai model** | 2.87 % | **5.39 %** | 3.23 % | 0.148 |

- Trên 120 câu mới, bản ghép tốt hơn Whisper ở 72 câu, kém hơn ở 7 câu, bằng nhau ở 41 câu. Mức giảm là 3.46 điểm, khoảng tin cậy 95 % từ 2.68 đến 4.27 (bootstrap theo câu).
- Ba dòng trong bảng dùng cùng một lượt Whisper nên so sánh theo cặp. Whisper không cho kết quả y hệt giữa các lượt: 40 câu cũ ra 6.66 % ở ADR 0001 và 7.41 % ở lượt này, khác nhau vài từ ở 8 câu. Chưa tách được phần do chuyển đổi audio và phần do tính toán trên GPU.
- Bốn cuộc họp mẫu (15 phút) không có transcript chuẩn nên không có WER. Đọc một phần các chỗ bị thay (chưa nghe đối chiếu với audio) thì phần lớn hợp nghĩa hơn. Bảy đoạn Whisper bịa được tìm thấy, sáu đoạn có lời nói thật và được khôi phục, đoạn dài nhất 19 giây.
- Máy demo (GTX 1650 Ti 4 GB), cuộc họp 232 giây: Whisper một mình 30.1 giây, chạy cả hai 30.1 giây. VRAM không đổi (1137 MiB).

Chạy lại: `evaluation/spikes/dual_asr/README.md`.

### Cập nhật 2026-12-25: lời Whisper bỏ hẳn

Trên file dài có nhiều người nói, Whisper đôi khi bỏ nguyên một câu hoặc một lượt nói. Trước bản sửa này, lời Gipformer nghe được ở đó bị dồn vào từ kế tiếp của Whisper: sai thứ tự, sai giờ, sai người nói. Nay nó thành đoạn riêng đúng lúc được nói. Ngưỡng tin cậy giữ như đoạn bịa: từ 3 từ, xác suất trung bình từ 0.6.

Đo trên 5 file dài của benchmark (40 phút, các clip ViMD nối nhau, 8425 từ). Hai model chỉ chạy một lượt, chỉ luật ghép thay đổi:

| Cách nhận dạng | WER |
|---|---|
| Whisper `large-v3-turbo` | 17.52 % |
| Ghép, luật cũ | 12.52 % |
| **Ghép, luật mới** | **7.77 %** |

- Whisper bỏ 7 quãng, dài từ 7 đến 28 giây, tổng 139 giây; Gipformer nghe được 472 từ ở đó.
- Clip ngắn hầu như không đổi. Trong 59 clip benchmark mà Gipformer nghe thêm từ 3 từ liền nhau, chữ chỉ đổi ở một clip và bớt 3 lỗi. Trong 160 câu FLEURS ở bảng trên chỉ một câu như vậy, chữ không đổi, nên bảng vẫn đúng.

### Cập nhật 2026-12-25: benchmark đầy đủ

Clip mới, 3 lượt chạy. Các ngưỡng không chỉnh theo hai bộ này; bản sửa ở mục trên chỉ đổi chữ ở một clip ngắn ([`evaluation/benchmark/`](../../evaluation/benchmark/README.md)):

| Bộ | Whisper một mình | Ghép | Số lỗi giảm (khoảng tin cậy 95 %) |
|---|---|---|---|
| Giọng đọc, 187 câu (5965 từ) | 7.58 % | **4.58 %** | 39.6 % (33.3 đến 45.8 %) |
| Nói tự nhiên, 63 tỉnh, 126 clip (8425 từ) | 11.92 % | **7.51 %** | 37.0 % (28.2 đến 44.7 %) |

- Mức giảm giữ được ở micro xa, ồn, vang (35.5 %) và ở cả ba miền (31.7 đến 40.5 %).
- Trên bộ nói tự nhiên, Gipformer một mình còn thấp hơn bản ghép 0.28 điểm. Vẫn chọn ghép vì transcript cần dấu câu, chữ hoa, chữ số: WER nguyên văn 10.66 % so với 23.72 %.

## Phương án đã cân nhắc

| Phương án | Vì sao không chọn |
|---|---|
| LLM chọn từng từ (cách của TrustedAI) | Cần LLM đã fine-tune hoặc gửi thêm dữ liệu ra ngoài; mặc định hệ thống không gọi LLM |
| Dùng riêng Gipformer | Mất dấu câu, chữ số và tên nước ngoài; WER cao hơn bản ghép trên giọng đọc, thấp hơn 0.28 điểm trên bộ nói tự nhiên |
| Chỉ thay khi Gipformer chắc hơn Whisper | Đã thử nhiều ngưỡng xác suất trên tập cũ, ngưỡng nào cũng bằng hoặc kém hơn |

## Hệ quả

- **Được:** ít lỗi từ tiếng Việt hơn, không mất lời nói ở chỗ Whisper bịa hoặc bỏ sót, không cần thêm GPU.
- **Mất:** thêm một dependency (`sherpa-onnx`) và khoảng 75 MB model tải lần đầu; CPU bận 4 luồng trong lúc nhận dạng (`GIPFORMER_THREADS`).
- **Giấy phép:** model là CC BY-NC 4.0, © G-Group AI Lab. Chỉ dùng phi thương mại và phải ghi nguồn. Model không nằm trong image phát hành. Muốn dùng thương mại thì đặt `ASR_SECOND=none`.

## Giới hạn

- FLEURS là giọng đọc, toàn giọng nam. Không biết FLEURS có nằm trong dữ liệu huấn luyện của Gipformer hay không; nếu có thì mức giảm trên cuộc họp thật sẽ thấp hơn.
- Bản ghép vẫn có thể thay một từ đúng bằng từ sai ("hút" thành "thuốc" ở một câu FLEURS).
- Lời khôi phục từ đoạn Whisper bịa hoặc bỏ sót không có dấu câu, và thiếu từ nước ngoài vì không có Whisper đối chiếu.
