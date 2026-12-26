# Kế hoạch demo

> Cập nhật 2026-12-25. Dành cho người chạy demo (C) và các bạn tham gia ghi âm cuộc họp mẫu. Tổng duyệt ngày 25/12, nộp dự án ngày 26/12.

## 1. Demo cần cho thấy gì

Đi hết một vòng với cuộc họp tiếng Việt thật:

1. Tải lên (hoặc ghi âm) cuộc họp, có xác nhận đồng ý ghi âm.
2. Hệ thống tự chạy 6 bước: tiền xử lý, VAD, nhận dạng giọng nói (Whisper large-v3-turbo ghép với Gipformer), phân biệt người nói (pyannote community-1), ghép transcript, tóm tắt bằng LLM (Gemini).
3. Kết quả: transcript có người nói và thời gian; biên bản gồm tổng quan, ý chính, quyết định, công việc có người nhận và hạn chót.
4. Mỗi mục trong biên bản có căn cứ: bấm vào là audio nhảy tới đúng đoạn được nói.
5. Sửa được (tên người nói, transcript, công việc), có lịch sử sửa, xuất TXT, Markdown, JSON, PDF.
6. Cho người khác xem: chia sẻ theo nhóm hoặc gửi trong khung chat, thu hồi được bất cứ lúc nào.
7. Quyền riêng tư: audio không rời máy (trừ khi tự bật `INFERENCE_URL` để dùng GPU thuê, xem [vast.md](../deploy/vast.md)); chỉ gửi text cho LLM khi đã cấu hình; xóa được dữ liệu.

## 2. Chọn cách chạy

| | A. Trên máy có GPU (khuyên dùng) | B. Docker Compose, pipeline thật | C. Dự phòng: chỉ giao diện |
|---|---|---|---|
| Dùng khi | Demo trực tiếp trên laptop GTX 1650 Ti | Cho thấy triển khai một lệnh; máy không cài Python/Node | Mọi thứ khác đều hỏng |
| Lệnh | `scripts/demo_local.sh start` | `docker compose -f docker-compose.yml -f docker-compose.real.yml up --build -d` | `cd frontend && npm run dev` |
| AI | Thật, ASR và diarization trên GPU | Thật, chạy CPU (Docker máy này chưa có nvidia-container-toolkit) | Dữ liệu mẫu, có dải "Bản xem thử" |
| Cuộc họp 2–3 phút xử lý mất | Khoảng 30 giây khi model đã sẵn sàng | Khoảng 8–10 phút | Ngay lập tức |
| Địa chỉ | http://localhost:5173 | http://localhost | http://localhost:5173 |

Đo ngày 2026-12-25 trên laptop của C, cách A, model đã nạp xong, tính từ lúc tải lên tới khi có tóm tắt: file 1 phút mất 11–19 giây, file 2 phút 42 giây mất 31 giây.

Đo ngày 2026-12-10 trên cùng máy với cùng một file 87 giây (6 câu FLEURS, 3 người đọc), tính từ lúc tải lên tới khi xong, gồm cả thời gian nạp model: cách A 70 giây, cách B khoảng 290 giây. Cả hai đều cho 3 người nói và cùng transcript. Cách B quá chậm để chờ trước khán giả: nếu dùng B, xử lý cuộc họp từ trước và chỉ mở kết quả.

### Cách A: trên máy

1. Tạo `.env` ở gốc repo (file này không commit), tối thiểu:

   ```bash
   LLM_PROVIDER=gemini
   GEMINI_API_KEY=<key tạo ở Google AI Studio>
   POSTGRES_PORT=55433        # máy C đã có Postgres hệ thống ở cổng 5432
   ```

2. Kiểm điều kiện, chạy, tạo tài khoản:

   ```bash
   scripts/demo_local.sh check
   scripts/demo_local.sh start
   scripts/demo_local.sh user demo@example.com "Người demo"   # nhập mật khẩu khi được hỏi
   ```

3. Mở http://localhost:5173. Xem tiến trình: `scripts/demo_local.sh status`; log ở `.demo/`.
4. Dừng: `scripts/demo_local.sh stop` (giữ Postgres) hoặc `down`.

