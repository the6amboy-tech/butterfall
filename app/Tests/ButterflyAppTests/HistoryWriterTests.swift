import Foundation
import Testing
@testable import ButterflyApp

@Test func flushingHistoryWritesOnlyTheLatestCompleteSnapshot() {
    var saved: [[TaskRecord]] = []
    var sessions: [String?] = []
    let writer = HistoryWriter(delay: 60) { tasks, session in
        saved.append(tasks)
        sessions.append(session)
    }
    var task = TaskRecord(id: "1", title: "Sample", state: "active", started: Date(), mode: "drive")
    writer.submit([task], session: "first")
    task.state = "done"
    writer.submit([task], session: "second")
    task.title = "Later edit"
    writer.flush()
    writer.flush()
    #expect(saved.count == 1)
    #expect(saved.first?.first?.title == "Sample")
    #expect(saved.first?.first?.state == "done")
    #expect(sessions == ["second"])
    writer.submit([], session: nil)
    writer.flush()
    #expect(saved.last == [])
    #expect(sessions == ["second", nil])
}

@Test func historyCheckpointsWithoutWaitingForQuit() {
    let saved = DispatchSemaphore(value: 0)
    let writer = HistoryWriter(delay: 0.01) { _, _ in saved.signal() }
    writer.submit([], session: "test")
    #expect(saved.wait(timeout: .now() + 3) == .success)
    writer.flush()
    #expect(saved.wait(timeout: .now()) == .timedOut)
}
