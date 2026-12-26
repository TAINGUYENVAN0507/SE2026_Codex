package vn.se2026t05.bienban;

import android.Manifest;
import android.content.pm.PackageManager;
import android.os.Build;
import android.util.Base64;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;
import java.io.File;
import java.io.IOException;

/** Phần trang web gọi tới app: chọn máy chủ và ghi âm. Bản iOS: MeetingAppPlugin.swift. */
@CapacitorPlugin(
    name = "MeetingApp",
    permissions = {
        @Permission(alias = "microphone", strings = { Manifest.permission.RECORD_AUDIO }),
        @Permission(alias = "notifications", strings = { Manifest.permission.POST_NOTIFICATIONS }),
        @Permission(alias = "localNetwork", strings = { Manifest.permission.ACCESS_LOCAL_NETWORK })
    }
)
public class MeetingAppPlugin extends Plugin {

    private final MeetingRecorder recorder = MeetingRecorder.get();
    private int taskId;

    @Override
    public void load() {
        taskId = getActivity().getTaskId();
        // Tiến trình mới: bản ghi còn sót từ lần app bị tắt giữa chừng.
        if ("idle".equals(recorder.state())) recorder.discard(getContext());
        // Biên bản đã xuất lần trước (saveInApp trong frontend/src/features/native/app.ts).
        File[] exported = new File(getContext().getCacheDir(), "xuat").listFiles();
        if (exported != null) for (File file : exported) if (!file.delete()) file.deleteOnExit();
    }

    @PluginMethod
    public void info(PluginCall call) throws PackageManager.NameNotFoundException {
        JSObject info = new JSObject();
        info.put("platform", "android");
        info.put("version", getContext().getPackageManager().getPackageInfo(getContext().getPackageName(), 0).versionName);
        String server = ServerAddress.saved(getContext());
        info.put("server_url", server == null ? JSObject.NULL : server);
        call.resolve(info);
    }

    @PluginMethod
    public void ensureLocalNetwork(PluginCall call) {
        if (Build.VERSION.SDK_INT >= 37 && getPermissionState("localNetwork") != PermissionState.GRANTED) {
            requestPermissionForAlias("localNetwork", call, "afterLocalNetwork");
        } else {
            call.resolve();
        }
    }

    @PermissionCallback
    private void afterLocalNetwork(PluginCall call) {
        if (getPermissionState("localNetwork") == PermissionState.GRANTED) call.resolve();
        else call.reject("Chưa có quyền truy cập mạng nội bộ", "LOCAL_NETWORK_DENIED");
    }

    @PluginMethod
    public void setServer(PluginCall call) {
        String url = call.getString("url");
        if (!ServerAddress.isAllowed(url)) {
            call.reject("Địa chỉ máy chủ không hợp lệ", "INVALID_SERVER");
            return;
        }
        openServer(call, url);
    }

    @PluginMethod
    public void clearServer(PluginCall call) {
        openServer(call, null);
    }

    @PluginMethod
    public void startRecording(PluginCall call) {
        boolean needMicrophone = getPermissionState("microphone") != PermissionState.GRANTED;
        boolean needNotifications = Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            getPermissionState("notifications") != PermissionState.GRANTED;
        if (needMicrophone && needNotifications) {
            requestPermissionForAliases(new String[] { "microphone", "notifications" }, call, "afterPermission");
        } else if (needMicrophone) {
            requestPermissionForAlias("microphone", call, "afterPermission");
        } else if (needNotifications) {
            requestPermissionForAlias("notifications", call, "afterPermission");
        } else {
            begin(call);
        }
    }

    @PermissionCallback
    private void afterPermission(PluginCall call) {
        if (getPermissionState("microphone") == PermissionState.GRANTED) execute(() -> begin(call));
        else call.reject("Chưa có quyền micro", "MICROPHONE_DENIED");
    }

