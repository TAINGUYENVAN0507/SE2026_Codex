# 247 client trước và sau #86 xen kẽ, 2 process (AD-018, BE-10, 2026-11-30)

Người đo: C. Chạy thêm sau khi 8 lượt 1 và 2 process trên `main` đều trượt mốc ([`../default-2026-11-30/README.md`](../default-2026-11-30/README.md)).

| Tên | Bản app | Ghi trong `env.json` |
|---|---|---|
| `pre86` | `main` `14e7637` (sau #85; trước #86, #87), cùng `backend/app` đạt 4/4 ở 2 process ngày 11-28 | `14e7637` |
| `main` | `main` `e9e8816` (sau #86, #87) | `0c9687c`: `main` cộng hai commit test của C |

- #86 không đổi đường upload: nó đổi `POST /jobs`, `GET /audio`, persister và worker, thêm `httpx2` vào nhóm `dev`. Harness (`backend/scripts`) giống hệt ở hai bản.
- **Cấu hình:** 2 process API, `API_MAX_INFLIGHT` 40, 4 process sinh tải, `--search 4`, thư mục lưu tạm, pipeline fake, DB `load247` tạo mới trước lượt đầu.
- `pre86` chạy trong worktree tạm với `--out` tương đối rồi chép về đây.
- **Thứ tự:** ABBA ABBA, 8 lượt, nghỉ 30 s ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)), từ 12:52 đến 13:01, ngay sau 8 lượt ở `../default-2026-11-30/`.

## Kết quả

| Lượt | Bản | p95 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) | Load lúc bắt đầu |
|---|---|---|---|---|---|
| 1 | pre86 | 2,80 | 1,48 | 1,11 | 3,1 |
| 2 | main | 3,04 | 1,43 | 1,09 | 6,2 |
| 3 | main | 2,80 | 1,44 | 1,07 | 6,0 |
| 4 | pre86 | 2,73 | 1,38 | 0,99 | 6,7 |
| 5 | pre86 | 2,79 | 1,43 | 1,02 | 6,6 |
| 6 | main | 2,78 | 1,42 | 1,01 | 6,2 |
| 7 | main | 3,04 | 1,63 | 1,15 | 9,9 |
| 8 | pre86 | 2,70 | 1,36 | 1,01 | 11,7 |

Cả 8 lượt: 0 lỗi, 0 kết quả tìm sai, 0 dòng có query string.

| Bản | p95 upload (s) | Trung bình | Đạt mốc 2,0 s |
|---|---|---|---|
| pre86 | 2,70 đến 2,80 | 2,75 | 0/4 |
| main | 2,78 đến 3,04 | 2,92 | 0/4 |

- **Bản trước #86 cũng trượt cả 4 lượt**, dù ngày 11-28 cùng `backend/app` đạt 4/4. Phần chậm chung (khoảng 1 s so với 11-28) không do #86.
- `main` chậm hơn ở 3/4 cặp, trung bình 0,16 s. Hai khoảng chồng nhau một phần; 4 lượt mỗi bản không đủ để kết luận #86 làm chậm thêm.
- **40 client cùng buổi không chậm** (6/6, 0,49 đến 0,63 s, [`../../vt-018/load-40-2026-11-30/README.md`](../../vt-018/load-40-2026-11-30/README.md)), nên máy không chậm đều. Khác biệt C biết so với 11-28: cluster Postgres riêng được tạo lại hôm nay. C chưa kiểm giả thuyết đó; nguyên nhân chưa rõ.

## Giới hạn

Một máy dùng chung, pipeline fake, Postgres chung máy, mỗi bản 4 lượt.
