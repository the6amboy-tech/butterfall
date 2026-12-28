"""No desktop input. Exercise the new speech and action paths with fake clients."""

import asyncio

import pytest

from butterfly import instant
from butterfly.audio.utterance import replacement_request
from butterfly.server import calculator
from test_server import client, send, until, HEADER
from test_early_stt import voiced, quiet, CountingSTT


@pytest.mark.parametrize(
    "text,expected",
    [
        ("In Calculator, calculate 7 times 8.", "56"),
        ("Open Calculator, clear it, and calculate seven times eight using the buttons.", "56"),
        ("In Calculator, what is 4 minus nine?", "-5"),
        ("Use Calculator to send 3 plus 4", None),
        ("use Calculator 14 divided by 7", "2"),
        ("in calculator 1 / 3", None),
        ("in calculator 1 / 0", None),
        ("in calculator 1 + 2 and then open Notes", None),
        ("in calculator 1 + 2\npress return", None),
        ("in calculator 12+34", "46"),
        ("in calculator 99999 times 2", None),
        ("please calculate 7×8", "56"),
        ("Calculate seven times eight.", "56"),
        ("Now calculate 9 times 6.", "54"),
        ("Then, calculate two plus two.", "4"),
        ("Could you calculate 3 plus 4?", "7"),
        ("Now calculate 9 times 6 and save it", None),
        ("Calculate 2 plus 2 and send that", None),
        ("what is seven times eight?", None),
        ("7 times 8", None),
    ],
)
def test_calculator_exact_requests(text, expected):
    calc = calculator.match(text)
    assert (calc.result if calc else None) == expected


def buttons(calc):
    return [
        dict(role="AXButton", label=key, x=20 * i, y=10, w=20, h=20) for i, key in enumerate(dict.fromkeys(calc.keys))
    ]


def test_keypad_relocates_repeated_keys_and_refuses_occlusion_hints():
    calc = calculator.match("In Calculator 7 times 7")
    els = buttons(calc)
    size = [150, 100]
    assert calculator.keypad(els, calc.keys, size) == [
        "click 10 20",
        "click 30 20",
        "click 50 20",
        "click 30 20",
        "click 70 20",
    ]
    for invalid in (
        els[:-1],
        els + els[:1],
        els + [dict(layer="menu")],
        [dict(els[0], x=300)] + els[1:],
        [dict(els[0], enabled=False)] + els[1:],
    ):
        assert calculator.keypad(invalid, calc.keys, size) is None


def test_display_must_contain_expression_and_result():
    calc = calculator.match("In calculator 7 times 8")
    display = [dict(role="AXStaticText", value=v) for v in ("\u200e7×\u200e8", "56")]
    assert calculator.verified(display, calc)
    assert not calculator.verified(display + [dict(role="AXStaticText", value="0")], calc)
    assert not calculator.verified(display + [dict(layer="dialog")], calc)
    assert not calculator.verified(display[1:], calc)
    assert not calculator.verified(display[:1], calc)
    assert not calculator.verified(display, calculator.match("In Calculator 8 times 7"))


@pytest.mark.parametrize(
    "text,keys",
    [
        ("switch to tab three", ("cmd", "3")),
        ("focus the address bar", ("cmd", "l")),
        ("reset zoom", ("cmd", "0")),
        ("scroll to the bottom of this page", ("cmd", "down")),
        ("Go to the top.", ("cmd", "up")),
    ],
)
def test_browser_navigation(text, keys):
    assert instant.match(text, app="Safari", platform="macos").keys == keys
    assert instant.match(text, app="Mail", platform="macos") is None
    assert instant.match(text, app="Safari", platform="linux") is None
    assert instant.match(text + " and submit", app="Safari", platform="macos") is None


@pytest.mark.parametrize(
    "text,app",
    [
        ("Now switch to Finder.", "Finder"),
        ("Then, switch to Text Edit.", "TextEdit"),
        ("Open Text Edit.", "TextEdit"),
        ("Next, launch Preview.", "Preview"),
    ],
)
def test_spoken_app_switches(text, app):
    assert instant.match(text, platform="macos", allow_app_switch=True).text == app
    assert instant.match(text.rstrip(".") + " and type a reply", platform="macos", allow_app_switch=True) is None


def test_app_switch_is_bounded():
    assert instant.match("switch to Notes", platform="macos") is None
    assert instant.match("switch to Notes", platform="macos", allow_app_switch=True).text == "Notes"
    assert instant.match("launch /tmp/Unknown", platform="macos", allow_app_switch=True) is None
    assert instant.match("switch to Notes and delete it", platform="macos", allow_app_switch=True) is None


