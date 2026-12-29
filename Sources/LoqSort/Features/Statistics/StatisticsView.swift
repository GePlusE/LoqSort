import SwiftUI

struct StatisticsView: View {
    @Bindable var model: AppModel
    @Environment(\.brandTheme) private var theme
    private var stats: FilingStatistics { model.state.statistics ?? FilingStatistics() }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Space.xxl) {
                VStack(alignment: .leading, spacing: Space.md) {
                    Text("Filing activity").font(.headline)
                    HStack(spacing: Space.md) {
                        metric("Filed", stats.filed, "tray.and.arrow.down")
                        metric("Restored", stats.undone, "arrow.uturn.backward")
                        metric("Net filed", stats.netFiled, "checkmark.circle")
                        metric("In Review", stats.pending, "tray.2")
                    }
                    Text("All recorded moves in this journal. Net filed excludes restored moves.")
                        .font(.callout).foregroundStyle(.secondary)
                }.gridProbe("stats-activity", area: "", edge: "=stats<")

                HStack(alignment: .top, spacing: Space.lg) {
                    feedback
                        .frame(minWidth: 320, maxWidth: .infinity, alignment: .leading)
                    VStack(alignment: .leading, spacing: Space.xxl) {
                        FilingBreakdownView(stats: stats)
                            .gridProbe("stats-breakdown", area: "", edge: "=stats-right<")
                        archiveOverview
                            .gridProbe("stats-archive", area: "", edge: "=stats-right<")
                    }
                    .frame(minWidth: 240, maxWidth: .infinity, alignment: .leading)
                }
                .gridProbe("stats-sections", area: "", edge: "=stats<")
            }
            .padding(Space.xxl)
            .frame(maxWidth: .infinity, alignment: .leading)
        }.frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    private var feedback: some View {
        VStack(alignment: .leading, spacing: Space.md) {
            Text("Review feedback").font(.headline)
            if stats.tracked == 0 {
                Label("No measured filings yet", systemImage: "info.circle")
                    .foregroundStyle(.secondary)
                Text(
                    "Keep Require manual review enabled. When ready to file, turn off Dry run and confirm or correct each document. Completed moves contribute feedback here."
                )
                .font(.callout).foregroundStyle(.secondary)
            } else {
                Grid(alignment: .leading, horizontalSpacing: Space.md, verticalSpacing: Space.sm) {
                    GridRow {
                        Text("Decision").foregroundStyle(.secondary)
                        Text("Folder").fontWeight(.medium).gridColumnAlignment(.trailing)
                        Text("Filename").fontWeight(.medium).gridColumnAlignment(.trailing)
                    }
                    Divider().gridCellColumns(3)
                    feedbackRow("Confirmed", stats.folderAccepted, stats.nameAccepted)
                    feedbackRow("Corrected", stats.folderCorrected, stats.nameCorrected)
                    feedbackRow("No proposal", stats.folderNone, stats.nameNone)
                    feedbackRow("Not scored", stats.folderUnrated, stats.nameUnrated)
                    GridRow {
                        Text("Original-name choice")
                        Text("—").foregroundStyle(.secondary)
                        Text(stats.nameKept.formatted()).monospacedDigit()
                    }
                }
                .font(.callout)
                .padding(Space.md)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(.quaternary.opacity(0.5), in: .rect(cornerRadius: 12))
                VStack(alignment: .leading, spacing: Space.xs) {
                    Text("Confirmed / corrected by route").font(.caption.weight(.medium))
                        .foregroundStyle(
                            .secondary)
                    LabeledContent(
                        "Filename prefix",
                        value: "\(stats.prefixAccepted) / \(stats.prefixCorrected)")
                    LabeledContent(
                        "Other suggestions",
                        value: "\(stats.suggestedAccepted) / \(stats.suggestedCorrected)"
                    )
                    LabeledContent("Renamed", value: stats.renamed.formatted())
                }.font(.callout).monospacedDigit()
            }
            Text(
                "Compares your decision with the proposed or first-ranked folder and complete filename, not model confidence. Previewed or restored plans may already contain edits, so they are not scored. Undo excludes the move."
            )
            .font(.caption).foregroundStyle(.secondary)
            if stats.legacy > 0 {
                Text("\(stats.legacy) earlier net filings have no recorded feedback.")
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var archiveOverview: some View {
        VStack(alignment: .leading, spacing: Space.md) {
            Text("Archive overview").font(.headline)
            if let archive = model.archiveStatistics {
                HStack(spacing: Space.sm) {
                    metric("Files", archive.files, "doc.on.doc")
                    metric("Folders", archive.folders, "folder")
                }
                VStack(alignment: .leading, spacing: Space.sm) {
                    LabeledContent("Supported documents", value: archive.documents.formatted())
                    LabeledContent(
                        "File size",
                        value: ByteCountFormatter.string(
                            fromByteCount: Int64(archive.bytes), countStyle: .file)
                    )
                    if archive.partial || archive.skipped > 0 {
                        Label(
                            archive.partial
                                ? "Partial count · \(archive.skipped) skipped"
                                : "\(archive.skipped) entries skipped", systemImage: "info.circle"
                        )
                        .foregroundStyle(.secondary)
                    }
                    if let counted = model.archiveCountedAt {
                        Text("Counted \(counted.formatted(date: .abbreviated, time: .shortened))")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                }.font(.callout).monospacedDigit()
            } else {
                Label("Archive has not been counted", systemImage: "folder")
                    .font(.callout).foregroundStyle(.secondary)
            }
            Button {
                model.countArchive()
            } label: {
                Label(
                    model.archiveStatistics == nil ? "Count Archive" : "Refresh Archive",
                    systemImage: "arrow.clockwise")
            }
            .buttonStyle(.borderedProminent)
            .disabled(model.busy || !model.state.config.enabled)
            .help("Count local file and folder attributes without opening documents")
            if let error = model.archiveStatisticsError {
                Label(error, systemImage: "exclamationmark.triangle")
                    .font(.callout).foregroundStyle(.secondary)
            }
            if model.countingArchive {
                ProgressView("Counting local file attributes…").controlSize(.small)
            }
            Text(
                "Counts visible local files and folders except Inbox, hidden entries, package folders, symbolic links and placeholders. Supported means PDF, Word and Excel. File size is logical size. No document contents are opened or shared."
            )
            .font(.caption).foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func feedbackRow(_ title: String, _ folder: Int, _ name: Int) -> some View {
        GridRow {
            Text(title)
            Text(folder.formatted()).monospacedDigit()
            Text(name.formatted()).monospacedDigit()
        }
    }

    private func metric(_ title: String, _ count: Int, _ icon: String) -> some View {
        VStack(alignment: .leading, spacing: Space.sm) {
            Label(title, systemImage: icon).font(.callout).foregroundStyle(
                title == "Filed" ? theme.text : Color.secondary
            )
            .lineLimit(1).minimumScaleFactor(0.8)
            Text(count.formatted()).font(.title2.weight(.semibold)).monospacedDigit()
                .lineLimit(1).minimumScaleFactor(0.7)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(Space.md)
        .background(.quaternary.opacity(0.5), in: .rect(cornerRadius: 12))
        .accessibilityElement(children: .combine)
    }
}
