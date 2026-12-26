package vn.se2026t05.bienban;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.media.AudioManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import androidx.core.app.NotificationCompat;
import androidx.core.app.ServiceCompat;
import androidx.core.content.ContextCompat;

/**
 * Giữ app ở tiền cảnh trong lúc ghi: tắt màn hình hoặc sang ứng dụng khác thì micro vẫn chạy, và người dùng
 * luôn thấy thông báo đang ghi âm. Vuốt tắt app thì dịch vụ dừng và bản ghi dở bị hủy.
 */
public class RecordingService extends Service {

    private static final String CHANNEL = "recording";
    private static final int NOTIFICATION_ID = 1;
    private static final String STOP = "vn.se2026t05.bienban.STOP_RECORDING";
    private static final String SESSION_ID = "session_id";
    private static final String DURATION = "duration_ms";
    private static final long WAKE_LOCK_MARGIN_MS = 60_000L;
    private static final long CALL_CHECK_MS = 1_000L;

    private static volatile RecordingService running;

    private PowerManager.WakeLock wakeLock;
    private volatile long sessionId;
    private int durationMs;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable checkCall = new Runnable() {
        @Override
        public void run() {
            if (!MeetingRecorder.get().isCurrent(sessionId)) return;
            int mode = getSystemService(AudioManager.class).getMode();
            if (mode == AudioManager.MODE_IN_CALL || mode == AudioManager.MODE_IN_COMMUNICATION) {
                MeetingRecorder.get().finishIfCurrent(sessionId, true);
            } else {
                handler.postDelayed(this, CALL_CHECK_MS);
            }
        }
    };

    static boolean notificationsEnabled(Context context) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        NotificationChannel channel = manager.getNotificationChannel(CHANNEL);
        return manager.areNotificationsEnabled() &&
            (channel == null || channel.getImportance() != NotificationManager.IMPORTANCE_NONE);
    }

    static void start(Context context, long id, int durationMs) {
        Intent start = new Intent(context, RecordingService.class)
            .putExtra(SESSION_ID, id).putExtra(DURATION, durationMs);
        ContextCompat.startForegroundService(context, start);
    }

    /** Dịch vụ chưa kịp chạy thì bỏ qua: nó tự dừng trong onStartCommand khi thấy không còn ghi. */
    static void stop(long id) {
        RecordingService service = running;
        if (service != null && service.sessionId == id) service.stopSelf();
    }

    static void refresh(long id) {
        RecordingService service = running;
        if (service == null) return;
        service.handler.post(() -> {
            if (running == service && service.sessionId == id && MeetingRecorder.get().isCurrent(id)) {
                service.showRecording();
            }
        });
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        MeetingRecorder recorder = MeetingRecorder.get();
        long id = intent == null ? -1 : intent.getLongExtra(SESSION_ID, -1);
        if (intent != null && STOP.equals(intent.getAction())) {
            recorder.finishIfCurrent(id, false);
            if (!recorder.isRecording()) stopSelf(startId);
            return START_NOT_STICKY;
        }
        if (!recorder.isCurrent(id)) {
            stopSelf(startId);
            return START_NOT_STICKY;
        }
        sessionId = id;
        durationMs = intent.getIntExtra(DURATION, 0);
        running = this;
        showRecording();
        if (!recorder.isCurrent(id)) stopSelf(startId);
        return START_NOT_STICKY;
    }

    private void showRecording() {
        MeetingRecorder recorder = MeetingRecorder.get();
        int type = Build.VERSION.SDK_INT >= Build.VERSION_CODES.R ? ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE : 0;
        try {
            ServiceCompat.startForeground(this, NOTIFICATION_ID, notification(), type);
            releaseResources();
            if (recorder.isPaused()) return;
            wakeLock = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "bienban:recording");
            wakeLock.acquire(Math.max(0, durationMs - recorder.elapsed()) + WAKE_LOCK_MARGIN_MS);
            // Android 8 và 9 chưa báo khi hệ thống ngắt tiếng micro cho cuộc gọi.
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) handler.post(checkCall);
        } catch (RuntimeException error) {
            // Android có thể từ chối dịch vụ nếu app vừa chuyển nền hoặc quyền bị thu hồi.
            recorder.finishIfCurrent(sessionId, true);
            stopSelf();
        }
    }

    @Override
    public void onDestroy() {
        if (running == this) running = null;
        releaseResources();
        MeetingRecorder.get().discardIfCurrent(this, sessionId);
        super.onDestroy();
    }

    private void releaseResources() {
        handler.removeCallbacks(checkCall);
        if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
        wakeLock = null;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private Notification notification() {
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(
            new NotificationChannel(CHANNEL, getString(R.string.recording_channel), NotificationManager.IMPORTANCE_LOW)
        );
        Intent open = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        Intent stop = new Intent(this, RecordingService.class).setAction(STOP).putExtra(SESSION_ID, sessionId);
        PendingIntent stopAction = PendingIntent.getService(this, 1, stop,
            PendingIntent.FLAG_CANCEL_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        boolean paused = MeetingRecorder.get().isPaused();
        return new NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_microphone)
            .setWhen(System.currentTimeMillis() - MeetingRecorder.get().elapsed())
            .setUsesChronometer(!paused)
            .setShowWhen(!paused)
            .setOnlyAlertOnce(true)
            .setContentTitle(getString(paused ? R.string.recording_paused : R.string.recording_title))
            .setContentText(getString(R.string.recording_text))
            .addAction(R.drawable.ic_microphone, getString(R.string.recording_stop), stopAction)
            .setContentIntent(PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE))
            .setOngoing(true)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .build();
    }
}
