# Bằng chứng: model thường trú, suy luận từ xa, Gemini dự phòng

Đo ngày 2026-12-19 trên laptop i7-10750H, GTX 1650 Ti 4 GB, driver NVIDIA, ổ cứng HDD. Dữ liệu: 4 đoạn
họp tiếng Việt dài 3–4 phút (không có trong repo vì bản quyền). Chạy `run_job()` với pipeline thật, LLM
tắt, Whisper `large-v3-turbo` `int8_float16` và pyannote community-1 đều trên GPU.

## 1. Giữ model trong bộ nhớ

Thời gian cả job (giây), trong ngoặc là ASR / diarization:

| Cuộc họp | Dài | `PIPELINE_RESIDENT=0` | `PIPELINE_RESIDENT=1` |
|---|---|---|---|
| 01 (job đầu, phải nạp model) | 3:52 | 127 (64 / 54) | 82 (54 / 27) |
| 02 | 3:57 | 83 (49 / 31) | 44 (29 / 14) |
| 03 | 4:04 | 84 (50 / 31) | 43 (27 / 15) |
| 04 | 3:00 | 68 (39 / 27) | 27 (15 / 11) |

- Từ job thứ hai, mỗi cuộc họp nhanh hơn khoảng 40 giây.
- Không so được hàng 01: lượt `0` chạy trước khi file model có trong cache của hệ điều hành.
- Số đoạn transcript và số người nói giống nhau giữa hai chế độ ở cả 4 cuộc họp.
- VRAM cao nhất: 2866 MB (tắt), 3608 MB (bật) trên 4096 MB. Bản ghi 30 phút cũng chạy xong, cao nhất
  3478 MB. Trong một lượt, torch báo thiếu bộ nhớ rồi tự giải phóng cache và chạy tiếp. Hết VRAM thật
  thì job được thử lại với tiến trình mới, chỉ nạp model của bước đang chạy.

## 2. Server suy luận

Server và worker chạy trên cùng laptop, nên phần này kiểm chức năng, không cho thấy tốc độ GPU thuê.

| Kịch bản | Kết quả |
|---|---|
| Thiếu `INFERENCE_TOKEN` | server thoát, mã 1, in cách tạo token |
| Hai cuộc họp qua `http://127.0.0.1:8100` | xong, tên model có tiền tố `remote:` |
| `kill -9` server giữa lúc ASR | job vẫn xong bằng model tại chỗ, log `inference_fallback` `CONNECTION_FAILED` |
| Bản ghi 30 phút (57 MB) qua Cloudflare quick tunnel | xong; request ASR 185 giây và diarization 115 giây không bị Cloudflare ngắt |
| Gọi tunnel không có token | 401 |
| Tắt server và tunnel, giữ URL cũ, chạy lại bản 30 phút | xong bằng model tại chỗ, log `HTTP_530` |
| Token sai, qua tunnel | chạy tại chỗ, log `HTTP_401` |
| Tìm token trong log server | không có |

Image `infra/docker/inference.Dockerfile` (5.6 GB khi tải, 15.2 GB trên đĩa), chạy trên CPU vì laptop
không có NVIDIA Container Toolkit:

| Kiểm tra | Kết quả |
|---|---|
| Container không có mạng (`--network none`) | nạp Whisper từ image, `ok` sau 7 giây; ASR 5 giây audio trả 200 |
| Không có token trong request | 401 |
| Thiếu `INFERENCE_TOKEN`, hoặc không thấy GPU khi `ASR_DEVICE=cuda` | container thoát, in cách sửa |
| Trong image | chạy bằng uid 10001, không có token, không có pyannote |
| `TUNNEL=1` | in `INFERENCE_URL=https://….trycloudflare.com`, gọi `/health` từ ngoài được |
| `docker stop` | dừng sau 1 giây |

## 3. Gemini dự phòng

Gọi thật bằng key free tier, transcript của cuộc họp 04:

| Model | Kết quả |
|---|---|
| `LLM_MODEL` không tồn tại | chuyển sang `gemini-3.1-flash-lite`, có tóm tắt |
| `gemini-2.5-flash` | 404: bỏ khỏi danh sách mặc định |
| `gemini-3.8-flash` | trả lời được, 136 giây: model dự phòng thứ hai |
| `gemini-3.6-flash` | 504 sau 197 giây |

Lần 504 cho thấy model quá tải có thể treo rất lâu. Vì vậy model còn dự phòng phía sau chỉ được gọi một
lần với nửa `LLM_TIMEOUT_SEC`, để kịp chuyển model trong hạn 300 giây của bước tóm tắt.

## 4. Máy thuê thật trên vast.ai

Đo ngày 2026-12-26: RTX 4060 Ti 16 GB ở Việt Nam, 0,10 USD/giờ, image `sha-b412009` từ GHCR. Audio: 62
giây FLEURS (CC BY 4.0), tải lên qua địa chỉ công khai của hệ thống demo, tóm tắt bằng Gemini.

| Việc | Kết quả |
|---|---|
| Từ lúc thuê tới lúc máy chạy | 9 phút, gần hết là tải image |
| Nạp model sau khi máy chạy | dưới 1 phút |
| ASR (Whisper + Gipformer) | 2,8 giây |
| Diarization | 2,3–3,1 giây |
| Cả cuộc họp, từ lúc gửi tới lúc có tóm tắt | 12,1 giây; cùng file trên laptop 18,8–19,4 giây |
| Gọi server không có token | 401 |

Thử tự nối bằng cách khởi động lại máy thuê khi hệ thống đang chạy, không sửa `.env` và không bật lại gì:

| Lúc | Sự kiện |
|---|---|
| 10:25:41 | Máy thuê mất kết nối. Gửi ngay một cuộc họp: xong bằng laptop sau 25,0 giây, log `HTTP_530` ở cả hai bước |
| 10:26:06 | Hệ thống ghi nhận không còn máy thuê |
| 10:26:42 | Máy thuê sống lại với địa chỉ khác, hệ thống tự nối |

Chưa thử: thuê bằng template (lần này tạo máy bằng CLI), và bản ghi dài trên máy thuê thật.

## 5. Review độc lập

Reviewer riêng đọc toàn nhánh, tìm ra 4 lỗi quan trọng; mỗi lỗi đã sửa kèm test đỏ trước rồi xanh:

| Lỗi | Sửa |
|---|---|
| Lỗi CUDA bất thường giữ lại tiến trình hỏng, mọi job sau đều lỗi | bỏ tiến trình sau `INTERNAL_ERROR` |
| Kết nối treo im lặng có thể chờ lâu hơn `INFERENCE_TIMEOUT_SEC` | một hạn chót chung, im lặng 90 giây thì bỏ |
| Thiếu token làm job hỏng hẳn trong khi `check` báo ổn | chạy tại chỗ kèm log `CONFIG_INVALID`; `check` dùng cùng luật với worker |
| Token sai báo nhầm `CONNECTION_FAILED` với file vài MB | thăm dò trước khi gửi audio, báo đúng `HTTP_401` |