### Cách B: Docker Compose

```bash
# .env: như cách A, thêm HF_HUB_DIR để dùng lại model đã tải trên máy
HF_HUB_DIR=/home/<user>/.cache/huggingface/hub
HF_HUB_OFFLINE=1

docker compose -f docker-compose.yml -f docker-compose.real.yml up --build -d
docker compose exec api python -m app.scripts.create_user --email demo@example.com --name "Người demo"
```

Máy chưa có model: bỏ `HF_HUB_DIR`, `HF_HUB_OFFLINE`, đặt `HF_TOKEN` (tài khoản đã đồng ý điều kiện của `pyannote/speaker-diarization-community-1`), worker tự tải khoảng 2 GB vào volume `models` ở lần chạy đầu. Máy có GPU NVIDIA và nvidia-container-toolkit: thêm `WORKER_VARIANT=cuda` và `-f docker-compose.gpu.yml` (chưa thử trên máy của nhóm vì chưa máy nào có toolkit).

## 3. Chuẩn bị

### Trước 3 ngày

- [ ] Tạo key Gemini ở Google AI Studio, ghi vào `.env`. Không gửi key qua chat hay commit.
- [ ] `scripts/demo_local.sh check` báo "Đủ điều kiện".
- [ ] Ba bạn ghi âm cuộc họp mẫu theo kịch bản ở mục 4, ký phiếu đồng ý (`evaluation/datasets/consent_form.md`). Lưu file ngoài repo (repo không nhận audio).
- [ ] Chạy thử file đó từ đầu đến cuối. Ghi lại thời gian xử lý thật và chỗ transcript sai để biết trước khi demo.

### Trước 1 ngày

- [ ] Tập toàn bộ kịch bản ở mục 5 hai lần, bấm giờ.
- [ ] Tạo tài khoản thứ hai cho Lan bằng trang "Tạo tài khoản" (`lan@example.com`), dùng cho phần chia sẻ.
- [x] Đối chiếu tên nút trong mục 5.1 với giao diện thật: đã đi hết bảy bước bằng hai tài khoản trên trình duyệt ngày 25/12.
- [ ] Muốn có sẵn nhóm, lượt chia sẻ và tin nhắn để tập: chạy `uv run python -m app.scripts.seed` trong `backend/` với biến `SEED_DEMO_PASSWORD`. Seed tạo `demo@meeting.local`, `lan@meeting.local`, `minh@meeting.local`. Cuộc họp mẫu này không có file âm thanh nên không dùng để diễn phần nghe lại.
- [ ] Xử lý sẵn một bản của cuộc họp mẫu, đặt tên "Họp nhóm tuần 15 (bản chuẩn bị)". Đây là phương án dự phòng nếu lúc demo xử lý lỗi hoặc chậm.
- [ ] Hạn mức free tier của Gemini tính theo ngày, reset lúc nửa đêm giờ Thái Bình Dương (15:00 giờ Việt Nam vào tháng 12). Mỗi lần xử lý chỉ gọi LLM một lần, nhưng tránh bấm "chạy lại tóm tắt" nhiều lần trong ngày demo.

### Trước 30 phút

- [ ] Cắm sạc laptop (GPU chạy chậm khi dùng pin), tắt ứng dụng đang dùng GPU (pipeline cần khoảng 2,8 GB trong 4 GB VRAM).
- [ ] Kiểm Internet: tóm tắt cần gọi Gemini; ASR và diarization không cần mạng.
- [ ] Đóng VS Code và các ứng dụng nặng khác **trước** khi bật hệ thống. Lúc nạp model, máy thiếu bộ nhớ thì Ubuntu tắt chương trình đang mở (đã xảy ra với VS Code ngày 25/12). Hệ thống demo được xếp tắt sau cùng.
- [ ] `scripts/demo_local.sh start --lan`, chờ `scripts/demo_local.sh status` báo "model: sẵn sàng", rồi đăng nhập sẵn, mở danh sách cuộc họp.
- [ ] Mở hai cửa sổ cạnh nhau: cửa sổ thường đăng nhập `demo@example.com`, cửa sổ ẩn danh đăng nhập `lan@example.com`. Hai tab trong cùng một cửa sổ dùng chung phiên đăng nhập nên không thay được.
- [ ] Chrome: zoom 110–125 %, tắt thông báo, đóng tab khác. Nếu định ghi âm trực tiếp: cho phép micro trước.
- [ ] Mở sẵn file audio mẫu trong thư mục dễ tìm.

