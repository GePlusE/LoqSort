import Foundation
import Synchronization

#if canImport(LoqSortKit)
    @testable import LoqSortKit
#endif
#if LOQSORT_STANDALONE_TEST
    @main struct TransportTests {
        static func main() async throws {
            try await checkTransport()
            print("PASS engine JSON Lines, progress, errors and exit status")
        }
    }
#elseif canImport(Testing)
    import Testing
    @Test func engineRoundTrips() async throws { try await checkTransport() }
#elseif canImport(XCTest)
    import XCTest
    final class TransportTests: XCTestCase {
        func testEngineRoundTrip() async throws { try await checkTransport() }
    }
#else
    #error("Use Xcode for Swift package tests, or tools/test-core.sh for standalone tests.")
#endif

private func checkTransport() async throws {
    let script = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: script) }
    let source = """
        #!/bin/sh
        cat >/dev/null
        case "$1" in
            scan)
                echo '{"event":"scan_progress","checked":0,"total":1}'
                echo '{"event":"processing","name":"Invoice.pdf"}'
                echo '{"event":"scan_progress","checked":2,"total":1}'
                echo '{"event":"scan_progress","checked":1,"total":1}'
                echo '{"ok":true,"data":{"filed":1}}'
                ;;
            blocked) echo '{"ok":false,"error":"Refused"}'; exit 1 ;;
            *) exit 2 ;;
        esac
        """
    try source.write(to: script, atomically: true, encoding: .utf8)
    try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: script.path)
    let updates = Mutex<[ScanProgress]>([])
    let result = try await EngineProcess.request(
        binary: script, command: "scan", input: Data("{}".utf8),
        scanProgress: { update in
            updates.withLock { $0.append(update) }
        },
        progress: { name in
            precondition(name == "Invoice.pdf")
        })
    let summary = try JSONDecoder().decode([String: Int].self, from: result)
    precondition(summary == ["filed": 1])
    precondition(updates.withLock { $0.map(\.checked) } == [0, 1])
    precondition(ScanProgress(checked: 1, total: 0) == nil)
    for command in ["blocked", "failed"] {
        do {
            _ = try await EngineProcess.request(binary: script, command: command, input: Data()) {
                _ in
            }
            preconditionFailure("Expected an engine failure")
        } catch let error as EngineFailure {
            precondition(command != "blocked" || error.message == "Refused")
        }
    }
}
