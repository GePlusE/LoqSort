// Finder fallback for development environments without Icon Composer.
import AppKit

let dir = URL(fileURLWithPath: CommandLine.arguments[1])
for (points, scale, suffix) in [16, 32, 128, 256, 512].flatMap({ [($0, 1, ""), ($0, 2, "@2x")] }) {
    let pixels = points * scale
    let image = NSImage(size: NSSize(width: pixels, height: pixels), flipped: false) { _ in
        let transform = NSAffineTransform()
        transform.scale(by: CGFloat(pixels) / 1024)
        transform.concat()
        let base = NSBezierPath(
            roundedRect: NSRect(x: 60, y: 60, width: 904, height: 904), xRadius: 200, yRadius: 200)
        NSGradient(
            starting: NSColor(srgbRed: 0.20, green: 0.15, blue: 0.38, alpha: 1),
            ending: NSColor(srgbRed: 0.35, green: 0.27, blue: 0.58, alpha: 1))?.draw(
                in: base, angle: 55)
        let tab = NSBezierPath()
        tab.move(to: NSPoint(x: 242, y: 570))
        tab.line(to: NSPoint(x: 242, y: 664))
        tab.curve(
            to: NSPoint(x: 282, y: 704), controlPoint1: NSPoint(x: 242, y: 686),
            controlPoint2: NSPoint(x: 260, y: 704))
        tab.line(to: NSPoint(x: 415, y: 704))
        tab.line(to: NSPoint(x: 480, y: 638))
        tab.line(to: NSPoint(x: 746, y: 638))
        tab.curve(
            to: NSPoint(x: 786, y: 598), controlPoint1: NSPoint(x: 768, y: 638),
            controlPoint2: NSPoint(x: 786, y: 620))
        tab.line(to: NSPoint(x: 786, y: 570))
        tab.close()
        NSColor.white.withAlphaComponent(0.65).setFill()
        tab.fill()
        let folder = NSBezierPath(
            roundedRect: NSRect(x: 240, y: 282, width: 544, height: 348), xRadius: 36, yRadius: 36)
        let hole = NSBezierPath()
        hole.move(to: NSPoint(x: 512, y: 539))
        hole.curve(
            to: NSPoint(x: 468, y: 495), controlPoint1: NSPoint(x: 488, y: 539),
            controlPoint2: NSPoint(x: 468, y: 519))
        hole.curve(
            to: NSPoint(x: 492, y: 455), controlPoint1: NSPoint(x: 468, y: 477),
            controlPoint2: NSPoint(x: 479, y: 464))
        hole.line(to: NSPoint(x: 480, y: 386))
        hole.line(to: NSPoint(x: 544, y: 386))
        hole.line(to: NSPoint(x: 532, y: 455))
        hole.curve(
            to: NSPoint(x: 556, y: 495), controlPoint1: NSPoint(x: 545, y: 464),
            controlPoint2: NSPoint(x: 556, y: 477))
        hole.curve(
            to: NSPoint(x: 512, y: 539), controlPoint1: NSPoint(x: 556, y: 519),
            controlPoint2: NSPoint(x: 536, y: 539))
        hole.close()
        folder.append(hole)
        folder.windingRule = .evenOdd
        NSColor.white.setFill()
        folder.fill()
        return true
    }
    guard let tiff = image.tiffRepresentation, let bmp = NSBitmapImageRep(data: tiff),
        let png = bmp.representation(using: .png, properties: [:])
    else { exit(1) }
    try png.write(to: dir.appendingPathComponent("icon_\(points)x\(points)\(suffix).png"))
}
