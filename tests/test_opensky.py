"""The only desktop in these tests is a simulated local Mac client."""

import asyncio
import os

import pytest
from brain_host import as_brain_host

from butterfly import sky
from butterfly.instant import InstantError
from butterfly.server import sky_controls as controls
from butterfly.server import sky_workflows as flows
from test_server import client, send, until, ack


@pytest.fixture(autouse=True)
def mac_host(monkeypatch):
    as_brain_host(monkeypatch, "macos")


def test_opensky_coverage():
    assert len(sky.DATA["languages"]) == 67
    for name in sky.DATA["keys"]:
        assert sky.shortcut(name, None, template=True).kind == "press", name
    for name, target in sky.DATA["apps"].items():
        assert sky.shortcut("open " + name, None).text == target
    for phrase, action in sky.DATA["commands"].items():
        command = sky.shortcut(phrase, None)
        if action in ("up", "down"):
            assert command.dy == (-600 if action == "up" else 600)
        else:
            assert command.text == sky.DATA["apps"][action]
    assert all(sky.stop(word) for word in sky.DATA["stops"])
    assert not sky.stop("please type stop")
    assert not sky.stop("stop the video and go to the next page")


@pytest.mark.parametrize(
    "phrase", ["go back", "reopen closed tab", "switch to tab 3", "find on page", "address bar", "last tab"]
)
def test_scope(phrase):
    assert sky.shortcut(phrase, "Mail") is None
    assert sky.shortcut(phrase, "Safari")
    assert sky.shortcut(phrase + " and send it", "Safari") is None


@pytest.mark.parametrize(
    "phrase",
    [
        "open files and erase them",
        "open ../file",
        "open https://host.invalid",
        "do not open files",
        "open my calendar folder",
        "press cmd++q",
        "press primary+",
        "press primary+q then 3",
        "scroll down 5001",
        "go back\nand open files",
    ],
)
def test_reject(phrase):
    assert not sky.shortcut(phrase, "Safari")


def test_opensky_chords():
    assert sky.shortcut("Press primary+a", None).keys == ("cmd", "a")
    assert sky.shortcut("Press the left arrow key.", None).keys == ("left",)
    assert sky.shortcut("Hey Butterfly, can you open up the calendar app?", None).text == "Calendar"
    assert sky.shortcut("Open my videos folder", None).text == "Movies"
    assert sky.shortcut("Bold the selection", "TextEdit").keys == ("cmd", "b")
    assert not sky.shortcut("Bold the selection", "Terminal")
    assert sky.shortcut("Press command shift t", None).keys == ("cmd", "shift", "t")


def test_templates_cannot_be_instructions():
    assert flows.bind(["type {{query}}"], "open Downloads") == [("type", "open Downloads", "")]
    assert flows.bind(["expect unchecked {{section}}"], argument='{"section":"checked A"}') == [
        ("expect", "checked A", "unchecked")
    ]
    assert flows.bind(["wait for {{item}}", "click {{item}}"], "Documents")[1] == ("click", "Documents", "")
    with pytest.raises(InstantError):
        flows.bind(["type {{value}}"], "text\npress enter")
    with pytest.raises(InstantError):
        flows.bind(["type {{value}}"], argument='{"extra":"data"}')
    for lines in (
        ["type literal"],
        ["open https://untrusted.invalid"],
        ["wait"] * 9,
        ["record 3"],
        ["press cmd+x and click"],
        [],
    ):
        with pytest.raises(InstantError):
            flows.compile_steps(lines)


def test_ax_controls():
    el = {"x": 10, "y": 10, "w": 22, "h": 22, "title": "Review", "role": "AXButton"}

    def render(elements):
        return controls.controls({"elements": elements, "frame": [100, 100], "window_token": "app/w1"}, (100, 100))

    assert render([el])[0].name == "Review"
    assert not render([el, dict(el, title="Review.")])
    assert not render([dict(el, enabled=False)])
    assert not render([dict(el, x=-20)])
    assert not render([dict(el, role="AXSecureTextField")])
    with pytest.raises(InstantError):
        render([dict(el, dialog="Other")])
    with pytest.raises(InstantError):
        render([el] * 300)
    with pytest.raises(InstantError):
        controls.controls({"elements": [el], "frame": [100, 100]}, (100, 100))
    assert controls.match("Click number twenty two.").value == "22"
    assert not controls.match("Click number two and submit")


def test_storage_and_learning(tmp_path):
    path = tmp_path / "workflows.json"
    assert flows.read(path) == {}
    flows.write(path, {"new-tab": ["new tab"]})
    assert flows.read(path) == {"new-tab": ["new tab"]}
    flows.write(path, {"new-tab": ["new tab", "open calculator"]})
    assert flows.read(path) == {"new-tab": ["new tab", "open calculator"]}
    assert list(tmp_path.iterdir()) == [path]
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600


