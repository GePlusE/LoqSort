import AppKit
import LoqSortKit
import SwiftUI

enum Snapshot {
    static func run(model: AppModel, window: NSWindow, directory: String) async {
        guard model.fixture else { exit(1) }
        do {
            try FileManager.default.createDirectory(
                atPath: directory, withIntermediateDirectories: true)
        } catch { exit(1) }
        let selected = ProcessInfo.processInfo.environment["APP_SNAPSHOT_PAGES"].map {
            Set($0.split(separator: ",").map(String.init))
        }
        let selectedSteps = ProcessInfo.processInfo.environment["APP_SNAPSHOT_ONBOARDING_STEPS"].map
        {
            Set($0.split(separator: ",").compactMap { Int($0) })
        }
        for mode in ["light", "dark"] {
            NSApp.appearance = NSAppearance(named: mode == "light" ? .aqua : .darkAqua)
            window.appearance = NSApp.appearance
            for page in Page.allCases where selected?.contains(page.rawValue) != false {
                model.page = page
                try? await Task.sleep(for: .milliseconds(450))
                await capture(to: "\(directory)/\(page.rawValue)-\(mode).png", window: window)
                if page == .history {
                    let dryRun = model.state.config.dryRun
                    model.state.config.dryRun = false
                    model.historyQuery = "Telekom"
                    try? await Task.sleep(for: .milliseconds(300))
                    await capture(to: "\(directory)/history-search-\(mode).png", window: window)
                    model.historyQuery = "no matching fixture"
                    try? await Task.sleep(for: .milliseconds(300))
                    await capture(
                        to: "\(directory)/history-empty-search-\(mode).png", window: window)
                    model.historyQuery = ""
                    model.state.config.dryRun = dryRun
                }
                if page == .statistics {
                    model.countArchive()
                    while model.busy { try? await Task.sleep(for: .milliseconds(40)) }
                    try? await Task.sleep(for: .milliseconds(300))
                    await capture(to: "\(directory)/statistics-counted-\(mode).png", window: window)
                    model.archiveStatistics = nil
                    model.archiveCountedAt = nil
                    let saved = model.state.statistics
                    model.state.statistics = FilingStatistics()
                    try? await Task.sleep(for: .milliseconds(300))
                    await capture(to: "\(directory)/statistics-empty-\(mode).png", window: window)
                    model.state.statistics = FilingStatistics(
                        filed: 10, netFiled: 10, tracked: 10, manual: 10)
                    try? await Task.sleep(for: .milliseconds(300))
                    await capture(to: "\(directory)/statistics-manual-\(mode).png", window: window)
                    model.state.statistics = FilingStatistics(
                        filed: 10, netFiled: 10, tracked: 10, automatic: 10)
                    try? await Task.sleep(for: .milliseconds(300))
                    await capture(
                        to: "\(directory)/statistics-automatic-\(mode).png", window: window)
                    model.state.statistics = saved
                }
                if page == .settings {
                    model.busy = true
                    model.scanProgress = ScanProgress(checked: 819, total: 1_000)
                    model.status = "Building local reference"
                    try? await Task.sleep(for: .milliseconds(300))
                    await capture(to: "\(directory)/settings-busy-\(mode).png", window: window)
                    model.busy = false
                    model.scanProgress = nil
                    model.status = "Ready"
                }
                if page == .review {
                    if let original = model.state.queue.first(where: { $0.keepOriginalName == true }
                    ) {
                        model.selection = original.id
                        try? await Task.sleep(for: .milliseconds(300))
                        await capture(
                            to: "\(directory)/review-original-\(mode).png", window: window)
                        model.selection = model.state.queue.first?.id
                        try? await Task.sleep(for: .milliseconds(300))
                    }
                    model.previewItem = model.state.queue.first
                    try? await Task.sleep(for: .milliseconds(600))
                    guard let sheet = window.attachedSheet else { exit(1) }
                    await capture(to: "\(directory)/preview-\(mode).png", window: sheet)
                    model.previewItem = nil
                    try? await Task.sleep(for: .milliseconds(400))
                }
            }
            if selected != nil && selectedSteps == nil { continue }
            model.snapshotOnboardingStep = .welcome
            model.state.config.enabled = false
            for step in SetupStep.allCases where selectedSteps?.contains(step.rawValue + 1) != false
            {
                model.snapshotOnboardingStep = step
                try? await Task.sleep(for: .milliseconds(500))
                while model.busy { try? await Task.sleep(for: .milliseconds(40)) }
                await capture(
                    to: "\(directory)/onboarding-\(step.rawValue + 1)-\(mode).png", window: window)
            }
            model.snapshotOnboardingStep = nil
            model.state.config.enabled = true
        }
        if selected != nil {
            if selected?.contains(Page.statistics.rawValue) == true {
                NSApp.appearance = NSAppearance(named: .aqua)
                window.appearance = NSApp.appearance
                window.setContentSize(NSSize(width: 860, height: 620))
                model.page = .statistics
                model.countArchive()
                while model.busy { try? await Task.sleep(for: .milliseconds(40)) }
                try? await Task.sleep(for: .milliseconds(300))
                await capture(to: "\(directory)/statistics-compact.png", window: window)
            }
            NSApp.terminate(nil)
            return
        }
        NSApp.appearance = NSAppearance(named: .aqua)
        window.appearance = NSApp.appearance
        window.setContentSize(NSSize(width: 860, height: 620))
        model.page = .statistics
        model.countArchive()
        while model.busy { try? await Task.sleep(for: .milliseconds(40)) }
        try? await Task.sleep(for: .milliseconds(300))
        await capture(to: "\(directory)/statistics-compact.png", window: window)
        model.snapshotOnboardingStep = .welcome
        model.state.config.enabled = false
        for step in SetupStep.allCases {
            model.snapshotOnboardingStep = step
            try? await Task.sleep(for: .milliseconds(500))
            while model.busy { try? await Task.sleep(for: .milliseconds(40)) }
            await capture(
                to: "\(directory)/onboarding-\(step.rawValue + 1)-compact.png", window: window)
        }
        NSApp.terminate(nil)
    }

