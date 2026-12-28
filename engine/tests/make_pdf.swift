// Synthetic image-only and selectable-text fixtures for the packaged reader.
import AppKit
import CoreGraphics

let directory = URL(fileURLWithPath: CommandLine.arguments[1])
let page = CGRect(x: 0, y: 0, width: 616, height: 792)
struct Letter: Decodable {
    let name: String
    let scanned: Bool
    let lines: [String]
}
func drawLetter(_ lines: [String]) {
    NSColor.white.setFill()
    page.fill()
    for (index, line) in lines.enumerated() {
        (line as NSString).draw(
            at: NSPoint(x: 48, y: 735 - index * 30),
            withAttributes: [.font: NSFont.systemFont(ofSize: 16), .foregroundColor: NSColor.black])
    }
}
let examples = ["Deutsche Telekom", "Rechnung", "Rechnungsdatum: 2026-11-17", "Mobilfunk November"]
let letters =
    CommandLine.arguments.count > 2
    ? try JSONDecoder().decode(
        [Letter].self, from: Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2])))
    : [
        Letter(name: "scan.pdf", scanned: true, lines: examples),
        Letter(name: "letter.pdf", scanned: false, lines: examples),
    ]
for letter in letters {
    var media = page
    let url = directory.appendingPathComponent(letter.name)
    guard let pdf = CGContext(url as CFURL, mediaBox: &media, nil) else { exit(1) }
    pdf.beginPDFPage(nil)
    if letter.scanned {
        guard
            let bitmap = CGContext(
                data: nil, width: 1232, height: 1584, bitsPerComponent: 8, bytesPerRow: 0,
                space: CGColorSpaceCreateDeviceRGB(),
                bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
        else { exit(1) }
        bitmap.scaleBy(x: 2, y: 2)
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(cgContext: bitmap, flipped: false)
        drawLetter(letter.lines)
        NSGraphicsContext.restoreGraphicsState()
        pdf.draw(bitmap.makeImage()!, in: page)
    } else {
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(cgContext: pdf, flipped: false)
        drawLetter(letter.lines)
        NSGraphicsContext.restoreGraphicsState()
    }
    pdf.endPDFPage()
    pdf.closePDF()
}