## 4. Kịch bản cuộc họp mẫu để ghi âm

Ba người, khoảng 2,5 phút. Cuộc họp có đủ thứ để biên bản thể hiện: ý chính, quyết định, một đề xuất chưa chốt (không được ghi thành quyết định), công việc có tên người nhận và hạn. Khi tạo cuộc họp trên giao diện, đặt **Ngày họp** là ngày ghi âm để hệ thống tính được hạn chót.

Mẹo ghi âm: đặt một laptop hoặc điện thoại ở giữa bàn, phòng yên tĩnh, nói lần lượt, không nói chồng, gọi tên người khi giao việc.

> **Lan (trưởng nhóm):** Chào mọi người, mình bắt đầu họp nhóm tuần này nhé. Hôm nay có ba việc: tiến độ phần xử lý âm thanh, giao diện trên điện thoại, và lịch demo với thầy.
>
> **Minh:** Phần xử lý âm thanh xong rồi. Tuần này mình thử một cuộc họp dài một tiếng, máy có GPU chạy hết khoảng mười phút. Nhận dạng tiếng Việt khá đúng, chỉ hay sai tên riêng.
>
> **Hà:** Bên giao diện thì trang danh sách và trang chi tiết đã ổn trên máy tính. Trên điện thoại, bảng công việc vẫn bị tràn ra ngoài màn hình.
>
> **Lan:** Vậy Hà sửa giao diện điện thoại trước thứ Sáu tuần này được không?
>
> **Hà:** Được, thứ Sáu mình xong.
>
> **Minh:** Mình đề xuất thêm nút xuất biên bản ra PDF, thầy hay in ra để đọc.
>
> **Lan:** Ý hay. Minh làm phần xuất PDF, hạn là ngày hai mươi tháng mười hai nhé.
>
> **Minh:** Ok, ngày hai mươi mình gửi.
>
> **Hà:** Còn đăng nhập bằng tài khoản Google thì sao, có làm không?
>
> **Lan:** Cái đó để sau, mình chưa chốt. Tuần sau bàn tiếp.
>
> **Lan:** Về tóm tắt, nhóm thống nhất dùng Gemini bản miễn phí cho buổi demo, vì không tốn tiền. Dữ liệu demo là cuộc họp giả định nên không lo lộ thông tin.
>
> **Minh:** Đồng ý.
>
> **Hà:** Mình cũng đồng ý.
>
> **Lan:** Lịch demo với thầy mình chốt là sáng thứ Năm tuần sau. Mình sẽ gửi email báo thầy trước thứ Hai.
>
> **Minh:** Vậy trước buổi demo mình chạy thử toàn bộ một lần nữa nhé.
>
> **Lan:** Đúng rồi, chiều thứ Tư cả nhóm chạy thử. Hết việc rồi, cảm ơn mọi người.

Biên bản mong đợi (để so khi tập):

- Quyết định: dùng Gemini free tier cho demo; demo sáng thứ Năm tuần sau; chiều thứ Tư chạy thử. Không có "đăng nhập bằng Google" (chưa chốt).
- Công việc: Hà sửa giao diện điện thoại (thứ Sáu tuần này); Minh làm xuất PDF (ngày 20/12); Lan gửi email báo thầy (trước thứ Hai); cả nhóm chạy thử (chiều thứ Tư).

## 5. Kịch bản demo

Phần chính khoảng 11 phút. Phần chia sẻ và chat (mục 5.1) chen vào sau bước 8:00; bấm giờ lại khi tổng duyệt. Nếu phải rút ngắn thì bỏ bước 9:00.

