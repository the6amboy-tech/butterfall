"""Exercise the app protocol without ever injecting desktop input."""

import asyncio

import pytest

from butterfall.server.session import HEADER, VOICE_BACKLOG
from test_early_stt import voiced
from test_server import ack, client, frame, send, until


@pytest.fixture
def voice(monkeypatch):
    monkeypatch.setattr("butterfall.server.session.voice_stays_local", lambda _: True)
    monkeypatch.setattr("butterfall.server.session.early_enabled", lambda _: False)
    return client(capabilities=["audio.cancel"])


async def phrase(ws, seq=1):
    await ws.send(HEADER.pack(2, 0.6, seq) + voiced(500))
    await send(ws, "input.audio.end", hands_free=True, pointer={"x": seq, "y": 4})


def test_overlapping_recognition_then_repeated_turns(voice):
    async def run():
        async with voice as (ws, s):
            started, release = asyncio.Event(), asyncio.Event()
            apps = ["Calculator", "Calendar", "Notes", "Finder"] * 5
            upcoming = iter(apps)

            async def recognize(_):
                started.set()
                await release.wait()
                return "Open " + next(upcoming)

            s.transcribe = recognize
            await phrase(ws)
            await started.wait()
            await phrase(ws, 2)
            async with asyncio.timeout(2):
                while not s.voice_clips:
                    await asyncio.sleep(0.001)
            release.set()
            for i, app in enumerate(apps):
                if i > 1:
                    await phrase(ws, i + 1)
                cmd = (await until(ws, "computer.commands"))["cmds"][0]
                assert cmd["line"] == f'open "{app}"'
                assert s.request_pointer == (None if i == 1 else {"x": i + 1, "y": 4})
                await ack(ws, cmd)
                await until(ws, "task.updated", state="done", origin="user")
                await until(ws, "computer.label.updated", label="Listening")
                await asyncio.sleep(0.032)  # new display frame after a coarse Windows clock tick
                await ws.send(frame(18 + i))
            assert not s.voice_clips and not s.followups
            assert len(s.tasks.list()) == len(apps)

    asyncio.run(asyncio.wait_for(run(), 10))


@pytest.mark.parametrize("finish", ["done", "fail", "escape", "takeover", "mic_off", "stop", "expired", "approval"])
def test_followup_while_acting(voice, finish):
    async def run():
        async with voice as (ws, s):
            upcoming = iter(["Open Calculator", "Open Notes", "stop"])

            async def recognize(_):
                return next(upcoming)

            s.transcribe = recognize
            await phrase(ws)
            cmd = (await until(ws, "computer.commands"))["cmds"][0]
            assert cmd["line"] == 'open "Calculator"'
            await phrase(ws, 2)
            await until(ws, "computer.label.updated", detail="Queued follow-ups · 1")
            assert len(s.followups) == 1
            if finish in ("escape", "takeover", "stop"):
                if finish == "stop":
                    await phrase(ws, 3)
                else:
                    await send(
                        ws,
                        "computer.input.nack",
                        scope="escape" if finish == "escape" else "user-input",
                        cmd_ids=[cmd["cmd_id"]],
                    )
                await until(ws, "computer.label.updated", label="Paused")
            else:
                if finish == "mic_off":
                    await send(ws, "input.audio.cancel")
                elif finish == "expired":
                    text, _, mode = s.followups.pop()
                    s.followups.append((text, s.clock.now() - 60, mode))
                elif finish == "approval":
                    await s.label("Waiting for you")
                await ack(ws, cmd, ok=finish != "fail")
                if finish == "fail":
                    await asyncio.sleep(0.032)  # new display frame after a coarse Windows clock tick
                    await ws.send(frame(18))  # stale_target waits for the next view
                await until(ws, "computer.label.updated", label="Listening")
                if finish == "done":
                    await asyncio.sleep(0.032)  # new display frame after a coarse Windows clock tick
                    await ws.send(frame(18))
                    next_cmd = (await until(ws, "computer.commands"))["cmds"][0]
                    assert next_cmd["line"] == 'open "Notes"' and s.request_pointer is None
                    await ack(ws, next_cmd)
                    await until(ws, "task.updated", state="done", origin="user")
                else:
                    await s.job
            assert not s.followups
            assert len(s.tasks.list()) == (2 if finish == "done" else 1)

    asyncio.run(asyncio.wait_for(run(), 6))


def test_mic_off_cancels_recognizer_and_discards_burst(voice):
    async def run():
        async with voice as (ws, s):
            started = asyncio.Event()

            async def recognize(_):
                started.set()
                await asyncio.Future()

            s.transcribe = recognize
            await phrase(ws)
            await started.wait()
            for i in range(VOICE_BACKLOG + 1):
                await phrase(ws, i + 2)
            await until(ws, "error", code="audio_busy")
            assert len(s.voice_clips) == VOICE_BACKLOG
            await send(ws, "input.audio.cancel")
            await send(ws, "input.audio.end")
            await until(ws, "error", code="audio_empty")
            assert not s.voice_clips and s.transcription.cancelled() and not s.tasks.list()

    asyncio.run(asyncio.wait_for(run(), 5))


def test_followups_preserve_order_and_do_not_queue_blind_clicks(voice):
    async def run():
        async with voice as (ws, s):
            names = ["Notes", "Finder", "Calculator"]
            answers = iter(["Open Calendar", "click", "press enter", *["Open " + name for name in names], "Open Maps"])

            async def recognize(_):
                return next(answers)

            s.transcribe = recognize
            await phrase(ws)
            cmd = (await until(ws, "computer.commands"))["cmds"][0]
            for i in (2, 3):
                await phrase(ws, i)
                await until(ws, "error", code="audio_busy")
                assert not s.followups
            for i in range(len(names)):
                await phrase(ws, i + 4)
                await until(ws, "computer.label.updated", detail=f"Queued follow-ups · {i + 1}")
            await phrase(ws, 7)
            await until(ws, "error", code="audio_busy")
            assert len(s.followups) == VOICE_BACKLOG
            for i, name in enumerate(names):
                await ack(ws, cmd)
                await until(ws, "computer.label.updated", label="Listening")
                await asyncio.sleep(0.032)  # new display frame after a coarse Windows clock tick
                await ws.send(frame(18 + i))
                cmd = (await until(ws, "computer.commands"))["cmds"][0]
                assert cmd["line"] == f'open "{name}"'
            await ack(ws, cmd)
            await until(ws, "computer.label.updated", label="Listening")
            assert len(s.tasks.list()) == 4

    asyncio.run(asyncio.wait_for(run(), 8))
