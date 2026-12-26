import AVFoundation

/// Giữ micro và một bản ghi tạm trong thư mục tạm của app (không sao lưu lên iCloud). Trang web lấy bản ghi
/// xong thì xóa ngay. Bản còn sót khi app bị tắt giữa chừng được xóa ở lần mở kế tiếp.
/// Chỉ thay đổi trạng thái trên luồng chính. Hàng đợi nền chỉ đọc file đã đóng ghi.
final class MeetingRecorder: NSObject, AVAudioRecorderDelegate {
    enum State: String { case idle, recording, finished, failed }
    enum Failure: Error { case cannotStart, noRecording }

    static let shared = MeetingRecorder()
    static let mimeType = "audio/mp4"
    /// Giữ cùng giới hạn trong cả phiên, kể cả lúc tiếp tục sau cuộc gọi.
    private var maxDuration: TimeInterval = 0
    private static let maxChunkBytes = 2 * 1024 * 1024
    private let readQueue = DispatchQueue(label: "vn.se2026t05.bienban.read", qos: .userInitiated)
    private var reader: FileHandle?

    private(set) var state = State.idle
    private(set) var interruptedEarly = false
    private let file = FileManager.default.temporaryDirectory.appendingPathComponent("recording.m4a")
    private var recorder: AVAudioRecorder?
    private(set) var paused = false
    private(set) var levels: [Double] = []
    private var meterTimer: Timer?
    private var duration: TimeInterval = 0

    override private init() {
        super.init()
        NotificationCenter.default.addObserver(
            self, selector: #selector(interrupted), name: AVAudioSession.interruptionNotification, object: nil)
    }

    var elapsed: TimeInterval { state == .recording ? recorder?.currentTime ?? 0 : duration }

    var size: Int { (try? file.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0 }

    func start(maxDurationSec: Int) throws {
        discard()
        guard maxDurationSec > 0 else { throw Failure.cannotStart }
        // Chừa tối đa 5 giây cho sai số thời lượng AAC khi máy chủ kiểm tra file.
        let limit = TimeInterval(maxDurationSec)
        maxDuration = limit - min(5, limit * 0.01)
        let session = AVAudioSession.sharedInstance()
        try session.setCategory(.record)
        try session.setActive(true)
        // Khởi tạo bộ ghi có thể ném lỗi trước khi gán vào recorder.
        defer {
            if recorder == nil { close() }
        }
        let next = try AVAudioRecorder(url: file, settings: [
            AVFormatIDKey: kAudioFormatMPEG4AAC,
            AVSampleRateKey: 44_100,
            AVNumberOfChannelsKey: 1,
            AVEncoderBitRateKey: 64_000
        ])
        next.delegate = self
        next.isMeteringEnabled = true
        guard next.record(forDuration: maxDuration) else { throw Failure.cannotStart }
        recorder = next
        state = .recording
        // Chỉ giữ 8 giây mức âm gần nhất trong bộ nhớ, không ghi mẫu âm ra nhật ký.
        meterTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] _ in
            guard let self, let recorder = self.recorder, recorder.isRecording else { return }
            recorder.updateMeters()
            let db = Double(recorder.peakPower(forChannel: 0))
            self.levels.append(min(1, max(0, (db + 55) / 55)))
            if self.levels.count > 79 { self.levels.removeFirst() }
        }
    }

    func setPaused(_ value: Bool) throws {
        guard state == .recording, let recorder else { throw Failure.noRecording }
        guard value != paused else { return }
        if value {
            recorder.pause()
            paused = true
        } else {
            let remaining = maxDuration - recorder.currentTime
            guard remaining > 0 else { finish(); return }
            try AVAudioSession.sharedInstance().setActive(true)
            guard recorder.record(forDuration: remaining) else { throw Failure.cannotStart }
            paused = false
        }
    }

    /// Dừng ghi và giữ bản ghi để trang đọc. Gọi lại khi đã dừng thì không làm gì.
    func finish() {
        guard state == .recording, let recorder else { return }
        self.recorder = nil
        recorder.stop()
        settle()
    }

    func discard() {
        // Tác vụ đang chạy giữ FileHandle cũ nên không thể mở nhầm file của phiên mới.
        reader = nil
        let current = recorder
        recorder = nil
        current?.stop()
        if current != nil { close() }
        state = .idle
        interruptedEarly = false
        duration = 0
        try? FileManager.default.removeItem(at: file)
    }

    func read(offset: Int, length: Int, completion: @escaping (Result<String, Error>) -> Void) {
        guard state == .finished, let handle = reader else {
            completion(.failure(Failure.noRecording))
            return
        }
        // Đọc tuần tự trên cùng một file. Chỉ kiểm tra phiên và trả kết quả trên luồng chính.
        readQueue.async {
            let result = Result<String, Error> {
                try handle.seek(toOffset: UInt64(offset))
                let part = try handle.read(upToCount: min(length, Self.maxChunkBytes)) ?? Data()
                return part.base64EncodedString()
            }
            DispatchQueue.main.async {
                guard self.reader === handle else {
                    completion(.failure(Failure.noRecording))
                    return
                }
                completion(result)
            }
        }
    }

    /// Chỉ còn trường hợp iOS tự dừng (đủ giờ hoặc lỗi): `finish` và `discard` đã bỏ `recorder` trước khi dừng.
    func audioRecorderDidFinishRecording(_ source: AVAudioRecorder, successfully flag: Bool) {
        DispatchQueue.main.async {
            guard source === self.recorder else { return }
            self.recorder = nil
            if !flag { self.interruptedEarly = true }
            self.settle()
        }
    }

    private func settle() {
        let audio = try? AVAudioFile(forReading: file)
        duration = audio.map { Double($0.length) / $0.fileFormat.sampleRate } ?? 0
        if duration > 0, let handle = try? FileHandle(forReadingFrom: file) {
            reader = handle
            state = .finished
        } else {
            state = .failed
            try? FileManager.default.removeItem(at: file)
        }
        close()
    }

    private func close() {
        meterTimer?.invalidate()
        meterTimer = nil
        levels.removeAll()
        paused = false
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }

    /// Cuộc gọi đến làm iOS tạm dừng micro; hết cuộc gọi thì ghi tiếp vào cùng bản ghi.
    @objc private func interrupted(_ notification: Notification) {
        guard let raw = notification.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt,
              AVAudioSession.InterruptionType(rawValue: raw) == .ended else { return }
        DispatchQueue.main.async {
            guard !self.paused, let recorder = self.recorder, !recorder.isRecording else { return }
            let remaining = self.maxDuration - recorder.currentTime
            guard remaining > 0 else {
                self.finish()
                return
            }
            do {
                try AVAudioSession.sharedInstance().setActive(true)
                guard recorder.record(forDuration: remaining) else { throw Failure.cannotStart }
            } catch {
                // Giữ phần còn nghe được và báo cho trang biết bản ghi không trọn vẹn.
                self.interruptedEarly = true
                self.finish()
            }
        }
    }
}
