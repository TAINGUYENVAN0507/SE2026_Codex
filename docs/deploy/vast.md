# Chạy model trên GPU thuê (vast.ai)

Máy nhà giữ toàn bộ hệ thống và dữ liệu: web, API, database, worker. Máy thuê chỉ chạy model:
nhận audio, trả transcript và lượt nói, không lưu gì. Trả máy thì không mất dữ liệu.

```mermaid
flowchart LR
    subgraph HOME[Máy nhà]
        WEB[Web, API, Postgres] --> W[Worker]
        W -.->|server lỗi hoặc tắt| L[Model trên máy nhà]
    end
    W -->|audio WAV, HTTPS + token| T[Cloudflare Tunnel]
    subgraph VAST[Máy thuê]
        T --> S[Server suy luận<br/>Whisper, pyannote]
    end
    S -->|transcript, lượt nói| W
```

Tóm tắt vẫn gọi Gemini từ máy nhà. Không cần GPU thuê thì bỏ qua tài liệu này: hệ thống chạy model
trên máy nhà như cũ.

## 1. Chuẩn bị một lần

**Token.** Tạo một chuỗi ngẫu nhiên dùng cho cả hai phía:

```bash
openssl rand -hex 32
```

**Biến môi trường trên vast.ai.** Vào https://cloud.vast.ai/account/, mục *Environment Variables*,
thêm hai biến rồi bấm *Save Edits*. Vast đưa chúng vào mọi instance của tài khoản, nên template
không phải chứa secret.

| Biến | Giá trị |
|---|---|
| `INFERENCE_TOKEN` | chuỗi vừa tạo |
| `HF_TOKEN` | token Hugging Face đã đồng ý điều kiện của `pyannote/speaker-diarization-community-1` |

**Image.** Workflow `cd` build image, chạy smoke test trên CPU
([`infra/docker/smoke_inference.sh`](../../infra/docker/smoke_inference.sh)) rồi đẩy lên registry mỗi
lần merge vào `main`. Image công khai được vì không có secret và không có pyannote (model gated, tải
lúc khởi động bằng `HF_TOKEN`). Gipformer (CC BY-NC 4.0) cũng được tải lúc khởi động, khoảng 75 MB,
không cần token.

| Registry | Image | Cần làm một lần |
|---|---|---|
| GHCR | `ghcr.io/tainguyenvan0507/se2026_codex-inference:latest` | Không cần: package công khai như repo, tải được không cần đăng nhập (đã kiểm 2026-12-20). Nếu vast báo không tải được: *Packages* → `se2026_codex-inference` → *Package settings* → *Change visibility* → Public |
| Docker Hub | `docker.io/<user>/meeting-inference:latest` | Trong repo GitHub, *Settings → Secrets and variables → Actions*: biến `DOCKERHUB_USERNAME` và secret `DOCKERHUB_TOKEN` (access token *Read & Write* tạo ở Docker Hub). Thiếu hai giá trị này thì workflow bỏ qua Docker Hub |

Mỗi lần đẩy có thêm tag `sha-<7 ký tự commit>`; bản phát hành `v*` có tag cùng tên. Tự build trên máy:

```bash
docker build -f infra/docker/inference.Dockerfile -t meeting-inference .
infra/docker/smoke_inference.sh meeting-inference     # khoảng 1 phút, không cần GPU
```

