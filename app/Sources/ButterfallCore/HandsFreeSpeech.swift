import Foundation

/// Bounded local endpointing for 24 kHz, mono PCM16. Silence is discarded;
/// a short pre-roll preserves word beginnings. No audio survives reset/stop.
public struct HandsFreeSpeech {
    private var pending = Data()
    private var preRoll = Data()
    private var utterance = Data()
    private var voiced = 0
    private var quiet = 0
    private let frameBytes = 1920 // 40 ms
    public init() {}
    public mutating func reset() { self = Self() }

    public mutating func push(_ pcm: Data) -> [Data] {
        pending.append(pcm)
        var ready: [Data] = []
        while pending.count >= frameBytes {
            let frame = Data(pending.prefix(frameBytes))
            pending.removeFirst(frameBytes)
            var sum = 0.0
            frame.withUnsafeBytes { raw in
                for i in stride(from: 0, to: raw.count, by: 2) {
                    let v = Double(Int16(bitPattern: UInt16(raw[i]) | UInt16(raw[i + 1]) << 8)) / 32768
                    sum += v * v
                }
            }
            let speech = (sum / 960).squareRoot() >= 0.008
            if utterance.isEmpty {
                if !speech {
                    preRoll.append(frame)
                    if preRoll.count > frameBytes * 5 { preRoll.removeFirst(frameBytes) }
                    continue
                }
                utterance = preRoll
                preRoll = Data()
            }
            utterance.append(frame)
            if speech { voiced += 1; quiet = 0 } else { quiet += 1 }
            // 640 ms to finish a phrase, at least 240 ms of speech, 20 s cap.
            if quiet >= 16 || utterance.count >= frameBytes * 500 {
                if voiced >= 6 { ready.append(utterance) }
                utterance = Data()
                voiced = 0
                quiet = 0
            }
        }
        return ready
    }
}