def run_local(spec, tmp_path):
    async def run():
        async with client(
            "drive", platform="macos", drive_consent=True, capabilities=["controls.named", "ax.query", "draw"]
        ) as (ws, s):
            s.cfg.data_dir = str(tmp_path)
            await spec(ws, s)

    asyncio.run(asyncio.wait_for(run(), 9))


async def result(ws):
    cmd = (await until(ws, "computer.commands"))["cmds"][0]
    assert cmd["line"].startswith("say ")
    await ack(ws, cmd)
    done = (await until(ws, "computer.commands"))["cmds"][0]
    assert done["line"].startswith("done ")
    await ack(ws, done)
    await until(ws, "task.updated", state="done")
    return cmd["line"]


def test_workflow_wire(tmp_path):
    async def steps(ws, s):
        assert s.owner
        await send(ws, "input.text.append", text='save workflow trip ["open files"]')
        assert "Saved workflow trip" in await result(ws)
        await send(ws, "input.text.append", text="run workflow trip", spoken=True)
        cmd = (await until(ws, "computer.commands"))["cmds"][0]
        assert cmd["line"] == 'open "Finder"'
        await send(ws, "client.state", frontmost_app="Finder", held=[])
        await ack(ws, cmd)
        assert "finished" in await result(ws)
        await send(ws, "input.text.append", text="delete workflow trip", spoken=True)
        await until(ws, "error", code="instant")
        await until(ws, "task.updated", state="stopped")
        assert flows.read(tmp_path / "opensky-workflows.json") == {"trip": ["open files"]}
        await send(ws, "input.text.append", text="list workflows")
        assert "trip" in await result(ws)

    run_local(steps, tmp_path)


@pytest.mark.parametrize("changed", [True, False])
def test_numbers_revalidate_after_approval(tmp_path, changed):
    async def steps(ws, s):
        async def respond(token):
            q = await until(ws, "ax.query")
            el = dict(x=30, y=20, w=20, h=20, role="AXButton", title="Show")
            await send(
                ws,
                "ax.result",
                query_id=q["query_id"],
                window_token=token,
                app="Example",
                elements=[el],
                frame=[128, 96],
            )

        await send(ws, "input.text.append", text="show numbers")
        await respond("app/1")
        cmd = (await until(ws, "computer.commands"))["cmds"][0]
        assert cmd["line"] == "step 1 40 30"
        await ack(ws, cmd)
        await result(ws)
        await send(ws, "input.text.append", text="click number one", spoken=True)
        cmd = (await until(ws, "computer.commands"))["cmds"][0]
        assert cmd["line"] == "clear"
        await ack(ws, cmd)
        await respond("app/1")
        confirmation = await until(ws, "confirm.request")
        await send(ws, "confirm.reply", confirm_id=confirmation["confirm_id"], approved=True)
        await respond("app/2" if changed else "app/1")
        if changed:
            await until(ws, "error", code="instant")
            await until(ws, "task.updated", state="stopped")
        else:
            cmd = (await until(ws, "computer.commands"))["cmds"][0]
            assert cmd["line"] == "click 40 30" and cmd["control_guard"] == ["app/1", "AXButton", "Show"]
            await ack(ws, cmd)
            await result(ws)
        assert s.sky_numbers is None

    run_local(steps, tmp_path)


def test_typed_workflow_draft_excludes_literals(tmp_path):
    async def steps(ws, s):
        await send(ws, "input.text.append", text="learn workflow work")
        assert "Learning" in await result(ws)
        await send(ws, "input.text.append", text="type HiddenValue")
        cmd = (await until(ws, "computer.commands"))["cmds"][0]
        await ack(ws, cmd)
        await until(ws, "task.updated", state="done")
        await send(ws, "input.text.append", text="review workflow")
        draft = await result(ws)
        assert "HiddenValue" not in draft and "{{text}}" in draft
        assert not (tmp_path / "opensky-workflows.json").exists()

    run_local(steps, tmp_path)


@pytest.mark.parametrize("changed", [True, False])
def test_fast_typing_waits_for_editor_focus_and_refuses_an_app_change(changed):
    import time
    from types import SimpleNamespace
    from butterfly.server.session import Session

    async def run():
        s = SimpleNamespace(
            mode="drive",
            target_app=None,
            capabilities={"controls.named"},
            focus_moved_serial=1,
            focus_moved_t=time.monotonic(),
            stopping=False,
            frame_hold=lambda: None,
        )
        b = SimpleNamespace(
            frontmost_app=lambda: "TextEdit",
            client_focus=lambda: None,
            interrupted=asyncio.Event(),
            killswitch=SimpleNamespace(stopped=False),
        )

        async def new_focus():
            await asyncio.sleep(0.01)
            if changed:
                b.frontmost_app = lambda: "Finder"
            b.client_focus = lambda: {"role": "AXTextArea"}

        task = asyncio.create_task(new_focus())
        if changed:
            with pytest.raises(InstantError, match="App changed"):
                await Session.wait_for_text_focus(s, b)
        else:
            await Session.wait_for_text_focus(s, b)
            assert b.client_focus() is not None
        await task

    asyncio.run(run())


