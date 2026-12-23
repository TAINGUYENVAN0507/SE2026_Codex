# Thiết kế: nhóm, chia sẻ cuộc họp và chat

Ngày 2026-12-23. Người duyệt: nhóm trưởng (member C). Phân công: [`tasks/2026-12-23/`](../../../tasks/2026-12-23/).

## Mục đích

Hiện chỉ chủ cuộc họp mở được cuộc họp. Người dùng cần cho người khác xem biên bản: theo nhóm, hoặc gửi riêng trong khung chat giống Messenger, Zalo.

## Mục tiêu, không làm, không được xảy ra

- **Đợt 1, nhóm và chia sẻ:**
  - Tạo nhóm, thêm người bằng đúng email đã đăng ký.
  - Chủ cuộc họp chia sẻ cho một nhóm hoặc một người, và thu hồi bất cứ lúc nào.
  - Người nhận thấy cuộc họp ở mục "Được chia sẻ với tôi"; chỉ xem, nghe lại và xuất file.
- **Đợt 2, chat:** hội thoại hai người và hội thoại của nhóm, gửi tin chữ và thẻ cuộc họp. Đợt 1 dùng được khi chưa có Đợt 2.
- **Không làm:** người nhận sửa nội dung, link công khai, gửi file, gọi, sửa hay thu hồi tin nhắn, "đang gõ", "đã xem", chặn người, thông báo đẩy, danh bạ người dùng.
- **Không được xảy ra:**
  - Người không được chia sẻ, hoặc đã bị thu hồi, đọc được bất kỳ phần nào của cuộc họp.
  - Người nhận sửa, xóa hay chạy lại được cuộc họp.
  - Nội dung tin nhắn, tên nhóm, email xuất hiện trong log hoặc trên URL.
  - Xóa tài khoản hay cuộc họp mà còn sót dữ liệu ở bảng mới.
  - Mất tin nhắn, hoặc hiện một tin hai lần.

## Các hướng đã cân nhắc

| Hướng | Đánh đổi | Kết quả |
|---|---|---|
| Link công khai | Ít việc nhất, nhưng ai có link cũng xem được nội dung họp | Không chọn |
| Nhóm và chia sẻ, không có chat | Đủ nhu cầu chia sẻ, chưa giống Messenger | Không chọn |
| Nhóm và chia sẻ trước, chat sau | Nhiều việc nhất, nhưng Đợt 1 vẫn dùng được nếu Đợt 2 trễ | **Chọn** |

Lấy tin mới: hỏi máy chủ theo chu kỳ, như các trang hiện tại, thay vì WebSocket. Tin đến chậm vài giây, đổi lại không thêm dịch vụ và không đổi cách chạy nhiều process của API.

## Quyền

**Người xem** của một cuộc họp là người được chia sẻ trực tiếp, hoặc đang là thành viên của một nhóm được chia sẻ. Quyền tính lại ở mỗi request, không lưu đệm.

| Thao tác | Chủ | Người xem | Người khác |
|---|---|---|---|
| `GET /meetings/{id}`, `/transcript`, `/summary`, `/action-items`, `/audio`; `GET /jobs/{id}` | 200 | 200 | 404 |
| `GET /meetings/{id}/export` bản hiện tại | 200 | 200 | 404 |
| `GET /meetings/{id}/export?variant=ai_original`, `GET /meetings/{id}/edits` | 200 | 403 | 404 |
| `PATCH`, `DELETE /meetings/{id}`; `PATCH` segment, speaker; `PUT /summary`; thêm, sửa, xóa công việc; `POST /jobs`, `POST /retry` | như cũ | 403 | 404 |
| Mọi thao tác trên `/meetings/{id}/shares` | có | 403 | 404 |

- Người khác luôn nhận 404 như hiện nay (PRIV-12). Người xem đã biết cuộc họp tồn tại nên nhận 403 `FORBIDDEN`.
- **Người xem chỉ thấy bản hiện tại.** Chủ có thể đã sửa để bỏ bớt nội dung. Với người xem, API trả `ai_text` bằng `text`, `ai_speaker_id` bằng `speaker_id`, `is_edited=false`, `ai_content=null`, `ai_original=null`. File ghi âm vẫn là bản gốc, nên hộp thoại Chia sẻ phải nói rõ người nhận nghe được bản ghi.

Kiểm quyền nằm ở một chỗ, thay cho 20 phép so `owner_id` trong 11 file:

```python
# backend/app/services/meetings/access.py
Access = Literal["owner", "viewer"]

def readable_by(user_id: str) -> ColumnElement[bool]: ...
def require_meeting(
    db: Session, meeting_id: str, user_id: str, *, need: Literal["read", "write"]
) -> tuple[Meeting, Access]: ...
```

