# Frontend

React SPA của Vietnamese Meeting Minutes Assistant. Owner: member A.

Đợt 06/11: [dẫn chứng FE-18](../docs/frontend/FE-18.md),
[xóa và hạn audio FE-19](../docs/frontend/FE-19.md),
[tiến độ FE-20](../docs/frontend/FE-20.md). Các chức năng thật gọi API;
chế độ MSW phục vụ xem thử và test component, không thay E2E stack thật.

Kiểm thử trình duyệt trên stack thật: xem [FE-17](../docs/frontend/FE-17.md).
Chạy `npm run e2e` sau khi cấu hình database E2E và mật khẩu demo theo tài liệu.
Ảnh mới, checklist và kịch bản demo 5 phút: [UX checklist](../docs/demo/ux-checklist.md).

## Trạng thái

Giao diện graphite/cam được triển khai từ bộ ảnh đã duyệt, gồm:

- `/login` và `/register` dùng khung xác thực chung, có cột sóng trang trí trên desktop và form gọn trên điện thoại.
- `/meetings`
- `/meetings/new`
- `/meetings/sprint-42`: cuộc họp mẫu đầy đủ để thử player và chỉnh sửa.
- `/meetings/:meetingId`: chi tiết cuộc họp từ API.
- `/meetings/:meetingId/processing`: theo dõi sáu bước xử lý, tách khỏi trang đọc transcript.
- `/settings`: thông tin tài khoản và xóa tài khoản. Contract trên main đã có `DELETE /auth/me`; E2E dùng user tổng hợp riêng kiểm xóa thật, cookie/phiên cũ vô hiệu, đăng nhập lại thất bại và user khác không bị ảnh hưởng.

`/meetings/sprint-42` vẫn là trang mẫu trong React Context. Danh sách,
upload và transcript của các cuộc họp khác dùng API. Khi chạy dev, MSW bật
mặc định và trả fixture từ `contracts/fixtures/api/`; đặt `VITE_API_MOCK=0`
để gọi backend thật. Bản mock không lưu file audio lên server. Đăng nhập gọi
API auth; cookie phiên do backend đặt, không lưu token/mật khẩu vào Web Storage.

Đã có tìm kiếm/lọc meeting và transcript, player mô phỏng hoặc nghe audio trên máy,
sửa transcript và speaker của segment, xem bản gốc, sửa tổng quan, quản lý công việc,
menu tải TXT/MD/JSON/PDF theo bản hiện tại hoặc bản AI gốc, upload preview và recorder có consent.
Waveform hiện là minh họa, không phân tích từ audio. Transcript mẫu không tự khớp
với file người dùng chọn. Với cuộc họp API, router export đã đọc DB và gọi module
JSON schema 1.1/TXT/Markdown/PDF; E2E kiểm download và evidence khớp UI. MSW vẫn chỉ trả file mẫu.

API client có type sinh từ `contracts/openapi.json`; MSW đọc fixture chung trong
`contracts/fixtures/api/`. Danh sách poll mỗi 5 giây khi còn cuộc họp đang chờ
hoặc xử lý; transcript pending cũng được lấy lại. Upload dùng XHR với tiến độ,
hủy và Idempotency-Key. `useJobQuery` và `JobStatusCard` đã gắn vào trang chi tiết
API và trang tiến độ riêng. Trang upload lấy giới hạn và đuôi file từ `GET /config`;
khi chưa tải được cấu hình, khóa chọn file và có nút thử lại. Khóa nguồn, metadata
và ghi âm trong lúc upload; hủy bằng bàn phím có thông báo trạng thái.
Tùy chọn số người nói đang disable vì chưa được xử lý.

## Thử giao diện

Mở `/meetings/sprint-42` để xem màn hình chính. Có thể tua và chạy mô phỏng;
chọn audio trên máy để nghe file thật. Tạo cuộc họp mới gửi file tới API; ở chế
độ MSW, phản hồi được mô phỏng bằng fixture và không tạo transcript từ file đó.

Recorder chỉ xin quyền micro khi bấm bắt đầu sau consent; dừng track khi dừng ghi
hoặc rời trang. Cần localhost/HTTPS và trình duyệt hỗ trợ MediaRecorder. File WebM
thiếu duration sử dụng thời gian đo trong phiên ghi âm làm fallback.
Logic ghi âm nằm trong `src/features/audio/useRecorder.ts`, có test giả lập quyền
micro, hủy và cleanup. Các cuộc họp API dùng endpoint cho chỉnh sửa segment,
tóm tắt và công việc; cuộc họp `sprint-42` vẫn là bản demo cục bộ.

## Chạy local

