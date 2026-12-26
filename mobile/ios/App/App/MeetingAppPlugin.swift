import AVFoundation
import Capacitor

extension Notification.Name {
    static let serverChanged = Notification.Name("serverChanged")
}

/// Phần trang web gọi tới app: chọn máy chủ và ghi âm. Bản Android: MeetingAppPlugin.java.
@objc(MeetingAppPlugin)
final class MeetingAppPlugin: CAPPlugin, CAPBridgedPlugin {
    let identifier = "MeetingAppPlugin"
    let jsName = "MeetingApp"
    let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "info", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "setServer", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "clearServer", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "startRecording", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "recordingStatus", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "setRecordingPaused", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "stopRecording", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "readRecording", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "discardRecording", returnType: CAPPluginReturnPromise)
    ]
    private let recorder = MeetingRecorder.shared

    override func load() {
        // Tiến trình mới: bản ghi còn sót từ lần app bị tắt giữa chừng.
        if recorder.state == .idle { recorder.discard() }
        // Biên bản đã xuất lần trước (saveInApp trong frontend/src/features/native/app.ts).
        if let cache = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask).first {
            try? FileManager.default.removeItem(at: cache.appendingPathComponent("xuat"))
        }
    }

    @objc func info(_ call: CAPPluginCall) {
        let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
        let server: Any = ServerAddress.saved ?? NSNull()
        call.resolve(["platform": "ios", "version": version, "server_url": server])
    }

    @objc func setServer(_ call: CAPPluginCall) {
        guard let url = call.getString("url"), ServerAddress.isAllowed(url) else {
            call.reject("Địa chỉ máy chủ không hợp lệ", "INVALID_SERVER")
            return
        }
        openServer(call, url)
    }

    @objc func clearServer(_ call: CAPPluginCall) {
        openServer(call, nil)
    }

    @objc func startRecording(_ call: CAPPluginCall) {
        // Giao diện web cũ chưa gửi giới hạn nên giữ mặc định trước đây.
        let maxDurationSec = call.getInt("max_duration_sec") ?? 3_600
        AVAudioSession.sharedInstance().requestRecordPermission { granted in
            DispatchQueue.main.async {
                guard granted else {
                    call.reject("Chưa có quyền micro", "MICROPHONE_DENIED")
                    return
                }
                do {
                    try self.recorder.start(maxDurationSec: maxDurationSec)
                    self.resolveStatus(call)
                } catch {
                    self.recorder.discard()
                    call.reject("Không bắt đầu ghi âm được", nil, error)
                }
            }
        }
    }

    @objc func recordingStatus(_ call: CAPPluginCall) {
        DispatchQueue.main.async { self.resolveStatus(call) }
    }

    private func resolveStatus(_ call: CAPPluginCall) {
        call.resolve([
            "state": recorder.state.rawValue,
            "elapsed_ms": Int(recorder.elapsed * 1000),
            "can_pause": true,
            "paused": recorder.paused,
            "levels": recorder.levels
        ])
    }

    @objc func setRecordingPaused(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            guard let paused = call.getBool("paused") else {
                call.reject("Thiếu trạng thái tạm dừng")
                return
            }
            do {
                try self.recorder.setPaused(paused)
                self.resolveStatus(call)
            } catch {
                call.reject("Không đổi được trạng thái ghi âm", nil, error)
            }
        }
    }

    @objc func stopRecording(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            self.recorder.finish()
            guard self.recorder.state == .finished else {
                call.reject("Không có bản ghi", "NO_RECORDING")
                return
            }
            call.resolve([
                "size": self.recorder.size,
                "duration_ms": Int(self.recorder.elapsed * 1000),
                "interrupted": self.recorder.interruptedEarly,
                "mime_type": MeetingRecorder.mimeType
            ])
        }
    }

    @objc func readRecording(_ call: CAPPluginCall) {
        guard let offset = call.getInt("offset"), let length = call.getInt("length"), offset >= 0, length > 0 else {
            call.reject("Vị trí đọc không hợp lệ")
            return
        }
        DispatchQueue.main.async {
            self.recorder.read(offset: offset, length: length) { result in
                switch result {
                case .success(let data):
                    call.resolve(["data": data])
                case .failure(let error):
                    call.reject("Không đọc được bản ghi", nil, error)
                }
            }
        }
    }

    @objc func discardRecording(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            self.recorder.discard()
            call.resolve()
        }
    }

    /// Nạp lại app với máy chủ mới; nil thì quay về trang nhập địa chỉ.
    private func openServer(_ call: CAPPluginCall, _ origin: String?) {
        DispatchQueue.main.async {
            guard self.recorder.state != .recording else {
                call.reject("Đang ghi âm", "RECORDING")
                return
            }
            self.recorder.discard()
            ServerAddress.saved = origin
            call.resolve()
            NotificationCenter.default.post(name: .serverChanged, object: nil)
        }
    }
}