- `readable_by` dùng `EXISTS`, không `JOIN`: cuộc họp được chia sẻ qua hai nhóm vẫn chỉ hiện một lần.
- `require_meeting` với chủ cuộc họp không thêm truy vấn nào, để giữ ngân sách ở `tests/api/test_poll_query_budget.py`.
- Đường ghi cần khóa hàng `meetings` vẫn khóa như ADR 0004.

## Dữ liệu

Khóa ngoài đều `ON DELETE CASCADE`, trừ `messages.meeting_id` là `SET NULL`. ID là UUID dạng chuỗi như các bảng khác.

**Đợt 1** (migration `0011`)

| Bảng | Cột chính | Ràng buộc |
|---|---|---|
| `groups` | `id`, `name` (1–100 ký tự), `owner_id`, `created_at` | |
| `group_members` | `group_id`, `user_id`, `joined_at` | PK (`group_id`, `user_id`); index `user_id` |
| `meeting_shares` | `id`, `meeting_id`, `group_id` hoặc `user_id`, `created_at` | đúng một trong hai cột khác null; unique (`meeting_id`, `group_id`) và (`meeting_id`, `user_id`); index `group_id`, `user_id` |

**Đợt 2** (migration `0012`)

| Bảng | Cột chính | Ràng buộc |
|---|---|---|
| `conversations` | `id`, `group_id` hoặc cặp `user_a_id` < `user_b_id`, `last_seq`, `last_message_at`, `created_at` | unique `group_id`; unique (`user_a_id`, `user_b_id`) |
| `messages` | `id`, `conversation_id`, `seq`, `sender_id`, `kind` (`text`, `meeting`), `body` (1–2000 ký tự), `meeting_id`, `client_message_id`, `created_at` | unique (`conversation_id`, `seq`); unique (`conversation_id`, `sender_id`, `client_message_id`) |
| `conversation_reads` | `conversation_id`, `user_id`, `last_read_seq` | PK (`conversation_id`, `user_id`) |

- **`seq` tăng dần trong từng hội thoại.** Khi gửi: khóa hàng `conversations`, tăng `last_seq`, ghi tin với `seq` đó trong cùng giao dịch. Nhờ vậy tin commit đúng thứ tự `seq`, và hỏi "các tin sau `seq` N" không bao giờ sót tin.
- **Chống gửi trùng** bằng `client_message_id` do web sinh. Không dùng `idempotency_keys`, vì bảng đó lưu cả nội dung phản hồi 28 ngày.
- Migration `0012` tạo hội thoại cho các nhóm đã có. Từ đó, tạo nhóm là tạo luôn hội thoại.
- Số tin chưa đọc là số tin có `seq` > `last_read_seq`. Không lấy hiệu hai số, vì tin của tài khoản đã xóa không còn nữa. Gửi tin cũng cập nhật `last_read_seq` của người gửi. Người mới vào nhóm bắt đầu từ `last_seq` lúc đó, nên tin cũ không tính là chưa đọc.

## API

Mọi đường dẫn nằm dưới `/api/v1` và cần đăng nhập. Email chỉ gửi trong body. Tìm người theo email không phân biệt chữ hoa, chữ thường.

**Đợt 1**

| API | Ai gọi được | Kết quả |
|---|---|---|
| `GET /groups` | mọi người | nhóm của tôi: `id`, `name`, `member_count`, `is_owner`, `created_at` |
| `POST /groups` `{name}` | mọi người | 201; người tạo là chủ nhóm và là thành viên |
| `GET /groups/{id}` | thành viên | thông tin nhóm và `members`: `user_id`, `display_name`, `email`, `is_owner`, `joined_at` |
| `PATCH /groups/{id}` `{name}` | chủ nhóm | 200 |
| `DELETE /groups/{id}` | chủ nhóm | 204; mất theo các lượt chia sẻ và tin nhắn của nhóm |
| `POST /groups/{id}/members` `{email}` | chủ nhóm | 201 |
| `DELETE /groups/{id}/members/{user_id}` | chủ nhóm, hoặc chính người đó (rời nhóm) | 204 |
| `GET /meetings/{id}/shares` | chủ cuộc họp | danh sách `id`, `kind` (`group`, `user`), `group`, `user`, `created_at` |
| `POST /meetings/{id}/shares` `{group_id}` hoặc `{email}` | chủ cuộc họp | 201; đã chia sẻ rồi thì 200 với bản ghi cũ |
| `DELETE /meetings/{id}/shares/{share_id}` | chủ cuộc họp | 204 |
| `GET /meetings?scope=owned\|shared` | mọi người | mặc định `owned`, nên client cũ không đổi |

