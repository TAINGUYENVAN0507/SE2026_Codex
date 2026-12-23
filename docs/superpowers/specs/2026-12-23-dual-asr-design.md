# Thiết kế: ghép Gipformer với Whisper ở bước nhận dạng

Ngày 2026-12-23. Người duyệt: nhóm trưởng (member C).

## Mục đích

Whisper hay sai từ tiếng Việt ("cuộc họp" thành "của học"). Gipformer 1.5 (Zipformer RNN-T, 68M tham số) nghe tiếng Việt đúng hơn nhưng không có dấu câu, chữ hoa, chữ số và hay sai tên nước ngoài. Ghép hai bản để lấy phần mạnh của từng model. Ý tưởng từ hai poster Zalo AI Challenge 2026 (TrustedAI, OldSchool).

## Mục tiêu, không làm, không được xảy ra

- Mục tiêu:
  - Whisper giữ dấu câu, số, tên nước ngoài và mốc thời gian. Gipformer sửa từ tiếng Việt.
  - Chạy bằng CPU, song song với Whisper trên GPU; không thêm nhiều thời gian chờ.
  - Chạy được cả tại máy lẫn trên server suy luận.
- Không làm: fine-tune, dùng LLM để chọn từ, đổi contract `asr.json`.
- Không được xảy ra:
  - Job hỏng vì Gipformer lỗi, thiếu thư viện hay chưa tải model: khi đó dùng riêng kết quả Whisper.
  - Log có nội dung lời nói.
  - Bật mặc định khi tập câu mới chưa xác nhận là tốt hơn.

## Các hướng đã cân nhắc

| Hướng | Đánh đổi | Kết quả |
|---|---|---|
| Ghép từng từ bằng luật cố định | Chạy tại máy, lặp lại được, không cần LLM | **Chọn** |
| LLM chọn từng từ (cách của TrustedAI) | Cần LLM đã fine-tune hoặc gọi API; tắt LLM thì mất tác dụng | Không chọn |
| Thay hẳn Whisper bằng Gipformer | Nhẹ nhất, nhưng mất dấu câu, chữ số, tên nước ngoài | Loại |

## Thiết kế

- `engines/fusion.py`: `fuse(segments, heard)`. Căn hai chuỗi từ theo khoảng cách chỉnh sửa, chỉ ghép các từ lệch nhau tối đa vài giây. Đoạn giống nhau giữ nguyên chữ của Whisper. Đoạn khác nhau: có từ nước ngoài hoặc số trong bản Whisper thì giữ Whisper, còn lại lấy Gipformer, giữ dấu câu, chữ hoa và mốc thời gian của Whisper.
- `engines/gipformer.py`: nạp model bằng sherpa-onnx, cắt audio theo VAD, trả danh sách từ kèm thời gian.
- `engines/dual.py`: `DualAsr` chạy hai engine cùng lúc rồi ghép. Gipformer lỗi thì log mã lỗi và trả kết quả Whisper.
- `ASR_SECOND`: `gipformer` hoặc `none`. Tên model trong `asr.json` cho biết có ghép hay không.
- Model tải bằng `download-models`, ghim phiên bản. Giấy phép CC BY-NC 4.0: chỉ dùng phi thương mại, ghi nguồn; không đóng model vào image công khai.

## Cách kiểm trước khi bật mặc định

- Chỉnh luật trên 40 câu FLEURS cũ, chấm một lần trên 120 câu mới (`manifest-fleurs-heldout.csv`).
- Chạy bốn cuộc họp mẫu, đọc các chỗ bị thay, đo thời gian và VRAM.
