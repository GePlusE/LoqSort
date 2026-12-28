import AppKit
import SwiftUI

enum SetupStep: Int, CaseIterable {
    case welcome, privacy, inbox, archive, model, check, reference, rules, finish

    var title: String {
        switch self {
        case .welcome: "Welcome to LoqSort"
        case .privacy: "Your documents stay here"
        case .inbox: "Choose your Inbox"
        case .archive: "Choose your archive"
        case .model: "Set up local intelligence"
        case .check: "Check this Mac"
        case .reference: "Let LoqSort learn your folders"
        case .rules: "Stay in control"
        case .finish: "Ready for your first dry run?"
        }
    }

    var symbol: String {
        switch self {
        case .welcome: "tray.and.arrow.down"
        case .privacy: "lock.shield"
        case .inbox: "tray"
        case .archive: "folder"
        case .model: "cpu"
        case .check: "checkmark.shield"
        case .reference: "books.vertical"
        case .rules: "slider.horizontal.3"
        case .finish: "checkmark.circle"
        }
    }

    var shortTitle: String {
        switch self {
        case .welcome: "Welcome"
        case .privacy: "Privacy"
        case .inbox: "Inbox"
        case .archive: "Archive"
        case .model: "Local AI"
        case .check: "Check"
        case .reference: "Reference"
        case .rules: "Rules"
        case .finish: "Ready"
        }
    }
}

struct OnboardingView: View {
    @Environment(\.brandTheme) private var theme
    let model: AppModel
    @State private var config: FilingConfig
    @State private var step: SetupStep = .welcome
    @State private var online: OnlineAction?
    @State private var advanced = false
    @State private var details: Check?
    @State private var checkedChoices: FilingConfig?
    @State private var agreed = false
    @State private var buildReference = false
    @State private var selectedInitialModel = false

    enum OnlineAction: String, Identifiable {
        case installer, download
        var id: Self { self }
    }

    init(model: AppModel) {
        self.model = model
        var draft = model.state.config
        // Never silently select the user's Documents folder on a fresh setup.
        if !model.fixture {
            draft.inbox = ""
            draft.archive = ""
            draft.model = ""
            draft.allowSyncedInbox = false
            draft.allowSyncedArchive = false
        }
        if model.fixture && ProcessInfo.processInfo.environment["APP_SNAPSHOT_FILING"] == "1" {
            draft.allowSyncedInbox = true
        }
        draft.dryRun = true
        draft.reviewOnly = true
        draft.createPrefixFolders = false
        draft.keepOriginalOnPrefix = false
        draft.senderFolders = [:]
        _config = State(initialValue: draft)
    }