**Template.** Cài CLI của vast.ai và đăng nhập trên máy bạn (API key lấy ở
https://cloud.vast.ai/manage-keys/; script không đọc hay in key), rồi tạo template:

```bash
pip install vastai
vastai set api-key <key>
scripts/vast_template.sh ghcr.io/tainguyenvan0507/se2026_codex-inference:latest
scripts/vast_template.sh --dry-run <image>     # chỉ in lệnh, không gọi vast.ai
```

Script tạo template riêng tư với các giá trị dưới đây. Tạo bằng web
(https://cloud.vast.ai/templates/) thì điền tay đúng các giá trị này.

| Mục | Giá trị |
|---|---|
| Image | image ở trên |
| Docker options | `-e TUNNEL=1` |
| Launch mode | **docker ENTRYPOINT**. Chế độ SSH và Jupyter bỏ qua entrypoint của image nên server không chạy. Tạo bằng script xong vẫn nên mở template trên web kiểm lại mục này |
| Disk | 40 GB (`VAST_DISK_GB`; không đổi được sau khi thuê) |
| Bộ lọc máy | 1 GPU từ 8 GB, `cuda_vers>=12.6`, bỏ RTX 50xx, chỉ trung tâm dữ liệu (`VAST_DATACENTER_ONLY=0` để bỏ điều kiện này) |
| Hiển thị | riêng tư |

**Tự nối.** Đặt `INFERENCE_TOKEN` vào `.env` ở máy nhà, cùng giá trị với trên vast. Máy nhà đã chạy
`vastai set api-key` thì `scripts/demo_local.sh start` mở thêm một tiến trình nền
([`scripts/vast_watch.py`](../../scripts/vast_watch.py)) tìm máy đang thuê, nên không phải chép địa
chỉ mỗi lần.

## 2. Mỗi lần cần GPU

Đã bật tự nối thì chỉ cần thuê máy từ template (bước 1). Khi model trên máy thuê nạp xong, hệ thống
đang chạy tự chuyển sang trong khoảng 30 giây, không phải bật lại. `scripts/demo_local.sh status` cho
biết AI đang chạy ở đâu. Dùng xong thì **Destroy** instance (bước 5): hệ thống tự về máy nhà.

Bước 2 đến 4 chỉ dành cho máy không cài `vastai`, hoặc bản Docker production.

1. Chọn template, bấm *Create & Use*, chọn máy rồi bấm *Rent*. Điều kiện của máy:
   - 1 GPU NVIDIA từ 8 GB VRAM, CUDA 12.6 trở lên.
   - Không chọn RTX 50xx: torch trong image dùng CUDA 12.6, chưa hỗ trợ dòng này.
   - Ưu tiên nhãn **Secure Cloud** (mục 4).
2. Mở *View Logs* của instance, chờ dòng `INFERENCE_URL=https://….trycloudflare.com`.
3. Chép dòng đó vào `.env` ở máy nhà, cùng `INFERENCE_TOKEN`.
4. Kiểm tra, rồi khởi động lại hệ thống để worker đọc `.env` mới:

   ```bash
   scripts/demo_local.sh check     # cần thấy: Server suy luận: sẵn sàng
   scripts/demo_local.sh stop && scripts/demo_local.sh start
   ```

   Bản Docker production: `scripts/deploy.sh up <tag>`.
5. Dùng xong thì **Destroy** instance. *Stop* vẫn bị tính tiền ổ đĩa.

Tự nối chỉ nhận máy chạy image `se2026_codex-inference` hoặc `meeting-inference`; địa chỉ đặt tay
trong `INFERENCE_URL` được ưu tiên. URL đổi mỗi lần thuê máy hoặc khởi động lại instance. Trả máy rồi mà quên xóa `INFERENCE_URL` thì hệ
thống vẫn chạy: worker không gọi được server sẽ tự dùng model trên máy nhà.

## 3. Biết model chạy ở đâu

- Tên model lưu cùng transcript có tiền tố `remote:` khi chạy trên máy thuê. Có thêm
  `+gipformer…` nghĩa là Gipformer đã sửa từ cho Whisper ([ADR-0005](../adr/0005-dual-asr.md));
  không có nghĩa là lần đó chỉ dùng Whisper.
- Worker ghi log `inference_fallback` kèm `error_code` mỗi khi phải quay về máy nhà:

| `error_code` | Nguyên nhân thường gặp |
|---|---|
| `CONFIG_INVALID` | thiếu `INFERENCE_TOKEN`, hoặc `INFERENCE_URL` sai dạng, không phải https |
| `CONNECTION_FAILED`, `HTTP_530` | instance đã tắt, URL cũ |
| `HTTP_401` | `INFERENCE_TOKEN` hai bên khác nhau |
| `HTTP_413` | audio dài quá giới hạn 100 MB của Cloudflare, khoảng 52 phút |
| `HTTP_503` | server đang nạp model, hoặc một model không nạp được |
| `TIMEOUT` | quá `INFERENCE_TIMEOUT_SEC` (mặc định 900 giây), hoặc kết nối im lặng quá 90 giây |
| `OUT_OF_MEMORY` | GPU thuê thiếu VRAM |
| `INVALID_RESPONSE` | URL trỏ nhầm tới dịch vụ khác |

Cuộc họp dài hơn khoảng 52 phút vì vậy luôn chạy trên máy nhà.

## 4. Quyền riêng tư

- Audio đi qua HTTPS, server xóa file tạm ngay khi xử lý xong. Instance bị dừng
  đúng lúc đang xử lý thì file tạm còn tới lần khởi động sau, nên dùng xong hãy **Destroy**. Log chỉ có kích thước, thời gian và mã
  lỗi. `INFERENCE_URL` dạng `http://` ra ngoài mạng nội bộ bị từ chối.
- Chủ máy thuê về kỹ thuật vẫn đọc được dữ liệu đang xử lý trên máy của họ. Vast khuyên dùng trung tâm
  dữ liệu đã xác minh cho dữ liệu nhạy cảm
  ([tài liệu](https://docs.vast.ai/guides/instances/manage-instances.md)). Cuộc họp thật thì chỉ chọn
  Secure Cloud và cần người tham gia đồng ý.
- Lộ token thì tạo token mới, sửa ở vast.ai và `.env`, rồi khởi động lại instance.

## 5. Chạy server trên máy có GPU khác

Không cần vast.ai: máy nào có GPU NVIDIA cũng chạy được server.

```bash
cd pipeline
uv sync --extra asr --extra diarize-gpu --extra inference-server
INFERENCE_TOKEN=... HF_TOKEN=... uv run python -m meeting_pipeline serve-inference --port 8100
```

Cùng mạng LAN thì đặt `INFERENCE_URL=http://<ip>:8100`, không bị giới hạn 100 MB.
