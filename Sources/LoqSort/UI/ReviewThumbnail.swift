import AppKit
import LoqSortKit
import SwiftUI

/// The row owns only its current in-memory thumbnail. Leaving the visible
/// list releases it; no personal thumbnails are written to cache or logs.
struct ReviewThumbnail: View {
    let item: ReviewItem
    let fixture: Bool
    @State private var bitmap: NSImage?

    private var isPDF: Bool { item.path.lowercased().hasSuffix(".pdf") }
    private var isSpreadsheet: Bool { item.path.lowercased().hasSuffix(".xlsx") }
    private var thumbnailKey: String { item.id + (item.previewStamp ?? "") + item.path }

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 4).fill(.white)
            if let bitmap {
                Image(nsImage: bitmap)
                    .resizable().scaledToFit()
                    .padding(4)
            } else if !isPDF {
                // A metadata card, not a reconstruction of an Office page.
                VStack(alignment: .leading, spacing: 4) {
                    HStack(spacing: 4) {
                        Image(systemName: isSpreadsheet ? "tablecells" : "doc.text")
                        Text(isSpreadsheet ? "XLSX" : "DOCX").fontWeight(.semibold)
                    }.font(.system(size: 9)).foregroundStyle(
                        isSpreadsheet ? Color.green : Color.blue)
                    Divider()
                    Text(item.sender.isEmpty ? "Document" : item.sender)
                        .font(.system(size: 9, weight: .semibold)).lineLimit(1).foregroundStyle(
                            Color.black)
                    Text(item.kind).font(.system(size: 8)).lineLimit(2).foregroundStyle(Color.black)
                    Text(item.description).font(.system(size: 8)).lineLimit(2).foregroundStyle(
                        Color.black)
                    Spacer(minLength: 0)
                }.foregroundStyle(Color.black).environment(\.colorScheme, .light).padding(8)
            } else {
                Image(systemName: "doc.richtext")
                    .font(.title2).foregroundStyle(Color.gray)
            }
        }
        .frame(width: 76, height: 104)
        .clipShape(.rect(cornerRadius: 4))
        .overlay { RoundedRectangle(cornerRadius: 4).strokeBorder(.primary.opacity(0.13)) }
        .accessibilityHidden(true)
        .help(isPDF ? "First-page preview" : "Document metadata, not page preview")
        .task(id: thumbnailKey) {
            bitmap = nil
            guard isPDF else { return }
            let png: Data?
            if fixture {
                // Only synthetic fixture content in screenshot mode.
                png = FixtureDocument.pdf().flatMap(PDFThumbnailLoader.renderFirstPage)
            } else if let stamp = item.previewStamp {
                png = await PDFThumbnailLoader.shared.thumbnail(
                    path: item.path, expectedStamp: stamp)
            } else {
                png = nil
            }
            guard !Task.isCancelled, let png else { return }
            bitmap = NSImage(data: png)
        }
        .onDisappear { bitmap = nil }
    }
}
