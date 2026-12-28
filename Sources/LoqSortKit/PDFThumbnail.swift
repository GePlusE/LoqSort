import CoreGraphics
import CryptoKit
import Darwin
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// Bounded, read-only thumbnails. No Quick Look extensions, external URLs,
/// disk cache, or model calls. One document is decoded at a time.
public actor PDFThumbnailLoader {
    public static let shared = PDFThumbnailLoader()
    public static let maximumFileBytes = 24 * 1024 * 1024

    public init() {}

    public func thumbnail(path: String, expectedStamp: String) -> Data? {
        guard !Task.isCancelled,
            URL(fileURLWithPath: path).pathExtension.lowercased() == "pdf",
            let data = Self.readLocalPDF(
                path: path, expectedStamp: expectedStamp, maximumBytes: Self.maximumFileBytes),
            !Task.isCancelled
        else { return nil }
        return Self.renderFirstPage(data)
    }

    /// The engine hashes the same device, inode, size and nanosecond mtime
    /// to bind displayed previews to the exact file observed in its scan.
    public static func stamp(_ file: stat) -> String {
        let ns = Int64(file.st_mtimespec.tv_sec) * 1_000_000_000 + Int64(file.st_mtimespec.tv_nsec)
        let identity = "\(file.st_dev)/\(file.st_ino)/\(file.st_size)/\(ns)"
        return SHA256.hash(data: Data(identity.utf8)).map { String(format: "%02x", $0) }.joined()
    }

    public static func readLocalPDF(path: String, expectedStamp: String, maximumBytes: Int) -> Data?
    {
        guard path.hasPrefix("/"), !expectedStamp.isEmpty,
            setiopolicy_np(
                IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES, IOPOL_SCOPE_PROCESS,
                IOPOL_MATERIALIZE_DATALESS_FILES_OFF) == 0,
            getiopolicy_np(IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES, IOPOL_SCOPE_PROCESS)
                == IOPOL_MATERIALIZE_DATALESS_FILES_OFF
        else { return nil }
        var entry = stat()
        guard lstat(path, &entry) == 0, entry.st_flags & UInt32(SF_DATALESS) == 0 else {
            return nil
        }
        let fd = open(path, O_RDONLY | O_NONBLOCK | O_NOFOLLOW_ANY)
        guard fd >= 0 else { return nil }
        let handle = FileHandle(fileDescriptor: fd, closeOnDealloc: true)
        var before = stat()
        var volume = statfs()
        guard fstat(fd, &before) == 0,
            (before.st_mode & S_IFMT) == S_IFREG,
            before.st_flags & UInt32(SF_DATALESS) == 0,
            before.st_size > 0, before.st_size <= maximumBytes, maximumBytes <= 128 * 1024 * 1024,
            fstatfs(fd, &volume) == 0, volume.f_flags & UInt32(MNT_LOCAL) != 0,
            stamp(before) == expectedStamp,
            flock(fd, LOCK_SH | LOCK_NB) == 0
        else { return nil }
        guard !Task.isCancelled,
            let data = try? handle.read(upToCount: Int(before.st_size) + 1),
            data.count == before.st_size
        else { return nil }
        var after = stat()
        guard fstat(fd, &after) == 0, stamp(after) == expectedStamp,
            after.st_ctimespec.tv_sec == before.st_ctimespec.tv_sec,
            after.st_ctimespec.tv_nsec == before.st_ctimespec.tv_nsec,
            after.st_flags & UInt32(SF_DATALESS) == 0
        else { return nil }
        return data
    }

    /// CoreGraphics renders only page one from memory; annotations cannot
    /// launch external actions. Always bound the output bitmap dimensions.
    public static func renderFirstPage(_ data: Data) -> Data? {
        guard data.count <= maximumFileBytes,
            let provider = CGDataProvider(data: data as CFData),
            let document = CGPDFDocument(provider),
            !document.isEncrypted || document.isUnlocked,
            let page = document.page(at: 1)
        else { return nil }
        let bounds = page.getBoxRect(.cropBox)
        guard bounds.width.isFinite, bounds.height.isFinite,
            bounds.width > 0, bounds.height > 0,
            bounds.width <= 100_000, bounds.height <= 100_000
        else { return nil }
        let width = 160
        let height = 224
        guard
            let context = CGContext(
                data: nil, width: width, height: height,
                bitsPerComponent: 8, bytesPerRow: width * 4,
                space: CGColorSpaceCreateDeviceRGB(),
                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
        else { return nil }
        let rect = CGRect(x: 0, y: 0, width: width, height: height)
        context.setFillColor(CGColor(gray: 1, alpha: 1))
        context.fill(rect)
        context.concatenate(
            page.getDrawingTransform(
                .cropBox, rect: rect.insetBy(dx: 4, dy: 4),
                rotate: 0, preserveAspectRatio: true))
        context.drawPDFPage(page)
        guard let image = context.makeImage() else { return nil }
        let png = NSMutableData()
        guard
            let destination = CGImageDestinationCreateWithData(
                png, UTType.png.identifier as CFString, 1, nil)
        else { return nil }
        CGImageDestinationAddImage(destination, image, nil)
        guard CGImageDestinationFinalize(destination) else { return nil }
        return png as Data
    }
}
