import SwiftUI
import Capacitor

struct CapacitorView: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> CAPBridgeViewController {
        MeetingViewController()
    }

    func updateUIViewController(_ controller: CAPBridgeViewController, context: Context) {}
}

final class MeetingViewController: CAPBridgeViewController {
    /// Nạp thẳng trang web của máy chủ nên đăng nhập, tải lên và nghe lại chạy như trên trình duyệt.
    override func instanceDescriptor() -> InstanceDescriptor {
        let descriptor = super.instanceDescriptor()
        if let server = ServerAddress.saved {
            descriptor.serverURL = server
            descriptor.errorPath = "index.html"
        }
        return descriptor
    }

    override func capacitorDidLoad() {
        bridge?.registerPluginInstance(MeetingAppPlugin())
    }
}
