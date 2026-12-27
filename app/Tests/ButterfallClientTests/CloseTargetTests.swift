import AppKit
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
