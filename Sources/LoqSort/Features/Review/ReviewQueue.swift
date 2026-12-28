import SwiftUI

struct ReviewQueue: View {
    @Bindable var model: AppModel
    @Environment(\.brandTheme) private var theme
    @AppStorage("showReviewThumbnails") private var storedThumbnails = true
    @State private var fixtureThumbnails = true
    private var showThumbnails: Bool { model.fixture ? fixtureThumbnails : storedThumbnails }
    var body: some View {
        if model.state.queue.isEmpty {
            ContentUnavailableView(
                "Inbox is clear", systemImage: "tray",
                description: Text("Documents that need your attention will appear here.")
            )
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        } else {
            HStack(spacing: 0) {
                VStack(spacing: 0) {
                    HStack {
                        Text("Documents").font(.caption.weight(.medium)).foregroundStyle(.secondary)
                        Spacer()
                        Button {
                            if model.fixture {
                                fixtureThumbnails.toggle()
                            } else {
                                storedThumbnails.toggle()
                            }
                        } label: {
                            Image(systemName: showThumbnails ? "eye.fill" : "eye.slash")
                        }.buttonStyle(.plain)
                            .help(showThumbnails ? "Hide thumbnails" : "Show thumbnails")
                            .accessibilityLabel(
                                showThumbnails ? "Hide thumbnails" : "Show thumbnails")
                    }.padding(.horizontal, 12).padding(.vertical, 8)
                    Divider()
                    ScrollView {
                        LazyVStack(spacing: 4) {
                            ForEach(model.state.queue) { item in
                                Button {
                                    model.selection = item.id
                                } label: {
                                    HStack(alignment: .top, spacing: 8) {
                                        if showThumbnails {
                                            ReviewThumbnail(item: item, fixture: model.fixture)
                                        } else {
                                            Image(
                                                systemName: item.path.hasSuffix(".xlsx")
                                                    ? "tablecells" : "doc.text"
                                            )
                                            .foregroundStyle(.secondary)
                                        }
                                        VStack(alignment: .leading, spacing: 4) {
                                            Text(item.name).fontWeight(.medium).lineLimit(1)
                                                .truncationMode(.middle).help(item.name)
                                            if showThumbnails && !item.sender.isEmpty {
                                                Text(item.sender).font(.caption).lineLimit(2)
                                                    .foregroundStyle(.secondary)
                                            }
                                            Text(
                                                item.state == "preview"
                                                    ? "Dry run"
                                                    : item.state == "restored"
                                                        ? "Restored" : "Needs review"
                                            )
                                            .font(.caption).foregroundStyle(.secondary)
                                        }
                                        Spacer(minLength: 0)
                                    }
                                    .padding(8).frame(maxWidth: .infinity, alignment: .leading)
                                    .background(
                                        model.selection == item.id
                                            ? theme.selection : .clear,
                                        in: .rect(cornerRadius: 8)
                                    )
                                    .contentShape(Rectangle())
                                }.buttonStyle(.plain)
                            }
                        }.padding(8)
                    }
                }.frame(width: showThumbnails ? 260 : 212)
                Divider()
                if let item = model.state.queue.first(where: { $0.id == model.selection }) {
                    ReviewDetail(model: model, item: item).id(item)
                } else {
                    ContentUnavailableView("Select a document", systemImage: "doc.text")
                }
            }
        }
    }
}