    @PluginMethod
    public void recordingStatus(PluginCall call) {
        String owner = ownerOf(call);
        if (!recorder.accepts(owner)) {
            if (owner != null) recorder.discard(getContext());
            else {
                call.reject("Phiên ghi âm đã thay đổi", "SESSION_CHANGED");
                return;
            }
        }
        JSObject status = new JSObject();
        status.put("state", recorder.state());
        status.put("elapsed_ms", recorder.elapsed());
        status.put("recoverable", recorder.recoverableBy(owner));
        status.put("can_pause", true);
        status.put("paused", recorder.isPaused());
        call.resolve(status);
    }

    @PluginMethod
    public void setRecordingPaused(PluginCall call) {
        if (!checkOwner(call)) return;
        Boolean paused = call.getBoolean("paused");
        if (Boolean.FALSE.equals(paused) && !RecordingService.notificationsEnabled(getContext())) {
            call.reject("Cần bật thông báo ghi âm", "NOTIFICATIONS_DENIED");
            return;
        }
        if (paused == null || !recorder.setPaused(paused)) {
            call.reject("Không đổi được trạng thái ghi âm", "RECORDING_CHANGED");
            return;
        }
        recordingStatus(call);
    }

    /** Chỉ so khớp trong RAM với tài khoản của trang đã đăng nhập trên đúng máy chủ. */
    private String ownerOf(PluginCall call) {
        String user = call.getString("owner_id");
        String server = ServerAddress.saved(getContext());
        // Một tác vụ mới từ màn hình chính không được nhận lại file khi tiến trình cũ vẫn còn.
        return server == null || user == null || user.isEmpty() ? null : taskId + "/" + server + "/" + user;
    }

    private boolean checkOwner(PluginCall call) {
        if (recorder.accepts(ownerOf(call))) return true;
        call.reject("Phiên ghi âm đã thay đổi", "SESSION_CHANGED");
        return false;
    }

    @PluginMethod
    public void stopRecording(PluginCall call) {
        if (!checkOwner(call)) return;
        recorder.finish();
        if (!recorder.isFinished()) {
            call.reject("Không có bản ghi", "NO_RECORDING");
            return;
        }
        JSObject recording = new JSObject();
        recording.put("size", recorder.size());
        recording.put("duration_ms", recorder.elapsed());
        recording.put("mime_type", MeetingRecorder.MIME_TYPE);
        recording.put("interrupted", recorder.wasInterrupted());
        recording.put("size_limit_reached", recorder.sizeLimitReached());
        call.resolve(recording);
    }

    @PluginMethod
    public void readRecording(PluginCall call) {
        if (!checkOwner(call)) return;
        Integer offset = call.getInt("offset");
        Integer length = call.getInt("length");
        if (offset == null || length == null || offset < 0 || length <= 0) {
            call.reject("Vị trí đọc không hợp lệ");
            return;
        }
        try {
            JSObject part = new JSObject();
            part.put("data", Base64.encodeToString(recorder.read(offset, length), Base64.NO_WRAP));
            call.resolve(part);
        } catch (IOException error) {
            call.reject("Không đọc được bản ghi", error);
        }
    }

    @PluginMethod
    public void discardRecording(PluginCall call) {
        if (!checkOwner(call)) return;
        recorder.discard(getContext());
        call.resolve();
    }

    private void begin(PluginCall call) {
        if (!RecordingService.notificationsEnabled(getContext())) {
            call.reject("Cần bật thông báo ghi âm", "NOTIFICATIONS_DENIED");
            return;
        }
        try {
            recorder.start(getContext(), call.getInt("max_duration_sec", 3_600),
                call.getInt("max_upload_mb", 200), ownerOf(call));
            recordingStatus(call);
        } catch (IOException | RuntimeException error) {
            call.reject("Không bắt đầu ghi âm được", error);
        }
    }

    /** Nạp lại app với máy chủ mới; null thì quay về trang nhập địa chỉ. */
    private void openServer(PluginCall call, String origin) {
        if (recorder.isRecording()) {
            call.reject("Đang ghi âm", "RECORDING");
            return;
        }
        recorder.discard(getContext());
        ServerAddress.save(getContext(), origin);
        call.resolve();
        getActivity().runOnUiThread(getActivity()::recreate);
    }
}
