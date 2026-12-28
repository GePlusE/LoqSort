import SwiftUI

struct ContentView: View {
    @Bindable var model: AppModel
    @AppStorage("useSystemAccent") private var useSystemAccent = false
    @Environment(\.colorScheme) private var colorScheme
    @Environment(\.colorSchemeContrast) private var contrast
    private var theme: BrandTheme {
        BrandTheme(
            useSystemAccent: model.fixture ? false : useSystemAccent,
            dark: colorScheme == .dark, increasedContrast: contrast == .increased)
    }
    var body: some View {
        Group {
            if let failure = model.startupFailure {
                ContentUnavailableView {
                    Label(
                        "Local journal unavailable",
                        systemImage: "externaldrive.badge.exclamationmark")
                } description: {
                    Text(failure)
                } actions: {
                    Button("Try Again") { Task { await model.start() } }
                }
            } else if !model.ready {
                ProgressView("Opening local journal…")
            } else if !model.state.config.enabled {
                OnboardingView(model: model)
            } else {
                HStack(spacing: 0) {
                    sidebar
                    Divider()
                    VStack(spacing: 0) {
                        header
                        Divider()
                        if model.page != .settings, let progress = model.scanProgress,
                            progress.total > 0
                        {
                            ProgressView(
                                value: Double(progress.checked), total: Double(progress.total)
                            ) {
                                Text(
                                    "Checking Inbox: \(progress.checked) of \(progress.total) documents"
                                )
                            }.padding(.horizontal, 24).padding(.vertical, 8)
                            Divider()
                        } else if model.page == .review, !model.busy,
                            let summary = model.lastScanSummary
                        {
                            Label(summary, systemImage: "checkmark.circle")
                                .font(.callout).foregroundStyle(.secondary)
                                .padding(.horizontal, 24).padding(.vertical, 8)
                                .frame(maxWidth: .infinity, alignment: .leading)
                            Divider()
                        }
                        switch model.page {
                        case .review: ReviewQueue(model: model)
                        case .history: HistoryView(model: model)
                        case .statistics: StatisticsView(model: model)
                        case .health: HealthView(model: model)
                        case .settings: PreferencesView(model: model)
                        }
                    }
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(.background)
                }
            }
        }
        .frame(minWidth: 860, minHeight: 580)
        .sheet(item: $model.previewItem) { item in
            PDFPreviewPanel(item: item, fixture: model.fixture) { model.previewItem = nil }
        }
        .noInitialFocus()
        .overlay { if GridOverlay.enabled { GridOverlay() } }
        .alert(
            "\(AppIdentity.name) needs attention",
            isPresented: Binding(get: { model.issue != nil }, set: { if !$0 { model.issue = nil } })
        ) {
            Button("Dismiss") { model.issue = nil }
        } message: {
            Text(model.issue ?? "")
        }
        .environment(\.brandTheme, theme)
        .tint(theme.tint)
    }

    private var sidebar: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 8) {
                BrandGlyph().foregroundStyle(theme.text).accessibilityHidden(true)
                Text(AppIdentity.name).font(.title3.bold()).lineLimit(1).minimumScaleFactor(0.8)
            }.padding(.horizontal, 20).padding(.top, 28).padding(.bottom, 24)
            ForEach(Page.allCases) { page in
                Button {
                    model.page = page
                } label: {
                    HStack(spacing: 8) {
                        Image(systemName: page.icon).frame(width: 20)
                        Text(page.title).lineLimit(1)
                        Spacer(minLength: 4)
                        if page == .review {
                            Text("\(model.state.queue.count)").font(.caption.monospacedDigit())
                                .foregroundStyle(
                                    .secondary)
                        }
                    }
                    .padding(.horizontal, 12).padding(.vertical, 8)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .foregroundStyle(model.page == page ? theme.text : Color.primary)
                    .background(
                        model.page == page ? theme.selection : .clear,
                        in: .rect(cornerRadius: 8)
                    )
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(model.page == page ? .isSelected : [])
                .padding(.horizontal, 8)
            }
            Spacer()
            HStack(spacing: 8) {
                Image(systemName: model.state.config.dryRun ? "eye" : "tray.and.arrow.down")
                Text(
                    model.busy
                        ? model.status : model.state.config.dryRun ? "Dry run" : "Watching Inbox"
                )
                .lineLimit(2)
            }.font(.callout).foregroundStyle(.secondary).padding(16)
        }
        .frame(width: 188).background(.regularMaterial)
    }
    private var header: some View {
        HStack {
            Text(model.page.title).font(.system(size: 25, weight: .semibold))
            Spacer()
            switch model.page {
            case .review:
                Button {
                    model.selectAdjacent(-1)
                } label: {
                    Image(systemName: "chevron.up")
                }
                .help("Previous document (⌥↑)").keyboardShortcut(.upArrow, modifiers: .option)
                .disabled(model.busy || model.state.queue.first?.id == model.selection)
                Button {
                    model.selectAdjacent(1)
                } label: {
                    Image(systemName: "chevron.down")
                }
                .help("Next document (⌥↓)").keyboardShortcut(.downArrow, modifiers: .option)
                .disabled(model.busy || model.state.queue.last?.id == model.selection)
                Button {
                    model.scan(retry: true)
                } label: {
                    Label("Check Inbox", systemImage: "arrow.clockwise")
                }
                .disabled(model.busy).buttonStyle(.glass).tint(nil)
            case .health:
                Button {
                    model.health()
                } label: {
                    Label("Run Checks", systemImage: "arrow.clockwise")
                }
                .disabled(model.busy).buttonStyle(.glass)
            default: EmptyView()
            }
        }
        .padding(.horizontal, 24).padding(.vertical, 16)
    }
}
