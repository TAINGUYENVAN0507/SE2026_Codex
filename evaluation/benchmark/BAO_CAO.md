# Báo cáo: vì sao chọn Whisper large-v3-turbo, và ghép Gipformer cải thiện điều gì

Nhóm SE2026-T05, ngày 25/12/2026. Mọi con số trong báo cáo lấy từ một lần chạy thật và tính lại được từ dữ liệu trong repo.

## Tóm tắt

Hệ thống biến file ghi âm cuộc họp tiếng Việt thành biên bản. Bước quan trọng nhất là nhận dạng giọng nói: sai ở đây thì tóm tắt, tìm kiếm và biên bản đều sai theo. Nhóm đo 12 hệ thống trên 603 clip tiếng Việt để trả lời hai câu hỏi.

**1. Vì sao chọn Whisper `large-v3-turbo` làm model chính?** Vì nó phù hợp nhất, không phải vì nó có tỷ lệ lỗi thấp nhất. Bốn model mã nguồn mở nghe tiếng Việt chính xác hơn, nhưng mỗi model thiếu ít nhất một thứ sản phẩm bắt buộc phải có: dấu câu và chữ hoa, mốc thời gian từng từ, hoặc giấy phép mở. Trong bốn model có đủ, turbo ngang `large-v3` về độ chính xác trên giọng nói tự nhiên, nhanh gấp 2,8 lần và tốn gần một nửa bộ nhớ GPU.

**2. Ghép thêm Gipformer cải thiện điều gì?** Bù đúng điểm yếu của turbo là nghe sai và bỏ sót từ tiếng Việt, mà vẫn giữ dấu câu, chữ hoa và mốc thời gian:

| | Chỉ Whisper turbo | Ghép Gipformer | Số lỗi giảm (khoảng tin cậy 95 %) |
|---|---|---|---|
| Giọng đọc (187 clip) | 7,58 % | **4,58 %** | **39,6 %** (33,3 đến 45,8 %) |
| Nói tự nhiên, 63 tỉnh (126 clip) | 11,92 % | **7,51 %** | **37,0 %** (28,2 đến 44,7 %) |
| Bộ nhớ GPU | 1303 MiB | 1303 MiB | không đổi |

Hai cột phần trăm ở giữa là WER, tỷ lệ từ bị sai (càng thấp càng tốt).

![WER của 12 hệ thống trên hai bộ chính](results/2026-12-25/figures/wer_two_suites.svg)

## 1. Bài toán

Máy của nhóm có GPU 4 GB (GTX 1650 Ti), và bản ghi âm cuộc họp không được gửi ra ngoài. Vì vậy model phải là mã nguồn mở, chạy tại chỗ. Transcript không chỉ để máy đọc: người dùng đọc và sửa trực tiếp, bấm vào một câu để nghe lại, và xem ai nói câu nào.

Từ đó có hai câu hỏi, dùng chung dữ liệu và cách chấm:

1. Trong các model mã nguồn mở chạy được, model nào phù hợp nhất để làm model chính?
2. Ghép thêm Gipformer vào model chính làm giảm được bao nhiêu lỗi?

**Luật được chốt trước khi đo.** Dữ liệu, cách đo, tiêu chí và luật kết luận nằm trong [PROTOCOL.md](PROTOCOL.md), commit `35a78ec` lúc 10:44 ngày 24/12, trước khi chạy hệ thống nào. Mọi thay đổi sau đó được ghi kèm lý do ở mục 8 của file đó.

## 2. Dữ liệu

| Bộ | Nội dung | Clip | Phút | Từ | Vai trò |
|---|---|---|---|---|---|
| `fleurs` | Giọng đọc, câu văn bách khoa (FLEURS, Google) | 187 | 39,9 | 5965 | **Chính** |
| `vimd` | Phỏng vấn trên truyền hình, nói tự nhiên, đủ 63 tỉnh, mỗi tỉnh 2 người (ViMD) | 126 | 41,4 | 8425 | **Chính** |
| `noisy` | 30 câu của `fleurs` với micro đặt xa, 4 người nói chen, phòng vang | 90 | 18,9 | 2754 | Phụ |
| `long` | 126 clip `vimd` nối thành 5 file gần 10 phút, nhiều người nói | 126 | 41,4 | 8425 | Phụ |
| `ggroup` | Clip rất ngắn từ video giáo dục, công nghệ, tài chính, hành chính | 200 | 11,4 | 2352 | Tham khảo |

