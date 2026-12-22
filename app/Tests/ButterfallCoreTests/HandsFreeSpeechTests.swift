import Foundation
import Testing
@testable import ButterfallCore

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
