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

@Test @MainActor func failedSpeechStopsHandsFreeAndDoesNotLookLikeListening() {
    let (s, mic) = handsFreeState()
    s.setHandsFree(true)
    s.label = .thinking
    s.session?.events.error(ErrorEvent(code: "audio", message: "Speech model not ready. See Settings.", speech_fallback: true))
    #expect(!s.handsFreeActive)
    #expect(mic.stops == 1)
    #expect(s.label == .error)
    #expect(s.answerIsProblem)
    s.session?.events.label(LabelUpdated(label: "Listening"))
    #expect(s.label == .error)
    s.session?.events.label(LabelUpdated(label: "Thinking"))
    #expect(s.label == .thinking)
}

@Test @MainActor func failedPlannerDoesNotLeaveThinkingOrLoseTheErrorAtRest() {
    let (s, _) = handsFreeState()
    s.label = .thinking
    s.session?.events.error(ErrorEvent(code: "task", message: "Cannot reach the local model."))
    #expect(s.label == .error)
    s.session?.events.label(LabelUpdated(label: "Listening"))
    #expect(s.label == .error)
    s.session?.events.label(LabelUpdated(label: "Working"))
    #expect(s.label == .working)
}

@Test @MainActor func handsFreeShowsOnlyCompletedDriveResults() {
    let (s, _) = handsFreeState()
    s.session = nil
    s.driveConsent = true
    s.mode = .drive
    s.handsFreeActive = true
    let update = TaskUpdated(taskID: "7", state: "done", title: "calculate", origin: "user")
    TaskBook.update(TaskUpdated(taskID: "7", state: "active", title: "calculate"),
                    session: s.brainSession, mode: "drive", in: &s.tasks)
    TaskBook.record(Step(id: "c7", line: "done \"7×8 = 56\"", text: "7×8 = 56", status: .done),
                    session: s.brainSession, in: &s.tasks)
    var failed = update
    failed.state = "stopped"
    s.showHandsFreeResult(failed)
    #expect(s.overlay.model.bubble == nil)
    s.showHandsFreeResult(update)
    #expect(s.answer == "7×8 = 56")
    #expect(s.overlay.model.bubble?.text == "7×8 = 56")
}

@Test @MainActor func handsFreeIndicatesSpeechAndNoAudioCrossesStop() async throws {
    let (s, mic) = handsFreeState()
    let created = try JSONDecoder().decode(SessionCreated.self, from: Data(
        #"{"session":"voice","voice_local":true,"audio_cancel":true}"#.utf8))
    s.session?.events.connected(created)
    var snapshots: [String] = []
    s.recordReadiness = { if let phase = $0.handsFreeStage { snapshots.append(phase) } }
    s.setHandsFree(true)
    #expect(s.handsFreeStage == .ready)
    let voice = PCMChunker.littleEndian([Int16](repeating: 3000, count: 960 * 8))
    let silence = Data(repeating: 0, count: 1920 * 16)
    s.consumeHandsFree(voice)
    #expect(s.handsFreeStage == .speech)
    #expect(s.audioSeq == 8)
    s.consumeHandsFree(silence)
    #expect(s.handsFreeStage == .decoding)
    #expect(s.audioSeq == 24)
    let late = mic.onChunk
    s.setHandsFree(false)
    #expect(s.handsFreeStage == .off)
    late?(voice)
    #expect(s.audioSeq == 24)
    #expect(snapshots.suffix(4) == ["Mic on · Speak now", "Hearing you", "Transcribing on Mac", "Mic off"])
}

@Test @MainActor func oneShortcutSupportsManyUtterancesAndQueuedWork() throws {
    let (s, mic) = handsFreeState()
    let created = try JSONDecoder().decode(SessionCreated.self, from: Data(
        #"{"session":"repeat","voice_local":true,"audio_cancel":true}"#.utf8))
    s.session?.events.connected(created)
    s.talkShortcutDown()
    s.talkShortcutUp()
    let voice = PCMChunker.littleEndian([Int16](repeating: 3000, count: 960 * 8))
    let silence = Data(repeating: 0, count: 1920 * 16)
    for i in 1...32 {
        s.consumeHandsFree(voice)
        #expect(s.handsFreeStage == .speech)
        s.consumeHandsFree(silence)
        #expect(s.handsFreeStage == .decoding)
        if i.isMultiple(of: 2) {
            s.session?.events.label(LabelUpdated(label: "Working", detail: "Queued follow-ups · 1"))
            #expect(s.handsFreeStage == .queued)
        }
        s.session?.events.task(TaskUpdated(taskID: String(i), state: "active", title: "Example", origin: "user"))
        s.session?.events.task(TaskUpdated(taskID: String(i), state: "done", title: "Example", origin: "user"))
        s.session?.events.label(LabelUpdated(label: "Listening"))
        #expect(s.handsFreeActive && s.handsFreeStage == .ready)
        #expect(s.audioSeq == UInt32(i * 24))
        #expect(mic.starts == 1 && mic.stops == 0)
    }
    s.session?.events.escape()
    #expect(!s.handsFreeActive && mic.stops == 1)
}