- `vimd` gần cuộc họp nhất: lời nói tự nhiên, có từ đệm, có giọng ba miền, nam và nữ.
- Clip được chọn bằng seed cố định, không nghe thử, không chạy model trước khi chọn. Không câu nào của `fleurs` từng được dùng để chỉnh luật ghép.
- `ggroup` do chính nhóm làm ra Gipformer công bố, nên chỉ để tham khảo, không dùng để kết luận.
- Audio và transcript của `fleurs`, `noisy` nằm trong [`data/`](data/README.md). `vimd` và `ggroup` không được nhóm đăng lại vì giấy phép; ở đó có danh sách clip, sha256 và cách tải từ nguồn.

## 3. Các hệ thống được so

| Hệ thống | Tham số | Cách chạy | Giấy phép |
|---|---|---|---|
| Whisper large-v3-turbo | 809M | faster-whisper, GPU | MIT |
| Whisper large-v3, medium, small | 1550M, 769M, 244M | faster-whisper, GPU | MIT |
| PhoWhisper large, medium, small | 1550M, 769M, 244M | faster-whisper, GPU | BSD-3-Clause |
| Qwen3-ASR 1.7B, 0.6B | 2349M, 938M | llama.cpp, GPU | Apache-2.0 |
| Gipformer 1.5 | 68M | sherpa-onnx, CPU | CC BY-NC 4.0 |
| Zipformer-30M | 30M | sherpa-onnx, CPU | CC BY-NC-ND 4.0 |
| **Turbo + Gipformer** (sản phẩm hiện tại) | 809M + 68M | GPU và CPU cùng lúc | MIT + CC BY-NC 4.0 |

Phiên bản ghim của từng model ở [`systems.yaml`](systems.yaml). Hai dòng "chỉ Whisper turbo" và "ghép" chạy qua đúng đoạn code mà sản phẩm dùng, chỉ khác một biến cấu hình (`ASR_SECOND`).

## 4. Cách đo

- **WER** = (sai từ + thiếu từ + thừa từ) / số từ của transcript gốc, tính sau khi chuẩn hóa chữ hoa, dấu câu, cách viết số ([RULES.md](../normalizer/RULES.md)).
- **WER nguyên văn** không chuẩn hóa gì: sai chữ hoa, dấu câu, chữ số đều tính là lỗi. Số này cho biết transcript có đọc được ngay không.
- **RTF** = thời gian xử lý / thời lượng audio. RTF 0,03 nghĩa là 60 phút audio xử lý trong 1,8 phút.
- **Khoảng tin cậy 95 %**: lấy lại mẫu ngẫu nhiên 10 000 lần theo từng câu. Chỉ gọi là "khác biệt rõ" khi khoảng này không chứa 0.
- **Phần cứng**: toàn bộ chạy trên Kaggle, GPU Tesla T4. Mọi hệ thống nghe cùng clip, chạy cùng code. Tốc độ và bộ nhớ đo trong một notebook riêng, từng hệ thống một, 3 lần lấy trung vị.
- Cấu hình trước và sau khi ghép chạy 3 lượt trên hai bộ chính. Không clip nào của hệ thống nào bị lỗi khi chạy.

### Năm yêu cầu với model chính

| Mã | Yêu cầu | Vì sao sản phẩm cần |
|---|---|---|
| K1 | Chạy hết không lỗi, đỉnh VRAM không quá 3800 MiB | GPU demo có 4 GB |
| K2 | RTF không quá 0,43 | Cuộc họp 60 phút phải xong trong 30 phút, tính cả các bước khác |
| K3 | Có mốc thời gian từng từ | Gán người nói cho từng câu; bấm vào câu để nghe lại |
| K4 | Có dấu câu (từ 50 % so với bản gốc) và chữ hoa | Transcript hiện thẳng cho người dùng và đi vào biên bản |
| K5 | Giấy phép mở | Quy tắc của nhóm: phần lõi không phụ thuộc thứ bị cấm dùng thương mại |

**Luật chọn:** trong các model đạt cả năm, lấy model có WER thấp nhất trên `vimd`. Model nào không phân biệt được với nó về thống kê thì coi là hòa, và chọn model nhanh nhất trong nhóm hòa.

## 5. Kết quả so 11 model

### 5.1 Độ chính xác

WER (%), xếp theo bộ nói tự nhiên. Dòng cuối là sản phẩm hiện tại, không xếp hạng.

