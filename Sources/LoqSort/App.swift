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
                    ? model.compactStatusText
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

final class Delegate: NSObject, NSApplicationDelegate, NSWindowDelegate {
    let model = AppModel.shared
    var window: NSWindow?
    func applicationDidFinishLaunching(_ notification: Notification) {
        // Fixture captures need a foreground window even when launched from a terminal.
        let capturing = ProcessInfo.processInfo.environment["APP_SNAPSHOT"] != nil
        NSApp.setActivationPolicy(capturing ? .regular : .accessory)
        Task {
            await model.start()
            if CommandLine.arguments.contains("--selftest") {
                // A concurrent personal beta must not compete for foreground focus.
                // Default self-tests still exercise the complete window lifecycle.
                if !CommandLine.arguments.contains("--skip-window-activation-test") {
                    await testWindowActivation()
                }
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
        show(window?.isVisible == true || window?.isMiniaturized == true ? model.page : .review)
        return true
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        false
    }

    func windowWillClose(_ notification: Notification) {
        guard let closed = notification.object as? NSWindow, closed === window else { return }
        // windowWillClose precedes the final ordering-out. Do not steal focus
        // or demote a window that was immediately reopened.
        DispatchQueue.main.async { [weak self, weak closed] in
            guard let self, let closed, closed === self.window,
                !closed.isVisible, !closed.isMiniaturized
            else { return }
            NSApp.setActivationPolicy(.accessory)
        }
    }

    func show(_ page: Page) {
        model.page = page
        // LSUIElement still gives us a clean menu-bar-only launch. Once the
        // real window is open, regular activation is needed for Dock, the
        // app menu and system/third-party window switchers.
        NSApp.setActivationPolicy(.regular)
        installForegroundMenu()
        if window == nil {
            let w = NSWindow(
                contentRect: NSRect(x: 0, y: 0, width: 1060, height: 700),
                styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                backing: .buffered, defer: false)
            w.delegate = self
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
        if window?.isMiniaturized == true { window?.deminiaturize(nil) }
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate()
    }

    private var foregroundMenu: NSMenu?

    private func installForegroundMenu() {
        if let foregroundMenu {
            NSApp.mainMenu = foregroundMenu
            return
        }
        // A MenuBarExtra-only scene does not supply a dependable foreground
        // menu. Provide the standard macOS app and responder-chain commands.
        let bar = NSMenu()
        func section(_ title: String) -> NSMenu {
            let item = NSMenuItem(title: title, action: nil, keyEquivalent: "")
            let menu = NSMenu(title: title)
            item.submenu = menu
            bar.addItem(item)
            return menu
        }
        func add(
            _ menu: NSMenu, _ title: String, _ action: Selector, _ key: String = "",
            target: AnyObject? = nil, modifiers: NSEvent.ModifierFlags = .command
        ) {
            let item = NSMenuItem(title: title, action: action, keyEquivalent: key)
            item.target = target
            if !key.isEmpty { item.keyEquivalentModifierMask = modifiers }
            menu.addItem(item)
        }
        let app = section(AppIdentity.name)
        add(app, "Settings…", #selector(openSettings), ",", target: self)
        app.addItem(.separator())
        add(app, "Hide \(AppIdentity.name)", #selector(NSApplication.hide(_:)), "h", target: NSApp)
        add(
            app, "Hide Others", #selector(NSApplication.hideOtherApplications(_:)), "h",
            target: NSApp, modifiers: [.command, .option])
        add(app, "Show All", #selector(NSApplication.unhideAllApplications(_:)), target: NSApp)
        app.addItem(.separator())
        add(
            app, "Quit \(AppIdentity.name)", #selector(NSApplication.terminate(_:)), "q",
            target: NSApp)
        let file = section("File")
        add(file, "Close Window", #selector(NSWindow.performClose(_:)), "w")
        let edit = section("Edit")
        add(edit, "Undo", Selector(("undo:")), "z")
        add(edit, "Redo", Selector(("redo:")), "Z")
        edit.addItem(.separator())
        add(edit, "Cut", #selector(NSText.cut(_:)), "x")
        add(edit, "Copy", #selector(NSText.copy(_:)), "c")
        add(edit, "Paste", #selector(NSText.paste(_:)), "v")
        add(edit, "Select All", #selector(NSText.selectAll(_:)), "a")
        edit.addItem(.separator())
        add(edit, "Find in History…", #selector(findInHistory), "f", target: self)
        let windows = section("Window")
        add(windows, "Minimize", #selector(NSWindow.performMiniaturize(_:)), "m")
        add(windows, "Zoom", #selector(NSWindow.performZoom(_:)))
        windows.addItem(.separator())
        add(
            windows, "Bring All to Front", #selector(NSApplication.arrangeInFront(_:)),
            target: NSApp)
        NSApp.windowsMenu = windows
        foregroundMenu = bar
        NSApp.mainMenu = bar
    }

    @objc private func openSettings() { show(.settings) }
    @objc private func findInHistory() {
        show(.history)
        model.historySearchRequested = true
    }

    private func testWindowActivation() async {
        func expect(_ condition: Bool, _ label: String) {
            print("\(condition ? "PASS" : "FAIL") \(label)")
            if !condition { exit(1) }
        }
        expect(NSApp.activationPolicy() == .accessory, "Menu bar launch has no Dock icon")
        show(.review)
        try? await Task.sleep(for: .milliseconds(300))
        expect(
            NSApp.activationPolicy() == .regular
                && NSRunningApplication.current.activationPolicy == .regular,
            "Open window is a regular macOS app for Dock and switchers")
        expect(
            window?.isVisible == true
                && NSApp.mainMenu?.items.first?.submenu?.title == AppIdentity.name,
            "Window visible with LoqSort foreground application menu")
        expect(
            NSApp.isActive && window?.isKeyWindow == true,
            "LoqSort owns the active key window and app menu")
        window?.miniaturize(nil)
        try? await Task.sleep(for: .milliseconds(500))
        expect(
            NSApp.activationPolicy() == .regular && window?.isMiniaturized == true,
            "Minimizing keeps LoqSort in Dock and switchers")
        show(.review)
        try? await Task.sleep(for: .milliseconds(300))
        expect(
            window?.isVisible == true && window?.isMiniaturized == false,
            "Menu command restores a minimized window")
        window?.close()
        try? await Task.sleep(for: .milliseconds(300))
        expect(
            NSApp.activationPolicy() == .accessory && window?.isVisible == false,
            "Closing window returns to menu bar without quitting")
        show(.settings)
        try? await Task.sleep(for: .milliseconds(300))
        expect(
            NSApp.activationPolicy() == .regular && window?.isVisible == true,
            "Reopening from menu returns Dock and regular activation")
        window?.close()
        try? await Task.sleep(for: .milliseconds(300))
    }
}
