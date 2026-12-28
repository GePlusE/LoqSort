import Darwin
import Foundation

final class InboxWatcher {
    private var source: DispatchSourceFileSystemObject?
    private var debounce: Task<Void, Never>?
    private var sweep: Task<Void, Never>?

    func start(path: String, scan: @escaping @MainActor () -> Void) {
        source?.cancel()
        debounce?.cancel()
        sweep?.cancel()
        attach(path: path, scan: scan)
        schedule(scan)
        sweep = Task { [weak self] in
            while !Task.isCancelled {
                do { try await Task.sleep(for: .seconds(45)) } catch { return }
                guard let self else { return }
                // Reattach after a folder is renamed or replaced. A sweep also catches slow copies.
                self.source?.cancel()
                self.attach(path: path, scan: scan)
                scan()
            }
        }
    }

    private func attach(path: String, scan: @escaping @MainActor () -> Void) {
        guard
            setiopolicy_np(
                IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES, IOPOL_SCOPE_PROCESS,
                IOPOL_MATERIALIZE_DATALESS_FILES_OFF) == 0,
            getiopolicy_np(IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES, IOPOL_SCOPE_PROCESS)
                == IOPOL_MATERIALIZE_DATALESS_FILES_OFF
        else { return }
        var info = stat()
        guard lstat(path, &info) == 0, info.st_flags & UInt32(SF_DATALESS) == 0 else { return }
        let fd = open(path, O_EVTONLY | O_NOFOLLOW_ANY)
        guard fd >= 0 else { return }
        let events = DispatchSource.makeFileSystemObjectSource(
            fileDescriptor: fd, eventMask: [.write, .rename, .delete, .extend], queue: .main)
        events.setEventHandler { [weak self] in self?.schedule(scan) }
        events.setCancelHandler { close(fd) }
        source = events
        events.resume()
    }

    private func schedule(_ scan: @escaping @MainActor () -> Void) {
        debounce?.cancel()
        debounce = Task {
            do { try await Task.sleep(for: .seconds(3)) } catch { return }
            scan()
        }
    }
}