| Model | `vimd` | `fleurs` | `noisy` | `long` | `ggroup` |
|---|---|---|---|---|---|
| Gipformer 1.5 | **7,23** | 6,02 | **9,62** | **7,42** | **24,19** |
| Zipformer-30M | 7,94 | 6,34 | 11,00 | 8,11 | 28,83 |
| PhoWhisper-large | 9,50 | 5,73 | 9,84 | 10,27 | 38,69 |
| Qwen3-ASR-1.7B | 9,65 | **5,13** | 10,93 | — | 33,04 |
| PhoWhisper-medium | 10,42 | 7,21 | 10,93 | 10,28 | 40,94 |
| Whisper large-v3 | 11,10 | 6,64 | 11,95 | 22,91 | 39,29 |
| Qwen3-ASR-0.6B | 11,42 | 8,30 | 14,56 | — | 40,39 |
| **Whisper large-v3-turbo** | 11,92 | 7,58 | 12,89 | 20,58 | 38,27 |
| PhoWhisper-small | 12,30 | 9,04 | 14,63 | 13,18 | 49,79 |
| Whisper medium | 15,61 | 11,08 | 18,88 | 16,72 | 50,64 |
| Whisper small | 21,88 | 18,73 | 30,97 | 24,93 | 58,29 |
| **Turbo + Gipformer** | 7,51 | 4,58 | 8,32 | 7,93 | 24,36 |

Qwen không có số trên `long` vì không có mốc thời gian để chia lời về từng clip.

Turbo chạy một mình đứng thứ 8 trên `vimd` và thứ 7 trên `fleurs`. Không model nào đứng đầu cả hai bộ chính: Gipformer đầu ở giọng nói tự nhiên, Qwen3-ASR-1.7B đầu ở giọng đọc. Theo luật đã chốt, **không model nào được gọi là "tốt nhất về WER"**.

### 5.2 So từng model với turbo

| Model | Số lỗi so với turbo, `vimd` | Số lỗi so với turbo, `fleurs` |
|---|---|---|
| Gipformer 1.5 | ít hơn 39,3 % (30,5 đến 47,1) | ít hơn 20,6 % (9,5 đến 30,6) |
| Zipformer-30M | ít hơn 33,4 % (25,1 đến 41,0) | ít hơn 16,4 % (4,9 đến 26,5) |
| PhoWhisper-large | ít hơn 20,3 % (9,4 đến 30,3) | ít hơn 24,3 % (12,6 đến 35,1) |
| Qwen3-ASR-1.7B | ít hơn 19,0 % (8,1 đến 29,0) | ít hơn 32,3 % (23,3 đến 40,6) |
| PhoWhisper-medium | ít hơn 12,5 % (1,6 đến 22,5) | chưa rõ khác biệt |
| Whisper large-v3 | **chưa rõ khác biệt** (−3,6 đến 16,4) | ít hơn 12,4 % (6,8 đến 18,1) |
| Qwen3-ASR-0.6B | chưa rõ khác biệt | chưa rõ khác biệt |
| PhoWhisper-small | chưa rõ khác biệt | nhiều hơn 19,2 % (5,2 đến 34,4) |
| Whisper medium | nhiều hơn 31,0 % (19,1 đến 44,0) | nhiều hơn 46,2 % (33,1 đến 61,8) |
| Whisper small | nhiều hơn 83,6 % (64,7 đến 104,8) | nhiều hơn 147,1 % (123,5 đến 175,3) |

Trong ngoặc là khoảng tin cậy 95 %. Bốn model đầu bảng ít lỗi hơn turbo một cách rõ ràng trên cả hai bộ.

### 5.3 Tốc độ, bộ nhớ, và năm yêu cầu

| Model | RTF | VRAM (MiB) | RAM (MB) | Mốc từng từ | Dấu câu so với bản gốc | Chữ hoa | WER nguyên văn (%) | Kết quả |
|---|---|---|---|---|---|---|---|---|
| Gipformer 1.5 | 0,056 | 0 (CPU) | 613 | có | 0 % | không | 23,72 | Thiếu K4, K5 |
| Zipformer-30M | 0,051 | 0 (CPU) | 564 | có | 0 % | không | 24,03 | Thiếu K4, K5 |
| PhoWhisper-large | 0,098 | 2263 | 3322 | có | 46 % | không | 20,80 | Thiếu K4 |
| Qwen3-ASR-1.7B | 0,035 | 3099 | 2648 | **không** | 89 % | có | 14,96 | Thiếu K3 |
| PhoWhisper-medium | 0,060 | 1271 | 1876 | có | 45 % | không | 21,97 | Thiếu K4 |
| Whisper large-v3 | 0,078 | 2359 | 3323 | có | 106 % | có | 12,20 | **Đạt** |
| Qwen3-ASR-0.6B | 0,020 | 1791 | 1811 | **không** | 55 % | có | 18,37 | Thiếu K3 |
| **Whisper large-v3-turbo** | **0,028** | **1303** | 1925 | có | 103 % | có | 13,39 | **Đạt** |
| PhoWhisper-small | 0,029 | 535 | 892 | có | 45 % | không | 23,23 | Thiếu K4 |
| Whisper medium | 0,054 | 1271 | 1871 | có | 97 % | có | 17,56 | **Đạt** |
| Whisper small | 0,025 | 535 | 893 | có | 104 % | có | 26,30 | **Đạt** |