| Phút | Màn hình | Thao tác | Nói gì |
|---|---|---|---|
| 0:00 | Slide hoặc trang đăng nhập | | Vấn đề: ghi biên bản họp mất thời gian, hay sót việc và hạn. Hệ thống nghe audio cuộc họp tiếng Việt và viết biên bản có căn cứ. |
| 1:00 | Đăng nhập | Đăng nhập `demo@example.com` | Người dùng tự đăng ký bằng link "Tạo tài khoản" rồi vào thẳng, hoặc quản trị viên tạo hộ; phiên đăng nhập bằng cookie HttpOnly. |
| 1:30 | Danh sách → Tạo cuộc họp mới | Chọn file cuộc họp mẫu, đặt tên, Ngày họp, Số người nói dự kiến 3, tick xác nhận đồng ý | Phải có xác nhận đồng ý mới tải lên được. Audio lưu trên máy chủ của mình, tự xóa sau 14 ngày. |
| 2:30 | Màn tiến độ 6 bước | Bấm "Xem tiến độ", chỉ vào từng bước khi nó chạy. Transcript có thể hiện trước tóm tắt vài giây | Giải thích pipeline. Whisper và pyannote chạy trên GPU của máy, không gửi audio đi đâu (chỉ nói câu này khi không bật `INFERENCE_URL`). Chỉ bước tóm tắt gửi **text** transcript cho Gemini. |
| 3:30 | Trang chi tiết: transcript | Bấm phát audio; bấm mốc giờ của một đoạn | Mỗi đoạn có người nói và thời gian, audio và transcript chạy theo nhau. |
| 4:30 | Người nói | Đổi "Người nói 1" thành "Lan", tương tự hai người còn lại | Hệ thống chỉ biết có ba giọng khác nhau; tên do người dùng đặt. |
| 5:30 | Tab Tóm tắt | Đọc tổng quan, quyết định; bấm một căn cứ | Mỗi ý có căn cứ là đoạn transcript; bấm là nghe lại đúng chỗ. "Đăng nhập Google" không nằm trong quyết định vì chưa chốt. |
| 7:00 | Tab Công việc | Chỉ người nhận, hạn; sửa hạn của một việc, lưu | Hạn "thứ Sáu tuần này" được đổi thành ngày cụ thể từ ngày họp. Việc thiếu căn cứ bị đánh dấu cần xem lại. |
| 8:00 | Tab Lịch sử, nút Xuất | Xem lịch sử sửa; xuất PDF, mở file | Mọi chỉnh sửa có lịch sử; xuất ra TXT, Markdown, JSON, PDF. |
| 9:00 | Cài đặt, nút Xóa cuộc họp | Chỉ, không cần bấm | Xóa cuộc họp xóa audio, transcript, biên bản. Không có key LLM thì tóm tắt tắt hẳn, không gửi gì ra ngoài. |
| 9:30 | Slide chất lượng | | Hơn 2.300 test tự động (backend, frontend, pipeline), CI chạy cho mỗi PR. Ghép Gipformer giảm khoảng 37–40 % số lỗi so với chỉ dùng Whisper: WER 4,58 % trên giọng đọc, 7,51 % trên giọng nói tự nhiên đủ 63 tỉnh (cuộc họp thật có thể cao hơn). GPU 4 GB xử lý cuộc họp 1 giờ trong khoảng 10 phút. |
| 10:30 | | | Hỏi đáp |

Nếu bước xử lý chậm hơn 2 phút: nói tiếp phần pipeline, rồi mở "Họp nhóm tuần 15 (bản chuẩn bị)" để trình bày kết quả, quay lại cuộc họp vừa tải khi nó xong.

### 5.1. Chia sẻ và chat, hai tài khoản

Bên trái là chủ cuộc họp, bên phải là Lan.

