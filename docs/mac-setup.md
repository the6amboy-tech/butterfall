# Run Butterfall on your Mac

Butterfall targets Apple silicon Macs (M1 or newer) running macOS 14 or later. Intel Macs are not supported by this distribution. This is a source build; a prebuilt Butterfall DMG has not been published.

## 1. Install the prerequisites

Open Terminal and run:

```sh
xcode-select --install
```

Finish Apple's installer before continuing. If the tools are already installed, you can continue. The build needs Swift 6 or newer; `swift --version` shows your version. Update the Command Line Tools through Software Update if needed.

Install Python **3.12 or 3.13** from [Python's macOS downloads](https://www.python.org/downloads/macos/), or install [uv](https://docs.astral.sh/uv/getting-started/installation/). The build script finds an installed Python or uses uv. For example, `python3.13 --version` should report Python 3.13 if you chose that installer.

## 2. Get the source

Once the project has been uploaded to GitHub:

```sh
git clone https://github.com/the6amboy-tech/butterfall.git
cd butterfall
```

If you downloaded `butterfall-source.zip` from the chat, extract it instead. In Terminal, type `cd ` (including the space), drag the extracted `butterfall` folder into Terminal, and press Return. You do not need to clone it again.

## 3. Build and open the app

From the Butterfall folder, run:

```sh
make app
open app/build/Butterfall.app
```

The first build downloads dependencies and compiles the app. Wait for `make app` to finish successfully before running `open`. Keep the source folder in place: this development build uses the Python environment inside it.

## 4. Set up the model and permissions

1. Open Butterfall from the menu bar.
2. Select a model provider and enter its API key. Use a vision-capable model that your account can access. Demo is a scripted test only; choose a real provider for actual AI assistance.
3. Grant **Butterfall** Screen Recording, Accessibility and Microphone access when prompted. These settings are under System Settings > Privacy & Security. Quit and reopen the app if macOS requests it after granting screen access.
4. Start with **Dry-run**, which shows the planned actions without clicking or typing.
5. Hold **Control-Space** to speak, or type a request in the app. Try a simple request such as “Find the search field.”

After checking the dry run, choose Background or explicitly allow Drive mode for real actions. Use **Stop** or press **Esc twice** to interrupt. Continuous conversation uses the app's **Live** switch and a supported Gemini Live or OpenAI Realtime model; it is a preview and requires the corresponding provider access.

## If setup fails

Run `make doctor` from the Butterfall folder. If the app cannot find its brain, rerun `make app`, then reopen the app. If a shortcut is unavailable, type into Butterfall or change the shortcut in its settings. Copy the exact error when asking for help.

The Mac app has not been executed in the Linux build workspace. See [validation results](../VALIDATION.md) for the checks performed and the remaining platform and model limitations.

## Hands-free voice

Select a downloaded model under Settings > Voice, then enable **Press talk shortcut to keep listening**. Press the configured talk shortcut once, speak a request, and pause. The microphone stays open for your next request while Butterfall works. **Escape once stops listening and the task**. Pressing the talk shortcut again also switches listening off. A connection loss closes the microphone; it does not silently resume after restarting the app. Keep confirmations enabled and begin in Dry-run. Spoken replies stay silent while hands-free listening is active to prevent feedback.