![Tốc độ và độ chính xác của 11 model](results/2026-12-25/figures/speed_vs_wer.svg)

## 6. Vì sao chọn Whisper large-v3-turbo

**Bước 1: loại các model thiếu thứ bắt buộc phải có.** Còn lại bốn model Whisper: large-v3, large-v3-turbo, medium, small.

**Bước 2: chọn trong bốn model đó.**

| So với turbo | Độ chính xác | Chi phí | Kết luận |
|---|---|---|---|
| `large-v3` | Hơn 0,82 điểm trên `vimd` nhưng chưa phân biệt được về thống kê; ít lỗi hơn 12,4 % trên `fleurs` | Chậm gấp 2,8 lần, VRAM gấp 1,8 lần | Hòa trên bộ quyết định, turbo nhanh hơn nên chọn turbo |
| `medium` | Nhiều lỗi hơn 31 % (`vimd`) và 46 % (`fleurs`) | Chậm gấp 2 lần, VRAM gần bằng | Turbo hơn về cả độ chính xác lẫn tốc độ |
| `small` | Nhiều lỗi hơn 84 % (`vimd`) và 147 % (`fleurs`) | Nhanh hơn 12 %, VRAM bằng 41 % | Sai quá nhiều, chỉ giữ làm phương án dự phòng khi GPU thiếu bộ nhớ |

VRAM là điểm thực tế trên máy 4 GB: bước phân biệt người nói cũng dùng GPU đó.

**Vì sao không chọn một trong bốn model có WER thấp hơn:**

- **Gipformer, Zipformer.** Chỉ sinh ra chữ thường liền một mạch: không dấu câu, không chữ hoa, số viết bằng chữ, tên nước ngoài hay sai. WER nguyên văn 23,72 % so với 13,39 % của turbo: người dùng phải sửa nhiều hơn dù từ nghe đúng hơn. Giấy phép cấm dùng thương mại.
- **PhoWhisper-large.** Không viết hoa, chỉ có 46 % số dấu câu, chậm gấp 3,5 lần turbo.
- **Qwen3-ASR-1.7B.** Đối thủ mạnh nhất: có dấu câu, chữ hoa, giấy phép mở, tốc độ gần bằng turbo. Nhưng không có mốc thời gian từng từ; phần mở rộng tạo mốc của Qwen không hỗ trợ tiếng Việt. Thiếu mốc này thì không gán được người nói và không bấm vào câu để nghe lại được. Nó cũng dùng 3099 MiB VRAM.

**Lựa chọn này phụ thuộc vào điều gì.** Nhóm thử bỏ từng yêu cầu rồi chọn lại:

| Thay đổi | Model được chọn |
|---|---|
| Giữ đủ năm yêu cầu | **Whisper large-v3-turbo** |
| Bỏ K1, K2 hoặc K5 | Whisper large-v3-turbo |
| Hạ ngưỡng dấu câu từ 50 % xuống 40 % | Whisper large-v3-turbo |
| Bỏ K3 (mốc thời gian từng từ) | Qwen3-ASR-1.7B |
| Bỏ K4 (dấu câu và chữ hoa) | PhoWhisper-large |

Vậy kết luận đứng trên hai yêu cầu K3 và K4. Với một sản phẩm khác, ví dụ chỉ cần chữ để tìm kiếm, Qwen hoặc PhoWhisper sẽ là lựa chọn đúng hơn. Với sản phẩm này, cả hai yêu cầu đều là chức năng người dùng thấy và bấm vào.

## 7. Giải pháp ghép Whisper với Gipformer

### 7.1 Ý tưởng

Hai model mạnh yếu ngược nhau:

| | Whisper turbo | Gipformer 1.5 |
|---|---|---|
| Từ tiếng Việt | Hay sai từ gần âm: "hàng hóa" thành "hoàn hóa" | Nghe đúng hơn rõ rệt |
| Lời nói tự nhiên | Đôi khi bỏ sót cả câu, hoặc bịa câu trên đoạn ồn | Ít bỏ sót |
| Dấu câu, chữ hoa, chữ số, tên nước ngoài | Tốt | Không có, hoặc hay sai |
| Chạy trên | GPU | CPU, chỉ 68M tham số |

Vì vậy nhóm không thay Whisper mà cho hai model nghe cùng lúc rồi ghép từng từ. Ý tưởng này đến từ đội TrustedAI ở Zalo AI Challenge 2026. Đội đó dùng một mô hình ngôn ngữ lớn để chọn từng từ; nhóm thay bằng luật cố định, vì nhanh, chạy tại chỗ, không gửi dữ liệu ra ngoài và cho cùng kết quả mỗi lần chạy.

### 7.2 Cách ghép

