import ButterflyClient
import ButterflyCore
import SwiftUI

/// Menu-bar popover: ask, pick a mode, watch the steps. Width 360.
struct PopoverView: View {
    @ObservedObject var state: AppState
    var openSettings: () -> Void = {}
    var openHistory: () -> Void = {}
    /// The tallest the box may be on the screen it opens on
    /// (`CommandBox.maxHeight`); nil for previews and `--shot` renders.
    var maximumHeight: CGFloat?
    @ViewState private var activityHeight: CGFloat = 0
    @FocusState var askFocused: Bool

    /// The controller for the popover or the floating window. AppKit places
    /// the popover from the view's size when the controller is attached, so
    /// the measured size is set first: a size that changed after placing
    /// pushed the box past the screen edge or under the menu bar (#854, #1007).
    func makeController() -> NSHostingController<PopoverView> {
        let host = NSHostingController(rootView: self)
        host.sizingOptions = [.preferredContentSize]
        host.view.setFrameSize(host.preferredContentSize)
        return host
    }

    var body: some View {
        VStack(spacing: 0) {
            header.padding(.horizontal, 14).padding(.top, 12).padding(.bottom, 10)
            if let note = state.brainNote, state.status != .connected {
                brainProblem(note).padding(.horizontal, 14).padding(.bottom, 10)
            }
            if state.status == .connected {
                sending.padding(.horizontal, 14).padding(.bottom, 10)
            }
            if let offer = state.modelOffer {
                modelOffer(offer).padding(.horizontal, 14).padding(.bottom, 10)
            }
            askField.padding(.horizontal, 14)
            talkHint.padding(.horizontal, 14).padding(.top, 6)
            if let note = state.talkMovedNote ?? state.shortcutNote {
                shortcutNotice(note, dismissable: state.talkMovedNote != nil).padding(.horizontal, 14).padding(.top, 6)
            }
            if let note = state.updateNote {
                updateNotice(note).padding(.horizontal, 14).padding(.top, 6)
            }
            mode.padding(.horizontal, 14).padding(.top, 10).padding(.bottom, 12)
            if maximumHeight != nil {
                // Its natural height until the screen runs out; then only the
                // answer, the steps and Recent scroll, and the controls stay.
                ScrollView {
                    activity.onGeometryChange(for: CGFloat.self, of: { $0.size.height }) { activityHeight = $0 }
                }
                .frame(idealHeight: activityHeight, maxHeight: activityHeight)
                .scrollBounceBehavior(.basedOnSize)
            } else {
                activity
            }
            Divider().overlay(P.hairline)
            footer.padding(.horizontal, 14).padding(.vertical, 9)
        }
        .frame(width: 360)
        .frame(maxHeight: maximumHeight)
        .fixedSize(horizontal: false, vertical: true)
        .background(P.surface.opacity(Theme.Accessibility.reduceTransparency ? 1 : 0))
    }

    private var activity: some View {
        VStack(spacing: 0) {
            if let a = state.answer {
                Divider().overlay(P.hairline)
                answerCard(a).padding(14)
            }
            if let t = state.current {
                Divider().overlay(P.hairline)
                now(t).padding(14)
            }
            if !state.recent.isEmpty || (state.draft.isEmpty && state.current == nil) {
                Divider().overlay(P.hairline)
                recent.padding(14)
            }
        }
    }

    var statusText: (String, Color) {
        switch state.status {
        case .off: return ("Not connected", P.ink3)
        case .connecting: return ("Connecting", P.hold)
        case .unreachable: return ("Not reachable", P.cutaway)
        case .connected:
            let s = state.menuBarActivity.displayLabel
            return s == .idle ? ("Ready", P.landed) : (s.word, s.dot)
        }
    }

    /// Why the brain is not there, in plain words, with a retry.
    func brainProblem(_ note: String) -> some View {
        let failed: Bool = { if case .unreachable = state.status { return true }; return false }()
        return HStack(alignment: .top, spacing: 8) {
            if failed {
                Image(systemName: "exclamationmark.triangle.fill").font(.system(size: 11)).foregroundStyle(P.cutaway)
            } else {
                ProgressView().controlSize(.mini)
            }
            Text(note).font(T.callout).foregroundStyle(P.ink2).fixedSize(horizontal: false, vertical: true)
                .textSelection(.enabled)
            Spacer(minLength: 0)
            if failed { Button("Retry") { state.connect() }.buttonStyle(LinkButton()) }
        }
        .accessibilityElement(children: .combine)
    }

