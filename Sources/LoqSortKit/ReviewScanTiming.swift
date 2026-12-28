/// Background watcher checks yield briefly to repeated manual review, but
/// never disappear and never postpone past the bounded idle-check deadline.
public enum ReviewScanTiming {
    public static let quietPeriod: Duration = .seconds(4)
    public static let maximumDeferral: Duration = .seconds(20)

    public static func deadline(
        now: ContinuousClock.Instant, requestedAt: ContinuousClock.Instant,
        quietUntil: ContinuousClock.Instant?, reviewing: Bool
    ) -> ContinuousClock.Instant {
        guard reviewing, let quietUntil else { return now }
        return max(now, min(quietUntil, requestedAt.advanced(by: maximumDeferral)))
    }
}
