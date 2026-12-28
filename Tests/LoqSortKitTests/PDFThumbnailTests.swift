import CoreGraphics
import Darwin
import Foundation
import ImageIO
import Testing

@testable import LoqSortKit

private func syntheticPDF() throws -> Data {
    let output = NSMutableData()
    let consumer = try #require(CGDataConsumer(data: output))
    var box = CGRect(x: 0, y: 0, width: 400, height: 600)
    let context = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
    context.beginPDFPage(nil)
    context.setFillColor(CGColor(red: 0.1, green: 0.3, blue: 0.8, alpha: 1))
    context.fill(CGRect(x: 24, y: 500, width: 200, height: 60))
    context.endPDFPage()
    context.beginPDFPage(nil)
    context.setFillColor(CGColor(gray: 0, alpha: 1))
    context.fill(box)
    context.endPDFPage()
    context.closePDF()
    return output as Data
}

private func token(_ url: URL) throws -> String {
    var info = stat()
    try #require(lstat(url.path, &info) == 0)
    return PDFThumbnailLoader.stamp(info)
}

@Test func rendersFirstPageAtBoundedSize() throws {
    let pdf = try syntheticPDF()
    let png = try #require(PDFThumbnailLoader.renderFirstPage(pdf))
    let source = try #require(CGImageSourceCreateWithData(png as CFData, nil))
    let image = try #require(CGImageSourceCreateImageAtIndex(source, 0, nil))
    #expect(image.width == 160 && image.height == 224)
    #expect(PDFThumbnailLoader.renderFirstPage(Data("not a PDF".utf8)) == nil)
}

@Test func localThumbnailRejectsStaleAndSymlinkedPaths() async throws {
    let canonical = try #require(realpath(FileManager.default.temporaryDirectory.path, nil))
    defer { free(canonical) }
    let folder = URL(fileURLWithPath: String(cString: canonical)).appendingPathComponent(
        UUID().uuidString)
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
    defer { try? FileManager.default.removeItem(at: folder) }
    let file = folder.appendingPathComponent("Synthetic.pdf")
    let data = try syntheticPDF()
    try data.write(to: file)
    let stamp = try token(file)
    let loader = PDFThumbnailLoader()
    #expect(await loader.thumbnail(path: file.path, expectedStamp: stamp) != nil)
    #expect(await loader.thumbnail(path: file.path, expectedStamp: "invalid") == nil)
    let symlink = folder.appendingPathComponent("Alias.pdf")
    try FileManager.default.createSymbolicLink(at: symlink, withDestinationURL: file)
    #expect(await loader.thumbnail(path: symlink.path, expectedStamp: stamp) == nil)
    let parentAlias = folder.appendingPathComponent("AliasFolder")
    try FileManager.default.createSymbolicLink(at: parentAlias, withDestinationURL: folder)
    #expect(
        await loader.thumbnail(
            path: parentAlias.appendingPathComponent(file.lastPathComponent).path,
            expectedStamp: stamp) == nil)
    try Data("changed".utf8).write(to: file)
    #expect(await loader.thumbnail(path: file.path, expectedStamp: stamp) == nil)
    let invalidStamp = try token(file)
    #expect(await loader.thumbnail(path: file.path, expectedStamp: invalidStamp) == nil)
    let oversized = folder.appendingPathComponent("Oversized.pdf")
    try data.write(to: oversized)
    let writer = try FileHandle(forWritingTo: oversized)
    try writer.truncate(atOffset: UInt64(PDFThumbnailLoader.maximumFileBytes + 1))
    try writer.close()
    let largeStamp = try token(oversized)
    #expect(await loader.thumbnail(path: oversized.path, expectedStamp: largeStamp) == nil)
}
