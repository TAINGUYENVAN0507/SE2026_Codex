# 2026-12-23 · Member B: quyền xem, API nhóm, chia sẻ và tin nhắn (Đợt 25)

- **Người làm:** B (`@minhquangha`), nhánh `haquang`.
- **Số việc:** 6. Mỗi việc ít nhất một commit.
- **Thiết kế:** [`docs/superpowers/specs/2026-12-23-sharing-groups-chat-design.md`](../../docs/superpowers/specs/2026-12-23-sharing-groups-chat-design.md). Bảng quyền, bảng dữ liệu, API và mã lỗi ở đó là chuẩn. Khi file này khác thiết kế thì theo thiết kế.
- **Điều kiện bắt đầu:** PR hợp đồng API của C (việc 1 của C) đã vào `main`. PR đó có sẵn schema và router trả 501 (`raise not_ready()`); B thay phần thân rồi xóa `app/api/v1/pending.py` khi không còn chỗ nào dùng.
- **Hạn (nộp dự án 26/12, tổng duyệt 25/12):**
  - 24/12, 12:00: PR Đợt 1 (việc 1–4). A và C đều cần PR này, nên đây là mốc quan trọng nhất.
  - 24/12, 18:00: PR Đợt 2 (việc 5–6).
  - Trễ mốc nào thì báo C ngay, không đợi tới hạn.
- **Mở PR:** một PR cho Đợt 1, một PR cho Đợt 2. A cần PR của B để chạy test trình duyệt, nên B mở PR trước.

## Bước 0

```bash
git checkout haquang && git fetch origin && git merge origin/main
```

## Quy ước cho mọi việc

- Lệnh kiểm tra, chạy trong `backend/`: `uv run ruff check . && uv run ruff format --check . && uv run pytest`, rồi `uv run python scripts/generate_openapi.py --check`.
- Test có khóa hoặc `CASCADE` phải chạy trên PostgreSQL thật, đặt trong `backend/tests/integration/`.
- Hợp đồng chỉ được thêm, không đổi tên hay xóa field. Cần đổi thì báo A và C trên PR.
- Log chỉ ghi ID.
- C đã viết sẵn test quyền: `tests/privacy/test_priv18_roles.py` và `test_priv19_chat.py`. Các ca chờ API của B đang là `xfail` và **tự bật** khi file router không còn chữ `not_ready`, nên B không phải sửa test. Đợt 1 xong khi PRIV-18 xanh, Đợt 2 xong khi PRIV-19 xanh. Thấy test sai so với thiết kế thì báo C.

## Đợt 1: nhóm và chia sẻ

### 1. [x] Bảng nhóm, thành viên, lượt chia sẻ (BE-20)
- **Commit:** `c80c2b4`.
- **Việc:** model `groups`, `group_members`, `meeting_shares` và migration `0011` có downgrade.
- **File:** `app/db/models/`, `alembic/versions/`.
- **Xong khi:** PostgreSQL chặn được lượt chia sẻ có cả nhóm lẫn người, lượt không có bên nào, và lượt trùng; nâng rồi hạ cấp trên database có dữ liệu không lỗi.
- **Lưu ý:** nhiều file test tạo bảng SQLite theo danh sách viết tay (`tables = [...]`). Test nào gọi API bằng người không phải chủ sẽ cần thêm bảng mới.
- **Message:** `feat(backend): add groups, members and meeting shares (BE-20)`

### 2. [x] Một chỗ kiểm quyền cho cuộc họp (BE-20, PRIV-12)
- **Commit:** `42bfb10`, `4dd576d`.
- **Việc:** `app/services/meetings/access.py` với `readable_by` và `require_meeting` như thiết kế, thay 20 phép so `owner_id` ở 11 file:

  | File trong `app/` | Số chỗ |
  |---|---:|
  | `api/v1/meetings.py` | 5 |
  | `api/v1/action_items.py` | 4 |
  | `api/v1/jobs.py`, `api/v1/summary.py` | 2 mỗi file |
  | `api/v1/audio.py`, `edits.py`, `segments.py`, `speakers.py`, `transcript.py` | 1 mỗi file |
  | `services/meeting_export.py`, `services/erasure/service.py` (`erase_meeting`) | 1 mỗi file |

- **Làm hai commit:** commit đầu chỉ gom về một chỗ, chưa cho người xem vào, toàn bộ test cũ phải xanh mà không sửa test. Commit sau mới mở quyền xem.
- **Xong khi:**
  - `tests/api/test_priv12_owner_scoping.py` và `tests/api/test_poll_query_budget.py` xanh, không nới số truy vấn.
  - Người xem không nhận được chữ mà chủ đã sửa bỏ, ở mọi API đọc và mọi định dạng xuất.
  - Có test quét mã nguồn: phép so `owner_id` ngoài `access.py` làm test đỏ. Được miễn: tải lên và kiểm tra file trùng, xóa tài khoản, dọn file hết hạn, seed.
  - `/audio` với người lạ vẫn trả mã `NOT_FOUND` như hiện nay.
