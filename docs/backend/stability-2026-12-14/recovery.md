# Vận hành và phục hồi backend

## Trước khi triển khai

1. Kiểm tra đúng SHA của PR và các job `test`, `release`, `check-contracts`, `scan` cùng các kiểm tra liên quan trên PR. Dừng nếu có lỗi hoặc thiếu bằng chứng tải theo [ma trận](matrix.csv).
2. Dùng PostgreSQL và volume riêng cho thử nghiệm. Với dữ liệu thật, tạo bản sao nhất quán của DB và kho tệp trong thời gian ngừng ghi, kiểm soát truy cập và thử khôi phục trên môi trường cách ly. Không đưa bản sao vào Git, log hoặc artifact công khai.
3. Kiểm tra `/ready`, worker, kết nối trống và dung lượng đĩa. Chạy thử tạo, đọc trạng thái, xuất và xóa bằng mẫu tổng hợp. Kiểm tra LLM theo đúng cấu hình của worker và API.

## Khi gián đoạn

| Dấu hiệu | Xử lý | Xác nhận phục hồi |
|---|---|---|
| Mất phản hồi sau khi tải hoặc yêu cầu chạy lại | Gửi lại cùng nội dung, cùng tài khoản và cùng Idempotency-Key trong thời hạn 24 giờ. Nếu 409, đọc trạng thái job và chờ. Nếu 422 do đổi nội dung, kiểm tra yêu cầu ban đầu. | Cùng ID cuộc họp hoặc job, không có hai job hoạt động trên cùng cuộc họp. |
| Key cũ kẹt ở processing | Đối chiếu thời điểm tạo, giao dịch và trạng thái cuộc họp trước khi thử lại. Bản mới ghi key và kết quả cùng giao dịch. Bản ghi cũ vẫn áp dụng TTL. Không xóa hàng loạt key hay gửi lại mù sau TTL. | Đã xác định kết quả cũ hoặc xác nhận chưa tạo trước khi tạo yêu cầu mới. |
| DB mất kết nối khi xác nhận COMMIT | Khôi phục DB, kiểm tra ID và key trước khi xử lý kho tệp. Nếu không xác minh được giao dịch, dịch vụ có thể giữ tệp. Đối chiếu DB, kho tệp và hàng đợi dọn dẹp trước khi xóa. | Cuộc họp đã ghi vẫn đọc được âm thanh. Không còn tệp chưa đối chiếu. |
| Xóa tài khoản trả 500 do lỗi kho tệp | Khắc phục quyền truy cập, ổ đĩa hoặc mount rồi gửi lại DELETE cho cùng tài khoản. Các lô đã xóa không tự khôi phục. | Đã xóa hết cuộc họp, tệp, job, key của chủ sở hữu. Dữ liệu tài khoản khác giữ nguyên. |
| Tóm tắt bị khóa | Kiểm tra giao dịch giữ khóa. Đợi worker chuyển từ retry_scheduled sang lần thử tiếp theo. Không tạo job trùng. | Trạng thái succeeded, hết mã lỗi và transcript đã sửa còn nguyên. |
| Tải lên chậm, 503 hoặc hết kết nối | Giảm tải đầu vào, tách máy sinh tải, theo dõi p95, thời gian xếp hàng, ffprobe, CPU, dung lượng và kết nối. Giữ ngân sách kết nối khi đổi số worker. | Đo lại đủ tải và đối chiếu số phản hồi, kết quả tìm kiếm, p95, số lần restart. |

Nếu cần quay lại phiên bản cũ, dừng nhận yêu cầu ghi, đợi job kết thúc hoặc xác nhận trạng thái có thể tiếp tục, sau đó triển khai lại cặp image đã kiểm chứng. Đợt này không thay schema. Không tự động khôi phục bản sao cũ lên DB đang dùng vì có thể làm mất sửa đổi hoặc đưa dữ liệu đã xóa trở lại. Chỉ ghi mã lỗi, số lượng, thời gian và ID cần thiết trong hệ thống log được kiểm soát.

## Kiểm chứng trên máy thử

Dùng checkout sạch, Docker Compose có hỗ trợ `!override`, uv, Node 24 và các cổng loopback 18093, 18094, 55494 còn trống. Chạy từ gốc repo trên Linux.

```sh
export LOAD_API_IMAGE=release-api:local LOAD_WEB_IMAGE=release-web:local
docker build -f infra/docker/api.Dockerfile -t "$LOAD_API_IMAGE" .
docker build -f infra/docker/web.Dockerfile -t "$LOAD_WEB_IMAGE" .
(cd frontend && npm ci --legacy-peer-deps && npx playwright install --with-deps chromium)
cd backend
uv sync --locked
uv run --locked python -m scripts.release_checks
uv run --locked python -m scripts.release_soak
```

Chạy riêng một hoặc nhiều ca bằng `--case restore --case retry`. Chín ca mặc định dùng pipeline giả lập và project tạm. Không chạy song song các lệnh dùng cùng cổng. Script dọn volume do nó tạo khi thoát bình thường hoặc gặp ngoại lệ. Nếu máy bị ngắt, kiểm tra đúng nhãn project trước khi dọn. Không dùng lệnh dọn toàn bộ Docker.

Kiểm tra migration riêng bằng `uv run --locked python -m scripts.release_migrations` với DATABASE_URL dùng driver `postgresql+psycopg` trên máy PostgreSQL tạm được phép tạo DB. Công cụ tạo hai DB có tên ngẫu nhiên, nâng và hạ bản sao rồi xóa hai DB thử.
