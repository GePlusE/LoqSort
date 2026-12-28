import AppKit
import PDFKit
import Vision

// Each invocation holds a single document in memory and exits after writing one reply.
@main
struct DocumentReader {
    static func main() {
        if CommandLine.arguments.contains("--health") {
            let request = VNRecognizeTextRequest()
            guard let languages = try? request.supportedRecognitionLanguages(),
                languages.contains("en-US"), languages.contains("de-DE")
            else { exit(1) }
            return
        }
        let data = FileHandle.standardInput.readDataToEndOfFile()
        guard let document = PDFDocument(data: data), !document.isLocked,
            (1...500).contains(document.pageCount)
        else { exit(1) }
        var text = ""
        var firstPageOCR = false
        for index in 0..<document.pageCount {
            guard let page = document.page(at: index) else { exit(1) }
            let part: String? = autoreleasepool {
                let embedded = page.string?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
                if embedded.filter({ $0.isLetter }).count >= 24 { return embedded }
                if index == 0 { firstPageOCR = true }
                let bounds = page.bounds(for: .cropBox)
                let longest = max(bounds.width, bounds.height)
                guard longest.isFinite, longest > 0 else { return nil }
                let scale = 2400 / longest
                let image = page.thumbnail(
                    of: CGSize(
                        width: max(1, bounds.width * scale),
                        height: max(1, bounds.height * scale)), for: .cropBox)
                guard let bitmap = image.cgImage(forProposedRect: nil, context: nil, hints: nil)
                else {
                    return nil
                }
                let request = VNRecognizeTextRequest()
                request.recognitionLevel = .accurate
                request.recognitionLanguages = ["de-DE", "en-US"]
                request.usesLanguageCorrection = false
                do { try VNImageRequestHandler(cgImage: bitmap).perform([request]) } catch {
                    return nil
                }
                let recognized = (request.results ?? []).compactMap {
                    $0.topCandidates(1).first?.string
                }
                .joined(separator: "\n")
                return recognized.isEmpty ? embedded : recognized
            }
            guard let part else { exit(1) }
            text += part.prefix(16000 - text.count)
            if text.count >= 16000 { break }
            text += "\u{000C}"
        }
        var timestamps: [String: Double] = [:]
        for (key, source) in [
            (PDFDocumentAttribute.creationDateAttribute, "pdf_created"),
            (.modificationDateAttribute, "pdf_modified"),
        ] {
            if let date = document.documentAttributes?[key] as? Date {
                timestamps[source] = date.timeIntervalSince1970
            }
        }
        guard
            let json = try? JSONSerialization.data(withJSONObject: [
                "ok": true, "text": text, "timestamps": timestamps, "firstPageOCR": firstPageOCR,
            ])
        else { exit(1) }
        FileHandle.standardOutput.write(json)
    }
}
