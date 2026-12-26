# App điện thoại (Android và iOS)

Một dự án [Capacitor](https://capacitorjs.com) trong [`mobile/`](../mobile/) tạo ra cả hai bản. App dùng đúng giao diện web của nhóm, thêm phần chỉ điện thoại mới làm được:

| Phần | Trên trình duyệt | Trong app |
|---|---|---|
| Ghi âm | Micro của trình duyệt, phải mở bằng HTTPS và giữ tab mở | Micro của máy; tắt màn hình hoặc sang ứng dụng khác vẫn ghi |
| Xuất biên bản | Tải file về | Mở bảng chia sẻ: lưu vào máy, gửi Zalo, email |
| Máy chủ | Địa chỉ trên thanh trình duyệt | Nhập một lần, app nhớ; đổi ở Cài đặt, mục Ứng dụng |
| Mất kết nối | Trang lỗi của trình duyệt | Trang giải thích, cho thử lại hoặc nhập địa chỉ khác |

App chỉ là giao diện: nhận dạng giọng nói và tóm tắt vẫn chạy trên máy chủ, nên điện thoại phải kết nối được máy chủ.

## 1. Lấy file cài

Mỗi lần mã đổi, GitHub Actions build lại. Mở lần chạy mới nhất của workflow, phần Artifacts:

- [`mobile-android`](../.github/workflows/mobile-android.yml), artifact `bien-ban-android`: `bien-ban.apk`.
- [`mobile-ios`](../.github/workflows/mobile-ios.yml), artifact `bien-ban-ios`: `bien-ban-unsigned.ipa`, chưa ký, dùng cho mục 3.

## 2. Cài trên Android (8.0 trở lên)

1. Chép `bien-ban.apk` vào điện thoại và mở. Lần đầu, Android hỏi quyền cài từ nguồn này, chọn Cho phép.
2. Cài đè bản cũ báo lỗi thì gỡ bản cũ trước: mỗi lần build ký bằng một khóa thử nghiệm khác nhau.

## 3. Cài trên iPhone (iOS 16 trở lên)

Apple chỉ cho cài app đã ký. Có hai cách:

| | TestFlight | Apple ID miễn phí |
|---|---|---|
| Cần | Apple Developer Program, 99 USD mỗi năm, chờ Apple duyệt (thường vài ngày, có khi vài tuần) | Máy tính Linux, Windows hoặc Mac, cáp, một Apple ID |
| Người dùng cài | Mở link trong ứng dụng TestFlight | Phải cắm vào máy tính |
| Hạn dùng | 90 ngày mỗi bản | 7 ngày, rồi cài lại |

### TestFlight

1. Đăng ký [Apple Developer Program](https://developer.apple.com/programs/enroll/).
2. Trên [App Store Connect](https://appstoreconnect.apple.com): tạo app với Bundle ID `vn.se2026t05.bienban`; vào Users and Access, mục Integrations, tạo API key quyền Admin.
3. Trên GitHub, Settings, Secrets and variables, Actions, thêm bốn secret:
   - `APPLE_TEAM_ID`: Team ID ở trang Membership.
   - `APP_STORE_CONNECT_KEY_ID`, `APP_STORE_CONNECT_ISSUER_ID`: hiện cạnh key vừa tạo.
   - `APP_STORE_CONNECT_KEY`: toàn bộ nội dung file `.p8`.
4. Chạy workflow [`mobile-testflight`](../.github/workflows/mobile-testflight.yml). Apple xử lý xong thì thêm người thử trong tab TestFlight.

### Apple ID miễn phí

Nên tạo một Apple ID phụ cho việc này: công cụ cài app cần đăng nhập Apple ID. Không phải đổi Apple ID đang dùng trên iPhone.

1. Cài công cụ trên máy tính:
   - **Ubuntu:** tải file `.deb` của [iloader](https://github.com/nab138/iloader/releases/latest) (mã nguồn mở), rồi chạy trong thư mục chứa file đó:

     ```bash
     sudo apt install usbmuxd ./iloader-linux-amd64.deb
     ```

   - **Windows, Mac:** iloader cũng có bản tương ứng; hoặc dùng [Sideloadly](https://sideloadly.io). Windows cần cài thêm iTunes.
2. Đặt mật mã cho iPhone nếu chưa có. Nối bằng cáp, mở khóa máy, chọn Tin cậy.
3. Mở iloader. Trong Cài đặt của iloader, chọn Máy chủ Anisette là `iloader`, bấm "Đặt lại trạng thái Anisette" (Reset Anisette State). Làm trước khi đăng nhập để đỡ gặp lỗi `-29004` ở bảng dưới.
4. "Thêm tài khoản" (Add Account): đăng nhập Apple ID phụ, nhập mã xác minh 2 bước.
5. Chọn iPhone ở mục "Các thiết bị" (Devices), bấm "Chọn IPA" (Import IPA), chọn `bien-ban-unsigned.ipa`, chờ báo thành công.
6. Trên iPhone đang có Internet: Cài đặt, Cài đặt chung, VPN và Quản lý thiết bị, tin cậy Apple ID đó.
7. Bật Chế độ nhà phát triển: Cài đặt, Quyền riêng tư và Bảo mật, Chế độ nhà phát triển, rồi khởi động lại máy. Mục này chỉ hiện sau khi đã cài app ở bước 5.

| Lỗi khi cài | Cách xử lý |
|---|---|
| Đăng nhập báo `-29004 ... environment mismatch` | Apple từ chối danh tính máy tính mà iloader tạo ra, không phải sai mật khẩu. Nhiều người gặp từ khoảng 20/12/2026 ([ví dụ](https://github.com/nab138/iloader/issues/1611)). Làm lại bước 3, mở lại iloader rồi đăng nhập; chưa được thì đặt lại lần nữa |
| Không thấy iPhone | Mở khóa máy, chọn Tin cậy, đổi cáp hoặc cổng USB, bấm "Làm mới các thiết bị" (Refresh Devices) |
| Đã đạt số lượng chứng chỉ | Để iloader thu hồi chứng chỉ cũ rồi tiếp tục. App đã cài bằng chứng chỉ cũ có thể ngừng mở được, khi đó cài lại |
| Lỗi keyring trên Ubuntu | Trong Cài đặt của iloader, bật "Không sử dụng chuỗi khóa (keyring)". Chứng chỉ khi đó nằm trên ổ đĩa, kém an toàn hơn, nên chỉ dùng với Apple ID phụ |

App hết hạn sau 7 ngày. Cài ngay trước hôm demo một ngày để còn thời gian xử lý lỗi.

## 4. Kết nối máy chủ

Trên máy chạy demo:

```bash
scripts/demo_local.sh start --lan
```

Dòng cuối in ra địa chỉ để nhập vào app, ví dụ `192.168.1.20:5173`. Điện thoại và máy này phải cùng Wi-Fi.

- Trên Android 17 trở lên, chọn **Cho phép** khi app hỏi quyền truy cập mạng nội bộ để kết nối tới IP riêng hoặc tên `.local`.
- Nếu cần chọn máy chủ khác trước khi đăng nhập, bấm **Đổi máy chủ** trên trang đăng nhập trong app.
- Wi-Fi của trường thường chặn các máy gọi nhau. Khi đó bật điểm phát sóng trên điện thoại, cho máy chạy demo vào mạng đó, rồi chạy lại lệnh trên để lấy địa chỉ mới.
- Tường lửa của máy chạy demo phải mở cổng 5173. Trên Ubuntu có bật ufw: `sudo ufw allow 5173/tcp`, demo xong thì `sudo ufw delete allow 5173/tcp`.
- iPhone hỏi quyền tìm thiết bị trong mạng cục bộ: chọn Cho phép, rồi bấm Kết nối lần nữa.
- Điện thoại ở mạng khác, dùng 4G/5G, hoặc máy của người khác trong nhóm: chạy `scripts/demo_local.sh start --public` rồi nhập địa chỉ `https://….trycloudflare.com` in ra. Địa chỉ này mở được cả web lẫn app ([giới hạn và cách đóng](deploy/README.md#mở-ra-internet)).
- Máy chủ ngoài mạng nội bộ phải dùng `https`; app từ chối `http` ra Internet. Bản Docker Compose chạy chế độ production, cookie đăng nhập chỉ đi qua `https`, nên cũng cần `https`.

### Dùng giao diện điện thoại

- Từ **Cuộc họp**, chọn **+** để ghi âm hoặc tải tệp. Danh sách **Tất cả** gộp cuộc họp của bạn và cuộc họp được chia sẻ, xếp theo ngày tạo ở Việt Nam.
- Trong biên bản, chuyển giữa **Tóm tắt**, **Bản chép** và **Việc cần làm**. Bấm **…** cạnh tên cuộc họp để xem các thao tác như chia sẻ và xuất tệp theo quyền của bạn.
- Bấm ảnh đại diện để đổi chế độ tối, đổi máy chủ hoặc đăng xuất. Công tắc **Thông báo** chỉ điều khiển số tin chưa đọc ở thanh điều hướng.
- Giao diện được tải từ máy chủ. Cập nhật frontend để thấy bố cục mới. Trên iPhone, cần cài bản iOS mới để dùng nút tạm dừng và xem mức âm thanh từ micro.

## 5. Quyền riêng tư

- Chỉ ghi âm sau khi tích ô đồng ý và bấm nút. Lúc ghi, Android hiện thông báo cố định, iOS hiện chấm màu cam.
- Trên Android, bật quyền micro, thông báo của app và kênh **Ghi âm**. Có thể chọn **Dừng ghi âm** từ thông báo rồi quay lại app để nghe thử.
- Trên Android và iOS, chọn **Tạm dừng** rồi **Tiếp tục** để ghi tiếp. Đồng hồ không tính thời gian nghỉ. Chọn **Kết thúc** để nghe thử trước khi gửi. Bộ ghi dừng trước giới hạn thời lượng do máy chủ đặt. Android còn kiểm tra giới hạn dung lượng trong lúc ghi.
- Khi giao diện tải lại trong cùng tiến trình Android, chỉ đúng tài khoản và máy chủ mới nhận lại được bản ghi chưa chuyển xong. Sau khi dừng, bản tạm chờ nhận tối đa 30 phút. Đóng hẳn app hoặc đã nhận xong file thì không thể khôi phục.
- Nếu app báo gián đoạn, hãy nghe lại phần đã ghi trước khi gửi. Nếu đọc file gặp lỗi, chọn **Thử lấy lại bản ghi** ngay trên trang đó. Rời trang sau khi chọn **Bỏ bản ghi** sẽ xóa bản tạm.
- Bản ghi tạm nằm trong vùng riêng của app, không sao lưu lên đám mây, và bị xóa ngay khi trang nhận xong. Vuốt tắt app lúc đang ghi thì bản ghi bị hủy.
- Không tự tải lên: chỉ gửi khi bấm Tạo biên bản.
- Nếu mất mạng trong lúc gửi trên Android, giữ trang mở. App có thể thử gửi lại một lần trong 30 giây sau khi xác nhận lại tài khoản. Chọn **Hủy tải lên** để dừng chờ.

Chi tiết: [`privacy/data-policy.md`](privacy/data-policy.md), mục 2.

## 6. Sửa và kiểm thử

Xem các ca kiểm tra ghi âm trên [Android](../mobile/e2e/android-recording.md) và [iPhone](../mobile/e2e/ios-recording.md), gồm khóa màn hình, cuộc gọi và giới hạn thời lượng của máy chủ.

| Phần | File |
|---|---|
| Trang nhập máy chủ | `mobile/www/index.html` |
| Ghi âm, nhớ máy chủ (Android) | `mobile/android/app/src/main/java/vn/se2026t05/bienban/` |
| Ghi âm, nhớ máy chủ (iOS) | `mobile/ios/App/App/` |
| Phía web gọi vào app | `frontend/src/features/native/` |

```bash
cd mobile && npm ci && npm test          # trang nhập máy chủ
npx cap sync android && cd android && ./gradlew :app:testDebugUnitTest :app:assembleDebug
```

CI chạy thêm app thật trên máy ảo Android và iPhone, với backend thật và pipeline giả ([`mobile/e2e/`](../mobile/e2e/)): nhập máy chủ, đăng nhập, ghi âm, tải lên, xuất file, rồi tắt máy chủ để thử mất kết nối. Ảnh chụp từng bước nằm trong artifact `android-e2e` và `ios-e2e`. Bản lưu: [`docs/evidence/mobile-2026-12-25/`](evidence/mobile-2026-12-25/README.md).

## 7. Giới hạn đã biết

- Chưa có trên Google Play và App Store.
- Không có thông báo đẩy khi xử lý xong.
- Phiên đăng nhập giữ được 7 ngày kể cả khi app bị tắt hẳn, sau đó phải đăng nhập lại.
