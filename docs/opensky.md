# OpenSky commands in Butterfly on Mac

Select **Drive** and share the screen. Enable **Press talk shortcut to keep listening** in Voice settings. Tap **Control–Shift–Space** once and wait for **Mic on**. Give a short instruction, then pause. You can speak your next goal while Butterfly moves the pointer. Keep your hands off the mouse and keyboard until it finishes.

**Escape** stops the task and closes the microphone. Tapping the talk shortcut again closes the microphone. Touching the mouse or keyboard can interrupt Drive. A confirmation needs your review.

## Voice bar and standby

With the mic on, say “Hey Butterfly” to get a written acknowledgement, or say “Hey Butterfly, open Preview” in one phrase. You can keep giving commands without repeating the greeting. “Go to sleep” keeps local speech recognition on and waits for the next greeting. Escape closes the microphone. A local greeting cannot wake a closed microphone.

The bar stays at the top of the primary screen while you speak and the ribbon moves. A request to close an app needs an **Approve** click. Finder stays running and its current window closes. A save dialog is left for you. Butterfly keeps listening after a manual takeover unless you stop it. Give a fresh command to continue.

Butterfly corrects common recognition mistakes in simple app requests, such as “switch to Fender” for Finder. It leaves dictation and recipients alone.

## Try these commands

| Say or type | What happens |
| --- | --- |
| “Check my computer” | Shows the current mode, frame size, speech model and planner family. This checks the local connection. |
| “Open files” or “Open notepad” | Opens Finder or TextEdit. |
| “Open browser” | Opens Safari. |
| “Switch to Preview” | Brings Preview forward. |
| “Close Calculator” | Asks before quitting Calculator. |
| “Close Finder” | Asks before closing a Finder window. |
| “Select previous word” or “End of line” | Uses a keyboard shortcut in a compatible editor. |
| “Find on page” or “Reopen closed tab” | Uses the current browser. |
| “Show numbers” | Marks up to 48 distinct, named controls in the active window. |
| “Click number two” | Asks you to confirm the control, then checks the window and target again. Ask for fresh numbers if the screen changes or 20 seconds pass. |
| “Hide numbers” | Clears the overlay and the saved numbers. |
| “Point to Search” | Circles a uniquely named Search control if available. |
| “Label Weekend packing” | Displays a temporary label on the screen. |
| “Take a screenshot” | Asks before replacing the clipboard with an image of the shared screen. |

If controls are missing, close any menus and dialogs. Custom interfaces may lack accessible names. Numbered navigation skips ambiguous names, disabled controls and password fields.

## Follow the cursor

In whole-screen Drive, the planner prefers visible buttons, tabs and fields. To watch it work, say “In Calculator, multiply seven by eight using the buttons.” When opening an app, Butterfly points to the top of its window if macOS confirms that the window is in front and the point is on the shared screen. Moving to a window does not click inside it. Keyboard and menu shortcuts, text entry and commands without a visible target can leave the pointer still.

## Keep talking during a task

Give one complete goal at a time. For example, ask Butterfly to check boxes in a test PDF. While it works, say “Switch to Finder.” The new goal waits for the current task to finish. Only one task drives the pointer at a time. Wait until the pointer is free before giving a keyboard shortcut, workflow, or instruction tied to the current cursor or selection.

There is no session task count limit. Three follow-ups can wait at once, for up to 45 seconds. A failed task, confirmation, manual takeover, disconnect or stop clears pending work. Use a fresh command after an interruption.

Whisper recognizes speech locally in phrases. Matching shortcuts run locally. Other requests can send the transcript, allowed screen context and app text to the configured planner. This setup uses the existing Codex sign-in for planning. The separate cloud Live option needs its own provider access. The imported phrase tables do not change the selected speech language or add streaming mid-sentence control.

## Save a routine

Type this line into Butterfly while the pointer is free.

    save workflow trip ["open files","wait","open textedit"]

Say “Run workflow trip” to run it, or “List workflows” to check saved names. Type “Delete workflow trip” to remove it and confirm the deletion.

To build a draft, type “Learn workflow trip”, then enter supported shortcuts one at a time. Type “Review workflow” to see a command you can check and submit to save it. “Cancel workflow” drops the draft. Learning only captures supported Butterfly shortcuts. A draft expires after five minutes of inactivity.

Workflows allow up to eight local steps. Supported steps include opening an app, a keyboard shortcut, scrolling, a short wait, and checking or clicking a uniquely named control. Use `expect checked Notifications` or `wait for Search` to check the interface. Use `type {{text}}` for a runtime value and `run workflow NAME with VALUE` for a single input. Type and key actions require review during replay. Keep secrets out of commands, which can appear in task history. The workflow store is `opensky-workflows.json` in Butterfly's data directory.

## Source and scope

Butterfly includes [OpenSky 0.9.18](https://github.com/saadkamal/opensky/tree/84b73fba3e4b82ebfff777848c0716fd1aa8a20d) as a pinned Git submodule. The Mac integration uses its shortcut and language tables plus native implementations of numbered navigation, pointing, labels, clipboard capture and local workflows. It includes 40 shortcut phrases, 30 app and folder names, 391 command phrases across 67 locales for four common actions, and 115 stop phrases. Some phrases overlap with existing Butterfly commands.

The Windows and Linux clients can preview 40 shortcuts using PC key combinations in Dry-run. Mac Drive supports the local workflows and visual controls above. In Mac Settings → Models you can choose ChatGPT via Codex, OpenAI, Gemini, Anthropic, DeepSeek, OpenRouter, Vercel, TrustedRouter, Ollama, LM Studio or vLLM. For local servers, enter the exact loaded vision model ID. API keys for gateways with public catalogs are stored without a verification request. A public model list cannot verify a key.

The upstream Electron desktop app, separate browser workspace, recording tools, installer, other operating systems and provider integrations remain available in the source checkout. Butterfly does not start those services or install a second desktop controller. The native app continues to use its own speech model, planner, permissions, safety checks and visible pointer.

The generated data and MIT notice ship with Python. Node and the submodule are only needed to regenerate the data. From the repository root, run the following after reviewing the pinned source.

    git submodule update --init vendor/opensky
    node scripts/import-opensky.cjs
    python -m pytest tests/test_opensky.py

The Mac diagnostic `app/build/butterfly-client doctor --controls` checks whether the active window is stable and its accessibility tree can be read.