Thành viên gọi API chỉ dành cho chủ nhóm thì nhận 403 `FORBIDDEN`. Xóa một người không ở trong nhóm thì nhận 404 `USER_NOT_FOUND`.

`MeetingOut` thêm hai field có giá trị mặc định: `access` (`owner`, `viewer`; mặc định `owner`) và `owner_name` (tên chủ cuộc họp khi `access=viewer`, ngược lại `null`).

**Đợt 2**

| API | Kết quả |
|---|---|
| `GET /conversations` | tối đa 100 hội thoại, mới nhất trước: `id`, `kind` (`direct`, `group`), `title` (tên người kia hoặc tên nhóm), `group_id`, `other_user`, `last_message`, `last_message_at`, `unread_count` |
| `POST /conversations` `{email}` | mở hội thoại hai người; 201, đã có thì 200 |
| `GET /conversations/{id}/messages?after=&before=&limit=` | tin theo `seq` tăng dần; mặc định 50 tin mới nhất, tối đa 100; gửi cả `after` và `before` thì 422 |
| `POST /conversations/{id}/messages` `{client_message_id, body}` hoặc `{client_message_id, meeting_id}` | 201; gửi lại cùng `client_message_id` thì 200 với tin cũ |
| `PUT /conversations/{id}/read` `{seq}` | 204; chỉ tăng, không lùi |

Mỗi tin gồm `id`, `seq`, `kind`, `sender` (`id`, `display_name`), `body`, `meeting`, `created_at`. `other_user` và `user` trong lượt chia sẻ gồm `id`, `display_name`, `email`.

Gửi thẻ cuộc họp chỉ dành cho chủ cuộc họp (người xem nhận 403, người khác nhận 404), và tạo luôn lượt chia sẻ cho người kia hoặc cho nhóm trong cùng giao dịch. Tin không lưu tiêu đề: mỗi lần đọc, API điền `meeting` (`available`, `id`, `title`, `meeting_date`, `status`) nếu người đọc còn quyền; không còn thì `available=false` và các field kia là `null`.

**Mã lỗi mới**

| Mã | HTTP | Khi nào |
|---|---|---|
| `GROUP_NOT_FOUND` | 404 | không có nhóm, hoặc không phải thành viên |
| `USER_NOT_FOUND` | 404 | email chưa có tài khoản, hoặc người đó không ở trong nhóm |
| `SHARE_NOT_FOUND` | 404 | lượt chia sẻ không thuộc cuộc họp này |
| `CONVERSATION_NOT_FOUND` | 404 | không có hội thoại, hoặc không tham gia |
| `ALREADY_GROUP_MEMBER` | 409 | thêm người đã ở trong nhóm |
| `GROUP_FULL` | 409 | nhóm đủ 50 người |
| `CANNOT_TARGET_SELF` | 422 | chia sẻ hoặc nhắn cho chính mình |
| `RATE_LIMITED` | 429 | gửi quá 20 tin trong 60 giây; kèm `Retry-After` |

50 người, 20 tin mỗi phút và 2000 ký tự là giá trị khởi tạo, đặt thành hằng số.

## Tình huống phải xử lý đúng

| Tình huống | Kết quả |
|---|---|
| Bị xóa khỏi nhóm hoặc rời nhóm | Mất quyền xem ngay ở request kế tiếp, trừ khi còn được chia sẻ trực tiếp hoặc qua nhóm khác |
| Thành viên từng chia sẻ cuộc họp cho nhóm rồi rời nhóm hoặc bị xóa | Lượt chia sẻ của người đó cho nhóm bị xóa |
| Chủ nhóm rời nhóm hoặc xóa tài khoản | Người vào nhóm sớm nhất thành chủ nhóm; không còn ai thì xóa nhóm |
| Chia sẻ cho nhóm mình không tham gia | 404 `GROUP_NOT_FOUND` |
| Người được thêm vào nhóm sau | Xem được các cuộc họp và tin nhắn cũ của nhóm. Hộp thoại Chia sẻ và Thêm thành viên đều nói rõ |
| Rời nhóm khi đã nhắn tin | Không đọc được hội thoại nhóm nữa; tin đã gửi vẫn còn trong nhóm |
| Xóa tài khoản | Xóa tin nhắn của người đó và các hội thoại hai người có họ |
| Xóa cuộc họp | Xóa lượt chia sẻ; thẻ trong chat thành "Không còn được chia sẻ" |
| Đang mở cuộc họp thì bị thu hồi | Lần tải kế tiếp nhận 404, web hiện trang "Không tìm thấy cuộc họp" |
| Chia sẻ khi cuộc họp đang xử lý | Cho phép; người xem thấy tiến độ, không có nút thao tác |

