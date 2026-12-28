import AppKit
import SwiftUI

enum AppIdentity {
    static let name =
        Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String ?? "LoqSort"
    static let menuIcon: NSImage? = {
        guard let url = Bundle.main.url(forResource: "MenuBarIcon", withExtension: "png"),
            let image = NSImage(contentsOf: url)
        else { return nil }
        image.size = NSSize(width: 16, height: 16)
        image.isTemplate = true
        return image
    }()
}

@main struct LoqSortApp: App {
    @NSApplicationDelegateAdaptor(Delegate.self) var delegate
    let model = AppModel.shared
    var body: some Scene {
        MenuBarExtra {
            MenuContent(model: model, show: { delegate.show($0) })
        } label: {
            BrandGlyph().accessibilityLabel(AppIdentity.name)
        }
        .menuBarExtraStyle(.menu)
    }
}

struct MenuContent: View {
    let model: AppModel
    let show: (Page) -> Void
    var body: some View {
        if model.state.config.enabled {
            Text(
                model.busy
                    ? model.status
                    : model.state.config.dryRun
                        ? "\(AppIdentity.name) · Dry run" : "\(AppIdentity.name) · Watching Inbox")
            Button("Review Queue (\(model.state.queue.count))") { show(.review) }
            Button("Check Inbox Now") { model.scan(retry: true) }.disabled(model.busy)
            Button("Open Inbox in Finder") {
                NSWorkspace.shared.open(URL(fileURLWithPath: model.state.config.inbox))
            }
            Divider()
            Button("History") { show(.history) }
            Button("Statistics") { show(.statistics) }
            Button("Health Check") { show(.health) }
        } else {
            Button("Set Up \(AppIdentity.name)…") { show(.settings) }
        }
        Button("Settings…") { show(.settings) }.keyboardShortcut(",")
        Divider()
        Button("Quit \(AppIdentity.name)") { NSApp.terminate(nil) }.keyboardShortcut("q")
    }
}

final class Delegate: NSObject, NSApplicationDelegate {
    let model = AppModel.shared
    var window: NSWindow?
    func applicationDidFinishLaunching(_ notification: Notification) {
        // Fixture captures need a foreground window even when launched from a terminal.
        let capturing = ProcessInfo.processInfo.environment["APP_SNAPSHOT"] != nil
        NSApp.setActivationPolicy(capturing ? .regular : .accessory)
        Task {
            await model.start()
            if CommandLine.arguments.contains("--selftest") {
                await SelfTest.run(model)
                return
            }
            if let path = ProcessInfo.processInfo.environment["APP_SNAPSHOT"] {
                show(.review)
                await Snapshot.run(model: model, window: window!, directory: path)
            } else if !model.state.config.enabled || model.issue != nil {
                show(.review)
            }
        }
    }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool)
        -> Bool
    {
        show(.review)
        return true
    }
    func show(_ page: Page) {
        model.page = page
        if window == nil {
            let w = NSWindow(
                contentRect: NSRect(x: 0, y: 0, width: 1060, height: 700),
                styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                backing: .buffered, defer: false)
            w.title = AppIdentity.name
            w.titlebarAppearsTransparent = true
            w.titleVisibility = .hidden
            w.isReleasedWhenClosed = false
            w.isRestorable = false
            w.minSize = NSSize(width: 860, height: 620)
            w.contentViewController = NSHostingController(rootView: ContentView(model: model))
            w.setContentSize(NSSize(width: 1060, height: 700))
            w.center()
            window = w
        }
        NSApp.activate()
        window?.makeKeyAndOrderFront(nil)
    }
}
