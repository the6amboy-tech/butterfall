# Butterfall validation

Validation date: 2026-12-21. Environment: Linux x86_64, Python 3.12.14, Rust 1.98.1.

## What was checked

- The optimized Linux native client builds with the committed Cargo.lock.
- A release-binary smoke test connected to the real Python brain through a loopback WebSocket, used a simulated desktop, and received five successful dry-run action acknowledgements.
- The Linux end-to-end test passed against two actual GTK fixture windows in an isolated Xvfb display with a private D-Bus session. It exercises X11 capture, AT-SPI accessibility, input injection, privacy boundaries and the Python brain.
- 79 focused voice, duplex Live, stale-audio, stop-before-send and frame-count tests passed.
- Python/Rust safety and parser parity fixtures were updated for the new name, including owner-proof interoperability vectors, text split across streaming chunks, and the existing 20-unit Unicode injection batch limit. Confirmations and action safety policies remain enabled.
- Ruff lint and formatting, cargo fmt, and Clippy with warnings treated as errors passed. Pinned dependency checks and `pip check` passed. Fifteen shell scripts passed syntax checks.
- The documentation page was checked in headless Chromium at desktop (1440 px) and mobile (390 px) widths: no script errors, missing images or horizontal overflow. The preview server also responded on the machine's non-loopback address.
- Mac manifest checks verified the app name, executable, bundle ID, version, minimum OS, module paths and icon. The ICNS and Windows ICO assets decode successfully.
- A text and path audit found the previous product name only in the legally required original copyright notice in LICENSE.

## Final regression results

The final Python checks were run in three groups after the branding fixtures were corrected:

| Check | Result |
|---|---|
| Python suite excluding the two parity fixture modules | 5,190 passed, 49 skipped |
| Python safety parity fixture module | 7 passed |
| Python parser/stream/event parity fixture module | 9 passed |
| Python total | **5,206 passed, 49 skipped** |
| Rust workspace excluding the gate crate | 288 passed |
| Rust gate unit tests | 35 passed |
| Rust gate parity | 13 passed, including the corrected text-normalization case rerun |
| Rust adversarial/backtrack checks | 1 passed; 1 release-only timing check ignored in debug |
| Real Linux desktop end-to-end check | 1 passed |

Python reproduction:

```sh
python -m pytest -p no:cacheprovider --ignore=tests/test_gate_parity_fixture.py --ignore=tests/test_lines_parity_fixture.py
python -m pytest -p no:cacheprovider tests/test_gate_parity_fixture.py
python -m pytest -p no:cacheprovider tests/test_lines_parity_fixture.py
```

The 49 Python skips include platform-specific cases and tests requiring resources absent from this source distribution. The Mac/Windows execution limits below still apply. The Rust gate's other 12 parity cases passed in the initial sweep; its two stale branding normalization strings were corrected and the affected case passed on rerun. No safety rule was relaxed to obtain these results.

## Pipeline latency

Command:

```sh
.venv/bin/python scripts/bench_speed.py --runs 3 --scenario all --label butterfall-linux-pipeline
```

Fifteen of fifteen fixture runs completed successfully, three per scenario. This uses the real wire protocol, session loop and action gate, with simulated speech recognition, planner, decision model and desktop. The injected model first-token latency was 1,200 ms, speech recognition 300 ms and decisions 400 ms, with 15% seeded jitter. Times below are measured from the end of speech and include roughly 500 ms of endpoint detection.

| Scenario | First feedback p50 | First action p50 | Completion p50 | Success |
|---|---:|---:|---:|---:|
| Search | 795 ms | 2,013 ms | 2,990 ms | 3/3 |
| Answer | 812 ms | — | 2,349 ms | 3/3 |
| Scroll | 855 ms | 875 ms | 927 ms | 3/3 |
| Find | 837 ms | 1,972 ms | 3,876 ms | 3/3 |
| Click | 763 ms | 2,429 ms | 2,975 ms | 3/3 |

