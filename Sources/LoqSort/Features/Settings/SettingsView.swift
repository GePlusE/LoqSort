import AppKit
import SwiftUI

struct PreferencesView: View {
    let model: AppModel
    @AppStorage("useSystemAccent") private var useSystemAccent = false
    @State private var fixtureSystemAccent = false
    @State private var config: FilingConfig
    @State private var online: SetupAction?
    @State private var senderName = ""
    @State private var destination = ""
    @State private var referenceAction: ReferenceAction?
    @State private var confirmAutomatic = false
    enum ReferenceAction: String, Identifiable {
        case build, clear
        var id: Self { self }
    }
    enum SetupAction: String, Identifiable {
        case page, download
        var id: Self { self }
    }

    init(model: AppModel) {
        self.model = model
        var initial = model.state.config
        if model.fixture && ProcessInfo.processInfo.environment["APP_SNAPSHOT_FILING"] == "1" {
            initial.allowSyncedInbox = true
            initial.reviewOnly = true
        }
        _config = State(initialValue: initial)
    }
    var body: some View {
        VStack(spacing: 0) {
            if model.busy {
                VStack(alignment: .leading, spacing: 8) {
                    Label("Settings are temporarily read-only", systemImage: "lock")
                        .font(.headline)
                    Text(
                        "You can keep browsing. Changes are available after the current operation finishes."
                    )
                    .font(.callout).foregroundStyle(.secondary)
                    if let progress = model.scanProgress, progress.total > 0 {
                        ProgressView(value: Double(progress.checked), total: Double(progress.total))
                        {
                            Text(model.progressText)
                        }
                    } else {
                        ProgressView(model.status)
                    }
                }.padding(16).frame(maxWidth: .infinity, alignment: .leading)
                Divider()
            } else if let summary = model.lastScanSummary {
                Label(summary, systemImage: "checkmark.circle")
                    .font(.callout).foregroundStyle(.secondary)
                    .padding(12).frame(maxWidth: .infinity, alignment: .leading)
                Divider()
            }
            ScrollViewReader { proxy in
                Form {
                    Section("Folders") {
                        location("Inbox", $config.inbox)
                        Toggle("Allow iCloud Drive for this Inbox", isOn: $config.allowSyncedInbox)
                            .disabled(model.busy)
                        location("Archive", $config.archive)
                        Toggle(
                            "Allow iCloud Drive for this Archive", isOn: $config.allowSyncedArchive
                        )
                        .disabled(model.busy)
                        Text(
                            "Apple may sync those folders independently of LoqSort. Only already downloaded files are processed. Manual review is recommended; other cloud providers remain blocked."
                        )
                        .font(.caption).foregroundStyle(.secondary)
                        Text("Archive destinations are first-level folders.")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                    if config.archive == model.state.config.archive {
                        Section("Local archive reference") {
                            Text("\(model.state.referenceCount ?? 0) local reference examples")
                            Text(
                                "Build from up to 1,000 previously curated documents. Learns locally without moving files or storing raw document text. Rebuild to use the new classifier. Confirm only if the archive has been manually checked."
                            )
                            .font(.caption).foregroundStyle(.secondary)
                            HStack {
                                Button("Build Local Reference…") { referenceAction = .build }
                                    .disabled(
                                        model.busy)
                                Button("Forget Reference…") { referenceAction = .clear }
                                    .disabled(model.busy || (model.state.referenceCount ?? 0) == 0)
                            }
                        }
                    }
                    Section("Manual folder choice (filename prefix)") {
                        PrefixExplanation(separator: config.prefixSeparator)
                        TextField("Folder-name separator", text: $config.prefixSeparator).disabled(
                            model.busy)
                        Text(
                            "Use one to eight punctuation or symbol characters, without slashes or colons. Default is two underscores (__). Choose a separator that your ordinary filenames do not use."
                        )
                        .font(.caption).foregroundStyle(.secondary)
                        Toggle(
                            "Allow new folders named by a prefix", isOn: $config.createPrefixFolders
                        )
                        .disabled(
                            model.busy)
                        Text(
                            "Off: an unknown folder goes to Review. On: an eligible prefix can create a top-level archive folder during real filing. Dry run only previews it; Undo restores the file, not the folder."
                        )
                        .font(.caption).foregroundStyle(.secondary)
                        Toggle(
                            "Keep original filename if naming is uncertain",
                            isOn: $config.keepOriginalOnPrefix
                        ).disabled(model.busy)
                        Text(
                            "Only for an existing folder explicitly named by a valid filename prefix. When the metadata is not confirmed, keep the full existing filename instead of guessing. Manual review and dry run still apply."
                        )
                        .font(.caption).foregroundStyle(.secondary)
                    }
                    Section("Filing") {
                        Toggle("Dry run", isOn: $config.dryRun).disabled(model.busy).id("filing")
                        Toggle("Require manual review", isOn: $config.reviewOnly)
                            .disabled(model.busy)
                        if config.hasSyncedFolderConsent {
                            Label(
                                "Automatic moves in iCloud Drive may sync to your other devices.",
                                systemImage: "exclamationmark.triangle"
                            )
                            .font(.caption).foregroundStyle(
                                config.reviewOnly ? Color.secondary : Color.orange)
                        }
                        Text(
                            "When off, eligible documents can be filed automatically. Learned and similar-document suggestions alone never authorize automatic filing."
                        )
                        .font(.caption).foregroundStyle(.secondary)
                        LabeledContent("Minimum evidence score") {
                            Slider(value: $config.threshold, in: 0...1, step: 0.01).frame(
                                maxWidth: 160
                            )
                            .disabled(
                                model.busy)
                            Text(config.threshold, format: .percent).monospacedDigit().frame(
                                width: 44, alignment: .trailing)
                        }
                        TextField(
                            "Earliest document year", value: $config.minYear,
                            format: .number.grouping(.never)
                        ).disabled(model.busy)
                        Toggle("Notify after processing", isOn: $config.notifications).disabled(
                            model.busy)
                        Toggle(
                            "Start at login",
                            isOn: Binding(get: { model.loginEnabled }, set: { model.setLogin($0) })
                        ).disabled(model.busy)
                    }
                    if config.archive == model.state.config.archive {
                        Section("Approved sender mappings") {
                            ForEach(config.senderFolders.keys.sorted(), id: \.self) { sender in
                                LabeledContent(sender) {
                                    Text(config.senderFolders[sender] ?? "")
                                    Button("Remove") {
                                        config.senderFolders.removeValue(forKey: sender)
                                    }.disabled(
                                        model.busy)
                                }
                            }
                            TextField("Sender as printed", text: $senderName).disabled(model.busy)
                            Picker("Destination", selection: $destination) {
                                Text("Choose a folder").tag("")
                                ForEach(model.state.folders, id: \.self) { Text($0).tag($0) }
                            }.disabled(model.busy)
                            Button("Add or Update Mapping") {
                                config.senderFolders[
                                    senderName.trimmingCharacters(in: .whitespacesAndNewlines)] =
                                    destination
                                senderName = ""
                            }.disabled(
                                model.busy
                                    || senderName.trimmingCharacters(in: .whitespacesAndNewlines)
                                        .isEmpty
                                    || destination.isEmpty)
                        }
                    }
                    Section("Local Ollama") {
                        LocalModelPicker(options: model.modelOptions, modelName: $config.model)
                            .disabled(model.busy).id("ollama")
                        Button("Check Hardware and Installed Models") { model.inspectModels() }
                            .disabled(
                                model.busy)
                        TextField("Private endpoint", text: $config.endpoint).disabled(model.busy)
                        HStack {
                            Button("Get Ollama…") { online = .page }.disabled(model.busy)
                            Button("Download Model…") { online = .download }.disabled(model.busy)
                            Spacer()
                        }
                        Text(
                            "Only setup uses the internet. Document processing uses a private loopback connection and verified local weights."
                        )
                        .font(.caption).foregroundStyle(.secondary)
                    }
                    Section("Appearance") {
                        Toggle(
                            "Use system accent color",
                            isOn: model.fixture ? $fixtureSystemAccent : $useSystemAccent
                        )
                        .disabled(model.busy)
                        Text(
                            "LoqSort uses its indigo accent by default. Choose your Mac’s accent instead if you prefer."
                        )
                        .font(.caption).foregroundStyle(.secondary)
                    }
                }.formStyle(.grouped)
                    .task {
                        guard model.fixture,
                            ProcessInfo.processInfo.environment["APP_SNAPSHOT_FILING"] == "1"
                        else { return }
                        try? await Task.sleep(for: .milliseconds(150))
                        proxy.scrollTo("filing", anchor: .top)
                    }
            }
            Divider()
            HStack {
                Spacer()
                Button("Save Settings") {
                    if needsAutomaticConfirmation {
                        confirmAutomatic = true
                    } else {
                        savePreferences()
                    }
                }.buttonStyle(.glassProminent).keyboardShortcut(.defaultAction)
                    .disabled(model.busy || config == model.state.config)
            }.padding(16)
        }
        .onChange(of: config.inbox) { config.allowSyncedInbox = false }
        .onChange(of: config.archive) {
            config.allowSyncedArchive = false
            config.senderFolders = [:]
            destination = ""
        }
        .confirmationDialog(
            "Enable automatic filing?", isPresented: $confirmAutomatic, titleVisibility: .visible
        ) {
            Button("Enable Automatic Filing") { savePreferences() }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text(
                (config.dryRun
                    ? "Dry run still prevents moves. Once it is off, eligible files may move without your confirmation."
                    : "Waiting and new documents may be moved and renamed without your confirmation.")
                    + (config.hasSyncedFolderConsent
                        ? " iCloud Drive can sync incorrect moves to your other devices." : "")
                    + " Keep a backup. Other filing safety checks still apply."
            )
        }
        .alert(item: $referenceAction) { action in
            let build = action == .build
            return Alert(
                title: Text(
                    build ? "Read the curated archive locally?" : "Forget the local reference?"),
                message: Text(
                    build
                        ? "LoqSort samples downloaded documents on this Mac. No reference data is sent to an AI provider; no documents are moved. Use only a manually curated archive. This may take several minutes. Check Inbox again afterward."
                        : "Deletes reference examples and confirmed learning for this archive. Your documents are not changed."
                ),
                primaryButton: .default(Text(build ? "Build Reference" : "Forget")) {
                    if build { model.buildReference() } else { model.clearReference() }
                }, secondaryButton: .cancel())
        }
        .alert(item: $online) { action in
            let download = action == .download
            return Alert(
                title: Text(
                    download ? "Download \(config.model)?" : "Open Ollama’s download page?"),
                message: Text(
                    download
                        ? "This connects to the Ollama registry and stores the model on this Mac. The download may be several gigabytes."
                        : "Your browser will connect to ollama.com to download the Mac installer."),
                primaryButton: .default(Text(download ? "Download Model" : "Open Page")) {
                    model.onlineSetup(
                        download: download, model: config.model, endpoint: config.endpoint,
                        refreshModels: true)
                }, secondaryButton: .cancel())
        }
    }
    private var needsAutomaticConfirmation: Bool {
        let previous = model.state.config
        return !config.reviewOnly
            && (previous.reviewOnly || (previous.dryRun && !config.dryRun)
                || previous.inbox != config.inbox || previous.archive != config.archive
                || previous.allowSyncedInbox != config.allowSyncedInbox
                || previous.allowSyncedArchive != config.allowSyncedArchive)
    }

    private func savePreferences() {
        config.enabled = true
        model.save(config)
    }

    private func location(_ label: String, _ path: Binding<String>) -> some View {
        LabeledContent(label) {
            Text((path.wrappedValue as NSString).abbreviatingWithTildeInPath)
                .foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle).help(
                    path.wrappedValue)
            Button("Choose…") {
                let panel = NSOpenPanel()
                panel.canChooseDirectories = true
                panel.canChooseFiles = false
                panel.canCreateDirectories = true
                panel.allowsMultipleSelection = false
                if panel.runModal() == .OK, let url = panel.url { path.wrappedValue = url.path }
            }.accessibilityLabel("Choose \(label) folder").disabled(model.busy)
        }
    }
}
