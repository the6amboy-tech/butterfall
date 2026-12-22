import Foundation
import Testing
import ButterfallClient
import ButterfallCore
@testable import ButterfallApp

private final class HandsFreeMic: MicrophoneStreaming {
    var onChunk: ((Data) -> Void)?
    var onLevel: ((Double) -> Void)?
    var deviceID: UInt32?
    var starts = 0
    var stops = 0
    func start() throws { starts += 1 }
    func stop() { stops += 1 }
}

@MainActor
private func handsFreeState() -> (AppState, HandsFreeMic) {
    let store = UserDefaults(suiteName: "ai.butterfall.handsfree-tests.\(UUID())")!
    let mic = HandsFreeMic()
    let s = AppState(store: store, mic: mic)
    s.voiceOn = false
    s.provider = "ChatGPT plan"
    s.speechModel = "whisper:small"
    s.brainReportsVoiceLocal = true
    s.keyIsSaved = { _ in false }
    s.chatgptSignIn = .chatgpt
    s.handsFreeEnabled = true
    s.handsFreeStopReady = { _ in true }
    s.consent = Disclosure.Consent(accepted: Set(s.recipients(includeLive: false)))
    s.readPermissions = { .init(screenRecording: true, accessibility: true, microphone: .allowed) }
    s.recordReadiness = { _ in }
    s.startAudioWatch = { _ in {} }
    let client = ClientSession(config: SessionConfig())
    s.session = client
    s.wire(client)
    s.status = .connected
    return (s, mic)
}

@Test @MainActor func handsFreeShortcutLatchesUntilNextPressOrEscape() {
    let (s, mic) = handsFreeState()
    s.talkShortcutDown()
    #expect(s.handsFreeActive)
    #expect(mic.starts == 1)
    s.talkShortcutUp()
    #expect(s.handsFreeActive, "releasing the shortcut must not stop hands-free capture")
    s.session?.events.escape()
    #expect(!s.handsFreeActive)
    #expect(mic.stops == 1)
    s.talkShortcutDown()
    #expect(s.handsFreeActive)
    s.talkShortcutDown()
    #expect(!s.handsFreeActive)
    #expect(mic.stops == 2)
}

@Test @MainActor func handsFreeStopsOnDisconnectAndDoesNotStartAtLaunch() {
    let (s, mic) = handsFreeState()
    #expect(!s.handsFreeActive)
    s.talkShortcutDown()
    s.status = .off // no automatic network retry in this isolated test
    s.session?.events.disconnected("lost connection")
    #expect(!s.handsFreeActive)
    #expect(mic.stops == 1)
}

@Test @MainActor func handsFreeRequiresLocalVoiceAndKeepsRepliesSilent() {
    let (s, _) = handsFreeState()
    s.brainReportsVoiceLocal = false
    s.setHandsFree(true)
    #expect(!s.handsFreeActive)
    s.brainReportsVoiceLocal = true
    s.setHandsFree(true)
    s.voiceOn = true
    #expect(!s.speechSettings.enabled, "do not transcribe the speaker's own replies")
    s.stop()
    #expect(!s.handsFreeActive)
    #expect(s.speechSettings.enabled)
}

@Test @MainActor func handsFreeRefusesWhenEscapeCannotBeObserved() {
    let (s, mic) = handsFreeState()
    s.handsFreeStopReady = { _ in false }
    s.setHandsFree(true)
    #expect(!s.handsFreeActive)
    #expect(mic.starts == 0)
}
