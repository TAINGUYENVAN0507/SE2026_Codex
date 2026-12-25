# Giao thức benchmark ASR

Tài liệu này chốt dữ liệu, cách đo, tiêu chí và luật kết luận **trước khi chạy**. Ngày chốt là ngày của commit đầu tiên chứa file này. Mọi thay đổi sau đó ghi ở mục 8, kèm lý do.

## 1. Hai câu hỏi

1. **Trước và sau Gipformer:** ghép Gipformer vào Whisper làm WER giảm bao nhiêu phần trăm?
2. **Chọn model:** trong các model mã nguồn mở chạy được trên máy của nhóm, Whisper `large-v3-turbo` có phải model tốt nhất, hoặc phù hợp nhất, để làm model chính không?

Hai câu dùng chung dữ liệu, chung cách chấm. Kết quả được ghi đúng như đo được, kể cả khi model khác thắng.

## 2. Dữ liệu

| Bộ | Nội dung | Clip | Vai trò |
|---|---|---|---|
| `fleurs` | Giọng đọc (FLEURS `vi_vn` test). Chỉ lấy câu chưa từng được chấm trong repo, mỗi câu một clip | 187 | **Chính** |
| `vimd` | Phỏng vấn trên truyền hình (ViMD test), nói tự nhiên, đủ 63 tỉnh, mỗi tỉnh 2 người nói khác nhau | 126 | **Chính** |
| `noisy` | 30 câu của `fleurs`, mỗi câu 3 điều kiện: micro đặt xa, 4 người nói chen (SNR 10 dB), phòng vang | 90 | Phụ |
| `long` | Bộ `vimd` nối thành các file gần 10 phút, nhiều người nói, giống file cuộc họp | 126 | Phụ |
| `ggroup` | Clip ngắn cắt từ video thật về giáo dục, công nghệ, tài chính, hành chính | 200 | Tham khảo |

- Clip được chọn bằng seed cố định (`asr_suites.py`), không nghe thử hay chạy model trước khi chọn. Khi viết code, chỉ thử trên tập 40 câu cũ (`manifest.csv`), không câu nào nằm trong năm bộ này.
- `vimd` gần cuộc họp nhất: nói tự nhiên, có từ đệm, có giọng ba miền, có nam và nữ.
- `ggroup` do chính nhóm làm ra Gipformer công bố. Có xung đột lợi ích, nên **không dùng để kết luận**.
- Transcript tham chiếu giữ nguyên bản gốc, không sửa sau khi xem output của model.
- ViMD (CC BY-NC-ND 4.0) và G-Group (CC BY-NC 4.0) không được phân phối lại: repo chỉ có id, sha256 và số lỗi, không có audio hay transcript.

## 3. Hệ thống

Danh sách, phiên bản ghim và giấy phép nằm ở `systems.yaml`.

- **Trước** (`before`) và **sau** (`after`) gọi `engines.asr_engine()` của sản phẩm, chỉ khác biến `ASR_SECOND`. Đây là đúng đường mà worker chạy.
- Các model Whisper gốc dùng cùng tham số giải mã với sản phẩm: beam 5, `int8_float16`, lọc VAD, cùng hậu xử lý.
- PhoWhisper cũng beam 5, `int8_float16`, nhưng cắt đoạn theo VAD và mỗi đoạn chỉ giải mã một lần. Model này được huấn luyện không có token thời gian. Chạy theo cách của sản phẩm thì nó bịa thêm câu ở phần im lặng cuối clip: WER của bản small trên 12 câu ngoài benchmark là 54.4 %, chạy đúng cách còn 6.8 %. Dùng cách chạy sai để so sẽ thiệt cho PhoWhisper.
- Gipformer và Zipformer chạy bằng sherpa-onnx, bản int8 trên CPU, cùng cách cắt đoạn theo VAD với sản phẩm.
- Qwen3-ASR chạy bằng llama.cpp trên GPU, bản lượng tử hóa Q8 do chính nhóm llama.cpp đăng, cùng cách cắt đoạn. Bản int8 ONNX trên CPU đã thử và bỏ: chậm hơn thời gian thực (RTF 1.37 với bản 1.7B), WER trên clip ngoài benchmark kém bất thường.

**Không chạy**, kèm lý do:

| Model | Lý do |
|---|---|
| ChunkFormer-large-vie, wav2vec2 tiếng Việt | Chỉ có bản PyTorch, cần thêm runtime riêng ngoài sản phẩm |
| API đóng (Google, OpenAI, FPT...) | Không phải mã nguồn mở, và phải gửi audio cuộc họp ra ngoài |

## 4. Số đo

