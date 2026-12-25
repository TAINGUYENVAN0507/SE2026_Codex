# 2026-12-23 · Member C: hợp đồng API, quy tắc riêng tư, test phân quyền, demo (Đợt 25)

- **Người làm:** C (`@TAINGUYENVAN0507`), nhánh `tainguyen`.
- **Số việc:** 5. Mỗi việc ít nhất một commit.
- **Thiết kế:** [`docs/superpowers/specs/2026-12-23-sharing-groups-chat-design.md`](../../docs/superpowers/specs/2026-12-23-sharing-groups-chat-design.md).
- **Điều kiện bắt đầu:** không phải chờ ai. **Việc 1 làm đầu tiên**, vì A và B đều cần.

## Thứ tự của cả nhóm

| Bước | Ai | Việc | Mở khóa cho |
|---:|---|---|---|
| 1 | A | Gỡ xung đột PR #123, C merge | A làm phần mới |
| 2 | C | Việc 1: hợp đồng API | A và B |
| 3 | A, B, C | Đợt 1 song song | |
| 4 | C | Merge PR Đợt 1 của B, rồi của A | Đợt 2 |
| 5 | A, B, C | Đợt 2 song song, merge theo thứ tự như Đợt 1 | |

## Mốc thời gian

Nộp dự án ngày 26/12, tổng duyệt ngày 25/12, nên mọi việc phải xong trong ngày 24/12.

| Mốc | Ai | Phải có |
|---|---|---|
| 23/12, 21:00 | C, A | Hợp đồng API và PR #123 trên `main` |
| 24/12, 12:00 | B | PR Đợt 1 |
| 24/12, 15:00 | A | PR Đợt 1 |
| 24/12, 18:00 | B | PR Đợt 2 |
| 24/12, 21:00 | A | PR Đợt 2 |
| 24/12, 23:00 | C | Merge xong, dữ liệu demo chạy được |
| 25/12 | Cả nhóm | Tổng duyệt, chỉ sửa lỗi |

PR chat nào chưa xanh lúc 24/12, 23:00 thì không merge. Bản tổng duyệt khi đó có nhóm và chia sẻ, chưa có chat.

## Bước 0

```bash
git checkout tainguyen && git fetch origin && git merge origin/main
```

## Đợt 1: nhóm và chia sẻ

### 1. [x] Hợp đồng API và ADR (SH-06)
- **Commit:** `97ef419`, `b52664f`.
- **Việc:** viết hợp đồng cho cả hai đợt trong một PR:
  - Schema Pydantic trong `backend/app/schemas/`, router trả 501 cho mọi API mới.
  - Sinh lại `contracts/openapi.json` (`make openapi`) và `frontend/src/api/schema.d.ts` (`npm run gen:api`).
  - Dữ liệu mẫu trong `contracts/fixtures/api/`: nhóm, chi tiết nhóm, lượt chia sẻ, cuộc họp với `access=viewer`, danh sách hội thoại, tin chữ, thẻ cuộc họp còn và không còn được chia sẻ.
  - Mã lỗi mới trong `contracts/error_codes.md` và câu tiếng Việt trong `frontend/src/api/errors.ts`. Thiếu một bên thì `errorCoverage.test.ts` đỏ.
  - `docs/adr/0006-sharing-and-chat.md`: vì sao người xem nhận 403 còn người lạ nhận 404, vì sao hỏi theo chu kỳ thay cho WebSocket, vì sao có `seq`.
- **Xong khi:** client cũ không đổi hành vi (field và tham số mới đều có mặc định); CI kiểm lệch hợp đồng xanh; A và B được tag trong PR. Vì hạn gấp, C merge khi CI xanh; A hoặc B thấy thiếu thì báo, C bổ sung bằng một PR nhỏ.
- **Message:**
  - `feat(contracts): define the group, sharing and chat API (SH-06)`
  - `docs(adr): record how sharing and chat work (SH-06)`

### 2. [x] Quy tắc riêng tư, chính sách dữ liệu, lời đồng ý (SH-06)
- **Commit:** `cbb5809`, `34cf53d`.
- **Việc:** sửa `rules/privacy-security.md` và `docs/privacy/data-policy.md` theo mục Riêng tư của thiết kế; thêm PRIV-18, PRIV-19 vào bảng ID trong `rules/testing.md`; thêm ý "có thể được chia sẻ" vào lời xác nhận ở `frontend/src/pages/NewMeetingPage.tsx`.
- **Xong khi:** phần đầu "Tôi xác nhận đã có sự đồng ý" giữ nguyên chữ, nên các test và script tìm theo câu này không phải sửa; các giới hạn đã biết có trong chính sách dữ liệu.
- **Message:**
  - `docs(privacy): cover groups, shares and messages in the data policy (SH-06)`
  - `feat(frontend): say that a recording may be shared in the consent text (SH-06)`

