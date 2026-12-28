<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/butterfly-logo-dark.svg">
    <img src="assets/butterfly-logo-light.svg" alt="Butterfly" width="360">
  </picture>
</h1>
<p align="center"><b>Speak naturally. Move smoothly.</b><br>A voice and screen assistant with a streaming engine and native desktop clients.</p>
<p align="center">
  <a href="https://github.com/the6amboy-tech/butterfly/actions/workflows/ci.yml">CI</a> ·
  <a href="LICENSE">MIT license</a> ·
  <a href="VALIDATION.md">Validation and limits</a> ·
  <a href="docs/reference.md">Technical reference</a>
</p>

Butterfly is an open-source alternative to OpenAI Skydive for Mac, Windows and Linux. It connects your screen, voice and apps to the model you choose. The macOS app has the full companion interface; Windows and Linux clients remain previews.

## Download Butterfly

[Release notes](https://github.com/the6amboy-tech/butterfly/releases/tag/v0.3.8) · [SHA-256 checksums](https://github.com/the6amboy-tech/butterfly/releases/download/v0.3.8/SHA256SUMS) · [Source ZIP](https://github.com/the6amboy-tech/butterfly/archive/refs/tags/v0.3.8.zip)

| Platform | Download 0.3.8 | What you get |
| --- | --- | --- |
| macOS 14+ · Apple silicon | [Download DMG](https://github.com/the6amboy-tech/butterfly/releases/download/v0.3.8/Butterfly-macOS.dmg) | Menu bar app, local voice, visible Drive cursor and [OpenSky commands](docs/opensky.md) |
| Windows · x64 | [Download MSI](https://github.com/the6amboy-tech/butterfly/releases/download/v0.3.8/Butterfly-windows-x64.msi) | Native Dry-run window and app-scoped Background mode in the CLI |
| Linux · x86-64 | [Download AppImage](https://github.com/the6amboy-tech/butterfly/releases/download/v0.3.8/Butterfly-linux-x86_64.AppImage) | [Native command-line client](clients/README.md) preview |

The Mac build is ad hoc signed and lacks Apple notarization. If macOS blocks it, follow the [source build guide](docs/mac-setup.md). Check the [release notes](docs/release-notes/v0.3.8.md) for known limits and the dependency advisory.

### Preview a task on Windows

Open **Butterfly** from Start. Type a request or choose **Try an example**. To limit screenshots to one app, enter its executable name, such as `notepad`, before choosing **Plan task**. A blank field shares display 1. Review the recipients before accepting. The window shows the model, elapsed time and proposed steps. **Stop** or two presses of **Esc** end a running preview. The console and [CLI options](clients/windows/README.md) are still available.

### Try hands-free voice on Mac

Choose a local speech model in **Settings → Voice**, enable hands-free conversation and tap the talk shortcut. Say “Hey Butterfly,” then “Open Calculator.” While the cursor moves, say “Switch to Finder.” Press **Escape** to stop. Commands run in order. “Go to sleep” keeps the mic open locally until you say the greeting again.

In **Drive** with the whole screen shared, select **Parakeet v3** and enable **Switch apps while I’m speaking in Drive** in Voice settings. Try “Open Calculator and then switch to Finder.” Butterfly can switch to Calculator, Finder, Preview or TextEdit once it hears the first complete instruction twice in successive local transcriptions. You only have to say it once. If you change the request, the first app may already be open. The remaining actions wait for the full phrase and may require you to repeat them.

**Shorter pauses for quick commands** uses a 0.4-second pause for short, fluent speech. Turn it off if Butterfly cuts you off. Longer tasks can take time to plan. You can keep talking while it works. Up to three follow-ups can wait, and actions that depend on the exact mouse or keyboard focus may need to be repeated when the pointer is free.

## What it does

- Streams screen frames and voice rather than waiting for a whole recording.
- Plans with OpenAI, Anthropic, Gemini, OpenRouter or a compatible local server.
- Uses accessibility element IDs when available, verifies results, and replans after changes.
- Offers continuous multimodal Live mode with Gemini Live or OpenAI Realtime (preview).
- Keeps local shortcut handling, early transcription, frame filtering and persistent model connections.
- Supports dry runs, background actions, explicit desktop control, per-app notes and MCP.
- Preserves action confirmations, password masking, ownership checks and the double-Esc stop.

## Build and run

Requires Python 3.11+; use Python 3.12 or 3.13 for optional on-device speech. If you downloaded the source ZIP, extract it and open the `butterfly` folder in Terminal, then skip the clone commands. Otherwise clone this repository:

```sh
git clone https://github.com/the6amboy-tech/butterfly.git
cd butterfly
```

### macOS app

For a step-by-step walkthrough, see [Run Butterfly on your Mac](docs/mac-setup.md). See also [OpenSky commands and workflows](docs/opensky.md).

Apple silicon, macOS 14+, Swift 6 Command Line Tools (`xcode-select --install`):

```sh
make app
open app/build/Butterfly.app
```

The app starts its own brain. Pick a provider and enter its key, then grant **Butterfly** Screen Recording, Accessibility and Microphone permissions when prompted. Try Dry-run first. Use your configured talk shortcut or type a request. Settings and keys use Butterfly's own app identity.

### Python CLI

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
butterfly doctor
```

On Windows, use `py -3.12 -m venv .venv` and `.venv\Scripts\Activate.ps1` in PowerShell. The CLI needs the operating system's screen capture and input permissions. Linux desktop control uses the native client below.

Choose a vision-capable model available to your account; `<model-id>` is a placeholder:

```sh
export OPENAI_API_KEY='your-key'
butterfly run --provider 'openai:<model-id>' --decider local --dry-run --text 'Find the search field'
```

To actually control the computer after checking the dry run:

```sh
butterfly run --provider 'openai:<model-id>' --decider local --live --text 'Scroll down'
```

`--live` enables input injection and asks for consent. Keep confirmations enabled. The offline demo (`butterfly run --provider fake:demo --decider local --text hi`) is a scripted test, not an AI model.

### Windows and Linux native clients

Requires Rust **1.98.1** (the CI pin). From the repository root:

```sh
make venv
cargo build --locked --release --manifest-path clients/Cargo.toml
```

In one terminal run `.venv/bin/butterfly serve --provider 'openai:<model-id>' --decider local`; on Windows use `.venv\Scripts\butterfly.exe`. In another, run the appropriate executable under `clients/target/release/` with `--help`: `butterfly-linux` or `butterfly-windows.exe`. Set `BUTTERFLY_PYTHON` to your virtual environment's Python for tests that start the brain.

For a simulated desktop smoke check, start the brain with `--provider fake:demo --decider local`, then run `butterfly-linux --fake --mode dry-run --text hi`. Real Linux capture depends on X11 or the Wayland portal/PipeWire setup. See [client documentation](clients/README.md) for input, microphone, accessibility and platform limitations.

## Real-time voice

The macOS app's **Live** switch maintains a realtime multimodal connection. Add this to your personal `~/.config/butterfly/config.toml`, choosing a supported model ID for your account:

```toml
live_provider = "gemini-live:<model-id>"
# Alternative: "openai-realtime:<model-id>"
```

Set `GEMINI_API_KEY` or `OPENAI_API_KEY`, or enter the key in the app. Live streams audio and screen frames while active. **Live mode and the CLI's `--live` flag are different:** the flag enables real input; the app switch enables continuous voice conversation. Live is a preview; OpenAI Realtime's protocol is covered with fixtures, but a live API session was not tested for this distribution.

### Voice that stays on your Mac

For push-to-talk without streaming audio to a cloud provider, select local speech in Settings > Voice. The optional `local-stt` extra supports on-device speech; `--stt whisper-local` can use a separate loopback Whisper server. Setup and language choices are in the [speech reference](docs/reference.md#voice-that-stays-on-your-mac). Recognized text and screen content still go to your selected planner. Local-only speech disables continuous cloud Live mode.

### Hands-free local listening

In **Settings > Voice**, download and select a local speech model, then enable **Press talk shortcut to keep listening**. Press your talk shortcut once to open the microphone; releasing the keys leaves it on. Pause briefly between requests. You can speak another request while Butterfly works, using the same selected planner and action mode. The command box labels this **Hands-free local**.

Press **Escape once** to close the microphone and stop the task, or press the talk shortcut again to close the microphone. Listening also ends if the connection or microphone fails and never starts automatically at launch. The microphone indicator stays visible while listening. Spoken replies are temporarily silent to avoid feedback; written answers remain available. Local speech becomes text on your Mac, and that text and the permitted screen context go to your selected planner. This mode works with the existing ChatGPT/Codex sign-in and does not require a realtime API key. Cloud Live remains a separate option when hands-free local listening is disabled.

## Configuration

Settings load from `~/.config/butterfly/config.toml`, `butterfly.toml`, `BUTTERFLY_*` environment variables and CLI flags. Security-sensitive settings are ignored in a working-directory config. Do not commit API keys; `.env.example` lists provider variables, but `.env` must be loaded by your shell or secret manager.

| Purpose | Setting |
|---|---|
| Planner | `BUTTERFLY_PROVIDER=vendor:model` |
| Decision model | `BUTTERFLY_DECIDER=local` or a supported hosted decider |
| Live model | `BUTTERFLY_LIVE_PROVIDER=gemini-live:model` |
| Capture rate | `BUTTERFLY_FPS=4` (default) |
| Local model server | `BUTTERFLY_OLLAMA_BASE_URL=http://localhost:11434/v1` |
| Native tests' Python | `BUTTERFLY_PYTHON=/absolute/path/to/.venv/bin/python` |

Increase frame rate only when your model and network can keep up. Reuse model connections, use a nearby fast model, and keep accessibility targeting enabled. Accuracy and latency vary with the model, application, hardware and network; no fixed speed or accuracy is promised.

## Verify

```sh
make ci-schema
make ci-python
BUTTERFLY_PYTHON="$PWD/.venv/bin/python" cargo test --locked --manifest-path clients/Cargo.toml
.venv/bin/python scripts/bench_speed.py --runs 3 --scenario all
```

The benchmark uses simulated speech recognition, planner and decider latencies through the real session protocol. See [VALIDATION.md](VALIDATION.md) for this build's results and [BENCHMARKS.md](BENCHMARKS.md) for inherited baseline recordings. These are not interchangeable with a real-model accuracy evaluation.

## Privacy and control

Cloud providers receive the screen frames, selected accessibility text, task text and, when configured, voice needed for their role. Local providers can keep those calls on your computer. Password values are masked. Review the app's disclosure before connecting a model. Start with Dry-run; use Stop or double-Esc to interrupt control. Confirmations remain enabled for sensitive actions.

See the [technical reference](docs/reference.md), [contributing guide](CONTRIBUTING.md), [security policy](SECURITY.md) and [provenance](PROVENANCE.md). MIT license; required original copyright notices remain in [LICENSE](LICENSE).