```mermaid
flowchart LR
    A[Audio 16 kHz] --> W["Whisper turbo (GPU)<br/>câu, mốc giờ, dấu câu, chữ hoa"]
    A --> G["Gipformer (CPU)<br/>từ tiếng Việt, mốc giờ"]
    W --> C["Căn từng từ<br/>theo thời gian và chữ"]
    G --> C
    C --> D{"Hai bản khác nhau?"}
    D -->|"Số, tên nước ngoài"| E[Giữ từ của Whisper]
    D -->|"Từ tiếng Việt"| F["Lấy từ của Gipformer,<br/>giữ dấu câu và chữ hoa của Whisper"]
    D -->|"Whisper bỏ sót hoặc bịa"| H["Lấy lời của Gipformer<br/>nếu đủ 3 từ và đủ chắc"]
    E --> T[Transcript]
    F --> T
    H --> T
```

1. **Whisper là khung.** Câu, mốc thời gian, dấu câu, chữ hoa luôn là của Whisper.
2. **Từ khác nhau.** Từ của Whisper có chữ số hoặc không phải âm tiết tiếng Việt thì giữ nguyên. Còn lại lấy từ của Gipformer.
3. **Gipformer không nghe thấy từ của Whisper.** Chỉ bỏ khi Whisper cũng không chắc (xác suất dưới 0,9) và không quá 2 từ liền nhau.
4. **Whisper bỏ sót cả quãng, hoặc bịa câu trên tiếng ồn.** Thay bằng lời Gipformer nghe được ở đúng thời điểm đó, nếu có từ 3 từ và xác suất trung bình từ 0,6.
5. **Gipformer lỗi hoặc quá giờ.** Dùng riêng kết quả Whisper, cuộc họp không bị hỏng.

Các ngưỡng được chỉnh trên 40 câu FLEURS khác và khóa lại trước khi đo. Riêng cách đặt lời bị bỏ sót (luật 4) được sửa ngày 25/12, trước lượt chạy này; ảnh hưởng của việc đó ở mục 8.1. Code: [`fusion.py`](../../pipeline/meeting_pipeline/engines/fusion.py), [`dual.py`](../../pipeline/meeting_pipeline/engines/dual.py). Quyết định: [ADR 0005](../../docs/adr/0005-dual-asr.md).

## 8. Ghép cải thiện điều gì

### 8.1 Ít lỗi hơn ở mọi bộ

| Bộ | Trước (%) | Sau (%) | Giảm (điểm) | Số lỗi giảm (khoảng tin cậy 95 %) | Clip tốt hơn / bằng / kém |
|---|---|---|---|---|---|
| Giọng đọc (`fleurs`) | 7,58 | **4,58** | 3,00 | **39,6 %** (33,3 đến 45,8) | 96 / 81 / 10 |
| Nói tự nhiên (`vimd`) | 11,92 | **7,51** | 4,40 | **37,0 %** (28,2 đến 44,7) | 88 / 16 / 22 |
| Micro xa, ồn, vang (`noisy`) | 12,89 | 8,32 | 4,58 | 35,5 % (25,6 đến 44,7) | 56 / 23 / 11 |
| File dài (`long`) | 20,58 | 7,93 | 12,65 | 61,5 % (51,1 đến 69,4) | 91 / 19 / 16 |
| Clip ngắn (`ggroup`, tham khảo) | 38,27 | 24,36 | 13,90 | 36,3 % (30,5 đến 41,7) | 117 / 59 / 24 |

Số câu giọng đọc đúng hoàn toàn tăng từ 38 lên 74 trên 187 câu.

Con số 61,5 % ở `long` không nên dùng làm con số chính: một lỗi của luật ghép được tìm ra và sửa khi nhóm xem kết quả bộ này, nên nó không còn là dữ liệu chưa thấy. Trên clip ngắn, bản sửa chỉ đổi chữ ở một clip và bớt 3 lỗi, nên hai bộ chính vẫn dùng được.

### 8.2 Loại lỗi nào giảm

![Số lỗi sai từ, thiếu từ, thừa từ trước và sau khi ghép](results/2026-12-25/figures/error_kinds.svg)