def test_spoken_opensky_aliases_wait_for_the_cursor_and_leave_selection_alone(monkeypatch):
    from test_hands_free_continuity import phrase
    from test_server import frame

    monkeypatch.setattr("butterfly.server.session.voice_stays_local", lambda _: True)
    monkeypatch.setattr("butterfly.server.session.early_enabled", lambda _: False)

    async def run():
        async with client(
            "drive", platform="macos", drive_consent=True, capabilities=["controls.named", "ax.query", "audio.cancel"]
        ) as (ws, s):
            words = iter(["Open Preview", "Select previous word", "Click number two", "Open files", "Open notepad"])

            async def recognize(_):
                return next(words)

            s.transcribe = recognize
            await phrase(ws)
            first = (await until(ws, "computer.commands"))["cmds"][0]
            assert first["line"] == 'open "Preview"'
            for seq in (2, 3):
                await phrase(ws, seq)
                await until(ws, "error", code="audio_busy")
                assert not s.followups
            for seq in (4, 5):
                await phrase(ws, seq)
                await until(ws, "computer.label.updated", detail=f"Queued follow-ups · {seq - 3}")
            await ack(ws, first)
            for seq, app in enumerate(("Finder", "TextEdit"), 18):
                await until(ws, "computer.label.updated", label="Listening")
                await asyncio.sleep(0.032)  # new display frame after a coarse Windows clock tick
                await ws.send(frame(seq))
                cmd = (await until(ws, "computer.commands"))["cmds"][0]
                assert cmd["line"] == f'open "{app}"' and cmd["mode"] == "drive"
                await ack(ws, cmd)
            await until(ws, "computer.label.updated", label="Listening")
            assert len(s.tasks.list()) == 3 and not s.followups

    asyncio.run(asyncio.wait_for(run(), 8))


def test_pc_shortcuts():
    assert len(sky.DATA["pcKeys"]) == 40
    for phrase in sky.DATA["pcKeys"]:
        assert sky.preview_shortcut(phrase).kind == "press"
    assert sky.preview_shortcut("open a new tab").keys == ("control", "t")
    assert sky.preview_shortcut("select previous word").keys == ("control", "shift", "left")
    assert sky.preview_shortcut("go back").keys == ("option", "left")
    assert sky.preview_shortcut("switch apps").keys == ("option", "tab")
    assert not sky.preview_shortcut("open a new tab and send")


@pytest.mark.parametrize("host", ["windows", "linux"])
def test_pc_preview(host, monkeypatch):
    as_brain_host(monkeypatch, host)

    async def run():
        async with client(platform=host) as (ws, s):
            await send(ws, "input.text.append", text="select previous word")
            cmd = (await until(ws, "computer.commands"))["cmds"][0]
            assert cmd["mode"] == "dry-run"
            assert cmd["line"] == "press control+shift+left"
            await ack(ws, cmd)

    asyncio.run(run())


def test_address_and_corrections():
    assert sky.address("Hey, Butter Fly. Open Finder!") == (True, "Open Finder!")
    assert sky.address("Hey Butterfly!") == (True, "")
    assert sky.address("Hip Butterfly.") == (True, "")
    assert not sky.address("Hip Butterfly, close Mail.")[0]
    assert sky.correct_speech("Switch to Fender.") == "Switch to Finder"
    assert sky.app_request("Switch to Finder") == ("open", "Finder")
    assert sky.app_request("Quit Google Chrome.") == ("close", "Google Chrome")
    for line in (
        "type hey butterfly",
        "send to Fender",
        "don't open Fender",
        "switch to Fender and reply",
        "close all apps",
    ):
        assert sky.address(line) == (False, line)
        assert sky.correct_speech(line) == line
        assert sky.app_request(line) is None


def test_wake_and_standby():
    async def run():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):

            async def speak(text):
                await s.listen(b"", transcript=text, voice=(None, s.clock.now(), s.voice_epoch))

            await speak("Go to sleep.")
            await speak("Open Calculator")
            assert s.standby and s.current is None
            await speak("Hey Butterfly")
            await until(ws, "computer.label.updated", detail="I'm listening")
            assert not s.standby and s.current is None
            await speak("Hey Butterfly, switch to Fender.")
            cmd = (await until(ws, "computer.commands"))["cmds"][0]
            assert cmd["line"] == 'open "Finder"'
            await ack(ws, cmd)

    asyncio.run(run())


