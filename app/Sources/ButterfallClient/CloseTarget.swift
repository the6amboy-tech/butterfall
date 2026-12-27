import AppKit
import ApplicationServices
import ButterfallCore

/// Capture the exact app or Finder window when the confirmation appears.
/// The one-use approval never follows focus into another app.
struct CloseTarget {
    let id: String
    let name: String
    let app: NSRunningApplication
    let window: AXNode?

    static func requestedName(_ summary: String) -> String? {
        if summary == "Close Finder window?" { return "Finder" }
        guard summary.hasPrefix("Quit "), summary.hasSuffix("?") else { return nil }
        let name = String(summary.dropFirst(5).dropLast())
        guard (1...48).contains(name.count), name.lowercased() != "finder",
              name.range(of: #"^[\p{L}\p{N}][\p{L}\p{N} .&'_-]*$"#, options: .regularExpression) != nil else { return nil }
        return name
    }

    static func resolve(_ request: ConfirmRequest) -> CloseTarget? {
        guard let id = request.cmd_id, let name = requestedName(request.summary) else { return nil }
        let found = NSWorkspace.shared.runningApplications.filter {
            !$0.isTerminated && $0.activationPolicy == .regular && $0.processIdentifier != getpid() &&
                $0.localizedName?.caseInsensitiveCompare(name) == .orderedSame
        }
        guard found.count == 1, let app = found.first else { return nil }
        var window: AXNode?
        if name == "Finder" {
            guard app.bundleIdentifier == "com.apple.finder" else { return nil }
            let ax = AXNode.application(pid: app.processIdentifier)
            AXUIElementSetMessagingTimeout(ax.element, 0.2)
            window = ax.node(kAXFocusedWindowAttribute) ?? ax.node(kAXMainWindowAttribute)
            guard window?.subrole == kAXStandardWindowSubrole else { return nil }
        } else if app.bundleIdentifier == "com.apple.finder" { return nil }
        return CloseTarget(id: id, name: name, app: app, window: window)
    }

    func matches(id: String, name: String, line: String) -> Bool {
        self.id == id && self.name == name && line == (window == nil ? "press cmd+q" : "press cmd+w")
    }

    func perform(valid: @escaping () -> Bool, completion: @escaping (ExecOutcome) -> Void) {
        let failure = ExecOutcome(ok: false, error: "close_not_completed", via: "none")
        guard valid(), !app.isTerminated else { completion(failure); return }
        if let window {
            let ax = AXNode.application(pid: app.processIdentifier)
            AXUIElementSetMessagingTimeout(ax.element, 0.2)
            guard let current = ax.node(kAXFocusedWindowAttribute) ?? ax.node(kAXMainWindowAttribute),
                  CFEqual(current.element, window.element),
                  let close = window.node(kAXCloseButtonAttribute), close.enabled,
                  close.pid == app.processIdentifier, valid(), close.perform(kAXPressAction) else {
                completion(failure)
                return
            }
        } else if !app.terminate() {
            completion(failure)
            return
        }
        // Wait for the OS to confirm. Never force quit or answer a save dialog.
        func check(_ remaining: Int) {
            guard valid() else { return }
            if app.isTerminated || (window != nil && AXUIElementGetPidIsInvalid(window!.element)) {
                completion(ExecOutcome(ok: true, via: window == nil ? "workspace" : "ax-press"))
            } else if remaining > 0 {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { check(remaining - 1) }
            } else { completion(failure) }
        }
        check(20)
    }
}

private func AXUIElementGetPidIsInvalid(_ element: AXUIElement) -> Bool {
    var value: CFTypeRef?
    return AXUIElementCopyAttributeValue(element, kAXRoleAttribute as CFString, &value) == .invalidUIElement
}
