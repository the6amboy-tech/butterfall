import Foundation
import Testing
@testable import ButterflyClient
@testable import ButterflyCore

struct DrivePointerTests {
    let map = Mapping(shotW: 800, shotH: 600, display: DisplayGeometry(id: 1, x: 0, y: 0, widthPt: 800, heightPt: 600, scale: 1))

    @Test func movesOnceForVisibleForegroundLaunchWithoutClicking() throws {
        let sink = RecordingPoster()
        let driver = Executor(mode: .drive, poster: sink)
        var result = ExecOutcome(ok: true, via: "workspace")
        result.openedPID = 129
        let p = try #require(DrivePointer.destination(window: CGRect(x: 150, y: 100, width: 400, height: 300), mapping: map))
        let out = DrivePointer.follow(result, executor: driver, mapping: map, valid: { true },
                                      locate: { _, _ in p }, front: { 129 })
        #expect(out.cursor == CGPoint(x: 350, y: 122))
        #expect(sink.log.map { $0.0.kind } == [.mouseMove])
        #expect(DrivePointer.destination(window: CGRect(x: 950, y: 40, width: 400, height: 400), mapping: map) == nil)
    }

    @Test func noMovementWhenPrivateInterruptedMissingOrCovered() {
        let sink = RecordingPoster()
        var result = ExecOutcome(ok: true, via: "workspace")
        result.openedPID = 129
        let p = CGPoint(x: 65, y: 60)
        for mode in [InputMode.background, .guide, .dryRun, .drive] {
            let ex = Executor(mode: mode, targetApp: mode == .drive ? "Test" : nil, poster: sink)
            _ = DrivePointer.follow(result, executor: ex, mapping: map, valid: { true }, locate: { _, _ in p }, front: { 129 })
        }
        let drive = Executor(mode: .drive, poster: sink)
        _ = DrivePointer.follow(result, executor: drive, mapping: map, valid: { true }, locate: { _, _ in p }, front: { 332 })
        var active = true
        _ = DrivePointer.follow(result, executor: drive, mapping: map, valid: { active }, locate: { _, _ in active = false; return p }, front: { 129 })
        _ = DrivePointer.follow(result, executor: drive, mapping: map, valid: { true }, locate: { _, _ in nil }, front: { 129 })
        #expect(sink.log.isEmpty)
    }
}