The scroll path needed no planner call and sent no model frames. The answer's median first written answer was 1,905 ms. These figures validate the pipeline under the stated conditions; they do not measure real-model accuracy or a user's computer.

BENCHMARKS.md and model-pick scores are inherited baseline recordings. Their generator labels them accordingly. Rerun the harness with your own models and applications before making speed or accuracy claims.

## Platform and model limits

The full macOS interface targets Apple silicon and macOS 14+. This Linux environment cannot build or run Apple frameworks. The macOS Swift build/test and installer checks are present in `.github/workflows/ci.yml`; they have not been run on GitHub for this new repository. No Mac DMG has been built, signed or notarized for this distribution. Windows native execution and MSI installation were not exercised on a Windows machine here. Windows and Linux remain previews; the optional PipeWire/Wayland capture feature was not built in this session.

Live provider adapters and streaming behavior have fixture coverage. Real microphone audio, hosted model responses, model account access and OpenAI Realtime's live API were not exercised here. Real use requires your model credentials and OS permissions. Accuracy and end-to-end latency depend on the model, application, network and hardware.

## Local Mac verification (2026-12-21)

The prepared checkout was subsequently built on an Apple silicon Mac with Swift 6.3.2 Command Line Tools and Python 3.12.14.

- `make app` completed, producing Butterfall.app, FixtureApp.app and butterfall-client. The build used this Mac's existing Apple Development signing identity. Signature verification with `codesign --verify --deep --strict` and Info.plist validation passed.
- Butterfall.app was installed in `/Applications` and its first-run interface was opened.
- `make test-swift`: **702 tests passed in 74 suites**.
- Focused Python checks for app providers, app status, accounts, account timeouts and protocol specifications: **65 passed**. `pip check` found no broken requirements. A full local Python run was interrupted before completion and is not counted as a pass; the Linux regression results above remain separate.
- The installed app's `--self-test` passed. It started the real Python brain, verified the disclosure gate and completed five scripted dry-run steps using simulated frames. This is not a hosted-model accuracy test.
- Screen Recording, Accessibility and Microphone were verified enabled in macOS System Settings. After restarting the installed app, its readiness report recorded all three as available and screen frames as seen.

The local installation selected the existing ChatGPT plan sign-in through Codex. On 2026-12-22, an observation-only request completed through that real hosted provider in Dry-run: Butterfall described the visible window and returned a successful completion without clicking or typing. The task history recorded both the answer and completion as successful. This verifies one live screen-description request, not general accuracy or performance. Real microphone transcription remains unverified; cloud transcription needs an API key, or the user can select an optional local speech model in Settings > Voice. No DMG, notarization or published binary release was produced. The source build retains its Python environment in the checkout; keep that folder in place.

## Publishing

The prepared `main` branch, including commit `812f7fb2e823e8e2b1432c56e254a4d28eaa62bb`, was successfully published to `https://github.com/the6amboy-tech/butterfall` using the local Mac's GitHub CLI authorization after workflow access was approved. The remote head and README blob were verified against the local checkout. The earlier Cloud HTTP 403 failures did not apply to this Mac's authorization. This describes the original source handoff. See [release notes](docs/release-notes/v0.3.2.md) for the later installer builds. See `docs/mac-setup.md` for installation and first-run instructions.

## Hands-free local speech update (2026-12-22)

The Mac app now includes opt-in local hands-free listening: the talk shortcut toggles the microphone, a local PCM endpointer splits phrases at pauses, and Escape once closes the microphone and cancels the current task. Connection loss, mode changes and microphone failure stop capture. The app requires a connected brain reporting local speech and a functioning Escape monitor before opening the microphone. Listening does not resume automatically at launch. Spoken replies stay silent during capture to avoid feedback; written replies remain visible.

The full Swift suite passed **709 tests in 74 suites** after this change, including speech segmentation, bounded recordings, discarded audio on stop, shortcut latching, Escape, disconnection, missing Escape monitoring and muted spoken replies. `make app` completed and the installed app passed signature verification. This remains turn-based local speech with pauses between requests, using the existing planner, rather than a tested cloud realtime audio session.
