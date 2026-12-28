import AppKit
import LoqSortKit
import ServiceManagement
import SwiftUI
import UserNotifications

@Observable final class AppModel {
    @ObservationIgnored static let shared = AppModel()
    var state = EngineState()
    var page: Page = .review
    var historyQuery = ""
    var historySearchRequested = false
    var selection: String?
    var previewItem: ReviewItem?
    var checks: [Check] = []
    var ollamaVersionComparison: OllamaVersionComparison?
    var busy = false
    var status = "Ready"
    var snapshotOnboardingStep: SetupStep?
    var setupChecks: [Check] = []
    var modelOptions: LocalModelOptions?
    var archiveStatistics: ArchiveStatistics?
    var archiveStatisticsError: String?
    var archiveCountedAt: Date?
    var countingArchive = false
    var scanProgress: ScanProgress?
    // Keep the operation name separate from its measured progress. All
    // surfaces format the same count once, with a shorter version for menus.
    var progressText: String {
        guard let progress = scanProgress, progress.total > 0 else { return status }
        return
            "\(status): \(progress.checked.formatted()) of \(progress.total.formatted()) documents"
    }
    var compactStatusText: String {
        guard let progress = scanProgress, progress.total > 0 else { return status }
        return "\(status): \(progress.checked.formatted())/\(progress.total.formatted())"
    }
    var lastScanSummary: String?
    @ObservationIgnored private var operationID: UUID?
    var issue: String?
    var ready = false
    var startupFailure: String?
    var loginEnabled = SMAppService.mainApp.status == .enabled
    let fixture =
        ProcessInfo.processInfo.environment["APP_SNAPSHOT"] != nil
        || CommandLine.arguments.contains("--selftest")
    @ObservationIgnored private var stub: FixtureEngine?
    @ObservationIgnored private var watcher = InboxWatcher()
    @ObservationIgnored private var pendingScan = false
    @ObservationIgnored private var pendingSince: ContinuousClock.Instant?
    @ObservationIgnored private var reviewQuietUntil: ContinuousClock.Instant?
    @ObservationIgnored private var scheduledScan: Task<Void, Never>?

    func fixtureRequestCount(_ command: String) -> Int {
        guard fixture else { return 0 }
        return stub?.requestCounts[command] ?? 0
    }

    func request(_ command: String, _ body: [String: Any] = [:]) async throws -> Data {
        if fixture {
            if let stub { return try stub.request(command, body) }
            let created = try FixtureEngine()
            stub = created
            return try created.request(command, body)
        }
        guard
            let binary = Bundle.main.executableURL?.deletingLastPathComponent()
                .appendingPathComponent(
                    "loqsort-engine")
        else {
            throw EngineFailure("The bundled engine is missing.")
        }
        let currentID = operationID
        return try await EngineProcess.request(
            binary: binary, command: command,
            input: JSONSerialization.data(withJSONObject: body),
            scanProgress: { [weak self] update in
                Task { @MainActor in
                    guard let self, ["scan", "build-reference"].contains(command), self.busy,
                        self.operationID == currentID,
                        currentID != nil,
                        self.scanProgress.map({
                            update.total == $0.total && update.checked >= $0.checked
                        })
                            ?? true
                    else { return }
                    self.status = command == "scan" ? "Checking Inbox" : "Building local reference"
                    self.scanProgress = update
                }
            },
            progress: { [weak self] _ in
                Task { @MainActor in
                    guard let self, self.busy, self.operationID == currentID, currentID != nil
                    else {
                        return
                    }
                    if self.scanProgress == nil { self.status = "Reading documents…" }
                }
            })
    }
    @concurrent nonisolated static func decodeState(_ data: Data) async throws -> EngineState {
        try JSONDecoder().decode(EngineState.self, from: data)
    }

    @concurrent nonisolated static func decodeScan(_ data: Data) async throws -> ScanTotals {
        try JSONDecoder().decode(ScanTotals.self, from: data)
    }

    func refresh() async throws {
        applyState(try await Self.decodeState(try await request("state")))
    }

    private func applyState(_ updated: EngineState) {
        let previous = state.config
        state = updated
        if previous.archive != state.config.archive || previous.inbox != state.config.inbox
            || previous.allowSyncedInbox != state.config.allowSyncedInbox
            || previous.allowSyncedArchive != state.config.allowSyncedArchive
            || !state.config.enabled
        {
            archiveStatistics = nil
            archiveCountedAt = nil
            archiveStatisticsError = nil
        }
        if !state.queue.contains(where: { $0.id == selection }) {
            selection = state.queue.first?.id
        }
    }
    func start() async {
        startupFailure = nil
        do {
            try await refresh()
            ready = true
            if state.config.enabled { watch() }
        } catch { startupFailure = error.localizedDescription }
    }
    func watch() {
        guard !fixture else { return }
        watcher.start(path: state.config.inbox) { [weak self] in self?.requestAutomaticScan() }
    }

