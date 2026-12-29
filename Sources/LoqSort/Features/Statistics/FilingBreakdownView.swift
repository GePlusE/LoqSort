import SwiftUI

/// The journal already distinguishes user-approved and automatic moves.
struct FilingBreakdownView: View {
    let stats: FilingStatistics
    @Environment(\.brandTheme) private var theme

    private var total: Int { stats.automatic + stats.manual + stats.legacy }
    private var manualColor: Color { .secondary }
    private var unknownColor: Color { .secondary.opacity(0.35) }

    var body: some View {
        VStack(alignment: .leading, spacing: Space.md) {
            Text("Filing breakdown").font(.headline)
            ViewThatFits(in: .horizontal) {
                HStack(spacing: Space.lg) {
                    ring
                    legend
                }
                VStack(alignment: .leading, spacing: Space.sm) {
                    ring
                    legend
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(Space.md)
            .background(.quaternary.opacity(0.5), in: .rect(cornerRadius: 12))
            Text(
                total == 0
                    ? "Completed moves will appear here."
                    : stats.legacy > 0
                        ? "Net filings only. Earlier untracked moves are unknown."
                        : "Net filings only, excluding restored moves."
            )
            .font(.caption).foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var legend: some View {
        Grid(alignment: .leading, horizontalSpacing: Space.md, verticalSpacing: Space.sm) {
            legendRow("Automatic", count: stats.automatic, color: theme.text)
            legendRow("Manual", count: stats.manual, color: manualColor)
            if stats.legacy > 0 {
                legendRow("Unknown", count: stats.legacy, color: unknownColor)
            }
        }
        .font(.callout)
    }

    private var ring: some View {
        ZStack {
            Circle().strokeBorder(.quaternary, lineWidth: 8)
            if total > 0 {
                segment(from: 0, to: fraction(stats.automatic), color: theme.text)
                segment(
                    from: fraction(stats.automatic),
                    to: fraction(stats.automatic + stats.manual), color: manualColor)
                segment(
                    from: fraction(stats.automatic + stats.manual), to: 1, color: unknownColor)
            }
            VStack(spacing: Space.xs) {
                Text(total > 0 ? percent(stats.automatic) : "—")
                    .font(.headline).monospacedDigit()
                Text("Auto").font(.caption2).foregroundStyle(.secondary)
            }
        }
        .frame(width: 72, height: 72)
        .accessibilityHidden(true)
    }

    private func segment(from start: Double, to end: Double, color: Color) -> some View {
        Circle()
            .trim(from: start, to: end)
            .stroke(color, lineWidth: 8)
            .rotationEffect(.degrees(-90))
            .padding(Space.xs)
    }

    private func legendRow(_ title: String, count: Int, color: Color) -> some View {
        GridRow {
            HStack(spacing: Space.sm) {
                Circle().fill(color).frame(width: 8, height: 8)
                    .accessibilityHidden(true)
                Text(title)
            }
            Text(count.formatted()).monospacedDigit().gridColumnAlignment(.trailing)
            Text(total > 0 ? percent(count) : "—")
                .monospacedDigit().foregroundStyle(.secondary).gridColumnAlignment(.trailing)
        }
        .accessibilityElement(children: .combine)
    }

    private func fraction(_ count: Int) -> Double {
        total > 0 ? Double(count) / Double(total) : 0
    }

    private func percent(_ count: Int) -> String {
        fraction(count).formatted(.percent.precision(.fractionLength(0...1)))
    }
}
