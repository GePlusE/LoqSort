import SwiftUI

struct HistoryView: View {
    @Environment(\.brandTheme) private var theme
    let model: AppModel
    var body: some View {
        if model.state.history.isEmpty {
            ContentUnavailableView(
                "No filing history yet", systemImage: "clock",
                description: Text("Dry runs, reviews and file moves will appear here.")
            )
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        } else {
            List(model.state.history) { event in
                HStack(alignment: .top, spacing: 12) {
                    Image(
                        systemName: event.canUndo
                            ? "folder.fill"
                            : event.action == "Undo" ? "arrow.uturn.backward" : "doc.text"
                    )
                    .foregroundStyle(theme.text).frame(width: 32, height: 32).background(
                        .quaternary, in: .rect(cornerRadius: 8))
                    VStack(alignment: .leading, spacing: 4) {
                        Text(event.name.isEmpty ? event.action : event.name).font(.headline)
                        Text(
                            event.name.isEmpty
                                ? event.detail
                                : "\(event.phase == "failed" ? "Action blocked" : event.action) · \(event.detail)"
                        ).foregroundStyle(.secondary).textSelection(.enabled)
                        if let date = ISO8601DateFormatter().date(from: event.at) {
                            Text(date.formatted(date: .abbreviated, time: .shortened)).font(
                                .caption
                            )
                            .foregroundStyle(.secondary)
                        }
                    }
                    Spacer()
                    if event.canUndo {
                        Button(model.state.config.dryRun ? "Preview Undo" : "Undo") {
                            model.undo(event)
                        }
                        .buttonStyle(.bordered).disabled(model.busy)
                    } else if event.phase == "undone" {
                        Text("Restored").font(.caption).foregroundStyle(.secondary)
                    }
                }.padding(.vertical, 8)
            }.listStyle(.inset)
        }
    }
}
