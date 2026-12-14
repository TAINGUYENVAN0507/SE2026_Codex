# Ba đợt ổn định backend ngày 14/12/2026

**Chưa đề nghị phát hành ở mức 239 và 247 client.** Có thể tiếp tục kiểm thử chức năng trên nhánh `haquang`. Cả ba lượt 40 client và một lượt 40 tệp khác nhau đều đạt. Xem [hướng dẫn vận hành và phục hồi](recovery.md) và [phân công B](../../../tasks/2026-12-14/member-b.md).

## Đợt 1. Nhất quán khi có yêu cầu đồng thời

- Xóa tài khoản kiểm tra lại các cuộc họp dưới khóa hàng người dùng trước khi kết thúc. Ca kiểm thử tạo thêm cuộc họp trong lúc xóa phải dọn được cả tệp mới.
- Tạo job thử lại, ghi phản hồi gửi lại và hoàn tất key trong cùng giao dịch. Kiểm tra qua hai phiên PostgreSQL, cả khi ngắt trước commit và khi hai yêu cầu cùng key tranh chấp.
- Upload giữ giao dịch qua bước lưu và xác thực. Lỗi trước commit giải phóng key. Nếu mất xác nhận sau commit, kiểm tra cuộc họp trước khi xóa tệp. DB và ổ đĩa vẫn là hai hệ thống riêng, mất điện có thể để lại tệp cần đối chiếu. Thời gian giữ kết nối tăng khi ổ đĩa hoặc ffprobe chậm.

## Đợt 2. Xóa dữ liệu, tải lên và bộ nhớ

Cùng ca `test_erase_long_history` với 100 cuộc họp tổng hợp trên PostgreSQL 16, đếm bằng `before_cursor_execute` từ lúc gửi DELETE đến khi nhận phản hồi. Một lượt trước và một lượt sau khi chia lô, số câu SQL từ 1.909 xuống 14, thời gian từ 5,7581 xuống 0,2832 giây. Cả hai còn 0 thư mục của chủ cũ, dữ liệu của tài khoản đối chứng còn nguyên. Kiểm thử giới hạn 30 câu SQL và mô phỏng lỗi đĩa ở lô thứ hai. SQLite vẫn dùng đường xóa từng cuộc họp.

Chỉ gộp các lần chạy ffprobe đang diễn ra trong cùng process khi trùng chủ sở hữu, SHA-256 và phần mở rộng. Không lưu cache sau khi xong. Nếu lần đọc đầu thất bại, các yêu cầu chờ kiểm tra lại tệp của mình.

| Client | Ngưỡng p95 upload (s) | Trước khi gộp | Cùng WAV, ba lượt sau (s) | WAV khác nhau (s) |
|---:|---:|---:|---|---:|
| 40 | 1,5 | Chưa đo | 0,6562 / 0,5776 / 0,9464 | 1,2637 |
| 239 | 1,5 | 4,8702 | 2,8699 / 2,4499 / 3,0909 | 6,5146 |
| 247 | 2,0 | 3,6561 | 2,7469 / 4,1212 / 3,1927 | 7,6899 |

Sau khi kết thúc pytest, ASR và bài chạy liên tục, đo thêm cùng WAV trên máy này, không chạy tác vụ thử khác. Hai lượt `idle1c239` và `idle1c247` vẫn trượt, p95 lần lượt 2,6306 và 2,7812 giây. Trước khi tăng mức triển khai, cần tách máy sinh tải khỏi máy API và đo thời gian chờ đầu vào, truy vấn và ffprobe trên cấu hình đích. Chưa có số đo trên máy chủ triển khai.

[Ma trận](matrix.csv) có 16 lượt, gồm hai đối chứng trước thay đổi. [CSV](raw.csv) có 30.760 phản hồi, gồm 3.076 upload trả 201, 12.304 tìm kiếm và 15.380 poll trả 200. Đã tính lại từng p95 theo hạng `ceil(0,95 × N)`, đối chiếu số mẫu và kiểm tra kết quả tìm kiếm, không thấy sai lệch. Ở hai mức cao, p95 tìm kiếm cũng tăng. Số kết nối PostgreSQL trống thấp nhất quan sát được là 14, không thấy restart hay thiếu mẫu dịch vụ.

[Thông tin đo](env.json) ghi `git_commit` của máy sinh tải tại thời điểm chạy. Image API cố định theo nhóm, `e699b95` cho đối chứng từ `af977cc`, `77d5c35` từ `76d6ee5` cho 14 lượt sau. Windows chạy bốn process tạo tải, Docker Desktop 16 CPU, API 4 process × 20, PostgreSQL 16 và worker giả lập. Mỗi lượt dùng volume mới. Mỗi client dùng chung tài khoản thử, tải WAV 3 giây, tìm 4 lần và đọc trạng thái 5 lần. Nhóm unique thay bốn byte PCM cuối theo ID client, chỉ kiểm tra tác động của hash khác nhau. Có tác vụ khác trên cùng máy, gồm ASR và pytest trong một số lượt. Chưa thể quy toàn bộ chênh lệch cho thay đổi mã.

