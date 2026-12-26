package vn.se2026t05.bienban;

import android.os.Bundle;
import android.webkit.WebView;
import androidx.activity.EdgeToEdge;
import androidx.activity.OnBackPressedCallback;
import androidx.appcompat.app.AppCompatDelegate;
import com.getcapacitor.BridgeActivity;
import com.getcapacitor.CapConfig;

public class MainActivity extends BridgeActivity {

    @Override
    public void onDestroy() {
        // Xóa cả bản đã dừng nhưng trang chưa nhận khi người dùng đóng hẳn tác vụ.
        if (isFinishing()) MeetingRecorder.get().discard(this);
        super.onDestroy();
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        // Giao diện web chỉ có nền sáng: giữ biểu tượng trên thanh trạng thái màu tối.
        AppCompatDelegate.setDefaultNightMode(AppCompatDelegate.MODE_NIGHT_NO);
        registerPlugin(MeetingAppPlugin.class);
        String server = ServerAddress.saved(this);
        if (server != null) {
            // Nạp thẳng trang web của máy chủ nên đăng nhập, tải lên và nghe lại chạy như trên trình duyệt.
            config = new CapConfig.Builder(this).setServerUrl(server).setErrorPath("index.html").create();
        }
        super.onCreate(savedInstanceState);
        EdgeToEdge.enable(this);
        getOnBackPressedDispatcher().addCallback(
            this,
            new OnBackPressedCallback(true) {
                @Override
                public void handleOnBackPressed() {
                    WebView page = getBridge() == null ? null : getBridge().getWebView();
                    if (page != null && page.canGoBack()) page.goBack();
                    else moveTaskToBack(true);
                }
            }
        );
    }
}