    var body: some View {
        VStack(spacing: 0) {
            progressHeader
            Divider()
            HStack(alignment: .top, spacing: 40) {
                intro
                    .frame(width: 248, alignment: .leading)
                VStack(alignment: .leading, spacing: (step == .model || step == .rules) ? 12 : 16) {
                    pageContent
                    Spacer(minLength: 0)
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
                .disabled(model.busy)
                .id(step)
            }
            .padding(.horizontal, 32)
            .padding(.vertical, 28)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            Divider()
            footer
        }
        .background(.background)
        .onAppear {
            model.setupChecks = []
            if let recommended = model.modelOptions?.recommended, !selectedInitialModel {
                config.model = recommended
                selectedInitialModel = true
            }
            if model.fixture, let target = model.snapshotOnboardingStep { showFixture(target) }
        }
        .onChange(of: model.snapshotOnboardingStep) { _, target in
            if model.fixture, let target { showFixture(target) }
        }
        .onChange(of: model.modelOptions) { _, options in
            if !selectedInitialModel, let options {
                selectedInitialModel = true
                config.model = options.recommended ?? ""
            }
        }
        .onChange(of: config.inbox) {
            config.allowSyncedInbox = false
            invalidateCheck()
        }
        .onChange(of: config.archive) {
            config.allowSyncedArchive = false
            buildReference = false
            invalidateCheck()
        }
        .onChange(of: config.allowSyncedInbox) { invalidateCheck() }
        .onChange(of: config.allowSyncedArchive) { invalidateCheck() }
        .onChange(of: config.model) { invalidateCheck() }
        .onChange(of: config.endpoint) { invalidateCheck() }
        .sheet(isPresented: $advanced) {
            VStack(alignment: .leading, spacing: 16) {
                Text("Private model connection").font(.title2.weight(.semibold))
                Text(
                    "LoqSort uses a private localhost connection, never a remote AI endpoint. Change this only if the default port is occupied."
                ).foregroundStyle(.secondary)
                TextField("Private localhost endpoint", text: $config.endpoint)
                    .textFieldStyle(.roundedBorder)
                    .accessibilityLabel("Private localhost endpoint")
                HStack {
                    Spacer()
                    Button("Done") { advanced = false }.keyboardShortcut(.defaultAction)
                }
            }
            .padding(24).frame(width: 440)
        }
        .alert(item: $online) { action in
            let download = action == .download
            return Alert(
                title: Text(
                    download ? "Download the local model?" : "Open Ollama’s installer page?"),
                message: Text(
                    download
                        ? "The Ollama registry will receive the model name and ordinary connection information. The download can be several gigabytes. No documents are included."
                        : "Your browser will open the official Ollama website. Install the Mac app there, then return to LoqSort. No document information is sent."
                ),
                primaryButton: .default(Text(download ? "Download Model" : "Open Website")) {
                    invalidateCheck()
                    model.onlineSetup(
                        download: download, model: config.model, endpoint: config.endpoint,
                        refreshModels: true)
                }, secondaryButton: .cancel())
        }
        .alert(item: $details) { check in
            Alert(
                title: Text(check.name), message: Text(check.detail),
                dismissButton: .default(Text("Done")))
        }
    }

    private var progressHeader: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                HStack(spacing: 8) {
                    BrandGlyph().foregroundStyle(theme.text).accessibilityHidden(true)
                    Text("LoqSort Setup").font(.headline)
                }
                Spacer()
                Text("Step \(step.rawValue + 1) of \(SetupStep.allCases.count)")
                    .font(.callout.monospacedDigit()).foregroundStyle(.secondary)
            }
            HStack(spacing: 8) {
                ForEach(SetupStep.allCases, id: \.self) { item in
                    VStack(spacing: 4) {
                        Capsule().fill(
                            item.rawValue <= step.rawValue
                                ? theme.tint : Color.secondary.opacity(0.16)
                        )
                        .frame(height: 4)
                        Text(item.shortTitle)
                            .font(.caption.weight(item == step ? .semibold : .regular))
                            .foregroundStyle(item == step ? Color.primary : Color.secondary)
                            .lineLimit(1)
                    }
                    .frame(maxWidth: .infinity)
                    .accessibilityHidden(true)
                }
            }
        }
        .padding(.horizontal, 32).padding(.top, 40).padding(.bottom, 16)
    }

    private var intro: some View {
        VStack(alignment: .leading, spacing: 16) {
            Group {
                if step == .welcome {
                    BrandGlyph(size: 40)
                } else {
                    Image(systemName: step.symbol).font(.system(size: 36, weight: .medium))
                }
            }
            .foregroundStyle(theme.text)
            .frame(width: 72, height: 72)
            .background(theme.tint.opacity(0.09), in: .rect(cornerRadius: 16))
            .accessibilityHidden(true)
            Text(step.title).font(.system(size: 28, weight: .semibold))
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityAddTraits(.isHeader)
            Text(introText).font(.body).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            Label("Designed for private documents", systemImage: "lock.fill")
                .font(.caption).foregroundStyle(.secondary)
        }
    }

    private var introText: String {
        switch step {
        case .welcome: "Organize incoming documents without giving up ownership of your files."
        case .privacy: "Privacy is the starting point, not an optional feature."
        case .inbox:
            "LoqSort only watches the folder you choose. This is where new documents arrive."
        case .archive:
            "Keep the structure you already use in Finder. LoqSort suggests where each file belongs."
        case .model:
            "Ollama runs the AI model on this Mac so document processing does not need a cloud AI service."
        case .check: "Before you start, verify that the selected folders and local tools are ready."
        case .reference:
            "An optional local reference can help LoqSort suggest the folders you already use."
        case .rules:
            "Begin cautiously. You can change preferences later, once you trust the results."
        case .finish: "Review your choices. Nothing has been filed yet."
        }
    }

    @ViewBuilder private var pageContent: some View {
        switch step {
        case .welcome:
            Text("From Inbox to archive").font(.title2.weight(.semibold))
            feature(
                "Add documents", "Place PDFs, Word documents or spreadsheets in your Inbox.",
                "tray.and.arrow.down")
            feature(
                "Get a suggestion",
                "LoqSort reads each file locally and proposes a name and a destination.",
                "doc.text.magnifyingglass")
            feature(
                "Review and file",
                "Check proposals before moving files. Your ordinary Finder folders remain yours.",
                "checkmark.seal")
            note(
                "Start with a dry run to see what LoqSort would do without moving anything.", "eye")
        case .privacy:
            Text("What stays on this Mac").font(.title2.weight(.semibold))
            feature(
                "Local reading and AI",
                "Text recognition and model inference run on-device. The private model is blocked from internet access during processing.",
                "cpu")
            feature(
                "No cloud account required",
                "No document content is sent to an AI provider. Installer and model downloads are separate, explicitly approved online actions.",
                "network.slash")
            feature(
                "Local history and reference",
                "The local journal retains filing metadata and history; file locations are encrypted. Archive learning is optional and requires separate consent.",
                "lock.document")
            note(
                "Local-only folders offer the most privacy. You can explicitly allow iCloud Drive per folder; Apple may sync its contents. LoqSort cannot control sync or backups.",
                "info.circle")
        case .inbox:
            Text("A folder for new documents").font(.title2.weight(.semibold))
            folderCard("Inbox", path: $config.inbox, symbol: "tray")
            iCloudConsent("Inbox", allowed: $config.allowSyncedInbox)
            feature(
                "Start small",
                "For the first run, put copies of a few representative documents here. Keep the originals somewhere safe.",
                "doc.on.doc")
            feature(
                "Only when you are ready",
                "LoqSort starts monitoring this folder only after you finish setup. No documents are read during folder selection.",
                "clock")
        case .archive:
            Text("Your existing filing system").font(.title2.weight(.semibold))
            folderCard("Archive", path: $config.archive, symbol: "folder")
            iCloudConsent("Archive", allowed: $config.allowSyncedArchive)
            feature(
                "Keep your folders",
                "Use an existing local folder with subfolders for your filing destinations. LoqSort uses first-level folders.",
                "folder.badge.gearshape")
            feature(
                "Optional local reference",
                "In a later step you can choose to build suggestions from previously filed documents. This does not move them.",
                "books.vertical")
            note(
                "Both folders must be on the same local disk. Other cloud providers and network disks are not supported.",
                "externaldrive")
        case .model:
            Text("Choose your own local AI").font(.title2.weight(.semibold))
            HStack(spacing: 12) {
                Button("Get Ollama…") { online = .installer }
                if let version = model.modelOptions?.ollamaVersion {
                    Label("Installed · \(version)", systemImage: "checkmark.circle.fill")
                        .foregroundStyle(.green).font(.callout)
                } else if model.modelOptions != nil {
                    Text("Install Ollama, then check again.").font(.caption).foregroundStyle(
                        .secondary)
                }
                Spacer()
                Button("Check This Mac") { model.inspectModels() }
            }
            Text("Choose a suggested model or enter your own local GGUF tag.")
                .foregroundStyle(.secondary)
            LocalModelPicker(
                options: model.modelOptions, modelName: $config.model, showSuggestions: true)
            HStack {
                Button("Download Model…") { online = .download }
                    .disabled(
                        config.model.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                            || (model.modelOptions != nil
                                && model.modelOptions?.ollamaVersion == nil)
                            || model.modelOptions?.choices.contains {
                                $0.tag == config.model && $0.installed
                            }
                                == true
                    )
                if model.modelOptions?.choices.contains(where: {
                    $0.tag == config.model && $0.installed
                })
                    == true
                {
                    Label("Already installed", systemImage: "checkmark.circle.fill")
                        .font(.caption).foregroundStyle(.green)
                }
                Spacer()
                Button("Advanced…") { advanced = true }
            }
            note("No document uploads. The next step checks the selected model.", "lock.shield")
        case .check:
            Text("Local checks").font(.title2.weight(.semibold))
            if model.setupChecks.isEmpty {
                Text(
                    "The check looks at the selected folders, local text reader, Ollama installation, model files, private connection and local journal. It does not read your documents or contact the internet."
                )
                .foregroundStyle(.secondary)
                Button("Check This Mac") { check() }
                    .buttonStyle(.borderedProminent)
                note(
                    "Model loading is tested during the first document run; this step verifies local availability and metadata.",
                    "info.circle")
            } else {
                let passed = model.setupChecks.filter(\.ok).count
                Label(
                    "\(passed) of \(model.setupChecks.count) checks passed",
                    systemImage: allChecksPassed ? "checkmark.circle" : "exclamationmark.triangle"
                )
                .font(.headline)
                .foregroundStyle(allChecksPassed ? Color.green : Color.orange)
                VStack(spacing: 0) {
                    ForEach(model.setupChecks) { check in
                        HStack(spacing: 8) {
                            Image(
                                systemName: check.ok
                                    ? "checkmark.circle.fill" : "exclamationmark.triangle.fill"
                            )
                            .foregroundStyle(check.ok ? Color.green : Color.orange)
                            Text(checkLabel(check.name)).font(.callout.weight(.medium))
                            Spacer()
                            Button(check.ok ? "Passed" : "Details…") { details = check }
                                .buttonStyle(.borderless)
                                .foregroundStyle(check.ok ? Color.secondary : Color.orange)
                                .accessibilityLabel(
                                    "\(check.name), \(check.ok ? "passed" : "needs attention"), details"
                                )
                        }.padding(.vertical, 8)
                        if check.id != model.setupChecks.last?.id { Divider() }
                    }
                }
                HStack {
                    Button("Check Again") { check() }
                    if !allChecksPassed {
                        Text("Open Details for the failed check, then go back to fix it.")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                }
            }
        case .reference:
            Text("Improve folder suggestions (optional)").font(.title2.weight(.semibold))
            feature(
                "Use your existing examples",
                "LoqSort can read up to 1,000 previously filed documents in your selected archive. Only choose this if the archive has been manually curated.",
                "books.vertical")
            feature(
                "Keep the contents private",
                "The reference stores encrypted patterns for local learning, not the original text. It never moves the sampled documents or sends them to a cloud service.",
                "lock.shield")
            Toggle(
                "Build a local reference from my selected archive at the end of setup",
                isOn: $buildReference)
            note(
                "This can take several minutes. Leave unchecked to skip. You can build or forget the local reference at any time in Settings.",
                "info.circle")
        case .rules:
            Text("Safe starting preferences").font(.title2.weight(.semibold))
            Label(
                "First dry run: preview only. Nothing moves, is renamed or created.",
                systemImage: "eye"
            )
            .font(.callout)
            Label(
                "Manual review starts enabled. You check every proposal before real filing.",
                systemImage: "checkmark.shield"
            )
            .font(.callout)
            VStack(alignment: .leading, spacing: 8) {
                PrefixExplanation(separator: config.prefixSeparator)
                HStack {
                    Text("Folder-name separator")
                    TextField("Separator", text: $config.prefixSeparator)
                        .textFieldStyle(.roundedBorder).frame(width: 88)
                        .accessibilityLabel("Folder-name separator")
                }
                Text(
                    "Choose 1–8 special characters you do not normally use in filenames. Default: two underscores (__)."
                )
                .font(.caption).foregroundStyle(.secondary)
                Toggle("Allow new folders named by a prefix", isOn: $config.createPrefixFolders)
                Text("Off: missing folders go to Review. On: create only during real filing.")
                    .font(.caption).foregroundStyle(.secondary)
            }
            Toggle("Notify me when documents have been processed", isOn: $config.notifications)
        case .finish:
            Text("Your setup at a glance").font(.title2.weight(.semibold))
            VStack(alignment: .leading, spacing: 8) {
                summaryRow("Inbox", config.inbox)
                summaryRow("Archive", config.archive)
                summaryRow("Local model", config.model)
                summaryRow("Filing mode", "Dry run · Manual review initially required")
                if config.hasSyncedFolderConsent {
                    summaryRow("iCloud Drive", "Downloaded files only · Apple syncs separately")
                }
                summaryRow(
                    "Archive reference",
                    buildReference ? "Build locally with your consent" : "Skip for now")
            }
            .padding(16).background(.quaternary.opacity(0.4), in: .rect(cornerRadius: 12))
            Toggle("I am ready for LoqSort to read my selected Inbox locally.", isOn: $agreed)
            note(
                "Start Dry Run: preview all proposals in Review Queue. No files move.\nWhen ready: Settings → Filing → turn off Dry run, then Save Settings. Confirm each file. You may later disable Require manual review if you accept automatic moves.",
                "checkmark.shield")
        }
    }

    @ViewBuilder private func installedStatus(_ checkName: String, success: String) -> some View {
        if let result = model.setupChecks.first(where: { $0.name == checkName }) {
            Label(
                result.ok ? success : "Needs attention",
                systemImage: result.ok ? "checkmark.circle.fill" : "exclamationmark.triangle"
            )
            .font(.callout).foregroundStyle(result.ok ? Color.green : Color.orange)
            .help(result.detail)
        }
    }

    private func checkLabel(_ name: String) -> String {
        switch name {
        case "Apple Vision": "Local text recognition"
        case "Model weights": "Local model files"
        case "Private inference": "Private AI connection"
        case "Filing folders": "Folder access"
        case "Local journal": "Local filing history"
        default: name
        }
    }

    private func feature(_ title: String, _ detail: String, _ symbol: String) -> some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: symbol).font(.title3).foregroundStyle(theme.text)
                .frame(width: 28, alignment: .center).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 4) {
                Text(title).font(.headline)
                Text(detail).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private func note(_ text: String, _ symbol: String) -> some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: symbol).foregroundStyle(theme.text).accessibilityHidden(true)
            Text(text).font(.callout).fixedSize(horizontal: false, vertical: true)
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(theme.tint.opacity(0.07), in: .rect(cornerRadius: 12))
    }

    private func iCloudConsent(_ title: String, allowed: Binding<Bool>) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Toggle("Allow iCloud Drive for this \(title)", isOn: allowed)
            Text(
                "Apple may sync files and filing changes. LoqSort reads downloaded files only. Manual review is enabled at first; you can change it later. Use Keep Downloaded in Finder."
            )
            .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        }
    }

    private func folderCard(_ title: String, path: Binding<String>, symbol: String) -> some View {
        HStack(spacing: 12) {
            Image(systemName: symbol).font(.title2).foregroundStyle(theme.text)
            VStack(alignment: .leading, spacing: 4) {
                Text(title).font(.headline)
                Text(
                    path.wrappedValue.isEmpty
                        ? "No folder selected"
                        : (path.wrappedValue as NSString).abbreviatingWithTildeInPath
                )
                .foregroundStyle(.secondary).lineLimit(2).truncationMode(.middle)
                .help(path.wrappedValue)
            }
            Spacer()
            Button("Choose Folder…") {
                let panel = NSOpenPanel()
                panel.canChooseDirectories = true
                panel.canChooseFiles = false
                panel.canCreateDirectories = true
                panel.allowsMultipleSelection = false
                panel.message = "Choose the local \(title.lowercased()) folder for LoqSort."
                if !path.wrappedValue.isEmpty {
                    panel.directoryURL = URL(fileURLWithPath: path.wrappedValue)
                }
                if panel.runModal() == .OK, let url = panel.url { path.wrappedValue = url.path }
            }
            .accessibilityLabel("Choose \(title) folder")
        }
        .padding(16)
        .background(.quaternary.opacity(0.4), in: .rect(cornerRadius: 12))
    }

    private func summaryRow(_ title: String, _ value: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 12) {
            Text(title).font(.callout.weight(.medium)).frame(width: 104, alignment: .leading)
            Text(value).font(.callout).foregroundStyle(.secondary)
                .lineLimit(1).truncationMode(.middle).help(value)
            Spacer(minLength: 0)
        }
    }

    private var allChecksPassed: Bool {
        model.setupChecks.count == 6 && model.setupChecks.allSatisfy(\.ok)
            && checkedChoices.map {
                $0.inbox == config.inbox && $0.archive == config.archive
                    && $0.model == config.model && $0.endpoint == config.endpoint
                    && $0.allowSyncedInbox == config.allowSyncedInbox
                    && $0.allowSyncedArchive == config.allowSyncedArchive
            } == true
    }

    private var separatorValid: Bool {
        let scalars = config.prefixSeparator.unicodeScalars
        return (1...8).contains(scalars.count)
            && scalars.allSatisfy {
                !"/\\:".unicodeScalars.contains($0)
                    && (CharacterSet.punctuationCharacters.contains($0)
                        || CharacterSet.symbols.contains($0))
            }
    }

    private var canContinue: Bool {
        guard !model.busy else { return false }
        switch step {
        case .inbox: return !config.inbox.isEmpty
        case .archive: return !config.archive.isEmpty && config.archive != config.inbox
        case .model:
            return !config.model.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                && !config.endpoint.isEmpty
        case .check: return allChecksPassed
        case .rules: return separatorValid
        case .finish: return allChecksPassed && agreed && separatorValid
        default: return true
        }
    }

    private var footer: some View {
        HStack(spacing: 16) {
            if step != .welcome {
                Button("Back") {
                    if let previous = SetupStep(rawValue: step.rawValue - 1) {
                        agreed = false
                        step = previous
                    }
                }.disabled(model.busy)
            }
            if model.busy {
                ProgressView().controlSize(.small)
                Text(model.status).font(.callout).foregroundStyle(.secondary)
            } else if step == .rules && !separatorValid {
                Text("Use 1–8 punctuation or symbol characters, without slashes or colons.")
                    .font(.caption).foregroundStyle(.orange)
            } else if step == .archive && config.archive == config.inbox && !config.archive.isEmpty
            {
                Text("Choose a different folder from the Inbox.").font(.caption).foregroundStyle(
                    .orange)
            }
            Spacer()
            Button(
                step == .finish ? "Start Dry Run" : step == .welcome ? "Get Started" : "Continue"
            ) {
                guard canContinue else { return }
                if step == .finish {
                    config.enabled = true
                    config.dryRun = true
                    config.reviewOnly = true
                    model.save(config, completingSetup: true, buildInitialReference: buildReference)
                } else if let next = SetupStep(rawValue: step.rawValue + 1) {
                    step = next
                    if next == .model && model.modelOptions == nil { model.inspectModels() }
                    if next == .check && model.setupChecks.isEmpty { check() }
                }
            }
            .buttonStyle(SetupPrimaryButtonStyle()).keyboardShortcut(.defaultAction)
            .disabled(!canContinue)
        }
        .padding(.horizontal, 32).padding(.vertical, 20)
    }

    private func invalidateCheck() {
        checkedChoices = nil
        model.setupChecks = []
        agreed = false
    }

    private func check() {
        checkedChoices = config
        model.checkSetup(config)
    }

    private func showFixture(_ target: SetupStep) {
        step = target
        if target == .model && model.modelOptions == nil { model.inspectModels() }
        if target == .check && model.setupChecks.isEmpty { check() }
        if target == .finish { agreed = true }
    }
}

/// Retain a clearly visible primary action even in a non-key window.
private struct SetupPrimaryButtonStyle: ButtonStyle {
    @Environment(\.brandTheme) private var theme
    @Environment(\.isEnabled) private var enabled
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.body.weight(.semibold))
            .foregroundStyle(enabled ? theme.onTint : Color.secondary)
            .padding(.horizontal, 20).padding(.vertical, 8)
            .background(
                enabled
                    ? theme.tint.opacity(configuration.isPressed ? 0.75 : 1)
                    : Color.secondary.opacity(0.12), in: .rect(cornerRadius: 8)
            )
            .contentShape(.rect(cornerRadius: 8))
    }
}
