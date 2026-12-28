import Foundation
import LoqSortKit

/// Same JSON contract as the production CLI. The fixture never starts an engine or watcher.
final class FixtureEngine {
    private var state: EngineState
    private let checks: Data
    private var filedItems: [Int: ReviewItem] = [:]
    private(set) var requestCounts: [String: Int] = [:]
    init() throws {
        let root = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Fixtures")
        state = try JSONDecoder().decode(
            EngineState.self, from: Data(contentsOf: root.appendingPathComponent("state.json")))
        checks = try Data(contentsOf: root.appendingPathComponent("health.json"))
        state.statistics = FilingStatistics(
            filed: 42, undone: 3, netFiled: 39, legacy: 5, tracked: 34, renamed: 22,
            prefix: 10, manual: 32, automatic: 2, pending: 3, folderAccepted: 22,
            folderCorrected: 4,
            folderNone: 3, folderUnrated: 3, nameAccepted: 14, nameCorrected: 5, nameNone: 2,
            nameUnrated: 1,
            nameKept: 10, prefixAccepted: 10, prefixCorrected: 0, suggestedAccepted: 12,
            suggestedCorrected: 4)
        if let previous = state.history.first(where: \.canUndo) {
            filedItems[previous.id] = ReviewItem(
                id: "earlier", path: "/fixtures/Rechnung.pdf",
                name: previous.name, reason: "", state: "filed", sender: "Telekom",
                kind: "Rechnung",
                date: "2026-11-10", description: "Internet", folder: "Telekom", confidence: 1,
                evidence: [])
        }
    }
    func request(_ command: String, _ input: [String: Any]) throws -> Data {
        requestCounts[command, default: 0] += 1
        switch command {
        case "state": break
        case "configure", "complete-setup":
            state.config = try JSONDecoder().decode(
                FilingConfig.self, from: JSONSerialization.data(withJSONObject: input))
        case "health", "setup-check": return checks
        case "history-location":
            guard let id = input["id"] as? Int,
                state.history.contains(where: { $0.id == id && $0.canUndo })
            else { throw EngineFailure("Unknown fixture filing.") }
            return try JSONEncoder().encode(
                HistoryLocation(path: "/fixtures/Archive/Telekom/Rechnung.pdf"))
        case "archive-statistics":
            guard input["confirmed"] as? Bool == true else {
                throw EngineFailure("Confirm counting first.")
            }
            return Data(
                #"{"files":2381,"folders":68,"documents":2074,"bytes":8522000000,"skipped":4,"partial":false}"#
                    .utf8)
        case "model-options":
            return Data(
                #"{"memoryGB":16,"freeGB":80,"recommended":"gemma4:12b-it-q4_K_M","ollamaVersion":"0.40.26","choices":[{"tag":"gemma4:12b-it-q4_K_M","title":"Gemma 4 · 12B","sizeGB":8,"minimumRAM":16,"installed":true,"fits":true,"downloadFits":true},{"tag":"gemma4:e4b-it-q4_K_M","title":"Gemma 4 · E4B","sizeGB":6.6,"minimumRAM":12,"installed":false,"fits":true,"downloadFits":true},{"tag":"qwen3.5:4b-q4_K_M","title":"Qwen 3.5 · 4B","sizeGB":3.3,"minimumRAM":10,"installed":false,"fits":true,"downloadFits":true}]}"#
                    .utf8)
        case "download", "setup-page": break
        case "ollama-version-check":
            return Data(
                #"{"installed":"0.24.0","latest":"0.40.26","relation":"update-available"}"#.utf8)
        case "build-reference": state.referenceCount = 100
        case "clear-reference": state.referenceCount = 0
        case "scan":
            return try JSONEncoder().encode(
                ScanTotals(
                    filed: 0, review: 0, preview: 0, skipped: state.queue.count,
                    state: input["includeState"] as? Bool == true ? state : nil))
        case "approve":
            guard let index = state.queue.firstIndex(where: { $0.id == input["id"] as? String })
            else {
                throw EngineFailure("Unknown fixture document.")
            }
            var item = state.queue[index]
            item.keepOriginalName = input["keepOriginalName"] as? Bool ?? false
            for (key, path) in [
                ("kind", \ReviewItem.kind), ("sender", \.sender), ("date", \.date),
                ("description", \.description), ("folder", \.folder),
            ] {
                if let value = input[key] as? String { item[keyPath: path] = value }
            }
            let next = (state.history.first?.id ?? 0) + 1
            if state.config.dryRun {
                item.state = "preview"
                item.reason = "Dry run. The original is in the Inbox."
                state.queue[index] = item
            } else {
                filedItems[next] = item
                state.queue.remove(at: index)
            }
            state.history.insert(
                AuditEvent(
                    id: next, at: "2026-11-27T14:00:00Z",
                    action: state.config.dryRun ? "Dry run" : "Filed", name: item.name,
                    detail: item.folder,
                    phase: "complete", canUndo: !state.config.dryRun,
                    itemID: state.config.dryRun ? nil : item.id,
                    destinationFolder: state.config.dryRun ? nil : item.folder,
                    searchKeys: state.config.dryRun ? nil : [item.name, item.folder]), at: 0)
        case "undo":
            guard let id = input["id"] as? Int, var item = filedItems[id],
                let index = state.history.firstIndex(where: { $0.id == id && $0.canUndo })
            else {
                throw EngineFailure("Unknown fixture move.")
            }
            if state.config.dryRun {
                state.history.insert(
                    AuditEvent(
                        id: (state.history.first?.id ?? 0) + 1,
                        at: "2026-11-27T14:01:00Z", action: "Dry-run undo", name: item.name,
                        detail: "Inbox",
                        phase: "complete", canUndo: false), at: 0)
                break
            }
            filedItems[id] = nil
            state.history[index].phase = "undone"
            state.history[index].canUndo = false
            item.state = "restored"
            item.reason = "Restored to the Inbox."
            state.queue.insert(item, at: 0)
            state.history.insert(
                AuditEvent(
                    id: (state.history.first?.id ?? 0) + 1,
                    at: "2026-11-27T14:01:00Z", action: "Undo", name: item.name, detail: "Inbox",
                    phase: "complete", canUndo: false), at: 0)
        default: throw EngineFailure("Unsupported fixture command.")
        }
        return try JSONEncoder().encode(state)
    }
}
