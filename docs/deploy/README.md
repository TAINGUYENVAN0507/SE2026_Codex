# Deploy và CI/CD

> Cập nhật 2026-12-14. Nơi chạy production: máy demo của nhóm (GPU NVIDIA), mở ra Internet qua
> Cloudflare Tunnel. Image phát hành trên GitHub Container Registry (GHCR).

## 1. Luồng CI/CD

```mermaid
flowchart LR
    PR[Pull request] --> CI
    subgraph CI["CI: chạy trên mỗi PR"]
        direction TB
        B[backend: ruff, pytest trên Postgres 16, release checks]
        F[frontend: lint, typecheck, vitest + coverage, build]
        P[pipeline + evaluation: pytest]
        C[contracts: test hợp đồng pipeline]
        E[e2e: Playwright, cả bản qua Nginx]
        D[docker-images, worker-image: hadolint, build, smoke]
        Q[codeql: quét bảo mật Python, TypeScript]
        S1[cd/staging: build tại chỗ + smoke deploy]
    end
    CI -->|xanh, tự review, merge| M[main]
    M --> PUB[cd/publish: đẩy 4 image lên GHCR<br/>tag sha-xxxxxxx và latest]
    PUB --> STG[cd/staging: dựng từ image GHCR<br/>smoke test qua Nginx]
    T[git tag v1.2.3] --> PUB2[cd/publish: tag v1.2.3] --> STG2[cd/staging] --> REL[cd/release: GitHub Release]
    STG -.->|scripts/deploy.sh up TAG| PROD[(Máy demo<br/>production)]
    REL -.-> PROD
    PROD --> TUN[Cloudflare Tunnel<br/>https://….trycloudflare.com]
```

| Workflow | Khi nào chạy | Làm gì |
|---|---|---|
| `backend.yml` | PR, push main (đổi `backend/`) | ruff, format, OpenAPI khớp code, pytest trên Postgres 16 thật, release checks |
| `frontend.yml` | PR, push main (đổi `frontend/`) | `schema.d.ts` đồng bộ OpenAPI, eslint, prettier, tsc, vitest + coverage, vite build |
| `pipeline.yml`, `evaluation.yml` | PR, push main | ruff, pytest pipeline AI (bỏ test cần model), bộ đánh giá, kiểm manifest dữ liệu |
| `contracts.yml` | PR, push main | test hợp đồng dữ liệu giữa backend và pipeline |
| `e2e.yml`, `web-container-e2e.yml` | PR, push main | Playwright chạy luồng người dùng, cả qua image Nginx |
| `docker-images.yml`, `worker-image.yml` | PR, push main (đổi Dockerfile, lock) | hadolint, build, smoke test container |
| `codeql.yml` | PR, push main, thứ Hai hằng tuần | quét lỗ hổng bảo mật (SAST), kết quả ở tab Security |
| `cd.yml` | push main, tag `v*`, PR đổi file deploy | publish + inference-image → staging → release (mục 2) |
| Dependabot | hằng tháng, cảnh báo bảo mật thì ngay | PR cập nhật GitHub Actions, Docker, npm, uv |

## 2. CD: `.github/workflows/cd.yml`

1. **publish** (push main hoặc tag): build và đẩy 4 image lên GHCR.
   - `ghcr.io/tainguyenvan0507/se2026_codex-api`
   - `…-web` (React build + Nginx)
   - `…-worker-cpu`, `…-worker-cuda` (pipeline AI; model không nằm trong image)
   - Tag: `sha-<7 ký tự commit>` mọi lần, `latest` cho main, `v1.2.3` khi gắn tag.
   - **inference-image** chạy song song: build image suy luận cho GPU thuê
     (`…-inference`, Whisper có sẵn), smoke test trên CPU bằng `infra/docker/smoke_inference.sh`
     rồi mới đẩy, cùng quy tắc tag; đẩy thêm lên Docker Hub nếu repo có `DOCKERHUB_USERNAME` và
     `DOCKERHUB_TOKEN` ([vast.md](vast.md)). Trên PR đổi file deploy: chỉ build và smoke test.
2. **staging**: dựng cả hệ thống bằng `docker-compose.prod.yml` từ **đúng image vừa đẩy**, chạy
   `scripts/deploy_smoke.sh` qua Nginx: trang web, `/health`, tạo tài khoản, đăng nhập, tải audio,
   chờ xử lý xong, đọc transcript, xuất biên bản, xóa cuộc họp. Runner không có GPU nên worker
   dùng pipeline giả; pipeline thật được kiểm ở `pipeline.yml` và khi deploy lên máy demo.
   Trên PR đổi file deploy, staging build image tại chỗ (không đẩy) để kiểm trước khi merge.
3. **release** (chỉ tag `v*`): tạo GitHub Release, ghi tên image và lệnh deploy, đính kèm
   `docker-compose.prod.yml`, `docker-compose.gpu.yml`, `scripts/deploy.sh`.

Phát hành một phiên bản:

```bash
git switch main && git pull
git tag -a v1.0.0 -m "Bản demo cuối kỳ"
git push origin v1.0.0        # cd.yml: publish → staging → release
```

## 3. Deploy lên máy demo

Cần: Docker, `openssl`, `.env` ở gốc repo cho LLM (xem `.env.example`; key nhập tay, không
commit). Không cần clone đủ repo: chỉ cần 3 file đính kèm ở GitHub Release.

```bash
scripts/deploy.sh init                      # lần đầu: sinh .env.deploy (JWT_SECRET, mật khẩu DB)
HF_HUB_DIR=~/.cache/huggingface/hub scripts/deploy.sh up v1.0.0
scripts/deploy.sh user ban@example.com "Tên" # tạo tài khoản, nhập mật khẩu
scripts/deploy_smoke.sh                     # tùy chọn: kiểm bản vừa deploy (tạo 1 tài khoản smoke-*)
# mở http://127.0.0.1:8080
```