| Bước | Cửa sổ | Thao tác | Nói gì |
|---:|---|---|---|
| 1 | Trái | Nhóm → tạo "Nhóm dự án" → thêm `lan@example.com` | Thêm người bằng đúng email đã đăng ký, không có danh bạ để dò người dùng. |
| 2 | Trái | Mở cuộc họp → Chia sẻ → chọn "Nhóm dự án" | Hộp thoại nhắc người nhận nghe được cả bản ghi. |
| 3 | Phải | Cuộc họp → "Được chia sẻ với tôi" → mở, bấm một căn cứ để nghe | Lan xem, nghe và xuất được. Không có nút sửa, xóa hay lịch sử sửa. |
| 4 | Trái | "← Cuộc họp" → Tin nhắn → mở hội thoại với Lan → gửi một câu và gửi thẻ cuộc họp | Gửi thẻ cũng là cấp quyền xem, có báo trước khi gửi. |
| 5 | Phải | Đợi tin hiện, bấm thẻ, trả lời | Tin tới sau vài giây, trang hỏi máy chủ theo chu kỳ. |
| 6 | Trái | Chia sẻ → thu hồi cả nhóm và Lan | |
| 7 | Phải | Chờ vài giây, hoặc bấm vào cuộc họp | Cuộc họp không còn xem được, thẻ trong chat chỉ còn dòng "Không còn được chia sẻ". |

### 5.2. App điện thoại

Khoảng 2 phút, đặt trước phần chính: ghi âm bằng điện thoại, rồi mở kết quả trên web. Cài app và nối máy chủ theo [`docs/mobile.md`](../mobile.md) từ hôm trước. Máy chủ chạy bằng `scripts/demo_local.sh start --lan`.

**Bật hệ thống sớm ít nhất 5 phút, chờ `scripts/demo_local.sh status` báo "model: sẵn sàng", ghi nháp một lần rồi để chạy nguyên.** Đo ngày 2026-12-25 trên laptop của C ngay sau khi khởi động lại máy: nạp model từ ổ HDD mất 171 giây, sau đó file 1 phút đầu tiên mất 29 giây, các lượt sau 11–19 giây. RAM gần đầy thì chậm hơn; đóng bớt ứng dụng trước khi demo.

| Bước | Thao tác trên điện thoại | Nói gì |
|---:|---|---|
| 1 | Mở app, đăng nhập `demo@example.com` | Cùng một dự án cho Android và iOS, dùng chung giao diện và máy chủ với web. |
| 2 | Tạo cuộc họp → Ghi âm → tick đồng ý → Bắt đầu; tắt màn hình 10 giây, mở lại | Đồng hồ vẫn chạy. Trình duyệt trên điện thoại không làm được việc này. |
| 3 | Dừng, nghe thử, Tạo biên bản | Bản ghi tạm trên điện thoại bị xóa ngay khi trang nhận xong. |
| 4 | Đặt điện thoại xuống, mở cuộc họp đó trên web | Dữ liệu nằm ở máy chủ, thiết bị nào cũng xem được. |
| 5 | Trong app: Xuất biên bản → Bản in (.pdf) → gửi Zalo | Bảng chia sẻ của điện thoại. |

## 6. Rủi ro và cách xử lý

