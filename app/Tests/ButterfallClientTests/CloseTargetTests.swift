import AppKit
import ButterfallCore
import Testing
@testable import ButterfallClient

@Suite struct CloseTargetTests {
    @Test func requiresExactPromptAndDestination() {
        #expect(CloseTarget.requestedName("Close Finder window?") == "Finder")
        #expect(CloseTarget.requestedName("Quit Google Chrome?") == "Google Chrome")
        for bad in ["Quit Finder?", "Quit ?", "Quit Notes? (held: shift)", "Quit Notes?\n", "Quit /bin/sh?", "Quit A\nB?"] {
            #expect(CloseTarget.requestedName(bad) == nil)
        }
        let grant = CloseTarget(id: "one", name: "Example", app: .current, window: nil)
        #expect(grant.matches(id: "one", name: "Example", line: "press cmd+q"))
        #expect(!grant.matches(id: "two", name: "Example", line: "press cmd+q"))
        #expect(!grant.matches(id: "one", name: "Mail", line: "press cmd+q"))
        #expect(!grant.matches(id: "one", name: "Example", line: "press cmd+w"))
    }
}


extension CloseTargetTests {
    /// An opt-in end-to-end test. Only the child process created here can close.
    @MainActor @Test(.enabled(if: ProcessInfo.processInfo.environment["BUTTERFALL_TEST_CLOSE_FIXTURE"] == "1"))
    func closeDisposableFixture() async throws {
        let path = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().appendingPathComponent("build/FixtureApp.app")
        let bundle = try #require(Bundle(url: path))
        try #require(bundle.bundleIdentifier == "ai.butterfall.fixture")
        try #require(NSRunningApplication.runningApplications(withBundleIdentifier: "ai.butterfall.fixture").isEmpty)
        let config = NSWorkspace.OpenConfiguration()
        config.activates = false
        config.createsNewApplicationInstance = true
        let child = try await NSWorkspace.shared.openApplication(at: path, configuration: config)
        defer { if !child.isTerminated { child.terminate() } }
        let request = ConfirmRequest(confirmID: "test", cmdID: "fixture", summary: "Quit FixtureApp?", countdown: 10)
        for _ in 0..<40 {
            if CloseTarget.resolve(request)?.app.isFinishedLaunching == true { break }
            try await Task.sleep(nanoseconds: 100_000_000)
        }
        try await Task.sleep(nanoseconds: 900_000_000)
        let target = try #require(CloseTarget.resolve(request))
        try #require(target.app.processIdentifier == child.processIdentifier)
        try #require(target.app.bundleIdentifier == "ai.butterfall.fixture")
        let result = await withCheckedContinuation { continuation in
            target.perform(valid: { true }) { outcome in continuation.resume(returning: outcome) }
        }
        #expect(result.ok)
        #expect(target.app.isTerminated)
    }
}