- `HF_HUB_DIR` trỏ vào cache model sẵn có trên máy (không tải lại ~2 GB). Bỏ trống thì worker tải
  vào volume `models` lần đầu, khi đó cần `HF_TOKEN` (pyannote là model gated).
- `.env` cần `LLM_PROVIDER=gemini` và `GEMINI_API_KEY` để có tóm tắt.
- **Cập nhật**: `scripts/deploy.sh up <tag mới>`. **Quay về bản cũ**: `scripts/deploy.sh up <tag cũ>`.
  Migration DB chạy tự động khi API khởi động; quay về bản cũ hơn migration hiện tại thì phải
  khôi phục DB, nên chỉ quay về trong cùng mức migration.
- `scripts/deploy.sh status`, `logs [api|worker|web|db|tunnel]`, `down` (dữ liệu giữ trong volume).

### Chạy AI trên GPU

Image `worker-cuda` cần NVIDIA Container Toolkit trên máy (một lần, cần sudo; hướng dẫn gốc:
https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html):

```bash
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
  | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
  | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
  | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker && sudo systemctl restart docker
docker run --rm --gpus all ubuntu nvidia-smi    # thấy GPU là được
```

Sau đó thêm `WORKER_VARIANT=cuda` vào `.env.deploy` rồi `scripts/deploy.sh up <tag>`. Chưa cài
toolkit thì worker chạy CPU: 1 phút audio mất khoảng 2 phút xử lý, so với cuộc họp 60 phút
mất khoảng 10 phút trên GTX 1650 Ti (`evaluation/performance/results/`).

### Dùng GPU thuê

Máy demo không có GPU mạnh: thuê một máy GPU chỉ để chạy Whisper và pyannote, còn web, database và dữ
liệu vẫn ở máy demo. Máy thuê tắt thì worker tự chạy model tại chỗ. Workflow `cd` đẩy sẵn image
`ghcr.io/tainguyenvan0507/se2026_codex-inference` sau smoke test; `scripts/vast_template.sh` tạo
template vast.ai. Hướng dẫn: [vast.md](vast.md).

### Mở ra Internet

```bash
scripts/deploy.sh tunnel        # in ra https://<ngẫu nhiên>.trycloudflare.com
scripts/deploy.sh tunnel-stop   # đóng
```

Hệ thống demo chạy bằng `scripts/demo_local.sh` (dùng GPU, không cần image) có lệnh riêng:

```bash
scripts/demo_local.sh start --public   # bật hệ thống và in ra địa chỉ https
scripts/demo_local.sh tunnel-stop      # đóng địa chỉ, hệ thống vẫn chạy
```

Lệnh này dùng bản build của giao diện và khóa ký phiên đăng nhập sinh riêng cho máy
(`.demo/jwt_secret`), không dùng khóa mẫu trong repo. Đo ngày 2026-12-26 trên laptop của C: file 62
giây tải lên qua địa chỉ công khai có biên bản sau 19 giây.

- Cloudflare quick tunnel: miễn phí, không cần tài khoản, không mở cổng router. Kết nối từ máy đi
  ra ngoài; web chỉ nghe ở `127.0.0.1`, Postgres và API không mở cổng ra host.
- Lệnh chờ tới khi URL trả lời được (đo trên máy demo: 39–111 giây, có lúc lâu hơn do DNS).
  Mở tunnel trước giờ demo vài phút.
- URL đổi mỗi lần mở tunnel và chỉ sống khi máy bật. Cần URL cố định thì tạo named tunnel trong
  tài khoản Cloudflare (ngoài phạm vi demo).
- Cloudflare giới hạn request 100 MB: file ghi âm lớn hơn tải lên qua URL công khai sẽ lỗi 413,
  tải qua `http://127.0.0.1:8080` thì giới hạn là 200 MB của hệ thống.
- Ai có URL đều tự đăng ký được và dùng GPU, lượt Gemini của máy demo: đóng tunnel sau demo. Muốn
  chỉ người được cấp tài khoản mới vào, thêm `ALLOW_REGISTRATION=false` vào `.env.deploy` rồi chạy
  lại `scripts/deploy.sh up <tag>`; tạo tài khoản bằng `scripts/deploy.sh user`.

## 4. Cấu hình production khác bản dev

| | Dev (`docker-compose.yml`, `demo_local.sh`) | Production (`docker-compose.prod.yml`) |
|---|---|---|
| Image | build tại chỗ | kéo từ GHCR theo tag, đã qua staging |
| `ENVIRONMENT` | development | production: cookie `Secure`, từ chối `JWT_SECRET` mặc định hoặc < 32 ký tự |
| Secret | giá trị mẫu | `JWT_SECRET`, `POSTGRES_PASSWORD` ngẫu nhiên trong `.env.deploy` (quyền 600, không commit) |
| Cổng | API 8000, Postgres, web 80 ra mọi địa chỉ | chỉ web ở `127.0.0.1:8080`; ra ngoài qua tunnel |
| Worker | pipeline giả | pipeline AI thật, CPU hoặc GPU |

## 5. Lần đầu publish

Package GHCR mới tạo có thể ở chế độ private. Nếu `deploy.sh up` báo `unauthorized` khi kéo
image: vào GitHub → Packages của tài khoản → từng package `se2026_codex-*` → Package settings →
Change visibility → Public (repo đã public), hoặc đăng nhập:
`gh auth token | docker login ghcr.io -u <user> --password-stdin` (token cần quyền `read:packages`).
