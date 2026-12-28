import SwiftUI

struct HistoryView: View {
    @Environment(\.brandTheme) private var theme
    @Bindable var model: AppModel
    @FocusState private var searching: Bool
    @State private var filedOnly = false

    private var results: [AuditEvent] {
        model.state.history.filter {
            (!filedOnly || ($0.action == "Filed" && $0.phase == "complete"))
                && $0.matches(model.historyQuery)
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 12) {
                HStack(spacing: 8) {
                    Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                    TextField("Search filenames or archive folders", text: $model.historyQuery)
                        .textFieldStyle(.plain)
                        .focused($searching)
                        .accessibilityLabel("Search history")
                    if !model.historyQuery.isEmpty {
                        Button {
                            model.historyQuery = ""
                        } label: {
                            Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary)
                        }
                        .buttonStyle(.plain)
                        .help("Clear search")
                        .accessibilityLabel("Clear search")
                    }
                }
                .padding(8)
                .background(.quaternary, in: .rect(cornerRadius: 8))
                Toggle("Filed only", isOn: $filedOnly)
                    .help("Show only documents that are still recorded as filed")
                Text("\(results.count.formatted()) \(results.count == 1 ? "entry" : "entries")")
                    .monospacedDigit().foregroundStyle(.secondary)
                    .accessibilityLabel("\(results.count) matching history entries")
            }
            .padding(.horizontal, 24).padding(.vertical, 12)
            .gridProbe("history-search", area: "", edge: "=history<")
            Divider()
            if model.state.history.isEmpty {
                ContentUnavailableView(
                    "No filing history yet", systemImage: "clock",
                    description: Text("Dry runs, reviews and file moves will appear here.")
                )
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else if results.isEmpty {
                ContentUnavailableView {
                    Label("No matching entries", systemImage: "magnifyingglass")
                } description: {
                    Text("Try part of the original filename, archived filename or archive folder.")
                } actions: {
                    Button("Clear Filters") {
                        model.historyQuery = ""
                        filedOnly = false
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                List(results) { event in
                    row(event)
                }
                .listStyle(.inset)
            }
        }
        .tint(theme.text)
        .onKeyPress(.escape) {
            guard searching, !model.historyQuery.isEmpty else { return .ignored }
            model.historyQuery = ""
            return .handled
        }
        .onChange(of: model.historySearchRequested, initial: true) {
            if model.historySearchRequested {
                searching = true
                model.historySearchRequested = false
            }
        }
    }

    private func row(_ event: AuditEvent) -> some View {
        HStack(alignment: .top, spacing: 12) {
            Image(
                systemName: event.canUndo
                    ? "folder.fill"
                    : event.action == "Undo" ? "arrow.uturn.backward" : "doc.text"
            )
            .foregroundStyle(theme.text).frame(width: 32, height: 32).background(
                .quaternary, in: .rect(cornerRadius: 8))
            VStack(alignment: .leading, spacing: 4) {
                Text(event.name.isEmpty ? event.action : event.name)
                    .font(.headline).lineLimit(1).truncationMode(.middle)
                    .help(event.name)
                Text(
                    event.name.isEmpty
                        ? event.detail
                        : "\(event.phase == "failed" ? "Action blocked" : event.action) · \(event.detail)"
                )
                .foregroundStyle(.secondary).textSelection(.enabled)
                .lineLimit(2).truncationMode(.middle).help(event.detail)
                if let folder = event.destinationFolder {
                    Label(folder, systemImage: "folder")
                        .font(.caption).foregroundStyle(.secondary)
                        .lineLimit(1).truncationMode(.middle)
                        .help("Last recorded archive folder: \(folder)")
                }
                if let date = ISO8601DateFormatter().date(from: event.at) {
                    Text(date.formatted(date: .abbreviated, time: .shortened))
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            Spacer(minLength: 8)
            if event.canUndo {
                HStack(spacing: 8) {
                    Button("Show in Finder") { model.reveal(event) }
                        .buttonStyle(.bordered)
                        .disabled(model.busy)
                        .help("Show the filed document in Finder")
                        .accessibilityLabel("Show in Finder")
                    Button(model.state.config.dryRun ? "Preview Undo" : "Undo & Review") {
                        model.undo(event, reviewAfterUndo: true)
                    }
                    .buttonStyle(.bordered).disabled(model.busy)
                    .help("Return the document to the Inbox to choose a different folder")
                }
            } else if event.phase == "undone" {
                Text("Restored").font(.caption).foregroundStyle(.secondary)
            }
        }
        .padding(.vertical, 8)
        .contextMenu {
            if event.canUndo {
                Button("Show in Finder") { model.reveal(event) }.disabled(model.busy)
                Button(model.state.config.dryRun ? "Preview Undo" : "Undo & Review") {
                    model.undo(event, reviewAfterUndo: true)
                }
                .disabled(model.busy)
            }
        }
    }
}
