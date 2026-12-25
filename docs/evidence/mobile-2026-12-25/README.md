# App điện thoại chạy trên máy ảo iPhone và Android (2026-12-25)

App thật, build từ `mobile/`, chạy trong GitHub Actions theo cùng một kịch bản [`mobile/e2e/online.yaml`](../../../mobile/e2e/online.yaml): nhập máy chủ, đăng nhập, ghi âm, về màn hình chính rồi quay lại (vẫn đang ghi), dừng, tạo biên bản, xuất file. Sau đó [`offline.yaml`](../../../mobile/e2e/offline.yaml) tắt máy chủ để thử mất kết nối.

| | Lượt chạy | Commit | Kết quả |
|---|---|---|---|
| iPhone | [51756988945](https://github.com/TAINGUYENVAN0507/SE2026_Codex/actions/runs/51756988945) | `d97aa8d` (PR #150) | Đạt |
| Android | [51768903131](https://github.com/TAINGUYENVAN0507/SE2026_Codex/actions/runs/51768903131) | `619de90` (`main`) | Đạt |

Từ trái sang: nhập máy chủ, danh sách cuộc họp, đang ghi âm, biên bản đã xử lý xong, xuất biên bản.

**iPhone**

![App trên máy ảo iPhone](ios.png)

**Android**

![App trên máy ảo Android](android.png)

## Giới hạn

- Kịch bản dùng pipeline giả: ảnh chứng minh app chạy đúng luồng, không chứng minh chất lượng nhận dạng.
- **Chưa chạy trên iPhone thật.** Ngày 2026-12-25 nhóm thử cài lên iPhone 11 bằng iloader và Apple ID miễn phí, nhưng Apple từ chối bước đăng nhập (`-29004`, [nhiều người gặp từ khoảng 20/12](https://github.com/nab138/iloader/issues/1611)). File IPA đã build xong, chưa ký được.
- Trên `main` cùng ngày, `mobile-ios` có lượt lỗi ở bước chạy máy ảo (sửa ở PR #150), và lượt đầu tiên sau PR #150 bị GitHub hủy vì không còn máy macOS trống. Lượt đạt ở bảng trên là của nhánh PR #150.
- Chưa có kết quả trên điện thoại Android thật.
