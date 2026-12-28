import Foundation

/// Bounded local endpointing for 24 kHz, mono PCM16. Silence is discarded;
/// a short pre-roll preserves word beginnings. No audio survives reset/stop.
public struct HandsFreeSpeech {
    private var pending = Data()
    private var preRoll = Data()
    private var utterance = Data()
    private var voiced = 0
    private var quiet = 0
    private var hadPause = false
    private var noiseFloor = 0.0
    private var peak = 0.0
    private var steadyFrames = 0
    private var steadyLow = 0.0
    private var steadyHigh = 0.0
    private let frameBytes = 1920 // 40 ms
    /// Once speech qualifies, the local recognizer can process the prefix
    /// while we wait for the endpoint. The brain may act on a stable app switch.
    public var qualifiedPrefix: Data? { voiced >= 6 ? utterance : nil }
    private let quickPhrases: Bool
    public init(quickPhrases: Bool = false) { self.quickPhrases = quickPhrases }
    public mutating func reset() { self = Self(quickPhrases: quickPhrases) }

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
            let level = (sum / 960).squareRoot()
            let speech = level >= max(0.008, noiseFloor * 4)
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
            if speech { peak = max(peak, level) }
            if speech && quiet >= 6 { hadPause = true }
            if speech { voiced += 1; quiet = 0 } else { quiet += 1 }
            // Match the brain's noise-escape rule: steady room noise well
            // below the voice must not hold a phrase open for the 20 s cap.
            if speech && level < peak * 0.316 {
                let lo = min(steadyLow, level), hi = max(steadyHigh, level)
                if steadyFrames > 0 && hi <= lo * 2 {
                    steadyLow = lo; steadyHigh = hi; steadyFrames += 1
                } else {
                    steadyLow = level; steadyHigh = level; steadyFrames = 1
                }
            } else if speech {
                steadyFrames = 0
            }
            let noiseEscape = steadyFrames >= 19 // 760 ms, at least 10 dB below speech
            if noiseEscape { noiseFloor = max(noiseFloor, steadyHigh) }
            // On short commands the local decoder can already be working
            // during the pause. Keep the longer gap for dictation or a
            // speaker who paused mid-phrase. The final transcript still covers the entire phrase.
            let endFrames = quickPhrases && utterance.count <= frameBytes * 110 && !hadPause ? 10 : 16
            if quiet >= endFrames || noiseEscape || utterance.count >= frameBytes * 500 {
                if voiced >= 6 { ready.append(utterance) }
                utterance = Data()
                voiced = 0
                quiet = 0
                hadPause = false
                peak = 0
                steadyFrames = 0
                steadyLow = 0
                steadyHigh = 0
            }
        }
        return ready
    }
}
