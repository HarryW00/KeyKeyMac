import Foundation

let samples = ["香港測試", "𨋢", "👨‍👩‍👧‍👦😀", "e\u{0301}", "香ABC港", ""]
for s in samples {
    precondition(s.utf16.count >= 0 && s.unicodeScalars.count >= 0)
    let ns = s as NSString
    precondition(ns.length == s.utf16.count)
    _ = s.replacingOccurrences(of: "測試", with: "測試")
}
let data = Data(samples.joined(separator: "\n").utf8)
precondition(String(data: data, encoding: .utf8) == samples.joined(separator: "\n"))
print("[PASS] Swift sanitizer smoke")