Thêm, xóa thành viên và chia sẻ cho nhóm đều khóa hàng `groups` trước. Khi xử lý nhiều nhóm thì khóa theo thứ tự `id`, để không khóa chéo nhau.

## Giao diện

```text
Biên bản   Cuộc họp   Nhóm   Tin nhắn (3)                    ⚙  Lan  Đăng xuất
```

| Nơi | Nội dung |
|---|---|
| `/groups`, `/groups/:groupId` | danh sách nhóm, tạo nhóm; thành viên, thêm bằng email, rời nhóm, xóa nhóm |
| Trang cuộc họp, chủ | nút "Chia sẻ" cạnh "Xuất biên bản"; hộp thoại chọn nhóm hoặc nhập email, danh sách đang chia sẻ, nút thu hồi |
| `/meetings` | hai mục "Của tôi" và "Được chia sẻ với tôi"; mục sau ghi tên người chia sẻ |
| Trang cuộc họp, người xem | dải "Được chia sẻ bởi Lan · Chỉ xem"; ẩn mọi nút sửa, xóa, chạy lại, chia sẻ, mục Lịch sử, nút "Xem bản AI gốc" và lựa chọn xuất "Bản AI gốc" |
| `/messages`, `/messages/:conversationId` | Đợt 2: danh sách hội thoại bên trái, khung chat bên phải; trên điện thoại là hai màn hình |

- Hộp thoại Chia sẻ có câu: "Người nhận xem được biên bản và nghe được bản ghi. Chỉ chia sẻ khi người tham gia đã đồng ý."
- Mục "Tin nhắn" chỉ hiện khi Đợt 2 xong.
- Chu kỳ hỏi: khung chat đang mở 3 giây, danh sách hội thoại 15 giây, dừng khi tab bị ẩn. Giá trị khởi tạo.
- Tin nhắn hiện dạng chữ thuần, không diễn giải HTML hay Markdown.

## Riêng tư

- `rules/privacy-security.md`: câu "Mọi truy vấn lọc theo `owner_id`" đổi thành "Mọi truy vấn cuộc họp đi qua `services/meetings/access.py`". Có test chặn phép so `owner_id` ở nơi khác.
- `docs/privacy/data-policy.md`: thêm nhóm, lượt chia sẻ, tin nhắn; ai thấy email của ai (thành viên cùng nhóm, hai người trong một hội thoại, chủ cuộc họp với người mình chia sẻ); tin nhắn không tự hết hạn; cách xóa.
- Lời xác nhận khi tải lên phải nói thêm rằng bản ghi có thể được chia sẻ. Giữ nguyên phần đầu "Tôi xác nhận đã có sự đồng ý", vì test và script tìm theo câu này.
- Log chỉ ghi ID.

**Giới hạn đã biết, chấp nhận ở bản này:**

- Thêm vào nhóm không cần người đó đồng ý; họ tự rời được.
- Ai biết email của bạn cũng nhắn được cho bạn; chưa có chặn người.
- Nhập một email cho biết email đó có tài khoản hay không. Trang đăng ký hiện cũng cho biết điều này.
- Thu hồi không lấy lại được file người nhận đã xuất.

## Kiểm thử bắt buộc

- **PRIV-18:** ma trận quyền ở trên, chạy với chủ, người được chia sẻ trực tiếp, người xem qua nhóm, người đã bị thu hồi, người đã rời nhóm, người lạ, người chưa đăng nhập. Danh sách API lấy từ route của ứng dụng (OpenAPI thiếu `POST /meetings/{id}/retry`): API cuộc họp mới mà chưa có trong ma trận thì test đỏ.
- **PRIV-19:** người ngoài hội thoại không đọc, không gửi, không đánh dấu được; nội dung tin không có trong log.
- PostgreSQL thật: hai người gửi cùng lúc không trùng `seq` và không sót tin; gửi lại cùng `client_message_id` chỉ có một tin; xóa tài khoản và cuộc họp không để sót hàng nào.
- Trình duyệt, API thật, hai tài khoản: chia sẻ, xem, thu hồi rồi mất quyền; nhắn tin và mở thẻ cuộc họp.

## Để người làm tự quyết

Tên component và cách chia file, câu chữ phụ, bố cục chi tiết, thứ tự commit trong một việc.
