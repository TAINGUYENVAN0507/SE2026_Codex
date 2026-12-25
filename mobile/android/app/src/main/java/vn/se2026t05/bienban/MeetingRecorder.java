package vn.se2026t05.bienban;

import android.content.Context;
import android.media.AudioManager;
import android.media.AudioRecordingConfiguration;
import android.media.MediaRecorder;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.util.List;

/**
 * Giữ micro và một bản ghi tạm trong vùng riêng của app (không sao lưu lên đám mây). Trang web lấy bản ghi
 * xong thì xóa ngay; bản còn sót khi app bị tắt giữa chừng được xóa ở lần mở kế tiếp.
 */
final class MeetingRecorder {

    static final String MIME_TYPE = "audio/mp4";
    private static final int MAX_CHUNK_BYTES = 2 * 1024 * 1024;
    private static final MeetingRecorder INSTANCE = new MeetingRecorder();

    private final RecordingSession session = new RecordingSession();
    private MediaRecorder recorder;
    private File file;
    private RandomAccessFile reader;
    private AudioManager.AudioRecordingCallback audioCallback;
    private final Handler cleanup = new Handler(Looper.getMainLooper());

    private MeetingRecorder() {}

    static MeetingRecorder get() {
        return INSTANCE;
    }

    synchronized void start(Context context, int maxDurationSec, int maxUploadMb, String owner) throws IOException {
        if (isRecording()) throw new IllegalStateException("Đang ghi âm");
        int limitMs = RecordingSession.durationLimitMs(maxDurationSec);
        long limitBytes = RecordingSession.fileLimitBytes(maxUploadMb);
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
            next.setMaxDuration(limitMs);
            next.setMaxFileSize(limitBytes);
            next.setOutputFile(file.getAbsolutePath());
            next.setOnInfoListener((source, what, extra) -> {
                if (what == MediaRecorder.MEDIA_RECORDER_INFO_MAX_DURATION_REACHED ||
                    what == MediaRecorder.MEDIA_RECORDER_INFO_MAX_FILESIZE_REACHED) {
                    finish(source, true, false, what == MediaRecorder.MEDIA_RECORDER_INFO_MAX_FILESIZE_REACHED);
                }
            });
            next.setOnErrorListener((source, what, extra) -> fail(source));
            next.prepare();
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                // Chỉ theo dõi micro của bản ghi này, không cần quyền đọc cuộc gọi.
                audioCallback = new AudioManager.AudioRecordingCallback() {
                    @Override
                    public void onRecordingConfigChanged(List<AudioRecordingConfiguration> configs) {
                        for (AudioRecordingConfiguration config : configs) {
                            if (config.isClientSilenced()) {
                                finish(next, false, true, false);
                                return;
                            }
                        }
                    }
                };
                next.registerAudioRecordingCallback(app.getMainExecutor(), audioCallback);
            }
            next.start();
        } catch (IOException | RuntimeException error) {
            releaseRecorder(next);
            deleteFile();
            throw error;
        }
        recorder = next;
        session.start(SystemClock.elapsedRealtime(), owner);
        try {
            RecordingService.start(app, session.id(), limitMs);
        } catch (RuntimeException error) {
            discard(context);
            throw error;
        }
    }

    /** Dừng ghi và giữ bản ghi để trang đọc. Gọi lại khi đã dừng thì không làm gì. */
    synchronized void finish() {
        finish(recorder, false, false, false);
    }

    synchronized void finishIfCurrent(long id, boolean interrupted) {
        if (session.isCurrent(id)) finish(recorder, false, interrupted, false);
    }

    synchronized boolean isCurrent(long id) {
        return session.isCurrent(id);
    }

    synchronized boolean wasInterrupted() {
        return session.wasInterrupted();
    }

    synchronized boolean accepts(String caller) {
        // Bộ hẹn giờ Android có thể chạy muộn sau khi điện thoại ngủ sâu.
        if (session.expired(SystemClock.elapsedRealtime())) expire(session.id());
        return session.accepts(caller);
    }

    synchronized boolean isPaused() {
        return session.isPaused();
    }

    synchronized boolean setPaused(boolean paused) {
        if (!session.isRecording()) return false;
        if (session.isPaused() == paused) return true;
        try {
            if (paused) recorder.pause();
            else recorder.resume();
        } catch (RuntimeException error) {
            // Không để micro chạy khi người dùng đã yêu cầu tạm dừng.
            finish(recorder, false, true, false);
            return false;
        }
        session.setPaused(paused, SystemClock.elapsedRealtime());
        RecordingService.refresh(session.id());
        return true;
    }

    synchronized boolean recoverableBy(String caller) {
        return session.recoverableBy(caller);
    }

    synchronized boolean sizeLimitReached() {
        return session.sizeLimitReached();
    }

    private synchronized void finish(MediaRecorder source, boolean atLimit, boolean interrupted, boolean sizeLimit) {
        if (source != recorder || !session.isRecording()) return;
        boolean saved = true;
        try {
            recorder.stop();
        } catch (RuntimeException error) {
            // Khi đạt giới hạn, MediaRecorder có thể đã tự đóng file trước đó.
            saved = atLimit && file.length() > 0;
        }
        if (saved && file.length() > 0) {
            session.finish(SystemClock.elapsedRealtime(), interrupted, sizeLimit);
            long id = session.id();
            cleanup.postDelayed(() -> expire(id), RecordingSession.MAX_PENDING_MS);
        } else {
            session.fail();
            deleteFile();
        }
        release();
    }

    private synchronized void expire(long id) {
        if (session.id() == id && session.isFinished()) {
            session.reset();
            deleteFile();
        }
    }

    synchronized void discard(Context context) {
        release();
        session.reset();
        file = fileIn(context);
        deleteFile();
    }

    synchronized void discardIfCurrent(Context context, long id) {
        if (session.isCurrent(id)) discard(context);
    }

    synchronized byte[] read(long offset, int length) throws IOException {
        if (!session.isFinished()) throw new IOException("Không có bản ghi");
        if (reader == null) reader = new RandomAccessFile(file, "r");
        long left = Math.max(0, reader.length() - offset);
        byte[] part = new byte[(int) Math.min(left, Math.min(length, MAX_CHUNK_BYTES))];
        reader.seek(offset);
        reader.readFully(part);
        return part;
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

    private synchronized void fail(MediaRecorder source) {
        if (source != recorder || !session.fail()) return;
        release();
        deleteFile();
    }

    private void release() {
        if (recorder == null) return;
        releaseRecorder(recorder);
        recorder = null;
        RecordingService.stop(session.id());
    }

    private void releaseRecorder(MediaRecorder source) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q && audioCallback != null) {
            try {
                source.unregisterAudioRecordingCallback(audioCallback);
            } catch (IllegalArgumentException ignored) {
                // Đăng ký có thể đã thất bại khi bắt đầu ghi.
            }
            audioCallback = null;
        }
        source.release();
    }

    private void deleteFile() {
        cleanup.removeCallbacksAndMessages(null);
        if (reader != null) {
            try {
                reader.close();
            } catch (IOException ignored) {
                // Vẫn phải xóa bản ghi tạm.
            }
            reader = null;
        }
        if (file.exists() && !file.delete()) file.deleteOnExit();
    }

    private static File fileIn(Context context) {
        return new File(context.getNoBackupFilesDir(), "recording.m4a");
    }
}