private struct ReviewDetail: View {
    @Environment(\.brandTheme) private var theme
    let model: AppModel
    @State var item: ReviewItem
    @State private var confirmDuplicate = false
    @State private var learn = false
    @State private var keepOriginalName: Bool
    private let newPrefixFolder: String?
    init(model: AppModel, item: ReviewItem) {
        self.model = model
        _item = State(initialValue: item)
        _keepOriginalName = State(initialValue: item.keepOriginalName == true)
        newPrefixFolder = item.createFolder == true ? item.folder : nil
    }
    private var willCreateFolder: Bool {
        newPrefixFolder == item.folder && !model.state.folders.contains(item.folder)
    }
    var proposed: String {
        if keepOriginalName {
            return item.manualKeptFilename ?? "Enter a document date to replace the prefix."
        }
        return item.manualFilename ?? "Complete the required fields to preview the filename."
    }
    var body: some View {
        VStack(spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    HStack {
                        Image(systemName: "doc.text").font(.title2).foregroundStyle(theme.text)
                        Text(item.name).font(.title3.weight(.semibold)).textSelection(.enabled)
                        Spacer()
                        if item.path.lowercased().hasSuffix(".pdf") {
                            Button {
                                model.previewItem = item
                            } label: {
                                Label("Preview", systemImage: "eye")
                            }.buttonStyle(.glass).tint(nil)
                        }
                    }
                    .gridProbe("document-title", area: "", edge: "=detail<")
                    VStack(alignment: .leading, spacing: 8) {
                        HStack {
                            Label("Filing evidence score", systemImage: "checkmark.magnifyingglass")
                                .font(
                                    .headline)
                            Spacer()
                            Text(item.confidence, format: .percent.precision(.fractionLength(0)))
                                .monospacedDigit().fontWeight(.semibold)
                        }
                        ProgressView(value: item.confidence).tint(
                            item.confidence < model.state.config.threshold ? .orange : .green)
                        Text(item.reason).font(.callout).foregroundStyle(.secondary)
                        if let source = item.dateSource {
                            let label = source.replacingOccurrences(of: "_", with: " ")
                            Text(
                                item.dateFallback == true
                                    ? "Fallback date from \(label)" : "Date source · \(label)"
                            )
                            .font(.caption).foregroundStyle(.secondary)
                        }
                        if !item.evidence.isEmpty {
                            Text(item.evidence.joined(separator: " · ")).font(.caption)
                                .foregroundStyle(
                                    .secondary)
                        }
                    }.padding(16).background(.quaternary.opacity(0.45), in: .rect(cornerRadius: 12))
                        .gridProbe("document-evidence", area: "", edge: "=detail<")
                    if let suggestions = item.suggestions, !suggestions.isEmpty {
                        VStack(alignment: .leading, spacing: 8) {
                            Label("Suggested folders", systemImage: "folder.badge.questionmark")
                                .font(.headline)
                            Text(
                                "Choose a folder suggestion or set one manually. Suggestions do not guarantee correct filing."
                            )
                            .font(.caption).foregroundStyle(.secondary)
                            ForEach(suggestions) { suggestion in
                                Button {
                                    item.folder = suggestion.folder
                                } label: {
                                    HStack {
                                        Image(
                                            systemName: item.folder == suggestion.folder
                                                ? "checkmark.circle.fill" : "circle"
                                        )
                                        .foregroundStyle(
                                            item.folder == suggestion.folder
                                                ? theme.text : Color.secondary)
                                        Text(suggestion.folder).lineLimit(1).truncationMode(.middle)
                                            .foregroundStyle(
                                                item.folder == suggestion.folder
                                                    ? theme.text : Color.primary)
                                        Spacer()
                                        if suggestion.method == "classifier" {
                                            Text("Learned match").font(.caption).foregroundStyle(
                                                .secondary)
                                        } else {
                                            Text(
                                                suggestion.similarity,
                                                format: .percent.precision(.fractionLength(0))
                                            )
                                            .monospacedDigit().foregroundStyle(.secondary)
                                        }
                                    }
                                    .padding(.horizontal, 12).padding(.vertical, 4)
                                    .background(
                                        item.folder == suggestion.folder
                                            ? theme.selection : Color.primary.opacity(0.05),
                                        in: .rect(cornerRadius: 8)
                                    )
                                    .contentShape(Rectangle())
                                }.buttonStyle(.plain)
                                    .accessibilityAddTraits(
                                        item.folder == suggestion.folder ? .isSelected : []
                                    )
                                    .disabled(
                                        model.busy
                                            || !model.state.folders.contains(suggestion.folder)
                                    )
                                    .help(suggestion.folder)
                            }
                        }.gridProbe("archive-suggestions", area: "", edge: "=detail<")
                    }
                    Grid(alignment: .leading, horizontalSpacing: 12, verticalSpacing: 12) {
                        input("Document date", "YYYY-MM-DD", $item.date)
                        input("Type", "Rechnung", $item.kind)
                        input("Sender", "Organization", $item.sender)
                        input("Description (optional)", "Short subject", $item.description)
                        GridRow {
                            Text("Archive folder").foregroundStyle(.secondary)
                            Picker("Archive folder", selection: $item.folder) {
                                Text("Choose a folder").tag("")
                                ForEach(model.state.folders, id: \.self) { Text($0).tag($0) }
                                if let folder = newPrefixFolder,
                                    !model.state.folders.contains(folder)
                                {
                                    Text("\(folder) (new folder)").tag(folder)
                                }
                            }.labelsHidden()
                        }
                    }.textFieldStyle(.roundedBorder).gridProbe(
                        "document-fields", area: "", edge: "=detail<")
                }.padding(20).frame(maxWidth: .infinity, alignment: .leading).gridArea(
                    "document-detail")
            }
            Divider()
            VStack(alignment: .leading, spacing: 8) {
                if item.proposal?.isEmpty != false {
                    Label(
                        "Check Inbox again to refresh this proposal.",
                        systemImage: "arrow.clockwise"
                    )
                    .font(.caption).foregroundStyle(.secondary)
                }
                if item.duplicate == true {
                    Toggle("Keep and file this separate copy", isOn: $confirmDuplicate)
                }
                if !model.state.config.dryRun {
                    Toggle("Learn from this confirmed filing", isOn: $learn).disabled(model.busy)
                        .help(
                            "Keeps encrypted local learning features only. Undo forgets this confirmation."
                        )
                }
                Toggle("Keep original filename", isOn: $keepOriginalName).disabled(model.busy)
                    .help(
                        "Preserve the filename, replacing a valid folder prefix with the document date. A filename collision requires review."
                    )
                if keepOriginalName && item.manualPrefixRemainder != nil {
                    Text("The folder prefix is replaced by the document date.")
                        .font(.caption).foregroundStyle(.secondary)
                }
                HStack(alignment: .center, spacing: 12) {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(
                            keepOriginalName && item.manualPrefixRemainder == nil
                                ? "Original filename" : "Proposed filename"
                        ).font(
                            .caption.weight(.medium)
                        ).foregroundStyle(.secondary)
                        Text(proposed).font(.system(.callout, design: .monospaced))
                            .lineLimit(1).truncationMode(.middle).help(proposed).textSelection(
                                .enabled)
                    }
                    Spacer(minLength: 8)
                    Button {
                        model.approve(
                            item, confirmDuplicate: confirmDuplicate, learn: learn,
                            keepOriginalName: keepOriginalName)
                    } label: {
                        Label(
                            model.state.config.dryRun
                                ? "Record Dry Run"
                                : willCreateFolder
                                    ? "Create Folder & File Document"
                                    : keepOriginalName && item.manualPrefixRemainder == nil
                                        ? "File without Renaming"
                                        : learn ? "File & Learn" : "File Document",
                            systemImage: model.state.config.dryRun ? "eye" : "folder")
                    }.buttonStyle(.glassProminent).keyboardShortcut(.return, modifiers: .command)
                        .disabled(
                            model.busy || item.proposal?.isEmpty != false
                                || (item.duplicate == true && !confirmDuplicate)
                                || item.folder.isEmpty
                                || (keepOriginalName
                                    ? item.manualKeptFilename == nil : item.manualFilename == nil)
                        )
                }
            }.padding(20).frame(maxWidth: .infinity, alignment: .leading)
        }
    }
    func input(_ title: String, _ hint: String, _ value: Binding<String>) -> some View {
        GridRow {
            Text(title).foregroundStyle(.secondary)
            TextField(hint, text: value).accessibilityLabel(title)
        }
    }
}
