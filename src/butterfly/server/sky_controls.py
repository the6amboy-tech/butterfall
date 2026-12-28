"""Opensky named/numbered navigation adapted to the local Mac client.

All input still goes through SessionBrain.raw, the gate and a native hit
test. Never derive keyboard or click actions from untrusted AX text.
"""

from __future__ import annotations

import asyncio
import re
import uuid
from collections import Counter
from dataclasses import dataclass

from .. import sky
from ..commands import quote
from ..instant import InstantError

ROLES = {
    "AXButton",
    "AXMenuButton",
    "AXCheckBox",
    "AXRadioButton",
    "AXLink",
    "AXPopUpButton",
    "AXTab",
    "AXSwitch",
    "AXDisclosureTriangle",
    "AXTextField",
    "AXTextArea",
    "AXSearchField",
    "AXComboBox",
}
SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
NUMBERS = {name: i for i, name in enumerate(SMALL)}
for n, tens in enumerate(("twenty", "thirty", "forty"), 2):
    for j in range(10):
        NUMBERS[tens + (" " + SMALL[j] if j else "")] = 10 * n + j


@dataclass(frozen=True)
class Local:
    op: str
    value: str = ""
    kind: str = "opensky"


# Fixed, non-destructive navigation names only. Never interpret UI text
# as a command, or pick a similarly spelled button when a match is absent.
BUTTONS = {
    "settings": {"settings", "settings…", "settings...", "preferences", "preferences…", "preferences..."},
    "settings gear": {"settings", "settings…", "settings...", "preferences", "preferences…", "preferences..."},
    "zoom in": {"zoom in"},
    "zoom out": {"zoom out"},
    "search": {"search"},
    "show sidebar": {"show sidebar"},
    "hide sidebar": {"hide sidebar"},
    "back": {"back", "go back"},
    "forward": {"go forward"},
}
BUTTON_REQUEST = re.compile(
    r"click (?:on )?(?:the )?("
    + "|".join(map(re.escape, BUTTONS))
    + r")(?: button| icon)?( in (?:the )?top[ -]right(?: corner)?)?"
)


@dataclass(frozen=True)
class AppSequence:
    names: tuple[str, ...]
    kind: str = "app_sequence"


def app_sequence(text):
    """Only a complete list of explicitly named local application launches."""
    if len(text) > 240 or not text.isprintable():
        return None
    phrases = re.split(r"(?:,? (?:and then|then|and) |, )", sky.clean(text))
    if not 2 <= len(phrases) <= 4:
        return None
    names = []
    for phrase in phrases:
        item = sky.app_request(sky.correct_speech(phrase))
        if not item or item[0] != "open":
            return None
        names.append(item[1])
    return AppSequence(tuple(names))


async def launch_sequence(s, brain, request):
    for name in request.names:
        if s.stopping or s.guard_tripped() or s.frame_hold():
            raise InstantError("Stopped before switching apps.")
        await execute(brain, ["open " + quote(name)])
        # Wait only for actual focus. No guessed click or fixed sleep
        # between apps, and no continuation after a failed switch.
        until = s.clock.now() + 3
        while s.state.get("frontmost_app") != name:
            if s.stopping or s.guard_tripped() or s.frame_hold() or s.clock.now() >= until:
                raise InstantError(f"Could not verify {name} in front. Stopped switching apps.")
            await asyncio.sleep(0.04)
    return "Opened " + ", ".join(request.names) + "."


def match(text):
    line = sky.clean(text)
    if line in ("show numbers", "显示编号", "顯示編號"):
        return Local("show")
    if line in ("hide numbers", "隐藏编号", "隱藏編號"):
        return Local("hide")
    if line in ("check my computer", "check butterfly"):
        return Local("status")
    if m := re.fullmatch(r"(?:click (?:number )?|点击编号 *|點擊編號 *)(.+)", line):
        value = m[1].replace("-", " ")
        if value in NUMBERS or re.fullmatch("[0-9]{1,3}", value):
            return Local("number", str(NUMBERS.get(value, value)))
    if text.isprintable() and len(text) <= 100 and (m := BUTTON_REQUEST.fullmatch(line)):
        return Local("button_top_right" if m[2] else "button", m[1])
    if m := re.fullmatch(r"point (?:at|to) (?:the )?(.{1,96}?)(?: button)?", line):
        if " and " not in m[1]:
            return Local("point", m[1])
    if m := re.fullmatch(r"label (.{1,120})", text.strip(), re.I):
        return Local("label", m[1])
    if line in ("screenshot", "take a screenshot", "copy a screenshot"):
        return Local("capture")
    return None


@dataclass(frozen=True)
class Control:
    name: str
    role: str
    x: int
    y: int
    token: str
    value: str | None = None


def controls(reply, size):
    if not reply:
        raise InstantError("The app did not answer in time. Try again.")
    if reply.get("frame") != list(size):
        raise InstantError("The screen size changed. Try again.")
    if not reply.get("window_token"):
        raise InstantError("Keep a standard window in front and close any dialogs.")
    rows = reply.get("elements", [])
    if (
        not isinstance(rows, list)
        or len(rows) >= 300
        or any(not isinstance(e, dict) or e.get("layer") or e.get("dialog") for e in rows)
    ):
        raise InstantError("Close the menu or dialog and try again.")
    result = []
    for e in rows:
        name = e.get("title") or e.get("label")
        if (
            e.get("enabled") is False
            or not isinstance(name, str)
            or not name.isprintable()
            or not name.strip()
            or len(name) > 96
            or e.get("role") not in ROLES
        ):
            continue
        x, y, w, h = (e.get(k) for k in ("x", "y", "w", "h"))
        if not all(type(v) is int for v in (x, y, w, h)) or min(w, h) < 4:
            continue
        x += w // 2
        y += h // 2
        if 0 <= x < size[0] and 0 <= y < size[1]:
            result.append(
                Control(
                    name,
                    e["role"],
                    x,
                    y,
                    reply["window_token"],
                    e.get("value")
                    if e["role"] in {"AXCheckBox", "AXSwitch", "AXRadioButton", "AXTab", "AXDisclosureTriangle"}
                    else None,
                )
            )
    counts = Counter(sky.normalize(c.name) for c in result)
    return [c for c in result if counts[sky.normalize(c.name)] == 1]