    /// Captures the real window with screencapture, so glass, sidebars, and
    /// materials look exactly as on screen. That needs Screen Recording
    /// permission for the app that started this one (your terminal, or Claude).
    /// Without it, falls back to drawing the view hierarchy, which leaves
    /// sidebars and glass blank.
    private static func capture(to path: String, window: NSWindow? = nil) async {
        // Another app can hide this one while snapshots run (computer use hides
        // apps it does not control). Hidden windows cannot be captured.
        if NSApp.isHidden { NSApp.unhideWithoutActivation() }
        guard let window = window ?? NSApp.windows.first(where: { $0.canBecomeMain && !$0.isSheet })
        else {
            print("SNAPSHOT no window")
            return
        }
        // Active, like a window someone is using: real accent colors and focus rings.
        NSApp.activate()
        window.makeKeyAndOrderFront(nil)
        try? await Task.sleep(for: .milliseconds(240))
        let size = window.contentView?.bounds.size ?? .zero
        GridProbes.shared.write(
            to: path.replacingOccurrences(of: ".png", with: "-layout.json"), window: size)
        try? FileManager.default.removeItem(atPath: path)
        // The first capture of a run sometimes misses the window. Try three times.
        for _ in 1...3 {
            let shot = Process()
            shot.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
            shot.arguments = ["-x", "-o", "-l", String(window.windowNumber), path]
            try? shot.run()
            shot.waitUntilExit()
            if FileManager.default.fileExists(atPath: path) {
                print("SNAPSHOT \(path)")
                return
            }
            try? await Task.sleep(for: .milliseconds(500))
        }
        guard let view = window.contentView?.superview ?? window.contentView,
            let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds)
        else { return }
        view.cacheDisplay(in: view.bounds, to: rep)
        if let data = rep.representation(using: .png, properties: [:]) {
            try? data.write(to: URL(fileURLWithPath: path))
            print(
                "SNAPSHOT \(path) (fallback: no Screen Recording permission, sidebars and glass are blank)"
            )
        }
    }
}
