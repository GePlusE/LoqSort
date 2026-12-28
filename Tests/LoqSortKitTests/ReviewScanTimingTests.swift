import LoqSortKit
import Testing

@Test func reviewActivityDefersBackgroundScanUntilQuiet() {
    let now = ContinuousClock.now
    let deadline = ReviewScanTiming.deadline(
        now: now, requestedAt: now, quietUntil: now.advanced(by: .seconds(4)),
        reviewing: true)
    #expect(deadline == now.advanced(by: .seconds(4)))
}

@Test func continuousReviewCannotStarveInboxChecks() {
    let now = ContinuousClock.now
    let requested = now.advanced(by: .seconds(-19))
    let deadline = ReviewScanTiming.deadline(
        now: now, requestedAt: requested, quietUntil: now.advanced(by: .seconds(4)),
        reviewing: true)
    #expect(deadline == now.advanced(by: .seconds(1)))
}

@Test func noReviewOrExpiredQuietPeriodRunsImmediately() {
    let now = ContinuousClock.now
    #expect(
        ReviewScanTiming.deadline(
            now: now, requestedAt: now, quietUntil: now.advanced(by: .seconds(4)),
            reviewing: false) == now)
    #expect(
        ReviewScanTiming.deadline(
            now: now, requestedAt: now.advanced(by: .seconds(-1)),
            quietUntil: now.advanced(by: .seconds(-1)), reviewing: true) == now)
}