Yêu cầu Node.js 24 và npm. Đã kiểm tra trên clone sạch với Node v24.13.0, npm 11.6.2.
Chạy các lệnh sau trong thư mục `frontend/`.

```bash
npm ci
npm run dev
```

Nếu PowerShell chặn `npm.ps1`/`npx.ps1`, dùng `npm.cmd`/`npx.cmd` thay
`npm`/`npx` trong các lệnh dưới đây.
Để dùng backend thật, chạy PostgreSQL và API theo `backend/README.md`, rồi chạy:

```powershell
$env:VITE_API_MOCK = '0'
npm run dev
```

Proxy `/api` mặc định trỏ tới `http://localhost:8000`; đổi bằng
`VITE_API_PROXY_TARGET` nếu API chạy cổng khác. Mở frontend qua `localhost` để
request API và cookie cùng origin. Không đặt token, mật khẩu hoặc secret vào biến `VITE_*`.
MSW dùng tài khoản giả `user@example.com` / `demo-password`; phiên mock chỉ tồn tại
trong bộ nhớ service worker. Backend thật dùng tài khoản tự đăng ký ở `/register`
(`ALLOW_REGISTRATION=false` thì chỉ dùng được tài khoản do quản trị viên tạo).

Với PostgreSQL từ `docker-compose.yml` hiện tại, môi trường backend cần
`DATABASE_URL=postgresql+psycopg://postgres:postgrespassword@localhost:5432/meeting_assistant`
(thông tin dev trong Compose). Chạy `uv run alembic upgrade head` trước lần đầu.
Tạo tài khoản bằng `uv run python -m app.scripts.create_user --email <email> --name <tên>`;
CLI hỏi mật khẩu, không đưa mật khẩu vào tham số dòng lệnh.
Nếu seed dữ liệu mẫu, cung cấp `SEED_DEMO_PASSWORD` trong môi trường backend,
chạy `uv run python -m app.scripts.seed`, rồi bỏ biến đó. Seed tạo ba tài khoản cùng
mật khẩu đó: `demo@meeting.local` (chủ cuộc họp và nhóm), `lan@meeting.local`,
`minh@meeting.local` (người xem qua nhóm), kèm vài tin nhắn. Nếu máy có biến `DEBUG=release`, đặt `DEBUG=false` trong
terminal chạy backend vì cấu hình này yêu cầu boolean.

Đăng xuất xóa query cache và dữ liệu xem thử trong bộ nhớ. Tab Lịch sử hỗ trợ
lọc và phân trang, lấy edit event từ backend thật; E2E kiểm đúng các event vừa sửa.
Trang có thông báo mất mạng và lỗi giao diện an toàn.
Font Inter Variable được self-host tại `public/fonts/InterVariable.woff2`, kèm giấy phép OFL trong `Inter-LICENSE.txt`.

## Kiểm tra

```bash
npm run lint
npm run format:check
npm run typecheck
npm test
npm run test:coverage
npm run build
```

CI chạy lint, format, typecheck, test có coverage và build ở trên cho pull request thay đổi `frontend/`, push lên
`main`/`vantuong` có thay đổi frontend/workflow, hoặc khi chạy thủ công.
Node.js được thống nhất ở bản 24 qua `.nvmrc` và workflow.

FE-01 có smoke test cho các route, redirect và bộ provider trong
`src/app/scaffold.test.tsx`. Checklist và trạng thái nghiệm thu:
[docs/frontend/FE-01.md](../docs/frontend/FE-01.md).
CI trên GitHub chỉ được xác nhận sau khi được phép push và workflow chạy thành công.

## Quy ước

- Chia code theo feature khi bắt đầu FE-02; component dùng chung nằm trong `src/components/`.
- Server state dùng TanStack Query. State cục bộ dùng React state.
- Không import trực tiếp schema trong `contracts/pipeline/`; đó là contract giữa pipeline và backend.
- Khi kết nối backend, frontend phải đọc giới hạn upload từ `GET /api/v1/config`.

## Hardening và axe — 09/11/2026

401 từ API (ngoài lỗi đăng nhập) dọn cache và về login có thông báo hết phiên,
giữ URL đích qua `next`. Thông báo dùng router state, không lưu credential.
Ma trận rỗng/tải/lỗi: `docs/demo/ux-checklist.md`, có test các trang và panel.

