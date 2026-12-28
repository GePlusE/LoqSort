import SwiftUI

/// A fictional, live example of the configured filename shortcut.
/// This view never consults the user's files or folders.
struct PrefixExplanation: View {
    @Environment(\.brandTheme) private var theme
    let separator: String

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Want to decide the destination yourself?")
                .font(.headline)
            Text(
                "Start a document’s filename with the archive folder name, followed by your chosen separator and the normal filename."
            )
            .font(.callout).foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
            VStack(alignment: .leading, spacing: 8) {
                Text("Rename Rechnung.pdf in your Inbox to:").font(.caption).foregroundStyle(
                    .secondary)
                HStack(spacing: 0) {
                    Text("Telekom").fontWeight(.semibold).foregroundStyle(theme.text)
                    Text(separator.isEmpty ? "…" : separator)
                        .fontWeight(.semibold).foregroundStyle(theme.text)
                        .padding(.horizontal, 4)
                        .background(theme.tint.opacity(0.13), in: .rect(cornerRadius: 4))
                    Text("Rechnung.pdf")
                }
                .font(.callout.monospaced())
                .lineLimit(1).truncationMode(.middle)
                .accessibilityLabel(
                    "Example filename: Telekom, separator \(separator), Rechnung dot PDF")
                HStack(spacing: 8) {
                    Image(systemName: "arrow.turn.down.right").foregroundStyle(.secondary)
                    Image(systemName: "folder").foregroundStyle(theme.text)
                    Text("Archive / Telekom").font(.callout.weight(.medium))
                    Spacer(minLength: 0)
                    Text("Chosen folder").font(.caption).foregroundStyle(.secondary)
                }
                .accessibilityElement(children: .combine)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(.quaternary.opacity(0.45), in: .rect(cornerRadius: 8))
            Text(
                "A valid prefix takes priority over the AI’s folder suggestion. Safety checks still apply. Without the separator, LoqSort suggests a folder as usual."
            )
            .font(.caption).foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
        }
    }
}
