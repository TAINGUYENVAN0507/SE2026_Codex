import Foundation

/// Địa chỉ máy chủ người dùng đã chọn. Chỉ nhận https, hoặc http của máy trong mạng nội bộ.
enum ServerAddress {
    // Cùng quy tắc với www/index.html và ServerAddress.java (test chung: server-address-cases.tsv).
    private static let allowed = "^(https://[a-z0-9.-]+"
        + "|http://(localhost|127(\\.\\d{1,3}){3}|10(\\.\\d{1,3}){3}|192\\.168(\\.\\d{1,3}){2}"
        + "|172\\.(1[6-9]|2\\d|3[01])(\\.\\d{1,3}){2}|169\\.254(\\.\\d{1,3}){2}|([a-z0-9-]+\\.)+local))"
        + "(:\\d{1,5})?$"
    private static let key = "server_url"

    static func isAllowed(_ origin: String) -> Bool {
        origin.range(of: allowed, options: .regularExpression) != nil
    }

    /// nil thì quay về trang nhập địa chỉ.
    static var saved: String? {
        get { UserDefaults.standard.string(forKey: key).flatMap { isAllowed($0) ? $0 : nil } }
        set { UserDefaults.standard.set(newValue, forKey: key) }
    }
}