`axe-core` 4.x (MPL-2.0) là dev dependency. `npm test` chạy kiểm cấu trúc trên
bốn trang qua jsdom; chỉ kiểm Chromium mới bao gồm tương phản màu/layout.
`FAKE_SCENARIO=slow npx playwright test` gồm bốn ca axe desktop/mobile cùng E2E
hiện có. PowerShell đặt `$env:FAKE_SCENARIO='slow'` trước khi chạy lệnh.
Không tắt color-contrast trong browser. JSON/ảnh được ghi ở `test-results/`
(ngoài Git); bản tổng hợp đã soát ở `docs/demo/accessibility-2026-11-09.json`.
Kết quả tự động không thay kiểm screen reader hoặc chứng nhận toàn bộ WCAG.

## Coverage — 10/11/2026

Đo bằng Vitest 5.0.5 và `@vitest/coverage-v8` 5.0.5 (MIT), Node v24.13.0.
Lệnh: `npm run test:coverage`. CI frontend chạy lệnh này để chặn giảm coverage.

| Chỉ số   | Đo được | Ngưỡng tổng |
| -------- | ------- | ----------- |
| Lines    | 86.53%  | 84.53%      |
| Branches | 81.11%  | 79.11%      |

Ngưỡng lấy mức đã đo trừ 2 **điểm phần trăm**, không tự nâng/hạ và không
viết thêm test chỉ để tăng số. Include toàn bộ source TS/TSX, kể cả file
chưa được import trong test; loại file test, test helpers, mock và type API
sinh tự động. Không loại component khó test để nâng coverage.
Bản tổng hợp: [coverage-2026-11-10.json](../docs/frontend/coverage-2026-11-10.json).
HTML/JSON đầy đủ ở `coverage/` ngoài Git và ngoài Docker build context.
Cấu hình theo [tài liệu coverage của Vitest](https://vitest.dev/config/coverage).

## E2E từ clone sạch — 10/11/2026

Dev mặc định dùng MSW nên chỉ cần Node/npm; E2E sau đây cần thêm Python 3.12,
uv, Docker với PostgreSQL 16 và ffprobe. Nếu chưa có trong PATH, đặt `UV` và
`FFPROBE_BIN` tới executable tương ứng. Chromium được cài riêng bằng lệnh bên dưới.

Từ `frontend/`, PowerShell:

```powershell
npm ci
npx playwright install chromium
# Tên container/cổng sau phải chưa được dùng; chỉ tạo database E2E tổng hợp.
docker run --rm -d --name meeting-frontend-e2e-db -e POSTGRES_DB=meeting_e2e -e POSTGRES_PASSWORD=postgrespassword -p 127.0.0.1:55450:5432 postgres:16
docker exec meeting-frontend-e2e-db pg_isready -U postgres -d meeting_e2e
# Chờ pg_isready báo accepting connections rồi chạy tiếp.
$env:E2E_DATABASE_URL='postgresql+psycopg://postgres:postgrespassword@127.0.0.1:55450/meeting_e2e'
$env:SEED_DEMO_PASSWORD=[guid]::NewGuid().ToString()
$env:DEBUG='false'
$env:FAKE_SCENARIO='slow'
npm run e2e
# Chạy từng kịch bản, không chạy đồng thời vì dùng chung cổng 14173/18000.
$env:FAKE_SCENARIO='permanent'
npm run e2e
$env:FAKE_SCENARIO='transient_once'
npm run e2e
$env:FAKE_SCENARIO='summary_fail'
npm run e2e
# Dừng đúng container do các lệnh trên tạo, không dùng database thật.
docker stop meeting-frontend-e2e-db
Remove-Item Env:SEED_DEMO_PASSWORD
```

Stack tự sync backend, migrate, seed tài khoản tổng hợp, build frontend, bật
API/worker/preview rồi dừng các tiến trình của nó. Lệnh `docker stop` cuối cùng
xóa container/database E2E do dùng `--rm`. Cần giữ cổng 14173/18000 trống.
Chi tiết phạm vi và kết quả: [clean-clone-2026-11-10.md](../docs/frontend/clean-clone-2026-11-10.md).
E2E qua nginx dùng stack riêng và `npm run e2e:compose`; xem [FE-19](../docs/frontend/FE-19.md).

## Query đọc dữ liệu khi API bận — 11/11/2026

Query chung chỉ retry ApiError HTTP 503 hoặc NETWORK_ERROR, tối đa hai lần
sau request đầu; chờ Retry-After (thiếu thì 2 giây). 4xx/500 không tự gửi lại.
Mutation giữ retry false. Poll job có lịch riêng, không cộng retry của provider.
Danh sách/chi tiết hết lượt có thông báo và nút Thử lại. Thông báo poll với dữ
liệu cũ dùng status/polite; lỗi chặn thao tác dùng alert và không tự chuyển focus.

[Chi tiết hành vi và test](../docs/frontend/query-busy-2026-11-11.md),
[browser axe với response tổng hợp](../docs/frontend/accessibility-busy-2026-11-11.json).
Đợt này có 296 Vitest/48 file đạt; coverage lines 86.65%, branches 81.34%, giữ
floors 84.53/79.11 từ baseline ngày 10/11; xem [số đo](../docs/frontend/coverage-2026-11-11.json).
Nhóm test được giao chạy 20 lượt và E2E mặc định slow chạy 3 lượt; kết quả từng
lượt, commit nguồn và giới hạn ở [báo cáo flaky](../docs/evidence/vt-018/flaky-frontend-2026-11-11.md).
Phần này đã vào main qua [PR #50](https://github.com/TAINGUYENVAN0507/SE2026_Codex/pull/50) ngày 12/11; kết quả trên mô tả lượt local trước khi push.

## Kiểm clone sạch — 12/11/2026

[Báo cáo clone sạch](../docs/evidence/final/frontend-2026-11-12.md) ghi cả
lượt lỗi trên main và lượt đạt sau sửa, kèm commit/lệnh/coverage/E2E.
Khi route đăng nhập commit, cache được dọn lần cuối để không giữ query của
trang bảo vệ đã rời. Hai API cùng trả 401 vẫn chỉ bắt đầu kết thúc phiên một lần.
Chi tiết lỗi, test đỏ và sửa trong [báo cáo](../docs/evidence/final/frontend-fixes-2026-11-12.md).

Khi API tóm tắt còn trả pending nhưng cuộc họp partial, frontend hiện lại lỗi và
nút tạo lại tóm tắt; sau retry đọc lại latest_job_id. Job queued ghi Chờ bắt đầu,
không ghi Đang chạy. [Bằng chứng và giới hạn](../docs/evidence/final/frontend-progress-fixes-2026-11-12.md).

## Danh sách cuộc họp — kiểm 24/11/2026

Xóa bộ lọc bỏ từ khóa ngay, số đếm chỉ hiện khi query thành công và thanh
phân trang được giữ khi tải trang mới. E2E API/PostgreSQL thật kiểm trang 2
bị xóa hết và trạng thái lọc rỗng, đạt ba lượt với retries=0.
[Hành vi, cách chạy và giới hạn](../docs/frontend/FE-04.md),
[gate local và số đo](../docs/evidence/final/frontend-gates-2026-11-23.json).

## Lưu đổi tên và giới hạn transcript — 24/11/2026

Tên cuộc họp thật được lưu qua PATCH có version; lỗi giữ ô sửa và khôi phục
tên cũ. Bản demo vẫn chỉ lưu trong phiên. Ô sửa transcript giới hạn 5000 ký tự.
Khi tải trang danh sách mới, dòng cũ được đánh dấu đang tải và không thể mở nhầm.
Chi tiết: [FE-02](../docs/frontend/FE-02.md), [FE-10](../docs/frontend/FE-10.md),
[FE-04](../docs/frontend/FE-04.md), [E2E](../docs/frontend/FE-17.md).

## Giới hạn nhập và sửa tóm tắt — 25/11/2026

Trên cuộc họp thật, tóm tắt tối đa 50 ý chính và 50 quyết định; ô tổng quan 5000 ký tự. Form thêm/sửa công việc giới hạn nội dung 1000 và tên phụ trách 100 ký tự, đồng bộ schema backend. Khi API từ chối ngày họp, lỗi nằm cạnh ô ngày và giữ file/tên; sửa metadata sinh khóa upload mới, retry cùng payload giữ khóa cũ.

Chi tiết: [FE-12](../docs/frontend/FE-12.md), [FE-13](../docs/frontend/FE-13.md), [FE-05](../docs/frontend/FE-05.md). [E2E sửa tóm tắt](../docs/frontend/FE-17.md) đạt ba lượt API/PostgreSQL thật với worker fake, xác nhận nội dung sau reload và đúng một event lịch sử. [Gate local](../docs/evidence/final/frontend-gates-2026-11-25.json): 340 test/57 file, không skip; coverage lines 88.12%, branches 83.02%. Đợt này chưa push, chưa có kết quả CI PR.

## Từng ý tóm tắt, audio và dẫn chứng — 26/11/2026

Mỗi ý chính/quyết định giới hạn 1000 ký tự khi nhập và lưu; dữ liệu dài đã lưu vẫn đọc đầy đủ. Player phân biệt mất file với hết hạn, dựa trên retention lúc mở và probe 404/410. Editor giữ nháp và cho lưu lại khi API từ chối dẫn chứng. Chi tiết: [FE-12](../docs/frontend/FE-12.md), [FE-19](../docs/frontend/FE-19.md), [FE-18](../docs/frontend/FE-18.md).

[E2E bấm dẫn chứng](../docs/frontend/FE-17.md) đạt ba lượt API/PostgreSQL thật với worker fake: audio từ 0 tới 6 giây, trong đoạn 6–11,2 lấy từ API, không tự phát. [Gate local](../docs/evidence/final/frontend-gates-2026-11-26.json): 352 test/58 file, không skip; coverage lines 88.31%, branches 83.34%. Đợt này chưa push, chưa có kết quả CI PR. Các thay đổi API về giới hạn chữ và available vẫn thuộc task B.

## Storage E2E và đăng nhập khi bận — 27/11/2026

Stack E2E tự tạo storage tạm riêng, xuất E2E_STORAGE_DIR cho spec và đồng bộ STORAGE_DIR cho API/worker/helper, không ghi vào backend/appdata phát triển. Stack dọn sau khi dừng tiến trình; reporter onExit là fallback khi Windows dừng cứng. Có kiểm đường dẫn thật/token/PID trước xóa. Không cần đặt STORAGE_DIR bằng tay. Chi tiết và lệnh kiểm: [FE-17](../docs/frontend/FE-17.md).

[E2E audio mất file](../docs/frontend/FE-19.md) đạt 3 lượt API/PostgreSQL thật, worker fake bật: player báo mất file, API trả 404, transcript còn nguyên. Upload và retention cũng đạt 3 test; storage tạm đã dọn và thư mục phát triển 144/155 không đổi.

[Login 503](../docs/frontend/FE-03.md) báo máy chủ bận và giữ email/mật khẩu để bấm lại, chỉ lỗi sai thông tin đăng nhập xóa mật khẩu; thành công vẫn xóa trước chuyển trang. [Hook key](../docs/frontend/FE-05.md) memo primitive theo file/payload. [Gate local](../docs/evidence/final/frontend-gates-2026-11-27.json): 363 test/59 file, không skip; coverage lines 88.35%, branches 83.49%, build/lint/type/format đạt. Đợt này chưa push, chưa có CI PR.

## Thao tác khi máy chủ bận và kiểm audio — 28/11/2026

Đăng nhập, đăng xuất, xóa tài khoản và xuất biên bản dùng chung thông báo 503, có số giây từ `Retry-After` khi hợp lệ. Người dùng bấm lại để gửi request mới; lỗi bận không xóa phiên, email xác nhận hoặc lựa chọn xuất. Chi tiết và hồi quy các lỗi cũ: [FE-03](../docs/frontend/FE-03.md), [FE-19](../docs/frontend/FE-19.md), [FE-15](../docs/frontend/FE-15.md).

Player chỉ nhận `AUDIO_NOT_FOUND` là mất file; `NOT_FOUND` giữ lỗi phát chung. E2E trên API/PostgreSQL riêng đạt 1 test, không manual worker. Kiểm storage upload chuyển vào cuối test đầu, vẫn ghi `upload-storage-result.json`; cả 2 test upload đạt. Cùng lỗi chủ động trước upload: trước sửa có 2 error, sau sửa còn đúng 1 error; assertion tạm đã gỡ. [Cách chạy và bằng chứng](../docs/frontend/FE-17.md).

[Gate local ngày 28/11](../docs/evidence/final/frontend-gates-2026-11-28.json): 377 test/59 file, 0 skipped; coverage lines 88.35%, branches 83.75%; lint, format, typecheck qua build và production build đạt. Thư mục appdata phát triển không thay đổi, storage/container QA đã dọn. Đây là trạng thái kiểm tra local trước push, chưa có kết quả CI cho đợt này; pipeline fake không chứng minh chất lượng AI thật.

## Tóm tắt sau hết hạn audio và thử lại thao tác — 30/11/2026

Nút Tạo lại tóm tắt vẫn gửi `from_stage: summarize` sau khi audio đã hết hạn. E2E scenario summary_fail kiểm request 202, job mới lỗi theo kịch bản nhưng transcript vẫn đọc được cả sau reload. Spec mới và retention ready hồi quy đạt 2 test, không skipped/retry; helper expiry chỉ dùng DB/storage E2E riêng. [Cách chạy và bằng chứng FE-17](../docs/frontend/FE-17.md).

Các màn sửa transcript/speaker/tóm tắt/công việc/tên cuộc họp và xóa cuộc họp hiện số giây Retry-After khi 503, giữ bản nháp và chỉ gửi lại khi bấm. [FE-16](../docs/frontend/FE-16.md). Upload nhận 422 IDEMPOTENCY_KEY_REUSED thì giữ file, cấp khóa mới và nhắc gửi lại; đây là mã backend được giao trong ngày, kiểm bằng MSW ở frontend. [FE-05](../docs/frontend/FE-05.md).

Hai ca MSW cho meeting ready có latest_job failed/AUDIO_NOT_FOUND đã xanh sẵn: giữ transcript/summary/export và nhãn cuộc họp ở danh sách; không thay code sản phẩm cho tổ hợp này. [FE-20](../docs/frontend/FE-20.md). Test này không chứng minh bản sửa worker của B đã vào main.

[Gate local 30/11](../docs/evidence/final/frontend-gates-2026-11-30.json): 385 test/60 file, 0 skipped; coverage lines 88.72%, branches 83.85%, không đổi ngưỡng. Dữ liệu/thư mục QA đã dọn, appdata phát triển giữ nguyên. Trạng thái ghi trước push/mở PR, CI đợt này chưa chạy. Pipeline fake dùng để kiểm luồng, không đo chất lượng AI.

## Theo dõi tạo lại tóm tắt và lỗi khi job active — 01/12/2026

Sau 202, bảng tóm tắt theo dõi job vừa tạo bằng useJobQuery, ẩn nút tạo lại lúc job chưa kết thúc và đọc kết quả khi job terminal. E2E summary_fail_once kiểm nội dung mới tự hiện không reload trên API/PostgreSQL thật; summary_fail hồi quy vẫn đạt. Chi tiết [FE-12](../docs/frontend/FE-12.md), [FE-17 và cách chạy](../docs/frontend/FE-17.md).

Ba ca UI/MSW sửa text/gán người nói/đổi tên nhận JOB_ALREADY_ACTIVE đã xanh sẵn: giữ chữ đã gõ, rollback/version không tăng và không mở hộp xung đột. Câu IDEMPOTENCY_KEY_REUSED dùng chung upload/job, upload vẫn chỉ gửi lại khi bấm. [FE-16](../docs/frontend/FE-16.md), [FE-05](../docs/frontend/FE-05.md), [FE-20](../docs/frontend/FE-20.md).

[Gate local 01/12](../docs/evidence/final/frontend-gates-2026-12-01.json): 391 test/62 file, 0 skipped; coverage lines 88.90%, branches 84.27%, giữ ngưỡng. Build/lint/type/format/sinh API không drift đạt. Phần sửa backend của PR #90 vẫn chờ bản cập nhật để review riêng. Chưa push/mở PR hoặc xác nhận CI đợt này.

## Coverage — 02/12/2026

Sau việc 1–7, 401 test/65 file đạt, 0 skipped; đo lines **89.00%**, branches **84.93%**. Ngưỡng mới theo `floor(số đo - 1)` ở phần trăm nguyên: lines **88%**, branches **83%**, thay 84.53/79.11. Giữ toàn bộ include/exclude, không bỏ source hoặc test để nâng số. [Số đo và công thức](../docs/frontend/coverage-2026-12-02.json). Lượt chạy lại coverage với ngưỡng mới được ghi trong gate ngày 02/12.

## Đồng bộ kết quả khi chạy lại — 02/12/2026

Tạo lại tóm tắt gặp job active từ nơi khác thì theo dõi job đó; lỗi đọc job không tạm thời thôi theo dõi và đọc lại summary. Trang ready/partial theo latest_job active, cập nhật transcript/summary khi kết thúc. Lỗi PATCH 409 đọc lại meeting để biết job ngoài tab; 404 có nút tải lại transcript và giữ nháp cũ để chép. Tải lại thất bại giữ nguyên editor. Chi tiết [FE-12](../docs/frontend/FE-12.md), [FE-20](../docs/frontend/FE-20.md), [FE-16](../docs/frontend/FE-16.md).

[Kịch bản demo và lệnh E2E](../docs/frontend/demo-rerun-2026-12-02.md) ghi ba luồng API thật: summary thành công, sửa bị từ chối trong rerun và upload dùng lại key. Cả ba đạt; axe Chromium với response tổng hợp đạt ba trạng thái 0 serious/critical. [Gate local](../docs/evidence/final/frontend-gates-2026-12-02.json): 401 test/65 file, 0 skipped; lines 89.00%, branches 84.93%, ngưỡng 88/83. Dữ liệu QA đã dọn; chưa push/mở PR hoặc xác nhận CI đợt này, review PR mới của B còn chờ.

## Coverage và danh sách chạy lại — 03/12/2026

Sau việc 1–7, coverage đo lines **89.01%** (1378/1548), branches **85.08%** (1421/1670). Áp dụng max(ngưỡng cũ, floor(số đo - 1)): giữ lines **88%**, nâng branches **83 → 84%**. Không thay include/exclude hoặc bỏ source. [Số đo và công thức](../docs/frontend/coverage-2026-12-03.json); gate cuối ghi kiểm lại với ngưỡng mới.

Danh sách ready/partial có latest_job_status active hiện “Đang xử lý lại”, poll 5 giây đến terminal rồi dừng. Bộ lọc Đang xử lý vẫn gửi status=processing, không bao gồm ready rerun. [FE-20](../docs/frontend/FE-20.md). Bốn ca UI 503/Retry-After:2 xanh sẵn: giữ nháp/version và chỉ gửi lại khi người dùng thao tác. [FE-16](../docs/frontend/FE-16.md).

[Demo và lệnh E2E](../docs/frontend/demo-rerun-2026-12-02.md) đã bổ sung danh sách, phân biệt API thật/worker fake với response tổng hợp dùng cho axe. Review contract PR #97 đã đăng, kết quả kiểm độc lập ghi ở [review](../docs/frontend/reviews/PR-97-2026-12-03.md). Chưa push/mở PR hoặc xác nhận CI đợt này.

## Chỉnh sửa qua các lượt chạy lại — đợt 04/12, thực hiện 05/12/2026

Danh sách dùng một vùng thông báo polite chung, chỉ báo khi lượt chạy lại kết thúc; nhãn nằm đúng một lần trong tên link. Focus giữ qua poll. Tải trang dùng cùng vùng thông báo, khung skeleton vẫn hiển thị. [FE-16](../docs/frontend/FE-16.md).

Tóm tắt 409 giữ nháp/version gốc, xem riêng bản mới để đối chiếu; chỉ nhận version mới sau xác nhận và vẫn cần bấm Lưu. Công việc cũ 404/409 có tải riêng danh sách, nháp id cũ giữ để chép. GET lỗi không làm mất nháp. [FE-12](../docs/frontend/FE-12.md), [demo và lệnh kiểm](../docs/frontend/demo-rerun-2026-12-04.md).

Sau việc 1–7: **423 passed/70 file, 0 skipped**; coverage lines **89.59%** (1438/1605), branches **85.21%** (1481/1738). Theo max(ngưỡng cũ, floor(số đo - 1)), giữ **88/84**. Không thay include/exclude. [Số đo](../docs/frontend/coverage-2026-12-05.json).

Review chéo [PR #100](../docs/frontend/reviews/PR-100-2026-12-05.md) đã đăng, 86 test PostgreSQL chọn đạt; review muộn hơn hạn 18 giờ. E2E lưu trước rồi chạy lại kiểm trên main; không dùng nó thay cho test race lưu đồng thời của B. Pipeline fake không đánh giá chất lượng AI. Các kết quả local ghi trước push; CI PR đợt này chưa chạy.

## Xung đột hai tab và bản nháp — 07/12/2026

Công việc và tóm tắt giữ version lúc mở editor. Sau 409, đọc bản hiện tại
để đối chiếu, bấm Tiếp tục với bản nháp rồi Lưu riêng; không tự ghi đè
hoặc áp nháp lên công việc id mới. Nháp chưa lưu có cảnh báo rời/tải lại
tài liệu, vẫn chỉ ở bộ nhớ và mất nếu đồng ý rời trang.
[Hành vi và giới hạn FE-12](../docs/frontend/FE-12.md),
[demo hai cửa sổ](../docs/frontend/demo-two-tabs-2026-12-07.md).

Hai E2E API thật/pipeline fake đạt 10 vòng trên 10 database mới,
20 passed/0 failed/flaky/skipped, retries=0. Axe hai hộp trên desktop/mobile
và focus đạt. Bộ frontend đạt 435 test/73 file, 0 skipped; coverage
lines **89.91%**, branches **85.29%**, giữ ngưỡng **88/84** và toàn bộ
include/exclude. [Số đo](../docs/frontend/coverage-2026-12-07.json).
Đợt này mới kiểm local, chưa push/mở PR hoặc có CI cho nhánh mới.

## Sửa phân công công việc sau xung đột — 08/12/2026

Tên người phụ trách có thể lấy từ speaker ID khi tên tự nhập trống. Khi xác
nhận tiếp tục sau 409, giữ phân công mới nếu trường này chưa được sửa trong
nháp; thay đổi hoặc bỏ phân công chủ động vẫn được giữ.
[Hành vi FE-13](../docs/frontend/FE-13.md),
[bằng chứng sửa review PR #104](../docs/frontend/fix-pr104-assignee-2026-12-08.md).

## Bổ sung các trường hợp FE — 20/12/2026

Giữ nháp khi đổi tab nội dung, giữ version lúc bắt đầu sửa và làm mới lịch sử
sau lưu. Player giữ mốc tua khi chờ metadata, bỏ kết quả phát đã bị hủy.
Upload giữ đúng nguồn file, kiểm tra tiêu đề/thời lượng và cảnh báo rời trang
khi đang gửi. Export theo config của API; thời điểm hiển thị theo giờ Việt Nam.

[Danh sách 19 mục và bằng chứng kiểm tra](../docs/frontend/hardening-2026-12-20.md).
Nháp vẫn chỉ nằm trong bộ nhớ phiên; guard beforeunload áp dụng khi đóng/tải lại
tài liệu. Đợt bổ sung này đã vào main qua PR #123; nhóm/chia sẻ FE-21 được triển khai ở đợt riêng bên dưới.

## Nhóm và chia sẻ cuộc họp (FE-21)

- `/groups`: xem và tạo nhóm; mở từng nhóm để xem thành viên. Chủ nhóm có thể đổi tên, thêm/xóa thành viên, xóa nhóm; thành viên có thể rời nhóm. Các thao tác xóa/rời đều hỏi lại.
- Cuộc họp của mình có nút **Chia sẻ**: chọn nhóm hoặc nhập email đã đăng ký, xem quyền đã cấp và thu hồi. Người nhận nghe được audio nên phải có sự đồng ý của người tham gia.
- `/meetings?scope=shared`: danh sách được chia sẻ, giữ scope khi tải lại trang. Tìm kiếm và phân trang dùng đúng scope, chuyển scope trở về trang 1.
- Cuộc họp `access=viewer` chỉ cho đọc, nghe, tìm kiếm và xuất bản hiện tại; không có sửa, xóa, lịch sử hoặc bản AI gốc. Khi API báo mất quyền, nội dung và cache cuộc họp được dọn.

Trong MSW, fixture có sẵn một nhóm mình sở hữu, một nhóm mình là thành viên và một cuộc họp được chia sẻ. Mock phục vụ thử hai vai giao diện; không mô phỏng đầy đủ hai tài khoản độc lập. File xuất là dữ liệu mẫu và PDF mẫu; không có xử lý AI mới.

Luồng hai tài khoản thật nằm ở `e2e/flows/sharing.spec.ts`, thuộc nhóm `slow`. Chạy sau khi cấu hình E2E theo [FE-17](../docs/frontend/FE-17.md):

```bash
npx playwright test e2e/flows/sharing.spec.ts --project=chromium --repeat-each=5 --retries=0
```

Chi tiết triển khai, kết quả và giới hạn môi trường: [FE-21](../docs/frontend/FE-21.md). Ảnh local nằm trong `.preview-stitch/anh-duyet/fe21-2026-12-23/` ở thư mục gốc repo, được Git bỏ qua. FE-22 chưa triển khai trong đợt này.

## Nhóm, chia sẻ và tin nhắn

`/groups` và `/groups/:groupId` quản lý nhóm theo vai; cuộc họp của chủ có hộp thoại Chia sẻ. Người nhận mở cuộc họp ở chế độ chỉ xem. Chi tiết và E2E hai tài khoản: [FE-21](../docs/frontend/FE-21.md).

`/messages` liệt kê hội thoại; `/messages/:conversationId` đọc/gửi tin và thẻ cuộc họp. Có nút Tin nhắn mới bằng email và mở chat từ Nhóm. Desktop đặt danh sách cạnh nội dung; mobile tách hai màn. Enter gửi, Shift+Enter xuống dòng; không gửi lúc IME đang ghép dấu. Giới hạn 2000 ký tự; gửi lỗi giữ nội dung, thử lại cùng mã tin; 429 có thời gian chờ.

Gửi cuộc họp cấp quyền nghe/xem cho người nhận theo API, vì vậy picker có cảnh báo consent trước khi gửi. Thu hồi trong hộp thoại Chia sẻ làm thẻ cũ mất link và tiêu đề ở lần kiểm tra kế tiếp. Poll hội thoại 15 giây, tin 3 giây khi tab hiện; số chưa đọc chỉ giảm khi tin cuối thực sự đang thấy. [Thiết kế, acceptance và giới hạn FE-22](../docs/frontend/FE-22.md).

Test chat thật nằm trong kịch bản `slow`. Đặt biến môi trường `FAKE_SCENARIO=slow`, rồi chạy `npx playwright test e2e/flows/chat.spec.ts --project=chromium --repeat-each=5 --retries=0` sau khi chuẩn bị stack E2E theo hướng dẫn hiện có. Không dùng cơ sở dữ liệu có dữ liệu thật. Bằng chứng FE-22 dùng API/PostgreSQL trong Linux containers riêng và pipeline fake; không chứng minh chất lượng AI.
