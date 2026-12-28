import AppKit
import PDFKit

enum SelfTest {
    static func run(_ model: AppModel) async {
        func expect(_ condition: Bool, _ label: String) {
            print("\(condition ? "PASS" : "FAIL") \(label)")
            if !condition { exit(1) }
        }
        expect(model.fixture && model.ready, "Fixture engine initialized")
        expect(model.state.queue.count == 3 && model.selection == "a", "Review queue and selection")
        model.status = "Building local reference"
        model.scanProgress = .init(checked: 819, total: 1_000)
        expect(
            model.progressText
                == "Building local reference: \(819.formatted()) of \(1_000.formatted()) documents",
            "Reference progress count is rendered once")
        expect(
            model.compactStatusText
                == "Building local reference: \(819.formatted())/\(1_000.formatted())",
            "Compact menu progress count is rendered once")
        model.scanProgress = nil
        model.status = "Ready"
        expect(
            model.progressText == "Ready" && model.compactStatusText == "Ready",
            "Idle labels omit progress")
        var optionalSubject = model.state.queue[0]
        optionalSubject.description = ""
        expect(
            optionalSubject.manualFilename == "2026-11-17_Rechnung_Deutsche Telekom.pdf",
            "Empty manual description omits the filename component")
        optionalSubject.sender = ""
        expect(optionalSubject.manualFilename == nil, "Sender remains required for renaming")
        var prefixed = model.state.queue[1]
        expect(
            prefixed.manualKeptFilename == "2026-11-20_Beitragsbescheid.docx",
            "Manual keep-name replaces folder prefix with document date")
        prefixed.date = ""
        expect(prefixed.manualKeptFilename == nil, "A prefixed kept name requires a document date")
        expect(
            model.state.queue[0].manualKeptFilename == "scan.pdf",
            "Manual keep-name leaves an unprefixed basename unchanged")
        let history = model.state.history
        expect(
            history.filter { $0.matches("  TELEKOM internet ") }.map(\.id) == [1],
            "History search matches original and archived names and folder")
        expect(
            history.filter { $0.matches("ReCHnUnG.PDF") }.map(\.id) == [1],
            "History search is case insensitive")
        expect(
            history.filter { $0.matches("not-present") }.isEmpty,
            "History search has a no-results state")
        expect(
            history.filter { $0.matches(" ") }.count == history.count,
            "Clearing history search shows every entry")
        do {
            if let event = history.first(where: \.canUndo) {
                model.reveal(event)
                while model.busy { try await Task.sleep(for: .milliseconds(20)) }
                expect(model.issue == nil, "Explicit history reveal contract")
            }
            expect(model.state.queue[0].suggestions?.count == 3, "Local folder suggestions decode")
            model.selectAdjacent(1)
            expect(model.selection == "b", "Next document keyboard action")
            model.selectAdjacent(-1)
            expect(model.selection == "a", "Previous document keyboard action")
            model.buildReference()
            while model.busy { try await Task.sleep(for: .milliseconds(20)) }
            expect(model.state.referenceCount == 100, "Build reference contract")
            model.clearReference()
            while model.busy { try await Task.sleep(for: .milliseconds(20)) }
            expect(model.state.referenceCount == 0, "Forget reference contract")
            if let bytes = FixtureDocument.pdf(),
                let document = PDFDocument(data: bytes),
                let second = PDFDocument(data: bytes)?.page(at: 0)
            {
                document.insert(second, at: 1)
                let viewer = PDFView(frame: CGRect(x: 0, y: 0, width: 720, height: 640))
                viewer.displayMode = .singlePage
                viewer.document = document
                let controls = PDFPreviewController()
                controls.view = viewer
                controls.update()
                expect(controls.pages == 2, "Two-page PDF recognized")
                controls.next()
                expect(controls.page == 2, "Next PDF page")
                controls.previous()
                expect(controls.page == 1, "Previous PDF page")
                controls.fitPage()
                let startScale = controls.scale
                controls.zoomIn()
                expect(controls.scale > startScale, "PDF zoom in")
            } else {
                expect(false, "Synthetic PDF fixture")
            }
            let data = try await model.request("health")
            let health = try JSONDecoder().decode([Check].self, from: data)
            expect(health.count == 6 && health.allSatisfy(\.ok), "Health Check contract")
            model.inspectModels()
            while model.busy { try await Task.sleep(for: .milliseconds(20)) }
            expect(
                model.modelOptions?.memoryGB == 16
                    && model.modelOptions?.recommended == "gemma4:12b-it-q4_K_M",
                "Hardware model suggestion decodes")
            expect(
                model.modelOptions?.choices.contains(where: {
                    $0.installed && $0.tag == "gemma4:12b-it-q4_K_M"
                }) == true, "Installed local model appears")
            expect(
                model.modelOptions?.choices.contains(where: { !$0.installed }) == true,
                "Alternative local download appears")
            let stateCallsBeforeScan = model.fixtureRequestCount("state")
            model.scan(retry: true)
            while model.busy { try await Task.sleep(for: .milliseconds(20)) }
            expect(
                model.fixtureRequestCount("state") == stateCallsBeforeScan,
                "Scan consumes its single returned state snapshot")
            model.checkOllamaUpdates()
            while model.busy { try await Task.sleep(for: .milliseconds(20)) }
            expect(
                model.ollamaVersionComparison?.relation == "update-available",
                "Explicit Ollama version check contract")
            for step in SetupStep.allCases {
                expect(
                    NSImage(systemSymbolName: step.symbol, accessibilityDescription: nil) != nil,
                    step.shortTitle + " setup symbol")
            }
            for page in Page.allCases {
                expect(
                    NSImage(systemSymbolName: page.icon, accessibilityDescription: nil) != nil,
                    page.title + " symbol")
            }
            expect(
                model.state.statistics?.netFiled == 39
                    && model.state.statistics?.folderAccepted == 22, "Filing statistics contract")
            expect(
                AppIdentity.menuIcon?.isTemplate == true
                    && AppIdentity.menuIcon?.size == NSSize(width: 16, height: 16),
                "Custom monochrome menu bar icon loads")
            expect(model.archiveStatistics == nil, "Archive not counted on launch")
            model.countArchive()
            while model.busy { try await Task.sleep(for: .milliseconds(20)) }
            expect(
                model.archiveStatistics?.files == 2381
                    && model.archiveStatistics?.documents == 2074,
                "Explicit archive count contract")
            let preview = model.state.queue[1]
            let stateCallsBeforeApproval = model.fixtureRequestCount("state")
            model.approve(preview)
            while model.busy { try await Task.sleep(for: .milliseconds(20)) }
            expect(
                model.fixtureRequestCount("state") == stateCallsBeforeApproval,
                "Approval consumes its single returned state snapshot")
            expect(model.state.queue.count == 3 && model.issue == nil, "Dry run retains original")
            expect(
                !model.state.config.keepOriginalOnPrefix,
                "Original-name automatic fallback is off by default")
            model.approve(preview, keepOriginalName: true)
            while model.busy { try await Task.sleep(for: .milliseconds(20)) }
            expect(
                model.state.queue.first(where: { $0.id == preview.id })?.keepOriginalName == true,
                "Explicit original filename choice round trips")

            var config = model.state.config
            config.senderFolders = ["Magenta": "Telekom"]
            config.keepOriginalOnPrefix = true
            config.dryRun = false
            model.save(config)
            while model.busy { try await Task.sleep(for: .milliseconds(20)) }
            model.approve(preview)
            while model.busy { try await Task.sleep(for: .milliseconds(20)) }
            expect(
                model.state.config.senderFolders["Magenta"] == "Telekom",
                "Approved mapping round trip")
            expect(
                model.state.config.keepOriginalOnPrefix,
                "Original-name fallback setting round trips")
            expect(
                model.state.queue.count == 2 && !model.state.config.dryRun, "Filing through review")
            if let event = model.state.history.first(where: \.canUndo) {
                model.page = .history
                model.undo(event, reviewAfterUndo: true)
                while model.busy { try await Task.sleep(for: .milliseconds(20)) }
                expect(
                    model.state.queue.contains { $0.id == preview.id && $0.state == "restored" }
                        && model.state.history.first?.action == "Undo",
                    "Undo restores the document and retains history")
                expect(
                    model.page == .review && model.selection == preview.id,
                    "Undo & Review opens the restored document")
            }
            var setup = model.state.config
            setup.enabled = false
            setup.dryRun = true
            setup.reviewOnly = true
            let draftFields =
                try JSONSerialization.jsonObject(with: JSONEncoder().encode(setup))
                as! [String: Any]
            _ = try await model.request("configure", draftFields)
            try await model.refresh()
            model.checkSetup(setup)
            while model.busy { try await Task.sleep(for: .milliseconds(20)) }
            expect(
                !model.state.config.enabled && model.setupChecks.count == 6,
                "Draft health results do not enable setup")
            setup.enabled = true
            model.save(setup, completingSetup: true, buildInitialReference: true)
            while model.busy { try await Task.sleep(for: .milliseconds(20)) }
            expect(
                model.state.config.enabled && model.state.config.dryRun
                    && model.state.config.reviewOnly,
                "Setup completion starts safe review")
            expect(model.state.referenceCount == 100, "Explicit initial reference follows setup")
            let folder = FileManager.default.temporaryDirectory.appendingPathComponent(
                UUID().uuidString)
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
            var fired = false
            let watcher = InboxWatcher()
            watcher.start(path: folder.path) { fired = true }
            try Data().write(to: folder.appendingPathComponent("fixture.pdf"))
            try await Task.sleep(for: .seconds(4))
            expect(fired, "Inbox watcher and debounce")
            try FileManager.default.removeItem(at: folder)
        } catch { expect(false, "Fixture self-test failed") }
        exit(0)
    }
}