- **Nghe sai từ giảm khoảng một nửa** ở cả hai bộ chính: 386 xuống 201, và 474 xuống 216.
- **Bỏ sót lời giảm 79 %** khi nói tự nhiên: 423 xuống 87 từ. Có ba clip Whisper bỏ trắng hoàn toàn (38, 35 và 27 từ); sau khi ghép chỉ còn thiếu 6, 1 và 0 từ. Với biên bản họp, mất cả câu nguy hiểm hơn sai một từ, vì người đọc không biết là đã mất.
- **Từ thừa trên `vimd` lại tăng**, 107 lên 330. Phần lớn không phải bịa: 279 trong 330 từ (85 %) cũng được ít nhất một model thuộc họ khác nghe thấy ở cùng chỗ, nhiều nhất là "cái" (70), "là" (54), "thì" (28), "mà" (14). PhoWhisper và Qwen cũng "thừa" 351 và 338 từ. Transcript gốc của ViMD lược bớt từ đệm nên các từ nghe đúng này bị tính là lỗi. Mức cải thiện thật trên `vimd` vì vậy nhiều khả năng cao hơn 37 %, nhưng nhóm vẫn báo cáo 37 % vì không sửa transcript gốc sau khi xem kết quả.

### 8.3 Từng từ một: sửa được gì, làm hỏng gì

| | `fleurs` | `vimd` | `noisy` |
|---|---|---|---|
| Từ Whisper sai, ghép sửa thành đúng | 205 | 670 | 176 |
| Từ Whisper đúng, ghép làm thành sai | 25 | 76 | 39 |
| **Lãi** | **180** | **594** | **137** |
| Cả trước và sau đều sai | 212 | 227 | 153 |
| Khi chỉ Gipformer đúng, ghép chọn đúng | 205/221 | 670/703 | 176/183 |
| Khi chỉ Whisper đúng, ghép giữ được | 74/99 | 10/85 | 34/73 |

Hai dòng cuối cho thấy bản chất của luật ghép: nó gần như luôn tin Gipformer với từ tiếng Việt. Trên giọng đọc vẫn giữ được 74/99 từ mà chỉ Whisper đúng, nhưng trên giọng nói tự nhiên chỉ giữ được 10/85. Đổi lại, ở đó số từ chỉ Gipformer đúng nhiều gấp 8 lần (703 so với 85), nên tính chung vẫn lãi lớn. Đây là chỗ còn cải thiện được.

Ví dụ thật trên bộ giọng đọc (chỗ in đậm là chỗ sai):

| Lỗi trước → sau | Chỉ Whisper | Ghép Gipformer |
|---|---|---|
| 4 → 0 | …vận chuyển người và **hoàn** hóa của quốc gia, đồng thời can thiệp vào công tác **duy trì** người và **hoàn** hóa của quân địch. | …vận chuyển người và hàng hóa của quốc gia, đồng thời can thiệp vào công tác di chuyển người và hàng hóa của quân địch. |
| 7 → 1 | **Otawa** là thủ đô **xâm** ngữ quyến rũ của Canada, sở hữu **hoàn** loạt phòng **chứng** bày nghệ thuật và bảo tàng **chứng** bày các **hiên nhật** lịch sử… | **Otawa** là thủ đô song ngữ quyến rũ của Canada, sở hữu hàng loạt phòng trưng bày nghệ thuật và bảo tàng trưng bày các hiện vật lịch sử… |
| 5 → 1 | …làm như **thế** vì những lý do **học** pháp. […] anh ta đã có màn xóa dấu vết đầy **quạ ngục**. | …làm như thể vì những lý do hợp pháp. […] anh ta đã có màn xóa dấu vết đầy ngoạn mục. |
| **1 → 4** | Bởi vì lông vũ của khủng **lông** không có thân lông phát triển tốt… | Bởi vì **lâm** vũ của khủng long không có **thăng long** phát triển tốt… các đặc điểm khác của **long** vũ… |
| **0 → 2** | …kết quả của cuộc thập tự chinh mang đến… | …kết quả của cuộc **tập** tự **trinh** mang đến… |

Hai dòng cuối là hai câu ghép làm kém đi nhiều nhất trong 187 câu.

### 8.4 Mọi vùng miền, giới tính, điều kiện thu đều giảm

![WER theo nhóm trước và sau khi ghép](results/2026-12-25/figures/groups.svg)

| Nhóm | Clip | Trước (%) | Sau (%) | Số lỗi giảm (khoảng tin cậy 95 %) |
|---|---|---|---|---|
| Miền Bắc | 50 | 8,97 | 6,13 | 31,7 % (19,2 đến 44,4) |
| Miền Trung | 38 | 16,44 | 9,79 | 40,5 % (22,2 đến 53,9) |
| Miền Nam | 38 | 11,80 | 7,33 | 37,9 % (25,0 đến 49,4) |
| Giọng nữ | 39 | 9,43 | 7,31 | 22,5 % (7,7 đến 36,9) |
| Giọng nam | 87 | 13,02 | 7,61 | 41,6 % (31,6 đến 50,1) |
| Micro đặt xa | 30 | 15,90 | 10,57 | 33,6 % (18,7 đến 46,1) |
| 4 người nói chen | 30 | 10,02 | 7,41 | 26,1 % (2,1 đến 43,5) |
| Phòng vang | 30 | 12,75 | 6,97 | 45,3 % (32,9 đến 56,5) |

