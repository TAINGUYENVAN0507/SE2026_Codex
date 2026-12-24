package vn.se2026t05.bienban;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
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
    private static final long WAKE_LOCK_MS = 61 * 60 * 1000L;

    private static volatile RecordingService running;

    private PowerManager.WakeLock wakeLock;

    static void start(Context context) {
        ContextCompat.startForegroundService(context, new Intent(context, RecordingService.class));
    }

    /** Dịch vụ chưa kịp chạy thì bỏ qua: nó tự dừng trong onStartCommand khi thấy không còn ghi. */
    static void stop() {
        RecordingService service = running;
        if (service != null) service.stopSelf();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        int type = Build.VERSION.SDK_INT >= Build.VERSION_CODES.R ? ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE : 0;
        ServiceCompat.startForeground(this, NOTIFICATION_ID, notification(), type);
        running = this;
        if (wakeLock == null) {
            wakeLock = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "bienban:recording");
            wakeLock.acquire(WAKE_LOCK_MS);
        }
        if (!MeetingRecorder.get().isRecording()) stopSelf();
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        running = null;
        if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
        if (MeetingRecorder.get().isRecording()) MeetingRecorder.get().discard(this);
        super.onDestroy();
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
        return new NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_microphone)
            .setContentTitle(getString(R.string.recording_title))
            .setContentText(getString(R.string.recording_text))
            .setContentIntent(PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE))
            .setOngoing(true)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .build();
    }
}
