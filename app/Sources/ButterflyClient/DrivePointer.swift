import AppKit
import ApplicationServices
import ButterflyCore

/// Point out the result of a Workspace launch without clicking a guessed
/// Dock position. Never send a click or change keyboard focus here.
enum DrivePointer {
    static func destination(window: CGRect, mapping: Mapping) -> CGPoint? {
        guard window.width >= 100, window.height >= 55, window.midX.isFinite, window.minY.isFinite else { return nil }
        let point = CGPoint(x: window.midX, y: window.minY + 22)
        return mapping.toShot(point.x, point.y) == nil ? nil : point
    }

    static func windowPoint(pid: pid_t, mapping: Mapping) -> CGPoint? {
        guard Apps.frontmost?.processIdentifier == pid else { return nil }
        let app = AXNode.application(pid: pid)
        AXUIElementSetMessagingTimeout(app.element, 0.06)
        guard let window = app.node(kAXFocusedWindowAttribute), window.pid == pid else { return nil }
        AXUIElementSetMessagingTimeout(window.element, 0.06)
        guard let frame = window.frame, let point = destination(window: frame, mapping: mapping),
              Apps.pidAt(point) == pid else { return nil }
        return point
    }

    /// Keep this on the serial action queue. A manual takeover invalidates
    /// the ticket, including while Accessibility is answering.
    static func follow(_ result: ExecOutcome, executor: Executor, mapping: Mapping?,
                       valid: () -> Bool,
                       locate: (pid_t, Mapping) -> CGPoint? = windowPoint,
                       front: () -> pid_t? = { Apps.frontmost?.processIdentifier }) -> ExecOutcome {
        guard result.ok, result.via == "workspace", executor.mode == .drive,
              executor.targetApp == nil, executor.held.isEmpty,
              let pid = result.openedPID, pid != executor.ownPID, let mapping, valid(),
              let point = locate(pid, mapping), mapping.toShot(point.x, point.y) != nil,
              front() == pid, valid() else { return result }
        var out = result
        executor.injected.begin()
        defer { executor.injected.end() }
        do {
            let move = OSEvent(.mouseMove, x: point.x, y: point.y)
            try executor.postAll([move], to: .system)
            out.cursor = point
            out.planned.append(move)
        } catch {
            // The launch succeeded. A failed pointer indication must not retry it.
            out.localNote = "Opened the app but could not move the pointer."
        }
        return out
    }
}