- **WER** cấp corpus sau khi chuẩn hóa (`normalizer/RULES.md`), cùng CER, WER không dấu và S/D/I.
- **Mức giảm tương đối** = (WER trước − WER sau) / WER trước. Luôn ghi kèm số điểm phần trăm.
- **Khoảng tin cậy 95 %**: bootstrap ghép cặp 10 000 lần, lấy mẫu lại theo câu gốc. Ba bản ồn của cùng một câu được lấy cùng nhau.
- **Khác biệt rõ ràng** khi khoảng tin cậy của hiệu số không chứa 0.
- `before` và `after` chạy 3 lượt trên hai bộ chính, dùng số lỗi trung bình của từng clip. Bảng so model dùng lượt 1 của mọi hệ thống.
- **WER nguyên văn**: giữ chữ hoa, dấu câu, chữ số, so với transcript gốc của FLEURS. Đo xem transcript có đọc được ngay không.
- **RTF, VRAM, RAM**: đo riêng trên một file 3 phút, 3 lần lấy trung vị, không chạy song song với việc khác.
- Các bộ luôn báo cáo riêng, không cộng thành một con số.
- Clip bị lỗi được tính như hệ thống không nghe được gì, và ghi số clip lỗi.

## 5. Tiêu chí "phù hợp"

Lấy từ yêu cầu đã có trong repo trước benchmark này.

| Mã | Yêu cầu | Căn cứ | Cách kiểm |
|---|---|---|---|
| K1 | Chạy được trên máy demo, GPU 4 GB | ADR 0001 | Không clip nào lỗi, VRAM đỉnh ≤ 3800 MiB |
| K2 | Audio 60 phút xử lý xong trong 30 phút | Giả định S6 của kế hoạch triển khai | RTF ≤ 0.43. Các bước khác đã đo mất 252 giây, còn 1548 giây cho ASR |
| K3 | Có mốc thời gian từng từ | Stage `merge` gán người nói theo từng từ; bấm vào câu để nghe lại | Tài liệu của model và runtime |
| K4 | Transcript có dấu câu và chữ hoa | Transcript hiện thẳng cho người dùng và vào biên bản | Mật độ dấu câu ≥ 50 % so với transcript gốc, có cả chữ hoa và chữ thường |
| K5 | Giấy phép mở cho model chính | `rules/coding.md`: không dùng thư viện phi thương mại | MIT, Apache-2.0 hoặc BSD |

Gipformer không đạt K5. ADR 0005 chấp nhận nó ở vai trò model phụ, tắt được bằng `ASR_SECOND=none`.

## 6. Luật kết luận

- **"Tốt nhất về WER"**: chỉ nói khi model có WER thấp nhất trên **cả hai** bộ chính và khác biệt rõ ràng với model đứng thứ hai.
- **"Phù hợp nhất"**: trong các model đạt đủ K1–K5, lấy model có WER thấp nhất trên `vimd`. Nếu có model khác không phân biệt được với nó (khoảng tin cậy chứa 0) thì chọn model nhanh hơn trong nhóm hòa.
- `after` là sản phẩm hiện tại, không phải một model đơn, nên không tham gia xếp hạng ở câu hỏi 2. Nó được ghi thêm một dòng để so.
- Luật nằm trong code (`asr_criteria.py`) và có test, không chọn bằng tay.

## 7. Giới hạn biết trước

- Chưa có cuộc họp thật kèm transcript do người gõ, nên không bộ nào là cuộc họp thật.
- Whisper, Qwen và Gipformer không công bố hết dữ liệu huấn luyện, nên không loại trừ được việc model đã thấy các câu này. **Zipformer-30M có dùng FLEURS để huấn luyện**, số của nó trên `fleurs` và `noisy` có thể đẹp hơn thực tế.
- `noisy` là ồn mô phỏng. `long` là ghép clip, không có người nói chen nhau.
- ViMD viết số bằng chữ. Model viết "5km" bị tính sai vì bộ chuẩn hóa không đọc đơn vị dính liền số. Báo cáo ghi số token loại này để biết mức ảnh hưởng.
- PhoWhisper dùng bản chuyển CTranslate2 do người khác đăng, vì repo gốc của VinAI phải xin quyền.

## 8. Thay đổi sau khi chốt

