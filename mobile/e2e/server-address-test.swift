// Kiểm ServerAddress.swift bằng bảng ca chung. Chạy: xem job ios trong .github/workflows/mobile-ios.yml
import Foundation

@main
struct ServerAddressTest {
    static func main() throws {
        let table = try String(contentsOfFile: CommandLine.arguments[1], encoding: .utf8)
        var checked = 0
        for line in table.split(whereSeparator: \.isNewline) where !line.hasPrefix("#") {
            let columns = line.split(separator: "\t", omittingEmptySubsequences: false).map(String.init)
            let (typed, saved) = (columns[0], columns[1])
            // App chỉ lưu địa chỉ gốc mà trang kết nối đã chuẩn hóa.
            precondition(ServerAddress.isAllowed(typed) == (!saved.isEmpty && typed == saved), "gõ \"\(typed)\"")
            precondition(saved.isEmpty || ServerAddress.isAllowed(saved), "lưu \"\(saved)\"")
            checked += 1
        }
        precondition(checked > 20)
        print("\(checked) địa chỉ đúng quy tắc")
    }
}