Khoảng cách giữa miền Trung và miền Bắc thu hẹp từ 7,5 xuống 3,7 điểm. Mỗi nhóm chỉ có 30 đến 87 clip nên khoảng tin cậy rộng.

### 8.5 Dễ đọc hơn cả hai model gốc

WER nguyên văn, tính cả chữ hoa, dấu câu, chữ số: Whisper 13,39 %, Gipformer 23,72 %, **bản ghép 10,66 %**. Bản ghép là hệ thống duy nhất trong bài đo có WER nguyên văn dưới 12 %.

### 8.6 So với các model mạnh nhất

So sánh này làm thêm sau khi xem kết quả, không nằm trong luật kết luận. Số dương là bản ghép ít lỗi hơn; dấu * là khác biệt rõ.

| Bản ghép so với | `vimd` | `fleurs` |
|---|---|---|
| Gipformer 1.5 | −3,9 % (−7,8 đến −0,8) * | 24,0 % (16,0 đến 31,9) * |
| Zipformer-30M | 5,4 % (−3,4 đến 14,1) | 27,8 % (19,2 đến 36,1) * |
| PhoWhisper-large | 20,9 % (14,7 đến 26,6) * | 20,2 % (6,6 đến 31,2) * |
| Qwen3-ASR-1.7B | 22,1 % (14,1 đến 29,4) * | 10,8 % (−2,6 đến 22,7) |
| Whisper large-v3 | 32,3 % (22,8 đến 41,4) * | 31,1 % (23,4 đến 38,3) * |

Turbo đứng giữa bảng khi chạy một mình, nhưng khi ghép thì có WER thấp nhất bảng trên giọng đọc và thấp thứ hai trên giọng nói tự nhiên. Chỗ duy nhất nó thua rõ là Gipformer trên `vimd`, thua 0,28 điểm; đổi lại có dấu câu, chữ hoa, chữ số và tên riêng.

### 8.7 Chi phí

| | Chỉ Whisper | Ghép |
|---|---|---|
| RTF trên Kaggle (T4, CPU 4 luồng) | 0,028 | 0,066 |
| 60 phút audio, chỉ riêng bước nhận dạng | 1,7 phút | 4,0 phút |
| VRAM | 1303 MiB | 1303 MiB |
| RAM | 1925 MB | 1926 MB |
| Cuộc họp 232 giây trên máy demo (đo ngày 23/12, ADR 0005) | 30,1 giây | 30,1 giây |

Trên Kaggle, GPU nhanh còn CPU chỉ có 4 luồng nên phải chờ Gipformer. Trên máy demo, Whisper là bước chậm hơn nên chạy thêm Gipformer không làm lâu hơn. Cả hai đều dưới giới hạn 0,43. Phải tải thêm khoảng 75 MB model.

## 9. Kết quả có đáng tin không

- **Đo lại ra số cũ.** Mười hệ thống được chạy hai lượt trong hai notebook Kaggle riêng. Transcript giống hệt ở 99,6 % của 7290 cặp clip. WER trên hai bộ chính lệch nhiều nhất 0,01 điểm; trên mọi bộ là 0,38 điểm ([`second_run.csv`](results/2026-12-25/second_run.csv)).
- **Tính lại bằng code khác ra số cũ.** [Notebook 5](notebooks/05_phan_tich.ipynb) cộng lại từ số lỗi từng clip, viết lại phần bootstrap với seed khác, và dừng nếu lệch với số đã công bố.
- **Kết quả bất lợi vẫn được giữ.** Turbo không thắng về WER; bản ghép thua Gipformer trên `vimd`; hai câu bị ghép làm hỏng nặng nhất đều có trong báo cáo.

Những chỗ không diễn ra như kế hoạch, ghi đầy đủ ở [PROTOCOL.md](PROTOCOL.md), mục 8:

- Ngày 24/12, nhóm định đo một phần trên máy demo, một phần trên Kaggle. Chạy đối chứng thấy hai máy lệch nhau 0,12 điểm, quá mức 0,1 đã đặt trước, nên không trộn. Ngày 25/12 chạy lại toàn bộ trên Kaggle. Trước đó nhóm đã xem một phần kết quả của ngày 24/12.
- Lượt đo độ chính xác đầu tiên hỏng hai bản Qwen vì một lỗi đường dẫn thư viện. Hai bản này được chạy bù trong notebook 4. Việc lấy số từ lượt nào được chốt và commit trước khi chấm.

## 10. Giới hạn

