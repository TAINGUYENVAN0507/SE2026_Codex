import AVFoundation

/// Giữ micro và một bản ghi tạm trong thư mục tạm của app (không sao lưu lên iCloud). Trang web lấy bản ghi
/// xong thì xóa ngay; bản còn sót khi app bị tắt giữa chừng được xóa ở lần mở kế tiếp. Chỉ gọi từ luồng chính.
final class MeetingRecorder: NSObject, AVAudioRecorderDelegate {
    enum State: String { case idle, recording, finished, failed }
    enum Failure: Error { case cannotStart, noRecording }

    static let shared = MeetingRecorder()
    static let mimeType = "audio/mp4"
    /// Máy chủ nhận tối đa 60 phút: dừng sớm vài giây để bản ghi không bị từ chối.
    private static let maxDuration: TimeInterval = 3_595
    private static let maxChunkBytes = 2 * 1024 * 1024

    private(set) var state = State.idle
    private let file = FileManager.default.temporaryDirectory.appendingPathComponent("recording.m4a")
    private var recorder: AVAudioRecorder?
    private var duration: TimeInterval = 0

    override private init() {
        super.init()
        NotificationCenter.default.addObserver(
            self, selector: #selector(interrupted), name: AVAudioSession.interruptionNotification, object: nil)
    }

    var elapsed: TimeInterval { state == .recording ? recorder?.currentTime ?? 0 : duration }

    var size: Int { (try? file.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0 }

    func start() throws {
        discard()
        let session = AVAudioSession.sharedInstance()
        try session.setCategory(.record)
        try session.setActive(true)
        let next = try AVAudioRecorder(url: file, settings: [
            AVFormatIDKey: kAudioFormatMPEG4AAC,
            AVSampleRateKey: 44_100,
            AVNumberOfChannelsKey: 1,
            AVEncoderBitRateKey: 64_000
        ])
        next.delegate = self
        guard next.record(forDuration: Self.maxDuration) else {
            close()
            throw Failure.cannotStart
        }
        recorder = next
        state = .recording
    }

    /// Dừng ghi và giữ bản ghi để trang đọc. Gọi lại khi đã dừng thì không làm gì.
    func finish() {
        guard state == .recording, let recorder else { return }
        self.recorder = nil
        recorder.stop()
        settle()
    }

    func discard() {
        let current = recorder
        recorder = nil
        current?.stop()
        if current != nil { close() }
        state = .idle
        duration = 0
        try? FileManager.default.removeItem(at: file)
    }

    func read(offset: Int, length: Int) throws -> Data {
        guard state == .finished else { throw Failure.noRecording }
        let handle = try FileHandle(forReadingFrom: file)
        defer { try? handle.close() }
        try handle.seek(toOffset: UInt64(offset))
        return try handle.read(upToCount: min(length, Self.maxChunkBytes)) ?? Data()
    }

    /// Chỉ còn trường hợp iOS tự dừng (đủ giờ hoặc lỗi): `finish` và `discard` đã bỏ `recorder` trước khi dừng.
    func audioRecorderDidFinishRecording(_ source: AVAudioRecorder, successfully flag: Bool) {
        DispatchQueue.main.async {
            guard source === self.recorder else { return }
            self.recorder = nil
            self.settle()
        }
    }

    private func settle() {
        let audio = try? AVAudioFile(forReading: file)
        duration = audio.map { Double($0.length) / $0.fileFormat.sampleRate } ?? 0
        state = duration > 0 ? .finished : .failed
        close()
    }

    private func close() {
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }

    /// Cuộc gọi đến làm iOS tạm dừng micro; hết cuộc gọi thì ghi tiếp vào cùng bản ghi.
    @objc private func interrupted(_ notification: Notification) {
        guard let raw = notification.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt,
              AVAudioSession.InterruptionType(rawValue: raw) == .ended else { return }
        DispatchQueue.main.async {
            guard let recorder = self.recorder else { return }
            try? AVAudioSession.sharedInstance().setActive(true)
            recorder.record(forDuration: Self.maxDuration - recorder.currentTime)
        }
    }
}
