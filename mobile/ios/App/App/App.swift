import SwiftUI
import Capacitor

@main
struct CapacitorApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) var appDelegate
    /// Đổi máy chủ thì tăng lên để dựng lại toàn bộ WebView.
    @State private var generation = 0

    var body: some Scene {
        WindowGroup {
            ZStack {
                Color(red: 0.965, green: 0.969, blue: 0.976).ignoresSafeArea()
                // Chừa tai thỏ và thanh vuốt; bàn phím để WebView tự xử lý.
                CapacitorView().id(generation).ignoresSafeArea(.keyboard)
            }
            .onReceive(NotificationCenter.default.publisher(for: .serverChanged)) { _ in generation += 1 }
        }
    }
}
