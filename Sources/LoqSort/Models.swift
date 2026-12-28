import Foundation

enum Page: String, CaseIterable, Identifiable {
    case review, history, statistics, health, settings
    var id: Self { self }
    var title: String {
        switch self {
        case .review: "Review Queue"
        case .history: "History"
        case .statistics: "Statistics"
        case .health: "Health Check"
        case .settings: "Settings"
        }
    }
    var icon: String {
        switch self {
        case .review: "tray.2"
        case .history: "clock.arrow.circlepath"
        case .statistics: "chart.bar.xaxis"
        case .health: "checkmark.shield"
        case .settings: "gearshape"
        }
    }
}

nonisolated struct FilingConfig: Codable, Equatable, Sendable {
    var inbox = NSHomeDirectory() + "/Documents/Inbox"
    var archive = NSHomeDirectory() + "/Documents"
    var model = "gemma4:12b-it-q4_K_M"
    var endpoint = "http://127.0.0.1:11459"
    var senderFolders: [String: String] = [:]
    var minYear = 1990
    var threshold = 0.90
    var dryRun = true
    var enabled = false
    var notifications = false
    var prefixSeparator = "__"
    var createPrefixFolders = false
    var reviewOnly = true
    var keepOriginalOnPrefix = false
    var allowSyncedInbox = false
    var allowSyncedArchive = false
    var hasSyncedFolderConsent: Bool { allowSyncedInbox || allowSyncedArchive }
}
nonisolated struct FolderSuggestion: Codable, Hashable, Identifiable, Sendable {
    let folder: String
    let similarity: Double
    var method: String? = nil
    var id: String { folder }
}
nonisolated struct ReviewItem: Codable, Identifiable, Hashable, Sendable {
    let id, path, name: String
    var dateSource: String? = nil
    var dateFallback: Bool? = nil
    var duplicate: Bool? = nil
    var createFolder: Bool? = nil
    var keepOriginalName: Bool? = nil
    var manualPrefixRemainder: String? = nil
    var proposal: String? = nil
    var previewStamp: String? = nil
    var suggestions: [FolderSuggestion]? = nil
    var reason, state: String
    var sender, kind, date, description, folder: String
    let confidence: Double
    let evidence: [String]

    var manualKeptFilename: String? {
        guard let remainder = manualPrefixRemainder else {
            return URL(fileURLWithPath: path).lastPathComponent
        }
        guard date.range(of: #"^\d{4}-\d{2}-\d{2}$"#, options: .regularExpression) != nil
        else { return nil }
        return remainder.hasPrefix(date + "_") ? remainder : date + "_" + remainder
    }

    var manualFilename: String? {
        let values = [date, kind, sender]
        guard values.allSatisfy({ !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty })
        else { return nil }
        let subject = description.trimmingCharacters(in: .whitespacesAndNewlines)
        let components = subject.isEmpty ? values : values + [subject]
        return components.joined(separator: "_") + "."
            + URL(fileURLWithPath: path).pathExtension.lowercased()
    }
}
nonisolated struct AuditEvent: Codable, Identifiable, Sendable {
    let id: Int
    let at, action, name, detail: String
    var phase: String
    var canUndo: Bool
    var itemID: String? = nil
    var destinationFolder: String? = nil
    var searchKeys: [String]? = nil

    func matches(_ query: String) -> Bool {
        let terms = query.split(whereSeparator: \.isWhitespace)
        let fields = [name, detail, action, destinationFolder ?? ""] + (searchKeys ?? [])
        return terms.allSatisfy { term in
            fields.contains {
                $0.range(
                    of: String(term), options: [.caseInsensitive, .diacriticInsensitive]
                ) != nil
            }
        }
    }
}
struct HistoryLocation: Codable { let path: String }
nonisolated struct EngineState: Codable, Sendable {
    var config = FilingConfig()
    var queue: [ReviewItem] = []
    var history: [AuditEvent] = []
    var folders: [String] = []
    var referenceCount: Int? = nil
    var statistics: FilingStatistics? = nil
}
struct LocalModelChoice: Codable, Equatable, Identifiable {
    let tag, title: String
    let sizeGB: Double?
    let minimumRAM: Int?
    let installed: Bool
    let fits: Bool?
    let downloadFits: Bool
    var id: String { tag }
}

struct LocalModelOptions: Codable, Equatable {
    let memoryGB: Int
    let freeGB: Int?
    let recommended: String?
    let choices: [LocalModelChoice]
    let ollamaVersion: String?
}

struct Check: Codable, Identifiable {
    let name, detail: String
    let ok: Bool
    var id: String { name }
}
struct OllamaVersionComparison: Codable {
    let installed, latest, relation: String
    var message: String {
        switch relation {
        case "update-available": "An Ollama update is available."
        case "current": "Ollama is up to date."
        case "ahead": "Installed Ollama is newer than the latest stable release."
        default: "Compare the installed and latest stable versions."
        }
    }
}
nonisolated struct ScanTotals: Codable, Sendable {
    let filed, review, preview, skipped: Int
    var state: EngineState? = nil
}

nonisolated struct FilingStatistics: Codable, Equatable, Sendable {
    var filed = 0, undone = 0, netFiled = 0, legacy = 0, tracked = 0, renamed = 0
    var prefix = 0, manual = 0, automatic = 0, pending = 0
    var folderAccepted = 0, folderCorrected = 0, folderNone = 0, folderUnrated = 0
    var nameAccepted = 0, nameCorrected = 0, nameNone = 0, nameUnrated = 0, nameKept = 0
    var prefixAccepted = 0, prefixCorrected = 0, suggestedAccepted = 0, suggestedCorrected = 0

    enum CodingKeys: String, CodingKey {
        case filed, undone, netFiled, legacy, tracked, renamed, prefix, manual, automatic, pending
        case folderAccepted = "folder_accepted"
        case folderCorrected = "folder_corrected"
        case folderNone = "folder_none"
        case folderUnrated = "folder_unrated"
        case nameAccepted = "name_accepted"
        case nameCorrected = "name_corrected"
        case nameNone = "name_none"
        case nameUnrated = "name_unrated"
        case nameKept = "name_kept"
        case prefixAccepted = "prefix_accepted"
        case prefixCorrected = "prefix_corrected"
        case suggestedAccepted = "suggested_accepted"
        case suggestedCorrected = "suggested_corrected"
    }
}

struct ArchiveStatistics: Codable, Equatable {
    let files, folders, documents, bytes, skipped: Int
    let partial: Bool
}