Từ `backend/` sau khi dựng image trong [hướng dẫn](recovery.md), đặt thư mục kết quả mới và chạy bằng Python trong môi trường uv.

```python
from scripts import release_lab as lab

lab.OUT = lab.ROOT / "reports" / "recheck"
for prefix in ("rc1", "rc2", "rc3", "unique1"):
    for n in (239, 247, 40):
        with lab.stack() as project:
            lab.measure(project, f"{prefix}c{n}", n, client_procs=4,
                        distinct=prefix.startswith("unique"))
```

### Tải liên tục

[27 mẫu bộ nhớ Docker](soak.json) trong bài chạy 180 giây và lúc hoàn tất yêu cầu cuối. Bốn client đọc danh sách 2.688 lần, một client thực hiện 30 vòng tạo, đợi worker giả lập xử lý, kiểm tra bản xuất và xóa. Danh sách cuối trống. Không thiếu dịch vụ hay ghi nhận restart.

| Dịch vụ | Đầu (MiB) | Cao nhất đã lấy mẫu (MiB) | Cuối (MiB) |
|---|---:|---:|---:|
| API | 294,4 | 299,8 | 297,6 |
| Worker | 75,27 | 122,2 | 64,82 |
| PostgreSQL | 50,59 | 58,71 | 53,69 |

Phép thử ngắn, lấy mẫu cách quãng và dùng chung máy với pytest, chưa đủ loại trừ rò rỉ bộ nhớ sau nhiều giờ.

## Đợt 3. ASR thật và kiểm tra phát hành

Hai lần chạy `python -m scripts.release_real` dùng mẫu tiếng Việt 34,99 giây sinh bằng eSpeak NG. Whisper tiny CPU int8, beam 1, pipeline thật, mạng worker chỉ nối với DB qua mạng nội bộ. Lần đầu hoàn tất trong 27,33 giây với 1 đoạn, lần hai 32,11 giây với 2 đoạn. Cả hai bản xuất khớp văn bản từng đoạn trong cùng lượt. Sau khi xóa, API trả 404, kho tệp trống và tổng số cuộc họp, job, đoạn bằng 0.

Lần hai xác nhận API báo LLM tắt, tóm tắt disabled, hai bản xuất không có tóm tắt. Bộ đếm trong tiến trình summarize ghi 0 sự kiện Python connect, getaddrinfo hoặc sendto. Đối chứng phát một sự kiện audit connect cho kết quả 1. Phạm vi quan sát không bao gồm mã native hoặc tiến trình khác. Chưa đánh giá WER, tách người nói bằng model có kiểm soát truy cập, GPU hay chất lượng trên cuộc họp thật.

Để chạy lại, dùng image API hiện tại chứa cả mã pipeline và scripts. Cài eSpeak NG, cài `faster-whisper==1.2.1` vào venv backend, chép bốn tệp `config.json`, `model.bin`, `tokenizer.json`, `vocabulary.txt` từ `Systran/faster-whisper-tiny` phiên bản `d90ca5fe260221311c53c58e660288d3deb8d356` vào `/opt/asr` trong image thử cục bộ. Đặt `ASR_MODEL=/opt/asr`, `ASR_DEVICE=cpu`, `ASR_COMPUTE_TYPE=int8`, `ASR_BEAM_SIZE=1` trong image. Đặt LOAD_API_IMAGE trỏ tới image này và để trống hai cổng 18095, 55495. Không đưa trọng số, âm thanh hoặc văn bản nhận dạng vào repo. CI thông thường dùng pipeline giả lập.

### Kiểm tra mã tại `cd7dfab`

- Linux, Python 3.12.16, PostgreSQL 16.15, ffprobe 5.1.9. Pytest đạt 807/807 trong 371,79 giây. PostgreSQL cùng không gian mạng với test để kiểm tra cả IPv4 và IPv6. Lệnh `python -m scripts.release_migrations` đạt trên DB tạm.
- Ruff 0.17.1 kiểm tra và xác nhận định dạng 218 tệp. `python scripts/generate_openapi.py --check` khớp contract. Trên Windows, ba ca liên quan affinity, symlink và /proc được bỏ qua trong lần kiểm thử công cụ tải, sau đó chạy đủ trên Linux.
- GitHub Actions chạy 807/807 trong 160,04 giây. [PR #113](https://github.com/TAINGUYENVAN0507/SE2026_Codex/pull/113) giữ kết quả từng SHA.
- [Job release](https://github.com/TAINGUYENVAN0507/SE2026_Codex/actions/runs/49201215742/job/151358991410) dựng lại hai image và đạt cả chín ca trên GitHub, gồm retry, xung đột, phát audio, khôi phục, restart, cách ly tài khoản và Chromium.