1. **Chưa đo trên cuộc họp thật.** Nhóm chưa có bản ghi cuộc họp kèm transcript do người gõ. `vimd` là lời nói tự nhiên gần nhất có được, nhưng là phỏng vấn, mỗi clip một người nói.
2. **Model có thể đã thấy dữ liệu này khi huấn luyện.** Whisper, Qwen và Gipformer không công bố hết dữ liệu. Zipformer-30M có dùng FLEURS, nên số của nó trên `fleurs` và `noisy` có thể đẹp hơn thực tế.
3. **Tốc độ đo trên T4, không phải máy demo.** T4 nhanh hơn khoảng 3 lần. Thứ tự nhanh chậm giữa các model dùng được, con số tuyệt đối thì không.
4. **Bộ giọng đọc toàn giọng nam**, và `noisy` là ồn mô phỏng tạo từ chính bộ đó. Giọng nữ chỉ có ở `vimd`, 39 clip. Mỗi nhóm nhỏ ở mục 8.4 chỉ có vài chục clip.
5. **Giấy phép.** Gipformer là CC BY-NC 4.0: bản ghép chỉ dùng phi thương mại. Đặt `ASR_SECOND=none` để chỉ dùng Whisper (MIT), khi đó WER trở lại 7,58 % và 11,92 %.
6. **Chưa thử ghép Gipformer với model khác**, ví dụ `large-v3` hoặc PhoWhisper-large. Có thể còn tổ hợp tốt hơn.

## 11. Kết luận

1. **Whisper `large-v3-turbo` là model chính phù hợp nhất cho sản phẩm này.** Nó là một trong bốn model làm được đủ việc: có dấu câu, chữ hoa, mốc thời gian từng từ, giấy phép mở, chạy được trên GPU 4 GB. Trong bốn model đó, nó ngang model lớn nhất về độ chính xác trên giọng nói tự nhiên và nhanh gấp 2,8 lần. Nó **không** phải model có WER thấp nhất, và báo cáo này không nói như vậy.
2. **Ghép Gipformer bù đúng phần turbo còn yếu.** Số lỗi giảm 39,6 % trên giọng đọc và 37,0 % trên giọng nói tự nhiên; lời bị bỏ sót khi nói tự nhiên giảm 79 %; giảm ở cả ba miền và khi micro xa, ồn, vang. Không tốn thêm bộ nhớ GPU, và trên máy demo không lâu hơn.
3. **Hai quyết định này đi cùng nhau.** Turbo cho khung transcript mà các model chính xác hơn không cho được; Gipformer cho độ chính xác tiếng Việt mà turbo không có. Bản ghép có WER nguyên văn thấp nhất trong mọi hệ thống đã đo.

## 12. Số liệu, notebook và cách chạy lại

| Cần xem | Ở đâu |
|---|---|
| Notebook đã chạy trên Kaggle và notebook phân tích | [`notebooks/`](notebooks/README.md) |
| Audio, transcript, danh sách 603 clip | [`data/`](data/README.md) |
| Output của từng hệ thống trên `fleurs`, `noisy`; tốc độ; môi trường | [`runs/`](runs/) |
| Số lỗi từng clip của mọi hệ thống, mọi lượt | [`per_sample.csv`](results/2026-12-25/per_sample.csv) |
| Bảng đầy đủ, có CER và WER không dấu | [`models.md`](results/2026-12-25/models.md), [`before_after.md`](results/2026-12-25/before_after.md) |
| Phân tích từng từ | [`words.json`](results/2026-12-25/words.json) |
| Phiên bản model, thư viện, phần cứng, git SHA của từng lượt | [`env.json`](results/2026-12-25/env.json) |
| Luật chốt trước và mọi thay đổi | [`PROTOCOL.md`](PROTOCOL.md) |

Xem lại mọi bảng và biểu đồ, không cần GPU:

```bash
cd evaluation
uv run --with matplotlib==3.11.2 --with nbclient==0.11.0 --with ipykernel==7.4.0 \
  jupyter execute --inplace benchmark/notebooks/05_phan_tich.ipynb
```

Chạy lại cả phần nhận dạng: xem [README](README.md#chạy-lại).

## Nguồn

- Whisper: Radford và cộng sự, 2022, <https://arxiv.org/abs/2212.04356>. Bản dùng: <https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo>.
- Gipformer 1.5 © G-Group AI Lab, CC BY-NC 4.0, <https://huggingface.co/g-group-ai-lab/gipformer1.5-68M-rnnt>.
- FLEURS: Conneau và cộng sự, 2022, <https://arxiv.org/abs/2205.12446>, CC BY 4.0.
- ViMD: Dinh và cộng sự, EMNLP 2024, <https://aclanthology.org/2024.emnlp-main.426>, CC BY-NC-ND 4.0.
- Các model còn lại: đường dẫn và phiên bản ở [`systems.yaml`](systems.yaml).
