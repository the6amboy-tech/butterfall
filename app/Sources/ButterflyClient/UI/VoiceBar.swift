import SwiftUI

/// Hands-free status stays on the primary display, independent of the pointer.
/// Its meter uses the live microphone envelope, including during an active task.
struct VoiceBar: View {
    @ObservedObject var model: BuddyModel
    let status: String

    var caption: String {
        if status == "Hearing you", model.state == .working || model.state == .thinking {
            return "Hearing you · " + model.labelText
        }
        if status == "Mic on · Speak now", let bubble = model.bubble,
           model.state != .error && model.state != .paused {
            return bubble.text
        }
        switch model.state {
        case .thinking, .working, .error:
            if status == "Mic on · Speak now" { return model.labelText }
        default: break
        }
        if status == "Mic on · Speak now" { return "Speak now" }
        if status == "Queued · Mic on" { return "Next request queued" }
        return status
    }

    var body: some View {
        HStack(spacing: 10) {
            ButterShape()
                .fill(LinearGradient(colors: [.white, Color(red: 1, green: 0.84, blue: 0.24)],
                                     startPoint: .topLeading, endPoint: .bottomTrailing))
                .frame(width: 22, height: 22)
                .padding(3)
                .background(LinearGradient(colors: [Color(red: 0.24, green: 0.62, blue: 1), .blue],
                                           startPoint: .top, endPoint: .bottom), in: RoundedRectangle(cornerRadius: 8))
            Canvas { context, size in
                let level = min(1, max(0, model.micLevel * 1.8))
                for i in 0..<15 {
                    let height = 2 + 20 * level * (0.28 + 0.72 * abs(sin(Double(i) * 1.36))) *
                        sin(Double(i + 1) * .pi / 16)
                    let rect = CGRect(x: Double(i) * 3, y: (size.height - height) / 2, width: 2, height: height)
                    context.fill(Path(roundedRect: rect, cornerRadius: 1), with: .color(.cyan))
                }
            }
            .frame(width: 44, height: 24)
            Text("Mic on")
                .font(.system(size: 12, weight: .semibold))
                .foregroundStyle(.cyan)
            Rectangle()
                .fill(.white.opacity(0.24))
                .frame(width: 1, height: 16)
            Text(caption)
                .font(.system(size: 13, weight: .semibold))
                .foregroundStyle(.white)
                .lineLimit(1)
                // Leave Stop in the same place while the task and mic change.
                .frame(width: 220, alignment: .leading)
            Button { model.onStop?() } label: {
                Image(systemName: "stop.fill").font(.system(size: 11))
                    .foregroundStyle(Color(red: 0.06, green: 0.11, blue: 0.23))
                    .frame(width: 30, height: 30).background(.white, in: Circle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Stop task and microphone")
            .help("Stop task and microphone (Esc)")
        }
        .padding(.leading, 7).padding(.trailing, 6).padding(.vertical, 6)
        .background(LinearGradient(colors: [Color(red: 0.13, green: 0.21, blue: 0.37), Color(red: 0.06, green: 0.11, blue: 0.23)],
                                   startPoint: .top, endPoint: .bottom), in: Capsule())
        .overlay(Capsule().strokeBorder(.white.opacity(0.22), lineWidth: 1))
        .shadow(color: .black.opacity(0.25), radius: 7, y: 3)
        .fixedSize()
    }
}
