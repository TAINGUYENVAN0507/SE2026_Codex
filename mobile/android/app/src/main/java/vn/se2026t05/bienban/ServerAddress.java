package vn.se2026t05.bienban;

import android.content.Context;
import android.content.SharedPreferences;
import java.util.regex.Pattern;

/** Địa chỉ máy chủ người dùng đã chọn. Chỉ nhận https, hoặc http của máy trong mạng nội bộ. */
final class ServerAddress {

    // Cùng quy tắc với www/index.html và ServerAddress.swift (test chung: server-address-cases.tsv).
    private static final Pattern ALLOWED = Pattern.compile(
        "(https://[a-z0-9.-]+" +
            "|http://(localhost|127(\\.\\d{1,3}){3}|10(\\.\\d{1,3}){3}|192\\.168(\\.\\d{1,3}){2}" +
            "|172\\.(1[6-9]|2\\d|3[01])(\\.\\d{1,3}){2}|169\\.254(\\.\\d{1,3}){2}|([a-z0-9-]+\\.)+local))" +
            "(:\\d{1,5})?"
    );
    private static final String KEY = "url";

    private ServerAddress() {}

    static boolean isAllowed(String origin) {
        return origin != null && ALLOWED.matcher(origin).matches();
    }

    static String saved(Context context) {
        String origin = preferences(context).getString(KEY, null);
        return isAllowed(origin) ? origin : null;
    }

    static void save(Context context, String origin) {
        // commit: trang được nạp lại ngay sau đó nên phải ghi xong trước.
        preferences(context).edit().putString(KEY, origin).commit();
    }

    private static SharedPreferences preferences(Context context) {
        return context.getSharedPreferences("server", Context.MODE_PRIVATE);
    }
}
