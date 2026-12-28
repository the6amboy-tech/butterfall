import Foundation
import Testing
@testable import ButterflyCore

private func pcm(_ amplitude: Int16, frames: Int) -> Data {
    var result = Data()
    for _ in 0..<(960 * frames) {
        let x = UInt16(bitPattern: amplitude)
        result.append(UInt8(x & 255)); result.append(UInt8(x >> 8))
    }
    return result
}

@Test func handsFreeSegmentsMultiplePhrasesAndIgnoresSilence() {
    var endpoint = HandsFreeSpeech()
    #expect(endpoint.push(pcm(0, frames: 100)).isEmpty)
    #expect(endpoint.push(pcm(1000, frames: 10)).isEmpty)
    #expect(endpoint.push(pcm(0, frames: 15)).isEmpty)
    #expect(endpoint.push(pcm(0, frames: 1)).count == 1)
    #expect(endpoint.push(pcm(1000, frames: 10) + pcm(0, frames: 16)).count == 1)
}

@Test func handsFreeDropsClicksAndAudioBeforeStop() {
    var endpoint = HandsFreeSpeech()
    #expect(endpoint.push(pcm(1000, frames: 1) + pcm(0, frames: 16)).isEmpty)
    _ = endpoint.push(pcm(1000, frames: 10))
    endpoint.reset()
    #expect(endpoint.push(pcm(0, frames: 16)).isEmpty)
}

@Test func handsFreeBoundsLongSpeechAndAcceptsFragmentedPCM() {
    var endpoint = HandsFreeSpeech()
    #expect(endpoint.push(pcm(1000, frames: 1000)).count == 2)
    endpoint.reset()
    let data = pcm(1000, frames: 10) + pcm(0, frames: 16)
    var results: [Data] = []
    for b in data { results += endpoint.push(Data([b])) }
    #expect(results.count == 1)
    #expect(results.first == data)
}

@Test func handsFreeFinishesOverSteadyRoomNoiseAndDoesNotReopenOnIt() {
    var endpoint = HandsFreeSpeech()
    #expect(endpoint.push(pcm(2000, frames: 12)).isEmpty)
    #expect(endpoint.push(pcm(400, frames: 18)).isEmpty)
    #expect(endpoint.push(pcm(400, frames: 1)).count == 1)
    #expect(endpoint.push(pcm(400, frames: 600)).isEmpty)
    #expect(endpoint.push(pcm(2000, frames: 12) + pcm(400, frames: 16)).count == 1)
}

@Test func handsFreeDoesNotTreatSpeechLevelChangesAsSteadyNoise() {
    var endpoint = HandsFreeSpeech()
    #expect(endpoint.push(pcm(2000, frames: 10)).isEmpty)
    for _ in 0..<5 {
        #expect(endpoint.push(pcm(400, frames: 8)).isEmpty)
        #expect(endpoint.push(pcm(1800, frames: 4)).isEmpty)
    }
    #expect(endpoint.push(pcm(0, frames: 16)).count == 1)
}

@Test func earlyPrefixRequiresSpeechAndIncludesTheWholePause() {
    var endpoint = HandsFreeSpeech()
    let pre = pcm(0, frames: 5), voice = pcm(1000, frames: 6)
    _ = endpoint.push(pre + pcm(1000, frames: 5))
    #expect(endpoint.qualifiedPrefix == nil)
    _ = endpoint.push(pcm(1000, frames: 1))
    #expect(endpoint.qualifiedPrefix == pre + voice)
    _ = endpoint.push(pcm(0, frames: 10))
    #expect(endpoint.qualifiedPrefix == pre + voice + pcm(0, frames: 10))
    #expect(endpoint.push(pcm(0, frames: 6)) == [pre + voice + pcm(0, frames: 16)])
    #expect(endpoint.qualifiedPrefix == nil)
    _ = endpoint.push(voice)
    endpoint.reset()
    #expect(endpoint.qualifiedPrefix == nil)
}

@Test func quickPhrasesWaitForSpeechToEndAndKeepTheNextWord() {
    var endpoint = HandsFreeSpeech(quickPhrases: true)
    let word = pcm(1200, frames: 12)
    let silence = pcm(0, frames: 10)
    #expect(endpoint.push(word + pcm(0, frames: 9)).isEmpty)
    #expect(endpoint.push(pcm(0, frames: 1)) == [word + silence])
    #expect(endpoint.push(word + silence + word + silence) == [word + silence, word + silence])
    _ = endpoint.push(word)
    endpoint.reset()
    #expect(endpoint.push(word + silence) == [word + silence])
}

@Test func quickPhrasesKeepTheLongerPauseAfterHesitationOrDictation() {
    let word = pcm(1200, frames: 12)
    for input in [word + pcm(0, frames: 7) + word, pcm(1200, frames: 115)] {
        var endpoint = HandsFreeSpeech(quickPhrases: true)
        #expect(endpoint.push(input + pcm(0, frames: 15)).isEmpty)
        #expect(endpoint.push(pcm(0, frames: 1)) == [input + pcm(0, frames: 16)])
        #expect(endpoint.push(word + pcm(0, frames: 10)).count == 1)
    }
}
