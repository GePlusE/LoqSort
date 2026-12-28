import CoreGraphics
import CoreText
import Foundation

/// A visibly fictional invoice, used only in fixture and snapshot modes.
enum FixtureDocument {
    static func pdf() -> Data? {
        let output = NSMutableData()
        guard let consumer = CGDataConsumer(data: output) else { return nil }
        var box = CGRect(x: 0, y: 0, width: 595, height: 842)  // grid: ok A4 document page size
        guard let context = CGContext(consumer: consumer, mediaBox: &box, nil) else { return nil }
        let ink = CGColor(red: 0.13, green: 0.17, blue: 0.22, alpha: 1)
        let accent = CGColor(red: 0.16, green: 0.36, blue: 0.68, alpha: 1)
        let muted = CGColor(gray: 0.45, alpha: 1)
        let divider = CGColor(gray: 0.83, alpha: 1)
        func text(
            _ value: String, at x: CGFloat, _ y: CGFloat, size: CGFloat = 12,
            bold: Bool = false, color: CGColor? = nil
        ) {
            let attributes: [NSAttributedString.Key: Any] = [
                NSAttributedString.Key(kCTFontAttributeName as String):
                    CTFontCreateWithName(
                        (bold ? "Helvetica-Bold" : "Helvetica") as CFString, size, nil),
                NSAttributedString.Key(kCTForegroundColorAttributeName as String): color ?? ink,
            ]
            let line = CTLineCreateWithAttributedString(
                NSAttributedString(string: value, attributes: attributes))
            context.textPosition = CGPoint(x: x, y: y)
            CTLineDraw(line, context)
        }
        func rule(_ y: CGFloat, color: CGColor = divider) {
            context.setStrokeColor(color)
            context.setLineWidth(1)
            context.move(to: CGPoint(x: 48, y: y))
            context.addLine(to: CGPoint(x: 547, y: y))
            context.strokePath()
        }
        context.beginPDFPage(nil)
        context.setFillColor(CGColor(gray: 1, alpha: 1))
        context.fill(box)
        context.setFillColor(accent)
        context.fill(CGRect(x: 48, y: 766, width: 8, height: 36))
        text("Deutsche Telekom", at: 68, 784, size: 23, bold: true)
        text("SYNTHETIC TEST DOCUMENT", at: 68, 768, size: 8, color: muted)
        rule(742)
        text("Rechnung", at: 48, 696, size: 30, bold: true)
        text("Mobilfunk November", at: 48, 667, size: 16, color: muted)
        text("Rechnungsdatum", at: 392, 698, size: 10, color: muted)
        text("17. November 2026", at: 392, 680, size: 12, bold: true)
        text("LEISTUNG", at: 48, 606, size: 10, bold: true, color: muted)
        text("BETRAG", at: 465, 606, size: 10, bold: true, color: muted)
        rule(594)
        text("Mobilfunk Grundgebühr", at: 48, 568)
        text("29,90 €", at: 465, 568)
        rule(552)
        text("Zusatzleistungen", at: 48, 526)
        text("0,00 €", at: 465, 526)
        rule(510)
        text("Gesamtbetrag (Beispiel)", at: 48, 470, size: 14, bold: true)
        text("29,90 €", at: 465, 470, size: 14, bold: true, color: accent)
        text("Vielen Dank.", at: 48, 388, size: 13)
        rule(70)
        text(
            "Fiktives Dokument für LoqSort-UI-Tests. Keine reale Rechnung.", at: 48, 48, size: 9,
            color: muted)
        context.endPDFPage()
        context.closePDF()
        return output as Data
    }
}
