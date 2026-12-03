# AD-018 · Container Compose thật chạy 4 process API (CI của #95, 2026-12-02)

Người ghi: C, ngày 2026-12-03.

Từ #90 (`6d6ae10`), `docker-compose.yml` đặt `API_WORKERS: 4` và `API_MAX_INFLIGHT: 20`. Các lượt đo 247 client của C (12-02, 12-03) chạy cùng lệnh uvicorn với Compose nhưng **ngoài** container, vì máy đo không có Docker daemon. Đến #95, chưa có kiểm tra nào thấy 4 process trong container.

#95 (B, việc 5) thêm vào `backend/scripts/smoke_compose.py` bước đếm process worker uvicorn **trong** container `api` (`scripts/count_api_workers.py`, đọc `/proc`, bỏ qua resource tracker), báo lỗi nếu khác `API_WORKERS`.

## Kết quả

- **Workflow:** `docker-images`, job `compose-smoke`, run [46921936494](https://github.com/TAINGUYENVAN0507/SE2026_Codex/actions/runs/46921936494), head `5ed18ab` (#95, nay trong `main` `1f7bd98`). Job xanh.
- **Bước smoke** ([`smoke-step.log`](smoke-step.log), chép nguyên văn, bỏ cột thời gian):

  ```
     -> API workers: 4/4 process.
  === SMOKE TEST THÀNH CÔNG: Toàn bộ quy trình End-to-End đã đạt ===
  ```

- Cùng lượt smoke: tạo tài khoản tổng hợp trong container, đăng nhập, upload, tìm kiếm theo tiêu đề canary, theo dõi job tới `succeeded`, kiểm metric trên `/metrics`, log của container `api`, `worker` không chứa tiêu đề canary, xuất biên bản, rồi xóa dữ liệu.

## Điều này chứng minh và không chứng minh

- **Có:** container `api` dựng từ `docker-compose.yml` thật sự chạy 4 process worker, đúng cấu hình đã dùng khi đo 247 client ngoài container.
- **Không:** đây không phải đo tải. Chưa có lượt 247 client nào chạy **vào** container Compose. Runner CI là máy dùng chung, khác máy đo 12 CPU; đo tải trên đó sẽ không so được với các số cũ.