async def snapshot(s):
    if (
        "controls.named" not in s.capabilities
        or s.mode != "drive"
        or s.target_app
        or s.frame_hold()
        or s.guard_tripped()
    ):
        raise InstantError("Select Drive and share the screen to use named controls.")
    key = "named_" + uuid.uuid4().hex
    reply = await s.request(key, "ax.query", 2.5, query_id=key)
    f = s.ring.newest()
    if not f or s.frame_hold() or s.stopping:
        raise InstantError("The screen is unavailable.")
    return controls(reply, (f.width, f.height))


async def execute(brain, lines, guard=None):
    if not lines or brain.interrupted.is_set() or brain.killswitch.stopped:
        raise InstantError("Stopped before the next step.")
    start = len(brain.timings)
    brain.executor.control_guard = guard
    try:
        await brain.raw(lines)
    finally:
        brain.executor.control_guard = None
    ran = brain.timings[start:]
    if len(ran) != len(lines) or any(
        t.extra.get("error") or t.extra.get("skipped") or t.extra.get("verdict") == "deny" for t in ran
    ):
        raise InstantError("Step refused or target changed. Check the current window.")


async def approve(s, summary):
    key = uuid.uuid4().hex
    await s.label("Waiting for you")
    ok = await s.request(
        key, "confirm.request", 60, confirm_id=key, cmd_id="sky_" + key, summary=summary, countdown_s=60
    )
    await s.label("Working")
    if ok is not True:
        raise InstantError("Not approved. No further actions taken.")


async def click(s, brain, item, conditions=()):
    await approve(s, f"Click {item.name} in {s.state.get('frontmost_app') or 'the current app'}?")
    fresh = await snapshot(s)
    if item not in fresh or not all(c in fresh for c in conditions):
        raise InstantError("The control changed. Ask again.")
    await execute(brain, [f"click {item.x} {item.y}"], [item.token, item.role, item.name])


async def run(s, brain, request):
    op, value = request.op, request.value
    f = s.ring.newest()
    if op == "close":
        if s.mode != "drive" or s.target_app or "app.close" not in s.capabilities or s.state.get("held"):
            raise InstantError("Release the keys and use whole-screen Drive.")
        # The usual mandatory close approval applies. The native executor
        # targets the named process only, never the frontmost app by default.
        brain.gate.close_app = brain.executor.close_app = value
        try:
            await execute(brain, ["press cmd+w" if value == "Finder" else "press cmd+q"])
        except InstantError as exc:
            raise InstantError("Close not completed. Check the app name, approval or save dialog.") from exc
        finally:
            brain.gate.close_app = brain.executor.close_app = None
        return "Closed the Finder window." if value == "Finder" else f"Closed {value}."
    if op == "status":
        return f"Connected in {s.mode}. Screen {f.width} × {f.height}. Voice model {s.cfg.stt}. Planner {s.cfg.provider.split(':')[0]}."
    if op == "capture":
        await approve(s, "Replace the clipboard with the current screen image?")
        await execute(brain, [f"copy 0 0 {f.width} {f.height}"])
        return "Copied the screen image."
    if op == "label":
        await execute(brain, [f"label {f.width // 2} {f.height * 2 // 5} {quote(value)}"])
        return "Label shown."
    if op == "hide":
        s.sky_numbers = None
        await execute(brain, ["clear"])
        return "Hidden."
    if op == "number":
        saved, s.sky_numbers = s.sky_numbers, None
        if not saved or s.clock.now() - saved[0] > 20 or not 1 <= int(value) <= len(saved[1]):
            raise InstantError("Say show numbers for a fresh set.")
        control = saved[1][int(value) - 1]
        await execute(brain, ["clear"])
        if control not in await snapshot(s):
            raise InstantError("Window changed. Say show numbers again.")
        await click(s, brain, control)
        return f"Clicked {control.name}."
    entries = await snapshot(s)
    if op in ("button", "button_top_right"):
        choices = [
            item
            for item in entries
            if item.role in ("AXButton", "AXMenuButton")
            and sky.normalize(item.name) in BUTTONS[value]
            and (op != "button_top_right" or (item.x >= f.width / 2 and item.y < f.height / 2))
        ]
        if len(choices) != 1:
            raise InstantError("No unique matching button. Say show numbers to choose one.")
        target = choices[0]
        await click(s, brain, target)
        return f"Clicked {target.name}."
    if op == "point":
        target = next((c for c in entries if sky.normalize(c.name) == value), None)
        if not target:
            raise InstantError("No unique matching control in the current window.")
        await execute(brain, [f"circle {target.x} {target.y} 18"])
        return f"Found {target.name}."
    chosen = []
    for item in entries:
        if len(chosen) >= 48:
            break
        if all(abs(item.x - c.x) > 38 or abs(item.y - c.y) > 38 for c in chosen):
            chosen.append(item)
    if not chosen:
        raise InstantError("No unambiguous controls in this window.")
    await execute(brain, [f"step {i} {el.x} {el.y}" for i, el in enumerate(chosen, 1)])
    s.sky_numbers = s.clock.now(), chosen
    return f"Showing {len(chosen)} controls. Say click number followed by a number."