def test_partial_audio_cancel_never_dispatches(monkeypatch):
    stt = CountingSTT(text="open Calculator")
    monkeypatch.setattr("butterfly.server.session.make_stt", lambda *a: stt)

    async def run():
        async with client(capabilities=["audio.cancel"]) as (ws, s):
            s.cfg.stt_early = "on"
            await ws.send(HEADER.pack(2, 0, 1) + voiced(600) + quiet(400))
            await send(ws, "input.audio.cancel")
            await send(ws, "input.audio.end")
            assert (await until(ws, "error"))["code"] == "audio_empty"
            assert s.early is None and not s.audio and not s.tasks.list()

    asyncio.run(run())


@pytest.mark.parametrize(
    "user,status,spoken,switch",
    [
        (True, "Thinking", "Instead, open Calculator.", True),
        (True, "Working", "Change the task to open Calculator.", True),
        (True, "Working", "Open Calculator.", False),
        (False, "Working", "Instead, open Calculator.", False),
        (True, "Waiting for you", "Instead, open Calculator.", False),
    ],
)
def test_change_direction_only_for_active_user_request(user, status, spoken, switch):
    async def run():
        async with client() as (_, s):
            task = s.tasks.add("look for a button", activate=True)
            s.current = task.id
            if user:
                s.user_tasks.add(task.id)
            s.status = status
            old = s.job = asyncio.create_task(asyncio.sleep(5))
            await s.heard(spoken)
            assert old.cancelled() == switch
            if switch:
                assert task.id in s.stopped and s.current != task.id and s.fresh_after is not None
                assert s.tasks.get(s.current).title == "open Calculator."
            else:
                assert s.current == task.id
            await s.stop()

    asyncio.run(run())


def test_corrections_must_be_explicit():
    for text in ('type "instead, hello"', "Instead.", "I want to do this instead", "instead of"):
        assert replacement_request(text) is None


@pytest.mark.parametrize("blocked", [False, True])
@pytest.mark.parametrize("partial", [False, True])
@pytest.mark.parametrize("front", [True, False])
def test_calc_wire_stops_on_first_missed_key_and_checks_actual_result(blocked, partial, front, monkeypatch):
    import brain_host
    from test_server import ack

    brain_host.as_brain_host(monkeypatch, "macos")

    async def run():
        async with client(
            "drive", platform="macos", drive_consent=True, capabilities=["ax.query", "calculator.keys"]
        ) as (ws, s):
            if front:
                s.state["frontmost_app"] = "Calculator"
            text = "In Calculator 7 times 8"
            calc = calculator.match(text)
            await send(ws, "input.text.append", text=text)
            await until(ws, "task.updated", title=text)
            if not front:
                item = (await until(ws, "computer.commands"))["cmds"][0]
                assert item["line"] == 'open "Calculator"'
                await ack(ws, item)

            async def respond(els):
                ask = await until(ws, "ax.query")
                await send(ws, "ax.result", query_id=ask["query_id"], app="Calculator", frame=[128, 96], elements=els)

            if partial:
                initial = buttons(calc)
                initial[0] = dict(initial[0], label="Clear", x=2)
                await respond(initial)
                clear = (await until(ws, "computer.commands"))["cmds"][0]
                assert clear["calculator_key"] == "Clear" and clear["line"] == "click 12 20"
                await ack(ws, clear)
            await respond(buttons(calc))
            for i, key in enumerate(calc.keys):
                item = (await until(ws, "computer.commands"))["cmds"][0]
                assert item["calculator_key"] == key and item["line"].startswith("click ")
                if blocked and i == 1:
                    await send(
                        ws,
                        "computer.command.results",
                        results=[dict(cmd_id=item["cmd_id"], at=1, ok=False, error="calculator_target_changed")],
                    )
                    await until(ws, "error", code="instant")
                    await until(ws, "task.updated", state="stopped")
                    return
                await ack(ws, item)
            await respond([dict(role="AXStaticText", value=v) for v in ("7×8", "56")])
            item = (await until(ws, "computer.commands"))["cmds"][0]
            assert item["line"] == 'done "7×8 = 56"'
            await ack(ws, item)
            await until(ws, "task.updated", state="done")

    asyncio.run(run())


def test_visible_drive_prefers_real_controls_only_in_mac_app():
    from butterfly.brain.prompt import system_prompt

    prompt = system_prompt(platform="macos", app_client=True, visible_drive=True)
    assert "prefer clicking clearly visible" in prompt and "Prefer keyboard shortcuts inside an app" not in prompt
    assert "never by clicking the menu bar" in prompt
    for opts in (dict(app_client=False), dict(app_client=True, guide=True), dict(app_client=True, platform="windows")):
        assert "prefer clicking clearly visible" not in system_prompt(visible_drive=True, **opts)
    assert "Prefer keyboard shortcuts inside an app" in system_prompt(platform="macos", app_client=True)
