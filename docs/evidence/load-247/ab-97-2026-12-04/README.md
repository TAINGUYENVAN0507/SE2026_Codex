# A/B 247 client: trước và sau #97 (AD-018, 2026-12-04)

Người đo: C. Mục đích: ngày 12-04, 247 client trên `main` sau #97 có 2/6 lượt trên mốc 2,0 s ([`../compose-default-2026-12-04/`](../compose-default-2026-12-04/README.md)), sau 6/6 ngày 12-03. Kiểm xem do code hay do máy.

- **pre:** `main` `0dd3158` (trước #97, #98).
- **post:** cây gộp `main` + #97 + #98 mà C đã chạy gate trước khi merge (commit worktree `fa23436`, diff 0 dòng với `a704f48`).
- Mỗi bản chạy harness và app **từ worktree riêng của chính nó**, rồi chép kết quả vào đây ([`run.sh`](run.sh)). `env.json` ghi `git_commit` của từng worktree.
- Cấu hình: 4 process, `API_MAX_INFLIGHT=20`, 4 process sinh tải, `--search 4`, thư mục lưu tạm, pipeline fake, DB `loadab` tạo mới dùng chung cho 8 lượt, Postgres 16 cục bộ.
- Thứ tự `pre post post pre pre post post pre`, nghỉ 30 s, từ 10:34 đến 10:44 ([`run-log.txt`](run-log.txt)), ngay sau 12 lượt 40 client.

## Kết quả

| Lượt | Commit | p95 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) | Chờ admission trung bình (s) | Load lúc bắt đầu |
|---|---|---|---|---|---|---|
| pre-1 | `0dd3158` | 1,37 | 0,97 | 0,68 | 0,24 | 4,3 |
| post-2 | `fa23436` | 1,94 | 1,35 | 0,90 | 0,32 | 4,8 |
| post-3 | `fa23436` | 1,93 | 1,40 | 0,90 | 0,32 | 6,9 |
| pre-4 | `0dd3158` | **2,07** | 1,46 | 0,92 | 0,32 | 7,1 |
| pre-5 | `0dd3158` | **2,06** | 1,40 | 0,92 | 0,32 | 11,8 |
| post-6 | `fa23436` | 1,60 | 1,12 | 0,73 | 0,25 | 11,1 |
| post-7 | `fa23436` | 1,69 | 1,25 | 0,76 | 0,26 | 13,7 |
| pre-8 | `0dd3158` | 1,56 | 1,10 | 0,73 | 0,25 | 14,5 |

Cả 8 lượt: 0 lỗi, 0 kết quả tìm sai.

| Bản | p95 upload (s) | Trung bình | Đạt mốc 2,0 s |
|---|---|---|---|
| pre (trước #97) | 1,37 đến 2,07 | 1,77 | 2/4 |
| post (sau #97) | 1,60 đến 1,94 | 1,79 | 4/4 |

- Mỗi bản nhanh hơn ở 2 trên 4 cặp liền kề; trung bình chênh 0,02 s. **Không thấy khác biệt do #97.**
- Cả hai bản đều chậm hơn mọi lượt 4 process ngày 12-02 và 12-03 (1,05 đến 1,29 s). Load 1 phút lên tới 23 trong buổi đo.

## Giới hạn

4 lượt mỗi bản trên một máy dùng chung. Đủ để thấy #97 không gây ra mức chậm hôm nay; không đủ để đo một khác biệt nhỏ hơn khoảng 0,3 s.
