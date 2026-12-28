import AppKit
import LoqSortKit
import PDFKit
import SwiftUI

@Observable
final class PDFPreviewController {
    @ObservationIgnored weak var view: PDFView?
    var page = 0
    var pages = 0
    var scale = 1.0
    var loading = true
    var unavailable = false

    func update() {
        guard let view, let document = view.document else { return }
        pages = document.pageCount
        page = view.currentPage.map { document.index(for: $0) + 1 } ?? 1
        scale = Double(view.scaleFactor)
    }

    func previous() {
        view?.goToPreviousPage(nil)
        update()
    }
    func next() {
        view?.goToNextPage(nil)
        update()
    }
    func zoomIn() {
        view?.autoScales = false
        view?.zoomIn(nil)
        update()
    }
    func zoomOut() {
        view?.autoScales = false
        view?.zoomOut(nil)
        update()
    }
    func fitPage() {
        guard let view else { return }
        view.autoScales = true
        let fit = view.scaleFactorForSizeToFit
        if fit.isFinite && fit > 0 { view.scaleFactor = fit }
        update()
    }
}

/// A read-only native PDF viewer. Controls never modify the source document.
struct PDFPreviewPanel: View {
    let item: ReviewItem
    let fixture: Bool
    let dismiss: () -> Void
    @State private var controller = PDFPreviewController()

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 12) {
                Image(systemName: "doc.richtext").font(.title2).foregroundStyle(.secondary)
                VStack(alignment: .leading, spacing: 4) {
                    Text(item.name).font(.headline).lineLimit(1).truncationMode(.middle).help(
                        item.name)
                    Text("Local PDF preview").font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Button("Done", action: dismiss).buttonStyle(.borderedProminent).keyboardShortcut(
                    .cancelAction)
            }.padding(16)
            Divider()
            HStack(spacing: 8) {
                Button(action: controller.previous) { Image(systemName: "chevron.left") }
                    .help("Previous page").disabled(controller.page <= 1)
                Text(controller.pages > 0 ? "\(controller.page) / \(controller.pages)" : "—")
                    .monospacedDigit().foregroundStyle(.secondary)
                    .accessibilityLabel("Page \(controller.page) of \(controller.pages)")
                Button(action: controller.next) { Image(systemName: "chevron.right") }
                    .help("Next page").disabled(controller.page >= controller.pages)
                Spacer()
                Button(action: controller.zoomOut) { Image(systemName: "minus.magnifyingglass") }
                    .help("Zoom out").disabled(controller.loading || controller.unavailable)
                Text(controller.scale, format: .percent.precision(.fractionLength(0)))
                    .monospacedDigit().foregroundStyle(.secondary)
                Button(action: controller.zoomIn) { Image(systemName: "plus.magnifyingglass") }
                    .help("Zoom in").disabled(controller.loading || controller.unavailable)
                Button(action: controller.fitPage) {
                    Label("Fit Page", systemImage: "arrow.up.left.and.arrow.down.right")
                }
                .disabled(controller.loading || controller.unavailable)
            }.buttonStyle(.bordered).padding(.horizontal, 16).padding(.vertical, 8)
            Divider()
            ZStack {
                NativePDFSurface(item: item, fixture: fixture, controller: controller)
                if controller.loading {
                    ProgressView("Opening local PDF…").padding(20).background(
                        .regularMaterial, in: .rect(cornerRadius: 12))
                } else if controller.unavailable {
                    ContentUnavailableView(
                        "Preview unavailable", systemImage: "doc.badge.ellipsis",
                        description: Text(
                            "The file is unavailable, has changed, is locked, or exceeds the local preview limit. Check Inbox again."
                        ))
                }
            }
        }
        .frame(width: 720, height: 640)
        .onReceive(NotificationCenter.default.publisher(for: .PDFViewPageChanged)) { note in
            if (note.object as? PDFView) === controller.view { controller.update() }
        }
        .onReceive(NotificationCenter.default.publisher(for: .PDFViewScaleChanged)) { note in
            if (note.object as? PDFView) === controller.view { controller.update() }
        }
    }
}

private struct NativePDFSurface: NSViewRepresentable {
    let item: ReviewItem
    let fixture: Bool
    let controller: PDFPreviewController

    func makeNSView(context: Context) -> PDFView {
        let view = PDFView()
        view.delegate = context.coordinator
        view.backgroundColor = NSColor.windowBackgroundColor
        view.displayMode = .singlePage
        view.displayDirection = .vertical
        view.displaysPageBreaks = true
        view.pageBreakMargins = NSEdgeInsets(top: 16, left: 16, bottom: 16, right: 16)
        view.minScaleFactor = 0.1
        view.maxScaleFactor = 4
        view.autoScales = true
        controller.view = view
        context.coordinator.loading = Task { @MainActor in
            let data: Data?
            if fixture {
                data = FixtureDocument.pdf()
            } else if let stamp = item.previewStamp {
                data = await Self.read(path: item.path, stamp: stamp)
            } else {
                data = nil
            }
            guard !Task.isCancelled else { return }
            if let data, let document = PDFDocument(data: data), !document.isLocked,
                document.pageCount > 0
            {
                view.document = document
                controller.fitPage()
            } else {
                controller.unavailable = true
            }
            controller.loading = false
        }
        return view
    }

    @concurrent nonisolated private static func read(path: String, stamp: String) async -> Data? {
        PDFThumbnailLoader.readLocalPDF(
            path: path, expectedStamp: stamp, maximumBytes: 128 * 1024 * 1024)
    }
    func updateNSView(_ view: PDFView, context: Context) {}
    static func dismantleNSView(_ view: PDFView, coordinator: Coordinator) {
        coordinator.loading?.cancel()
        view.document = nil
    }
    func makeCoordinator() -> Coordinator { Coordinator() }
    final class Coordinator: NSObject, PDFViewDelegate {
        var loading: Task<Void, Never>?
        func pdfViewWillClick(onLink sender: PDFView, with url: URL) {}
    }
}