    private func requestAutomaticScan() {
        guard state.config.enabled else { return }
        pendingScan = true
        if pendingSince == nil { pendingSince = .now }
        schedulePendingScan()
    }

    private func schedulePendingScan() {
        scheduledScan?.cancel()
        scheduledScan = nil
        guard pendingScan, !busy, state.config.enabled else { return }
        let now = ContinuousClock.now
        let deadline = ReviewScanTiming.deadline(
            now: now, requestedAt: pendingSince ?? now, quietUntil: reviewQuietUntil,
            reviewing: page == .review && !state.queue.isEmpty)
        scheduledScan = Task { [weak self] in
            do { try await Task.sleep(until: deadline, clock: .continuous) } catch { return }
            guard let self, self.pendingScan, !self.busy else { return }
            self.pendingScan = false
            self.pendingSince = nil
            self.scheduledScan = nil
            self.scan(retry: false)
        }
    }
    func run(_ label: String, _ action: @escaping () async throws -> Void) {
        guard !busy else { return }
        busy = true
        operationID = UUID()
        scanProgress = nil
        status = label
        Task {
            do { try await action() } catch { issue = error.localizedDescription }
            operationID = nil
            busy = false
            scanProgress = nil
            status = "Ready"
            if pendingScan { schedulePendingScan() }
        }
    }
    func scan(retry: Bool) {
        guard state.config.enabled else { return }
        guard !busy else {
            if !retry { requestAutomaticScan() }
            return
        }
        if retry {
            scheduledScan?.cancel()
            scheduledScan = nil
            pendingScan = false
            pendingSince = nil
        }
        run("Checking Inbox…") {
            let report = try await Self.decodeScan(
                try await self.request("scan", ["retry": retry, "includeState": true]))
            guard let updated = report.state else {
                throw EngineFailure(
                    "The scan completed without an updated queue. Check Inbox again.")
            }
            self.applyState(updated)
            if retry || report.filed + report.review + report.preview > 0 {
                self.lastScanSummary =
                    "Inbox checked: \(report.filed) filed · \(report.review) for review · \(report.preview) dry runs · \(report.skipped) skipped"
            }
            if self.state.config.notifications && !self.fixture
                && report.filed + report.review + report.preview > 0
            {
                let note = UNMutableNotificationContent()
                note.title = "Inbox checked"
                note.body =
                    "\(report.filed) filed · \(report.review) for review · \(report.preview) dry runs"
                try? await UNUserNotificationCenter.current().add(
                    .init(identifier: UUID().uuidString, content: note, trigger: nil))
            }
        }
    }
    func save(
        _ config: FilingConfig, completingSetup: Bool = false, buildInitialReference: Bool = false
    ) {
        run("Saving settings…") {
            let data = try JSONEncoder().encode(config)
            let fields = try JSONSerialization.jsonObject(with: data) as? [String: Any] ?? [:]
            _ = try await self.request(completingSetup ? "complete-setup" : "configure", fields)
            let firstRun = !self.state.config.enabled
            try await self.refresh()
            self.checks = []
            self.ollamaVersionComparison = nil
            if config.enabled {
                if firstRun { self.page = .review }
                if completingSetup && firstRun && buildInitialReference {
                    // Setup consent is explicit and false by default. Never start the
                    // watcher during construction of the selected reference.
                    self.status = "Building local reference…"
                    do {
                        _ = try await self.request("build-reference", ["confirmed": true])
                        try await self.refresh()
                    } catch {
                        self.issue =
                            "Setup saved, but the local reference could not be built. You can try again in Settings. "
                            + error.localizedDescription
                    }
                }
                self.watch()
            }
            if config.notifications && !self.fixture {
                _ = try await UNUserNotificationCenter.current().requestAuthorization(options: [
                    .alert, .sound,
                ])
            }
        }
    }
    func approve(
        _ item: ReviewItem, confirmDuplicate: Bool = false, learn: Bool = false,
        keepOriginalName: Bool = false
    ) {
        guard !busy else { return }
        reviewQuietUntil = .now.advanced(by: ReviewScanTiming.quietPeriod)
        run("Checking destination…") {
            defer { self.reviewQuietUntil = .now.advanced(by: ReviewScanTiming.quietPeriod) }
            let response = try await self.request(
                "approve",
                [
                    "id": item.id, "proposal": item.proposal ?? "", "sender": item.sender,
                    "kind": item.kind,
                    "confirmDuplicate": confirmDuplicate, "learn": learn,
                    "keepOriginalName": keepOriginalName, "date": item.date,
                    "description": item.description,
                    "folder": item.folder,
                ])
            let position = self.state.queue.firstIndex(where: { $0.id == item.id }) ?? 0
            self.applyState(try await Self.decodeState(response))
            if !self.state.queue.isEmpty {
                let next =
                    self.state.config.dryRun
                    ? (position + 1) % self.state.queue.count
                    : min(position, self.state.queue.count - 1)
                self.selection = self.state.queue[next].id
            }
        }
    }
    func selectAdjacent(_ delta: Int) {
        guard let index = state.queue.firstIndex(where: { $0.id == selection }) else { return }
        let next = index + delta
        if state.queue.indices.contains(next) { selection = state.queue[next].id }
    }
    func buildReference() {
        run("Building local reference…") {
            _ = try await self.request("build-reference", ["confirmed": true])
            try await self.refresh()
        }
    }
    func clearReference() {
        run("Forgetting local reference…") {
            _ = try await self.request("clear-reference", ["confirmed": true])
            try await self.refresh()
        }
    }
    func reveal(_ event: AuditEvent) {
        run("Locating filed document…") {
            let location = try JSONDecoder().decode(
                HistoryLocation.self, from: await self.request("history-location", ["id": event.id])
            )
            // Finder sees the verified local location only on explicit user action.
            guard !self.fixture else { return }
            NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: location.path)])
        }
    }
    func undo(_ event: AuditEvent, reviewAfterUndo: Bool = false) {
        run("Restoring document…") {
            let response = try await self.request("undo", ["id": event.id])
            self.applyState(try await Self.decodeState(response))
            if reviewAfterUndo, !self.state.config.dryRun,
                let restored = self.state.queue.first(where: {
                    $0.id == event.itemID && $0.state == "restored"
                })
            {
                self.page = .review
                self.selection = restored.id
            }
        }
    }
    func countArchive() {
        guard !busy, state.config.enabled else { return }
        countingArchive = true
        archiveStatisticsError = nil
        run("Counting archive…") {
            defer { self.countingArchive = false }
            do {
                self.archiveStatistics = try JSONDecoder().decode(
                    ArchiveStatistics.self,
                    from: await self.request("archive-statistics", ["confirmed": true]))
                self.archiveCountedAt = Date()
            } catch {
                self.archiveStatisticsError =
                    "Unable to count the local archive. Check the folder and permissions."
            }
        }
    }
    func health() {
        run("Checking local components…") {
            self.checks = try JSONDecoder().decode([Check].self, from: await self.request("health"))
            self.ollamaVersionComparison = nil
            try await self.refresh()
        }
    }
    func inspectModels() {
        run("Checking local hardware and models…") {
            self.modelOptions = try JSONDecoder().decode(
                LocalModelOptions.self,
                from: await self.request("model-options"))
        }
    }
    func checkSetup(_ config: FilingConfig) {
        run("Checking this Mac…") {
            self.setupChecks = []
            self.setupChecks = try JSONDecoder().decode(
                [Check].self,
                from: await self.request(
                    "setup-check",
                    [
                        "inbox": config.inbox, "archive": config.archive, "model": config.model,
                        "endpoint": config.endpoint,
                        "allowSyncedInbox": config.allowSyncedInbox,
                        "allowSyncedArchive": config.allowSyncedArchive,
                    ]))
        }
    }
    func checkOllamaUpdates() {
        run("Checking the latest Ollama release…") {
            self.ollamaVersionComparison = nil
            self.ollamaVersionComparison = try JSONDecoder().decode(
                OllamaVersionComparison.self,
                from: await self.request("ollama-version-check", ["confirmed": true]))
        }
    }
    func onlineSetup(
        download: Bool, model: String, endpoint: String? = nil, refreshModels: Bool = false
    ) {
        run(download ? "Downloading model…" : "Opening Ollama setup…") {
            var fields: [String: Any] = ["confirmed": true, "model": model]
            if let endpoint { fields["endpoint"] = endpoint }
            _ = try await self.request(download ? "download" : "setup-page", fields)
            if !download && !self.fixture {
                NSWorkspace.shared.open(URL(string: "https://ollama.com/download/mac")!)
            }
            try await self.refresh()
            self.checks = []
            self.setupChecks = []
            self.ollamaVersionComparison = nil
            if refreshModels && download {
                self.modelOptions = try JSONDecoder().decode(
                    LocalModelOptions.self,
                    from: await self.request("model-options"))
            }
        }
    }
    func setLogin(_ enable: Bool) {
        guard !busy else { return }
        guard !fixture else {
            loginEnabled = enable
            return
        }
        do {
            if enable {
                try SMAppService.mainApp.register()
            } else {
                try SMAppService.mainApp.unregister()
            }
            if SMAppService.mainApp.status == .requiresApproval {
                SMAppService.openSystemSettingsLoginItems()
            }
        } catch { issue = error.localizedDescription }
        loginEnabled = SMAppService.mainApp.status == .enabled
    }
}
