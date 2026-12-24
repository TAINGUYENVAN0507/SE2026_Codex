package vn.se2026t05.bienban;

import android.content.Context;
import android.media.MediaRecorder;
import android.os.Build;
import android.os.SystemClock;
import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;

/**
 * Giữ micro và một bản ghi tạm trong vùng riêng của app (không sao lưu lên đám mây). Trang web lấy bản ghi
 * xong thì xóa ngay; bản còn sót khi app bị tắt giữa chừng được xóa ở lần mở kế tiếp.
 */
final class MeetingRecorder {

    static final String MIME_TYPE = "audio/mp4";
    /** Máy chủ nhận tối đa 60 phút: dừng sớm vài giây để bản ghi không bị từ chối. */
    private static final int MAX_DURATION_MS = 3_595_000;
    private static final int MAX_CHUNK_BYTES = 2 * 1024 * 1024;
    private static final MeetingRecorder INSTANCE = new MeetingRecorder();

    private final RecordingSession session = new RecordingSession();
    private MediaRecorder recorder;
    private File file;

    private MeetingRecorder() {}

    static MeetingRecorder get() {
        return INSTANCE;
    }

    synchronized void start(Context context) throws IOException {
        discard(context);
        file = fileIn(context);
        Context app = context.getApplicationContext();
        MediaRecorder next = Build.VERSION.SDK_INT >= Build.VERSION_CODES.S ? new MediaRecorder(app) : new MediaRecorder();
        try {
            next.setAudioSource(MediaRecorder.AudioSource.MIC);
            next.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
            next.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);
            next.setAudioChannels(1);
            next.setAudioSamplingRate(44_100);
            next.setAudioEncodingBitRate(64_000);
            next.setMaxDuration(MAX_DURATION_MS);
            next.setOutputFile(file.getAbsolutePath());
            next.setOnInfoListener((source, what, extra) -> {
                if (what == MediaRecorder.MEDIA_RECORDER_INFO_MAX_DURATION_REACHED) finish(true);
            });
            next.setOnErrorListener((source, what, extra) -> fail());
            next.prepare();
            next.start();
        } catch (IOException | RuntimeException error) {
            next.release();
            deleteFile();
            throw error;
        }
        recorder = next;
        session.start(SystemClock.elapsedRealtime());
    }

    /** Dừng ghi và giữ bản ghi để trang đọc. Gọi lại khi đã dừng thì không làm gì. */
    void finish() {
        finish(false);
    }

    private synchronized void finish(boolean atLimit) {
        if (!session.isRecording()) return;
        boolean saved = true;
        try {
            recorder.stop();
        } catch (RuntimeException error) {
            // Chưa ghi được khung âm thanh nào. Riêng khi đủ giờ, MediaRecorder đã tự đóng file trước đó.
            saved = atLimit && file.length() > 0;
        }
        if (saved) session.finish(SystemClock.elapsedRealtime());
        else {
            session.fail();
            deleteFile();
        }
        release();
    }

    synchronized void discard(Context context) {
        release();
        session.reset();
        file = fileIn(context);
        deleteFile();
    }

    synchronized byte[] read(long offset, int length) throws IOException {
        if (!session.isFinished()) throw new IOException("Không có bản ghi");
        try (RandomAccessFile source = new RandomAccessFile(file, "r")) {
            long left = Math.max(0, source.length() - offset);
            byte[] part = new byte[(int) Math.min(left, Math.min(length, MAX_CHUNK_BYTES))];
            source.seek(offset);
            source.readFully(part);
            return part;
        }
    }

    synchronized boolean isRecording() {
        return session.isRecording();
    }

    synchronized boolean isFinished() {
        return session.isFinished();
    }

    synchronized String state() {
        return session.state();
    }

    synchronized long elapsed() {
        return session.elapsed(SystemClock.elapsedRealtime());
    }

    synchronized long size() {
        return file.length();
    }

    private synchronized void fail() {
        if (!session.fail()) return;
        release();
        deleteFile();
    }

    private void release() {
        if (recorder == null) return;
        recorder.release();
        recorder = null;
        RecordingService.stop();
    }

    private void deleteFile() {
        if (file.exists() && !file.delete()) file.deleteOnExit();
    }

    private static File fileIn(Context context) {
        return new File(context.getNoBackupFilesDir(), "recording.m4a");
    }
}