| Sự cố | Dấu hiệu | Xử lý |
|---|---|---|
| App không nối được máy chủ | Trang "Không mở được máy chủ" | Wi-Fi chặn máy trong mạng gọi nhau: bật điểm phát sóng trên điện thoại, cho laptop vào mạng đó, chạy lại `scripts/demo_local.sh start --lan` để lấy địa chỉ mới. Hoặc `start --public` để có địa chỉ `https` dùng được ở mọi mạng. |
| Gemini hết hạn mức hoặc mất mạng | Bước tóm tắt lỗi, cuộc họp "Một phần" | Transcript vẫn dùng được. Mở bản chuẩn bị. Chạy lại tóm tắt sau. |
| Lượt đầu quá chậm | Cuộc họp đứng ở bước đầu vài phút | Model chưa nạp xong vì vừa bật lại hệ thống. Chờ `scripts/demo_local.sh status` báo "model: sẵn sàng"; các lượt sau nhanh lại. Trong lúc chờ, mở cuộc họp chuẩn bị sẵn. |
| Không có key | Tab Tóm tắt báo tính năng chưa bật | Kiểm `.env`, `scripts/demo_local.sh check`, rồi `stop` và `start` lại worker. |
| GPU lỗi, thiếu VRAM | Bước ASR hoặc diarization lỗi | Đóng ứng dụng dùng GPU; hoặc `DEMO_ASR_DEVICE=cpu DEMO_ASR_COMPUTE_TYPE=int8 scripts/demo_local.sh start` (chậm hơn khoảng 6 lần). |
| Cổng 5432 đã dùng | `start` báo lỗi khi bật Postgres | Đặt `POSTGRES_PORT=55433` trong `.env`. |
| Micro không được phép | Nút ghi âm báo lỗi quyền | Dùng file đã ghi sẵn. |
| Nhận dạng sai tên riêng | "Hà" thành "Hạ" | Sửa trực tiếp đoạn transcript, nói rõ đây là giới hạn của ASR. |
| Gộp hai người thành một | Chỉ thấy 2 người nói | Đặt Số người nói dự kiến 3 khi tạo; giải thích diarization dựa trên giọng. |
| Cả hệ thống không chạy | | Cách C: `cd frontend && npm run dev`, trình bày giao diện với dữ liệu mẫu. |

## 7. Câu hỏi có thể gặp

- **Audio có bị gửi lên mạng không?** Không. Tiền xử lý, VAD, ASR, diarization chạy trên máy. Chỉ text transcript được gửi cho LLM, và chỉ khi đã cấu hình key (`docs/privacy/data-policy.md`).
- **Gemini free tier có dùng dữ liệu của mình không?** Có: theo điều khoản, Google được dùng nội dung ở free tier để cải thiện sản phẩm. Vì vậy demo dùng cuộc họp giả định. Dùng thật thì bật trả phí, dùng Claude, hoặc tắt tóm tắt.
- **Người được chia sẻ có thấy phần mình đã sửa bỏ không?** Không thấy trong biên bản: họ chỉ nhận bản hiện tại, không có bản AI gốc và lịch sử sửa. Nhưng bản ghi âm là bản gốc, nên vẫn nghe được.
- **Thu hồi rồi thì sao?** Mất quyền ngay ở lần tải kế tiếp. File người đó đã xuất trước đó thì không lấy lại được.
- **Độ chính xác?** WER 4,58 % trên giọng đọc, 7,51 % trên giọng nói tự nhiên của 63 tỉnh (`evaluation/benchmark/README.md`). Micro xa, ồn, vang: 8,32 %. Chưa đo được trên cuộc họp thật vì chưa có transcript do người gõ.
- **Ghép hai model được gì?** Số lỗi giảm 39,6 % trên giọng đọc, 37,0 % trên giọng nói tự nhiên, so với Whisper một mình.
- **Whisper large-v3-turbo có phải tốt nhất không?** Không phải WER thấp nhất. Nó phù hợp nhất để làm model chính: trong các model có đủ dấu câu, mốc thời gian từng từ và giấy phép mở, chỉ Whisper large-v3 ngang nó trên giọng nói tự nhiên, mà turbo nhanh gấp 2,8 lần. Phần WER còn thua thì ghép Gipformer để bù.
- **Không có GPU thì sao?** Chạy được trên CPU, chậm hơn khoảng 2–3 lần thời lượng audio (`evaluation/performance/results/2026-10-25_i7-10750h-cpu-only`, và lần chạy Docker ngày 2026-12-10).
- **Cuộc họp dài?** Đo trên GTX 1650 Ti: cuộc họp 60 phút xử lý trong khoảng 10 phút.
- **Lỗi giữa chừng?** Job tự thử lại các lỗi tạm thời (mạng, hạn mức), lưu kết quả từng bước; tóm tắt lỗi thì transcript vẫn giữ.

## 8. Sau demo

- `scripts/demo_local.sh down`.
- Nếu đã dùng giọng thật của ai, xóa cuộc họp đó trên giao diện và xóa file audio trên máy khi người đó yêu cầu.
- Không commit audio hay `.env`.