- **Message:**
  - `refactor(backend): check meeting access in one place (BE-20, PRIV-12)`
  - `feat(backend): let viewers read a shared meeting without the AI original (BE-20, PRIV-18)`

### 3. [x] API nhóm và chia sẻ (BE-20)
- **Commit:** `2ec8ca1`, `8929fb1`, `805ec37`.
- **Việc:** thay các router 501 của Đợt 1; `GET /meetings?scope=shared`; điền `access` và `owner_name`.
- **Xong khi:**
  - Mỗi mã lỗi của Đợt 1 có một test.
  - Cuộc họp được chia sẻ qua hai nhóm và chia sẻ trực tiếp chỉ hiện một lần, `total` đúng.
  - Danh sách "được chia sẻ" có số truy vấn không đổi khi tăng từ 1 lên 20 cuộc họp.
  - Hai request cùng chia sẻ một cuộc họp cho một nhóm: không có 500, chỉ một bản ghi (PostgreSQL).
  - Rời nhóm hoặc bị xóa: lượt chia sẻ của người đó cho nhóm mất, chủ nhóm được chuyển đúng.
- **Message:**
  - `feat(backend): create groups and manage their members (BE-20)`
  - `feat(backend): share a meeting with a group or a person (BE-20)`
  - `feat(backend): list the meetings shared with me (BE-20)`

### 4. [x] Xóa dữ liệu nhóm và chia sẻ (BE-20, PRIV-13)
- **Commit:** `b09d852`, `538e3c3`.
- **Việc:** `erase_user` chuyển chủ nhóm hoặc xóa nhóm rỗng, trong giao dịch cuối, sau khi đã khóa hàng `users`. Xóa cuộc họp thì lượt chia sẻ mất theo.
- **File:** `app/services/erasure/service.py`, `tests/integration/test_erasure_postgres.py`.
- **Xong khi:** trên PostgreSQL, xóa tài khoản rồi đếm lại thì không còn hàng nào trỏ tới người đó ở ba bảng mới; nhóm còn thành viên vẫn sống và có chủ mới; test ngân sách truy vấn khi xóa vẫn xanh.
- **Message:** `feat(backend): erase group memberships and shares with the account (BE-20, PRIV-13)`

## Đợt 2: chat

Bắt đầu ngay khi PR Đợt 1 của B đã merge, không phải chờ A.

### 5. [x] Bảng và API tin nhắn (BE-21)
- **Commit:** `4180769`, `a55d7fb`, `13527c0`, `0331149`.
- **Việc:** `conversations`, `messages`, `conversation_reads`, migration `0012` (tạo hội thoại cho nhóm đã có), và 5 API của Đợt 2. Xóa dữ liệu tin nhắn nằm trong cùng PR.
- **Xong khi (PostgreSQL):**
  - 20 lượt gửi song song vào một hội thoại: `seq` liên tục, không trùng.
  - Một client hỏi `after` liên tục trong lúc đó nhận đủ 20 tin, mỗi tin một lần.
  - Gửi lại cùng `client_message_id`, kể cả hai request cùng lúc, chỉ có một tin.
  - Hai người cùng mở hội thoại với nhau một lúc: chỉ có một hội thoại.
  - Gửi thẻ cuộc họp mà bước chia sẻ lỗi thì không có tin nào được lưu.
  - `GET /messages` có số truy vấn không đổi khi tăng từ 1 lên 50 tin có thẻ cuộc họp.
  - Xóa tài khoản: hết tin của người đó và hội thoại hai người của họ; hội thoại nhóm còn chạy.
- **Message:**
  - `feat(backend): add conversations and messages (BE-21)`
  - `feat(backend): send and read messages in order without duplicates (BE-21)`
  - `feat(backend): send a meeting card that shares the meeting (BE-21)`
  - `feat(backend): erase messages with the account (BE-21, PRIV-13)`

### 6. [x] Giới hạn tốc độ gửi và log sạch (BE-21, PRIV-10)
- **Commit:** `fe43742`.
- **Việc:** quá 20 tin trong 60 giây thì trả 429 `RATE_LIMITED` kèm `Retry-After`. Đếm trong database, vì API chạy nhiều process nên đếm trong bộ nhớ sẽ sai.
- **Xong khi:** test dùng đồng hồ giả, không chờ thật; gửi lại tin cũ (cùng `client_message_id`) không bị tính; chuỗi canary đặt trong tin nhắn, tên nhóm và email không xuất hiện trong log, kể cả khi API trả 422 hay 500.
- **Message:** `feat(backend): limit how fast an account can send messages (BE-21, PRIV-10)`

## Việc chung (không tính commit)

- Hợp đồng REST do B sở hữu (`structure/contracts.md`). C viết thay lần này để A và B làm song song, nên B đọc PR hợp đồng và comment chỗ nào không làm được, kể cả khi PR đã merge.
- Trả lời khi A báo API khác hợp đồng.
- Tick `[x]` và ghi hash commit vào file này, trên nhánh `haquang`.
