"""Local hands-free speech through the app protocol, no desktop input."""

import asyncio

import pytest
from brain_host import as_brain_host

from butterfly.server import clauses
from test_early_stt import voiced
from test_server import HEADER, ack, client, frame, send, until

CAPS = ["audio.cancel", "audio.clauses", "calculator.keys", "ax.query"]
FIRST = "Open Calculator and then switch to"
FINAL = FIRST + " Text Edit."


@pytest.mark.parametrize(
    "text",
    [
        "Open Calculator",
        "Open Preview and click OK",
        "Do not open Finder and open TextEdit",
        "Open Terminal and open Finder",
        "Open Finder then type text",
        "Open Finder and calculate 5 times 6",
        "Open Finder and open Preview instead",
        "Open Calculator and close Finder",
        "Open Finder then open Preview\n",
        "Open Calculator if necessary",
        "I said open Calculator and open Finder",
    ],
)
def test_no_speculative_input(text):
    assert clauses.prefix(text) is None


def test_reconcile_final_speech():
    first = clauses.prefix(FIRST)
    assert first == ("Calculator", "switch to")
    assert clauses.remainder(FINAL, first, CAPS) == "Open TextEdit"
    assert clauses.remainder(FINAL + " Then click a button", first, CAPS) is None
    assert clauses.remainder(FIRST + " Terminal", first, CAPS) is None
    assert clauses.remainder("Open Preview then switch to Calculator", first, CAPS) is None
    calc = "Open Calculator and calculate"
    assert clauses.remainder(calc + " 7x8.", clauses.prefix(calc), CAPS) == "calculate 7x8"
    assert clauses.remainder(calc + " 7x8.", clauses.prefix(calc), []) is None
    assert clauses.remainder(calc + " 7x8 then 9x9", clauses.prefix(calc), CAPS) is None


@pytest.mark.parametrize(
    "blocked",
    [
        "other_client",
        "no_consent",
        "ptt",
        "standby",
        "voice_model",
        "old_client",
        "dry_run",
        "waiting",
        "scoped",
        "hold",
    ],
)
def test_no_prefix_decoding_without_eligible_handshake(blocked):
    async def run():
        async with client("drive", platform="macos", drive_consent=True, capabilities=CAPS) as (ws, s):
            s.cfg.stt = "parakeet:v3"
            assert clauses.eligible(s)
            if blocked == "other_client":
                s.owner = False
            elif blocked == "no_consent":
                s.consent = False
            elif blocked == "standby":
                s.standby = True
            elif blocked == "voice_model":
                s.cfg.stt = "openai:whisper-1"
            elif blocked == "old_client":
                s.capabilities.discard("audio.clauses")
            elif blocked == "dry_run":
                s.mode = "dry-run"
            elif blocked == "waiting":
                s.status = "Waiting for you"
            elif blocked == "scoped":
                s.target_app = "Finder"
            elif blocked == "hold":
                s.frames_held = ("held", 0)
            if blocked != "ptt":
                await send(ws, "input.audio.begin")
            await ws.send(HEADER.pack(2, 1, 1) + voiced(1250))
            while not s.audio:
                await asyncio.sleep(0.001)
            assert s.switch is None
            await send(ws, "input.audio.cancel")

    asyncio.run(asyncio.wait_for(run(), 3))


@pytest.mark.parametrize(
    "finish", ["normal", "queued", "revised", "cancel", "failed", "changed", "stop", "cancel_decoding"]
)
def test_switch_before_endpoint(monkeypatch, finish):
    as_brain_host(monkeypatch, "macos")
    monkeypatch.setattr("butterfly.server.session.early_enabled", lambda _: False)

    async def run():
        async with client("drive", platform="macos", drive_consent=True, capabilities=CAPS) as (ws, s):
            s.cfg.stt = "parakeet:v3"
            readings = asyncio.Queue()
            calls = 0

            class Local:
                async def transcribe(self, pcm, rate):
                    nonlocal calls
                    calls += 1
                    assert rate == 24000
                    readings.put_nowait(len(pcm))
                    if finish == "cancel_decoding" and calls == 2:
                        await asyncio.Future()
                    if finish == "changed" and calls == 1:
                        return "Open Finder and then switch to"
                    return FIRST if calls == 1 else FINAL

            monkeypatch.setattr(clauses, "make_stt", lambda spec, cfg: Local())

            async def final(pcm):
                return {"revised": "Open Finder and click Send", "stop": "stop"}.get(finish, FINAL)

            s.transcribe = final
            await send(ws, "input.audio.begin")
            await ws.send(HEADER.pack(2, 1.2, 1) + voiced(1200))
            await readings.get()
            assert not s.current and not s.tasks.list()
            await ws.send(HEADER.pack(2, 1.6, 2) + voiced(400))
            await readings.get()
            if finish == "cancel_decoding":
                task = s.switch.pending
                await send(ws, "input.audio.cancel")
                while not task.done():
                    await asyncio.sleep(0.001)
                assert not s.switch and not s.tasks.list()
                return
            if finish == "changed":
                assert not s.current and not s.tasks.list()
                await ws.send(HEADER.pack(2, 2.0, 3) + voiced(400))
            cmd = (await until(ws, "computer.commands"))["cmds"][0]
            assert cmd["line"] == 'open "Calculator"' and s.audio
            s.state["frontmost_app"] = "Calculator"
            if finish == "queued":
                await send(ws, "input.audio.end", hands_free=True)
                await until(ws, "computer.label.updated", detail="Queued follow-ups · 1")
            await ack(ws, cmd, ok=finish != "failed")
            if finish == "failed":
                await asyncio.sleep(0.04)
                await ws.send(frame(18))
            await until(ws, "computer.label.updated", label="Listening")
            if finish == "cancel":
                await send(ws, "input.audio.cancel")
            elif finish != "queued":
                await send(ws, "input.audio.end", hands_free=True)
            if finish == "revised":
                await until(ws, "error", code="audio_busy")
            elif finish == "stop":
                await until(ws, "computer.label.updated", label="Paused")
            elif finish in ("normal", "queued", "changed"):
                await asyncio.sleep(0.04)
                await ws.send(frame(19))
                cmd = (await until(ws, "computer.commands"))["cmds"][0]
                assert cmd["line"] == 'open "TextEdit"'
                await ack(ws, cmd)
                await until(ws, "task.updated", state="done")
            while s.audio:
                await asyncio.sleep(0.001)
            if s.voice_worker:
                await asyncio.gather(s.voice_worker, return_exceptions=True)
            assert not s.switch and not s.followups
            assert len(s.tasks.list()) == (2 if finish in ("normal", "queued", "changed") else 1)

    asyncio.run(asyncio.wait_for(run(), 5))