| Lúc | Thay đổi | Lý do |
|---|---|---|
| 2026-12-24, trước khi chạy Qwen3-ASR | llama.cpp dùng bản Vulkan thay cho bản CUDA, cùng phiên bản b13681 | Bản CUDA treo trên GTX 1650 Ti. Thử trên clip ngoài benchmark: bản CPU và bản Vulkan cho cùng một transcript |
| 2026-12-24, 14:00, khi đã xong 7/12 hệ thống | Tạm dừng và chấm phần đã xong để báo cáo tạm. Tiêu chí, luật kết luận, dữ liệu và danh sách hệ thống giữ nguyên | Máy cần cho việc khác. Kết quả tạm đã được xem trước khi năm hệ thống còn lại chạy xong |
| 2026-12-24, 14:00 | Chạy tiếp thì bỏ qua hẳn lượt đã xong; thêm `background.sh` | Trước đó, chạy tiếp ghi đè file môi trường của lượt đã xong. `runs/meta/` của `before` và `qwen3-asr-0.6b` trên `fleurs` vì vậy ghi giờ của lần chạy tiếp, không phải lần chạy ra kết quả; transcript không đổi |
| 2026-12-24, 14:09, trước khi chạy trên Kaggle | WER của Whisper medium, small và ba bản PhoWhisper chạy trên Kaggle (GPU T4, `kaggle_run.py`), cùng code, cùng phiên bản thư viện, dữ liệu dựng lại từ nguồn và kiểm bằng sha256. Tốc độ, VRAM, RAM (K1, K2) của cả 12 hệ thống vẫn đo trên máy demo | Máy demo cần cho việc khác |
| 2026-12-24, 14:09, trước khi chạy trên Kaggle | Đối chứng: `before` trên `fleurs`, `vimd` và `phowhisper-large` trên `fleurs` chạy lại trên Kaggle. WER lệch quá 0.1 điểm ở bất kỳ lượt nào thì không dùng output của Kaggle | Biết đổi GPU có làm đổi kết quả hay không, thay vì giả định là không |
| 2026-12-24, 15:05, sau khi Kaggle chạy xong | **Đối chứng không đạt, không dùng output của Kaggle.** `before` trên `fleurs`: 7.54 % và 7.58 %; `before` trên `vimd`: 12.04 % và 11.92 %, lệch 0.12 điểm (1014 và 1004 lỗi trên 8425 từ); `phowhisper-large` trên `fleurs`: 5.80 % và 5.73 %. Năm hệ thống còn lại đo WER trên máy demo như kế hoạch ban đầu | Đổi GPU làm đổi transcript ở 14–60 % số clip dù cùng code, thư viện và dữ liệu. Giới hạn đã đặt trước nên giữ nguyên |
| 2026-12-25, 11:52, trước khi chạy | **Chạy lại toàn bộ trên Kaggle:** cả 12 hệ thống, 5 bộ, 3 lượt cho `before` và `after`, và cả tốc độ, VRAM, RAM. Không dùng lại số nào của máy demo. Dữ liệu, cách chấm, tiêu chí và luật kết luận giữ nguyên | Trưởng nhóm quyết định: máy demo phải để dành cho buổi demo. Đối chứng hôm 24/12 dùng để biết có được *trộn* số của hai máy không; nay không trộn nên không cần nữa |
| 2026-12-25, 11:52, trước khi chạy | Số của 7 hệ thống trên máy demo và 5 hệ thống trên Kaggle **đã được xem** trước quyết định này | Ghi để người đọc biết. Lượt chạy mới không được chọn lại hay bỏ bớt sau khi xem |
| 2026-12-25, 11:52, trước khi chạy | `after` dùng luật ghép mới (PR #147, đã vào `main`): đoạn Whisper bỏ sót được đặt đúng thời điểm nó được nói | Đây là sản phẩm hiện tại. Lỗi này được tìm và sửa khi xem kết quả của `after` trên bộ `long`, nên **số của `after` trên `long` không còn là số trên dữ liệu chưa thấy** |
| 2026-12-25, 11:52, trước khi chạy | Tốc độ đo trên GPU T4, trong một notebook riêng không chạy việc khác. K2 vì vậy kiểm trên T4. VRAM là mức tăng của cả card | T4 nhanh hơn GTX 1650 Ti khoảng 3 lần, nên đạt K2 trên T4 không có nghĩa là đạt trên máy demo. Container không cho thấy bộ nhớ của từng process |
| 2026-12-25, 11:52, trước khi chạy | Qwen3-ASR dùng bản CUDA của llama.cpp, cùng phiên bản b13681 | Container của Kaggle không có trình điều khiển Vulkan của NVIDIA. Bản CUDA chỉ treo trên GTX 1650 Ti |
| 2026-12-25, 12:05, khi đang chạy | Hai bản Qwen3-ASR không chạy được trong lượt đầu: code ghi đè đường dẫn thư viện nên llama.cpp không thấy GPU. Đã sửa. Độ chính xác của Qwen chạy bù trong một notebook riêng. Notebook tốc độ chạy lại từ đầu đủ 12 hệ thống trên một máy, và chỉ lấy lượt chạy lại | Code của 10 hệ thống còn lại không đổi. Lúc quyết định mới thấy một con số tốc độ, của `before` |
| 2026-12-25, 14:50, trước khi chấm | Notebook chạy bù chạy cả 12 hệ thống thay vì chỉ hai bản Qwen, nên 10 hệ thống có hai lượt. **Giữ đúng cách đã ghi lúc 12:05:** 10 hệ thống lấy từ lượt đầu, Qwen lấy từ lượt bù. Lượt thừa không vào bảng kết quả, chỉ dùng để xem số lặp lại được tới đâu | `ONLY` không được chuyển cho tiến trình của từng GPU. Quyết định khi chưa xem WER của lượt nào |