    /// The selected model cannot do real work (the Demo model, or no key):
    /// say so plainly and offer one click to a model that can.
    func modelOffer(_ offer: ModelChoice.Offer) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .top, spacing: 8) {
                Image(systemName: "exclamationmark.triangle.fill").font(.system(size: 11)).foregroundStyle(P.hold)
                Text(offer.note).font(T.callout).foregroundStyle(P.ink).fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
            }
            .accessibilityElement(children: .combine)
            HStack(spacing: 10) {
                Button(offer.title) { if !state.acceptModelOffer() { openSettings() } }.buttonStyle(PrimaryButton())
                if offer.provider != nil {
                    Button("Other models") { openSettings() }.buttonStyle(LinkButton())
                }
            }
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: Theme.Radius.card).fill(P.surfaceSunken))
        .overlay(RoundedRectangle(cornerRadius: Theme.Radius.card).stroke(P.hold.opacity(0.6), lineWidth: 1))
        .onAppear { if state.chatgptSignIn == .unchecked { state.checkChatGPTPlan() } }
    }

    /// What streams, and to whom, while connected.
    var sending: some View {
        HStack(spacing: 6) {
            Image(systemName: "rectangle.inset.filled.and.person.filled")
                .font(.system(size: 12)).foregroundStyle(P.ink2)
            Text(state.sendingText).font(T.caption).foregroundStyle(P.ink2)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
        .accessibilityElement(children: .combine)
    }

    var header: some View {
        HStack(spacing: 6) {
            ButterMark(size: 20)
            Text("Butterfly").font(.system(size: 15, weight: .semibold)).foregroundStyle(P.ink)
            Spacer()
            HStack(spacing: 5) {
                Circle().fill(statusText.1).frame(width: 6, height: 6)
                Text(statusText.0 == "Waiting for you" ? "Waiting" : statusText.0)
                    .font(T.caption).foregroundStyle(P.ink2).lineLimit(1).minimumScaleFactor(0.88)
                    .help(statusText.0)
            }
            .padding(.horizontal, 8).frame(height: 23)
            .background(Capsule().fill(statusText.1.opacity(0.11)))
            .accessibilityElement(children: .combine)
            if state.current != nil || state.conversationActive || state.listening {
                Button { state.stop() } label: {
                    Label("Stop", systemImage: "stop.fill")
                        .font(T.label).foregroundStyle(P.cutaway)
                        .padding(.horizontal, 9).frame(height: 26)
                        .background(Capsule().fill(P.cutaway.opacity(0.12)))
                }
                .buttonStyle(.plain)
                .fixedSize()
                .accessibilityLabel("Stop task and microphone")
                .help("Stop the task and close the microphone")
            }
            Menu {
                Section("Apps") {
                    example("Open Calculator")
                    example("Switch to Finder")
                    example("Close Calculator")
                }
                Section("See the screen") {
                    example("Show numbers")
                    example("Hide numbers")
                    example("Point to Search")
                    example("Take a screenshot")
                }
                Section("Shortcuts and workflows") {
                    example("Open a new tab")
                    example("Reopen closed tab")
                    example("Select previous word")
                    example("List workflows")
                    example("Check my computer")
                }
            } label: {
                Image(systemName: "list.bullet.rectangle").foregroundStyle(P.ink2).frame(width: 22, height: 24)
            }
            .menuStyle(.borderlessButton)
            .menuIndicator(.hidden)
            .fixedSize()
            .disabled(!state.draft.isEmpty)
            .accessibilityLabel("Command examples")
            .help("Choose an example to fill the box. Press Return to run it.")
            Button(action: openSettings) {
                Image(systemName: "gearshape").font(.system(size: 13)).foregroundStyle(P.ink2).frame(width: 24, height: 24)
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Settings")
        }
    }

    private func example(_ phrase: String) -> some View {
        Button(phrase) {
            guard state.draft.isEmpty else { return }
            state.draft = phrase
            askFocused = true
        }
    }

    var askField: some View {
        HStack(spacing: 8) {
            Button { if state.handsFreeEnabled { state.talkShortcutDown() } else { (state.listening || state.handsFreeActive) ? state.stopListening() : state.startListening() } } label: {
                ZStack {
                    Circle().fill((state.listening || state.handsFreeActive) ? Color.butterflyAction : Color.clear)
                    Circle().stroke((state.listening || state.handsFreeActive) ? Color.clear : P.canopy, lineWidth: 1.2)
                    Image(systemName: "mic.fill").font(.system(size: 11, weight: .semibold))
                        .foregroundStyle((state.listening || state.handsFreeActive) ? Color.black : P.canopy)
                }
                .frame(width: 28, height: 28)
            }
            .buttonStyle(.plain)
            .accessibilityLabel((state.listening || state.handsFreeActive) ? "Stop listening" : "Talk")
            .help("\(state.talkInstruction): \(state.companion.talk.display)")
            TextField("What should I do?", text: $state.draft)
                .textFieldStyle(.plain)
                .font(T.body)
                .foregroundStyle(P.ink)
                .focused($askFocused)
                .onSubmit { state.ask(state.draft) }
            let ready = !state.draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            Button { state.ask(state.draft) } label: {
                Image(systemName: "arrow.up")
                    .font(.system(size: 13, weight: .bold))
                    .frame(width: 28, height: 28)
                    .foregroundStyle(ready ? Color.black : P.ink3)
                    .background(Circle().fill(ready ? Color.butterflyAction : P.hairline))
            }
            .buttonStyle(.plain).disabled(!ready)
            .accessibilityLabel("Run request")
            .help("Run request (Return)")
        }
        .padding(.leading, 6)
        .padding(.trailing, 8)
        .frame(height: 48)
        .background(RoundedRectangle(cornerRadius: Theme.Radius.field).fill(P.surfaceSunken))
        .overlay(RoundedRectangle(cornerRadius: Theme.Radius.field).stroke(askFocused ? P.canopy.opacity(0.6) : P.hairline, lineWidth: askFocused ? 1.5 : 0.5))
    }

    /// The talk shortcut, in words, right under the field (users asked for a
    /// shortcut that already existed), plus the instant commands.
    var talkHint: some View {
        HStack(spacing: 6) {
            Keycap(text: state.companion.talk.display, lit: state.conversationActive || state.listening)
            Text(state.handsFreeEnabled ? "Tap to toggle mic" : "Hold to talk").font(T.caption).foregroundStyle(P.ink2)
            Spacer(minLength: 2)
            if state.conversationActive {
                Text("Esc stops").font(T.caption).foregroundStyle(P.ink)
            } else {
                Text(state.handsFreeEnabled ? "“Hey Butterfly”" : "From any app")
                    .font(T.caption).foregroundStyle(P.ink2)
                    .help("Instant commands need no model: " + Butterfly.instantExamples.joined(separator: ", "))
            }
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(state.talkInstruction): \(state.companion.talk.words), from any app")
    }

    /// Under the talk hint: the shortcut was changed for this Mac, or the
    /// chosen one is held by macOS or another app (also in Settings > Shortcuts).
    func shortcutNotice(_ note: String, dismissable: Bool) -> some View {
        HStack(alignment: .top, spacing: 6) {
            Image(systemName: "keyboard").font(.system(size: 10)).foregroundStyle(P.hold)
            Text(note).font(T.caption).foregroundStyle(P.ink2).fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            if dismissable {
                Button("OK") { state.talkMovedNote = nil }.buttonStyle(LinkButton())
            } else {
                Button("Change") { openSettings() }.buttonStyle(LinkButton())
            }
        }
    }

    /// The opt-in daily check found a newer release: it only tells, the user downloads.
    func updateNotice(_ note: String) -> some View {
        HStack(alignment: .top, spacing: 6) {
            Image(systemName: "arrow.down.circle").font(.system(size: 10)).foregroundStyle(P.sky)
            Text(note).font(T.caption).foregroundStyle(P.ink2).fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            Button("Download…") { state.openUpdate() }.buttonStyle(LinkButton())
            Button("Later") { state.updateNote = nil }.buttonStyle(LinkButton())
        }
        .accessibilityElement(children: .contain)
    }

    /// Live: always-on voice + screen session (README: Live mode).
    var liveToggle: some View {
        HStack(spacing: 8) {
            Image(systemName: state.conversationActive ? "waveform" : "mic.slash")
                .font(.system(size: 13, weight: .medium))
                .foregroundStyle(state.conversationActive ? P.landed : P.ink2)
                .frame(width: 28, height: 28)
                .background(Circle().fill(state.conversationActive ? P.landed.opacity(0.14) : P.surfaceSunken))
            VStack(alignment: .leading, spacing: 1) {
                Text(state.handsFreeEnabled ? "Hands-free voice" : "Live voice").font(T.label).foregroundStyle(P.ink)
                Text(state.handsFreeEnabled ? (state.handsFreeActive ? state.handsFreeStage.rawValue : "Mic off · Tap the shortcut to start") : (state.live ? (state.liveDetail ?? "Listening and watching") : "Continuous audio with a Live provider"))
                    .font(T.caption).foregroundStyle(P.ink2).fixedSize(horizontal: false, vertical: true)
            }
            Spacer()
            Toggle("", isOn: Binding(get: { state.conversationActive }, set: { state.setLive($0) }))
                .toggleStyle(.switch).controlSize(.small).labelsHidden()
                .accessibilityLabel(state.handsFreeEnabled ? "Hands-free local listening" : "Live mode")
        }
    }

    var mode: some View {
        VStack(alignment: .leading, spacing: 7) {
            liveToggle.padding(.bottom, 3)
            ModeSegments(mode: $state.mode, driveAllowed: state.driveConsent)
            Text(BrainLaunch.provider(named: state.provider).scripted && state.mode != .guide
                 ? "The Demo model always runs as a dry run (or Guide): it plans and clicks nothing."
                 : state.mode.note).font(T.callout).foregroundStyle(P.ink2)
                .animation(Theme.Motion.snappy, value: state.mode)
        }
    }

    /// The latest answer in words: copy it, or type it into the field you were in.
    func answerCard(_ text: String) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            SectionHeader(text: state.answerIsProblem ? "What happened" : "Answer",
                          trailing: AnyView(Button("Dismiss") { state.answer = nil }.buttonStyle(LinkButton())))
            Text(text).font(T.body).foregroundStyle(P.ink).lineLimit(6).textSelection(.enabled)
                .frame(maxWidth: .infinity, alignment: .leading)
            HStack(spacing: 8) {
                Button("Copy") { state.copyAnswer() }.buttonStyle(SecondaryButton())
                if !state.answerIsProblem {  // an error is for reading, never for typing into an app
                    Button("Insert") { state.insertAnswer() }.buttonStyle(SecondaryButton())
                        .help("Types the answer into the field you were in, through the safety checks, in the current mode.")
                } else {
                    Button("Copy a report") { state.copyReport() }.buttonStyle(SecondaryButton())
                        .help(DiagnosticReport.contents)
                }
                Spacer()
                if let note = state.answerNote { Text(note).font(T.caption).foregroundStyle(P.ink2) }
            }
        }
        .padding(10)
        .background(RoundedRectangle(cornerRadius: Theme.Radius.card).fill(P.surfaceSunken))
    }

    func now(_ t: TaskRecord) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            SectionHeader(text: "Now")
            VStack(alignment: .leading, spacing: 0) {
                HStack {
                    Text(t.title).font(T.headline).foregroundStyle(P.ink).lineLimit(2).help(t.title)
                    Spacer()
                    TimelineView(.periodic(from: .now, by: 1)) { ctx in
                        Text(elapsed(max(0, (t.ended ?? ctx.date).timeIntervalSince(t.started))))
                            .font(T.mono.monospacedDigit()).foregroundStyle(P.ink2)
                    }
                }
                .padding(.bottom, 8)
                if t.steps.isEmpty {
                    HStack(spacing: 7) {
                        ProgressView().controlSize(.small)
                        Text(statusText.0 == "Ready" ? "Preparing task…" : statusText.0)
                            .font(T.callout).foregroundStyle(P.ink2)
                    }
                }
                ZStack(alignment: .topLeading) {
                    Rectangle().fill(P.hairlineStrong).frame(width: 1).padding(.leading, 7.5).padding(.vertical, 8)
                    VStack(alignment: .leading, spacing: 0) {
                        ForEach(t.steps) { s in
                            stepRow(s)
                                .transition(.move(edge: .top).combined(with: .opacity))
                        }
                    }
                }
            }
            .padding(10)
            .background(RoundedRectangle(cornerRadius: Theme.Radius.card).fill(P.surfaceSunken))
            .animation(Theme.Motion.soft, value: t.steps.count)
        }
    }

    func stepRow(_ s: Step) -> some View {
        HStack(spacing: 8) {
            Group {
                if s.status == .active && !Theme.Motion.reduce {
                    TimelineView(.periodic(from: .now, by: 0.25)) { ctx in
                        StepGlyph(status: s.status, time: ctx.date.timeIntervalSinceReferenceDate)
                    }
                } else {
                    StepGlyph(status: s.status)
                }
            }
            .background(Circle().fill(P.surfaceSunken))
            Text(s.text).font(s.status == .active || s.status == .waiting ? T.headline : T.body)
                .foregroundStyle(s.status == .todo ? P.ink3 : P.ink).lineLimit(1)
            Spacer()
            if s.status == .waiting {
                Text("in \(state.countdown) s").font(T.mono).foregroundStyle(P.hold)
            } else if s.totalMs > 0 {
                Text(String(format: "%.1f s", s.totalMs / 1000)).font(T.mono.monospacedDigit()).foregroundStyle(P.ink3)
            }
        }
        .frame(height: 24)
        .accessibilityElement(children: .combine)
        .accessibilityValue("\(s.status.rawValue), \(String(format: "%.1f", s.totalMs / 1000)) seconds")
    }

    var recent: some View {
        VStack(alignment: .leading, spacing: 6) {
            if !state.recent.isEmpty {
                SectionHeader(text: "Recent", trailing: AnyView(Button("See all", action: openHistory).buttonStyle(LinkButton())))
            } else if state.draft.isEmpty && state.current == nil {
                SectionHeader(text: "Try a request")
                HStack(spacing: 8) {
                    ForEach(["Open Calculator", "Check my computer"], id: \.self) { phrase in
                        Button(phrase) { state.draft = phrase; askFocused = true }
                            .font(T.callout).buttonStyle(.bordered).controlSize(.small)
                            .help("Fill the request box. Press Return to run.")
                    }
                }
            }
            ForEach(state.recent) { t in
                HStack(spacing: 8) {
                    StepGlyph(status: t.landed ? .done : .failed)
                    Text(t.title).font(T.body).foregroundStyle(P.ink).lineLimit(1).truncationMode(.middle)
                    Spacer()
                    Text(formatDuration(t.duration)).font(T.mono.monospacedDigit()).foregroundStyle(P.ink3)
                    Text(ago(t.started)).font(T.caption).foregroundStyle(P.ink3).frame(width: 34, alignment: .trailing)
                }
                .frame(height: 26)
                .accessibilityElement(children: .combine)
            }
        }
    }

    var footer: some View {
        HStack(spacing: 14) {
            Button(action: openSettings) {
                Label(state.plannerCaption, systemImage: "cpu")
                    .font(T.caption).foregroundStyle(P.ink2).lineLimit(1).truncationMode(.middle)
            }
            .buttonStyle(.plain)
            .help(state.plannerCaption + " · Open settings")
            Button("History", action: openHistory).buttonStyle(LinkButton())
            Spacer()
            Button("Quit") { NSApp.terminate(nil) }.buttonStyle(LinkButton())
        }
    }

    func elapsed(_ s: Double) -> String { String(format: "%d:%02d", Int(s) / 60, Int(s) % 60) }

    func ago(_ d: Date) -> String {
        let s = Date().timeIntervalSince(d)
        if s < 3600 { return "\(max(1, Int(s / 60))) m" }
        if s < 86400 { return "\(Int(s / 3600)) h" }
        let f = DateFormatter()
        f.dateFormat = "EEE"
        return f.string(from: d)
    }
}
