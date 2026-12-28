import Foundation

public struct EngineFailure: LocalizedError, Sendable {
    public let message: String
    public var errorDescription: String? { message }
    public init(_ message: String) { self.message = message }
}

public struct ScanProgress: Equatable, Sendable {
    public let checked: Int
    public let total: Int
    public init?(checked: Int, total: Int) {
        guard checked >= 0, total >= checked else { return nil }
        self.checked = checked
        self.total = total
    }
}

public enum EngineProcess {
    /// Drain stdout while the child runs. Only the engine's public error string reaches the UI.
    @concurrent public static func request(
        binary: URL, command: String, input: Data,
        scanProgress: @escaping @Sendable (ScanProgress) -> Void = { _ in },
        progress: @escaping @Sendable (String) -> Void
    ) async throws -> Data {
        let child = Process()
        let stdin = Pipe()
        let stdout = Pipe()
        child.executableURL = binary
        child.arguments = [command]
        child.standardInput = stdin
        child.standardOutput = stdout
        child.standardError = FileHandle.nullDevice
        child.environment = [
            "HOME": NSHomeDirectory(), "PATH": "/usr/bin:/bin:/opt/homebrew/bin",
            "LANG": "en_US.UTF-8",
        ]
        // Preserve the CLI's isolated state directory for end-to-end testing via the actual watcher.
        if let location = ProcessInfo.processInfo.environment["LOQSORT_HOME"],
            location.hasPrefix("/")
        {
            child.environment?["LOQSORT_HOME"] = location
        }
        if Bundle.main.bundleIdentifier == "com.loqsort.review"
            && child.environment?["LOQSORT_HOME"] == nil
        {
            child.environment?["LOQSORT_HOME"] =
                NSHomeDirectory() + "/Library/Application Support/LoqSort Review"
        }
        if let location = ProcessInfo.processInfo.environment["LOQSORT_OLLAMA_BINARY"],
            location.hasPrefix("/")
        {
            child.environment?["LOQSORT_OLLAMA_BINARY"] = location
        }
        try child.run()
        defer {
            if child.isRunning { child.terminate() }
        }
        try stdin.fileHandleForWriting.write(contentsOf: input)
        try stdin.fileHandleForWriting.close()
        var buffer = Data()
        var payload: Data?
        while true {
            let chunk = stdout.fileHandleForReading.availableData
            guard !chunk.isEmpty else { break }
            buffer.append(chunk)
            while let end = buffer.firstIndex(of: 10) {
                let line = Data(buffer[..<end])
                buffer.removeSubrange(...end)
                guard let frame = try JSONSerialization.jsonObject(with: line) as? [String: Any]
                else {
                    throw EngineFailure("The engine returned an unreadable reply.")
                }
                if frame["event"] as? String == "processing", let name = frame["name"] as? String {
                    progress(name)
                } else if frame["event"] as? String == "scan_progress",
                    let checked = frame["checked"] as? Int, let total = frame["total"] as? Int,
                    let value = ScanProgress(checked: checked, total: total)
                {
                    scanProgress(value)
                } else if frame["ok"] as? Bool == false {
                    throw EngineFailure(frame["error"] as? String ?? "The local operation failed.")
                } else if let value = frame["data"], frame["ok"] as? Bool == true {
                    payload = try JSONSerialization.data(withJSONObject: value)
                }
            }
        }
        child.waitUntilExit()
        guard child.terminationStatus == 0, buffer.isEmpty, let payload else {
            throw EngineFailure("The bundled engine stopped before completing its reply.")
        }
        return payload
    }
}