### 3. [x] Test mọi API cuộc họp theo vai (PRIV-18)
- **Commit:** `d9d6b37`. 113 ca của các vai được chia sẻ là `xfail` cho tới khi có API của B.
- **Việc:** test chạy bảng quyền trong thiết kế với 7 vai: chủ, được chia sẻ trực tiếp, xem qua nhóm, đã bị thu hồi, đã rời nhóm, người lạ, chưa đăng nhập.
- **Xong khi:**
  - Danh sách API lấy từ route của ứng dụng, vì `/meetings/{id}/retry` không có trong OpenAPI. Thêm API cuộc họp mới mà quên khai vai thì test đỏ.
  - Chủ sửa một câu có chuỗi canary; người xem không thấy chuỗi đó ở API nào hay file xuất nào.
  - Bỏ thử từng điều kiện trong `access.py` thì có test đỏ. Ghi kết quả vào PR.
- **Viết trước được:** bảng quyền và khung test không cần code của B. Chạy xanh sau khi việc 2 và 3 của B xong.
- **Message:** `test(privacy): check every meeting endpoint against every role (PRIV-18)`

## Đợt 2: chat

### 4. [x] Test riêng tư cho chat (PRIV-19)
- **Commit:** `230803a`, và `ad5ce1b` sửa lỗi log mà việc này tìm ra: lỗi database bất ngờ in cả nội dung người dùng ra log container. 11 ca chờ API của B.
- **Việc:** người ngoài hội thoại, người đã rời nhóm, người đã xóa tài khoản không đọc, không gửi, không đánh dấu đã đọc được. Người xem không gửi tiếp được thẻ cuộc họp. Thẻ không lộ tiêu đề sau khi thu hồi.
- **Xong khi:** mọi API `/conversations` đều có trong bảng vai; chuỗi canary trong tin nhắn không có trong log của API.
- **Message:** `test(privacy): keep outsiders out of conversations (PRIV-19)`

### 5. [x] Demo nhiều tài khoản, review và merge (SH-06)
- **Việc:**
  - `backend/app/scripts/seed.py` tạo thêm hai tài khoản, một nhóm, một cuộc họp đã chia sẻ, vài tin nhắn. Nội dung tự viết, chạy lại nhiều lần không sinh thêm.
  - `docs/demo/demo-plan.md` thêm đoạn diễn chia sẻ, thu hồi và chat. **Đã xong:** `217f997`.
  - Đợt 1: review, merge PR của B rồi của A. Đợt 2: như vậy.
- **Tiến độ 24/12:** dữ liệu mẫu `12102f7`, README `28da2d6`. Đã merge PR #123, #133, #134, #135, #138, #139, #141.
- **Kết quả 25/12:** đi hết bảy bước của mục 5.1 bằng hai tài khoản trên hai cửa sổ trình duyệt, nhận dạng thật, 19/19 thao tác đạt. Chạy bằng cách A (trên máy), **không** phải bản Compose: Compose trên laptop chỉ có CPU, một cuộc họp 87 giây mất gần 5 phút. Bản Compose được CI dựng và kiểm bằng trình duyệt với pipeline giả ở mọi PR có đổi code (`web-container-e2e.yml`).
- **Xong khi:** chạy trọn kịch bản trên bản Compose với hai trình duyệt; `README.md` nêu tính năng mới; mỗi PR merge bằng merge commit sau khi CI xanh.
- **Message:**
  - `feat(backend): seed two more accounts, a group and a shared meeting (SH-06)`
  - `docs(demo): show sharing, revoking and chat with two accounts (SH-06)`

## Việc chung (không tính commit)

- Khi A hoặc B báo hợp đồng thiếu: sửa hợp đồng trong một PR nhỏ, chỉ thêm, rồi báo cả hai.
- Đợt 2 trễ thì vẫn phát hành Đợt 1; mục "Tin nhắn" chưa hiện nên không ảnh hưởng người dùng.