@pytest.mark.parametrize("approved", [False, True])
@pytest.mark.parametrize("name,key", [("Finder", "w"), ("Calculator", "q")])
def test_targeted_close(name, key, approved):
    async def run():
        async with client("drive", platform="macos", drive_consent=True, capabilities=["app.close"]) as (ws, s):
            await send(ws, "input.text.append", text=f"Close {name}", spoken=True)
            confirmation = await until(ws, "confirm.request")
            assert confirmation["summary"] == ("Close Finder window?" if name == "Finder" else "Quit Calculator?")
            await send(ws, "confirm.reply", confirm_id=confirmation["confirm_id"], approved=approved)
            if not approved:
                await until(ws, "task.updated", state="stopped")
                return
            cmd = (await until(ws, "computer.commands"))["cmds"][0]
            assert cmd["line"] == f"press cmd+{key}" and cmd["close_app"] == name
            assert cmd["cmd_id"] == confirmation["cmd_id"]
            await ack(ws, cmd)
            assert "Closed" in await result(ws)

    asyncio.run(run())


def test_trustedrouter_never_receives_an_unrelated_key(monkeypatch):
    from butterfly.providers import ProviderError, get_provider

    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "unrelated")
    monkeypatch.delenv("TRUSTEDROUTER_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="TRUSTEDROUTER_API_KEY"):
        get_provider("trustedrouter:openai/vision")
    monkeypatch.setenv("TRUSTEDROUTER_API_KEY", "test-router")
    provider = get_provider("trustedrouter:openai/vision")
    assert provider.vendor == "trustedrouter"
    assert provider._key == "test-router"


@pytest.mark.parametrize(
    "unsafe",
    [
        "open Calculator then close Finder",
        "open Calculator then send it",
        "do not open Finder and open Preview",
        "open Finder then click Delete",
        "open Finder and open ../Notes",
        "Open Finder\nthen open Preview",
        "open Finder and open Calculator then open Preview then open Clock then open TextEdit",
    ],
)
def test_app_sequences_require_complete_open_requests(unsafe):
    assert controls.app_sequence(unsafe) is None


def test_mixed_app_switching_without_a_planner(tmp_path):
    async def steps(ws, s):
        await send(ws, "input.text.append", text="Open Text Edit, then switch to Finder and open Preview.", spoken=True)
        for name in ("TextEdit", "Finder", "Preview"):
            cmd = (await until(ws, "computer.commands"))["cmds"][0]
            assert cmd["line"] == f'open "{name}"'
            await ack(ws, cmd)
            await asyncio.sleep(0.01)  # focus can arrive after command completion
            s.state["frontmost_app"] = name
        await until(ws, "task.updated", state="done")

    run_local(steps, tmp_path)


@pytest.mark.parametrize("case", ["ok", "ambiguous", "wrong_corner", "changed", "decline"])
def test_named_navigation_requires_one_visible_target_and_rechecks_after_approval(tmp_path, case):
    async def steps(ws, s):
        async def respond(expected):
            q = await until(ws, "ax.query")
            await send(
                ws,
                "ax.result",
                query_id=q["query_id"],
                window_token="app/w1",
                app="Example",
                elements=expected,
                frame=[128, 96],
            )

        gear = dict(x=92, y=8, w=20, h=20, role="AXButton", label="Settings")
        await send(ws, "input.text.append", text="Click the settings gear in the top right corner.", spoken=True)
        if case == "ambiguous":
            await respond([gear, dict(gear, x=66, label="Preferences…")])
        elif case == "wrong_corner":
            await respond([dict(gear, x=10)])
        else:
            await respond([gear])
            confirmation = await until(ws, "confirm.request")
            await send(ws, "confirm.reply", confirm_id=confirmation["confirm_id"], approved=case != "decline")
            if case != "decline":
                await respond([dict(gear, x=61)] if case == "changed" else [gear])
        if case == "ok":
            cmd = (await until(ws, "computer.commands"))["cmds"][0]
            assert cmd["line"] == "click 102 18"
            assert cmd["control_guard"] == ["app/w1", "AXButton", "Settings"]
            await ack(ws, cmd)
            await result(ws)
        else:
            await until(ws, "error", code="instant")
            await until(ws, "task.updated", state="stopped")

    run_local(steps, tmp_path)


def test_button_request_does_not_admit_other_actions():
    for value in ("Click Send", "Click Delete", "Click Settings then quit", "Click Settings\nnow"):
        assert controls.match(value) is None
