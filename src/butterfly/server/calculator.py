"""Small, exact English requests for the macOS Calculator in Drive.

Resolve the current keypad from Accessibility, then require a native hit test
for every click. Never silently retry a partially executed calculation.
"""

from __future__ import annotations

import asyncio
import re
import uuid
from dataclasses import dataclass

from ..instant import InstantError

_NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
_OPS = {
    "+": ("+", "Add"),
    "plus": ("+", "Add"),
    "-": ("−", "Subtract"),
    "minus": ("−", "Subtract"),
    "x": ("×", "Multiply"),
    "×": ("×", "Multiply"),
    "*": ("×", "Multiply"),
    "times": ("×", "Multiply"),
    "multiplied by": ("×", "Multiply"),
    "/": ("÷", "Divide"),
    "÷": ("÷", "Divide"),
    "divided by": ("÷", "Divide"),
}
_NUMBER = r"(?:[0-9]{1,4}|" + "|".join(_NUMBERS) + ")"
_REQUEST = re.compile(
    r"(?:please )?(?:in |open |use )(?:the )?calculator(?: app)?[, .]+(?:and |then )?"
    r"(?:clear it[, ]+(?:and |then )?)?(?:calculate |compute |what is )?"
    rf"({_NUMBER}) *(" + "|".join(map(re.escape, _OPS)) + rf") *({_NUMBER})"
    r"(?:,? (?:using|with) (?:the )?buttons)?[.!?]?"
)


@dataclass(frozen=True)
class Calculation:
    expression: str
    result: str
    keys: tuple[str, ...]
    kind: str = "calculator"


def match(text: str) -> Calculation | None:
    if len(text) > 180 or "\n" in text or "\r" in text:
        return None
    phrase = " ".join(text.lower().split())
    phrase = re.sub(r"^(?:and then|then|now|next),? ", "", phrase)
    phrase = re.sub(r"^(?:can|could) you ", "", phrase)
    # A complete arithmetic imperative also works as a standalone follow-up
    # after "Open Calculator". Always verify the actual keypad before acting.
    if re.match(r"(?:please )?(?:calculate|compute) ", phrase):
        phrase = "in calculator " + phrase.removeprefix("please ")
    m = _REQUEST.fullmatch(phrase)
    if not m:
        return None
    a, b = (int(n) if n.isdigit() else _NUMBERS.index(n) for n in (m[1], m[3]))
    symbol, key = _OPS[m[2]]
    if symbol == "÷" and (not b or a % b):
        return None  # leave rounding, decimals and errors to the planner
    answer = {"+": a + b, "−": a - b, "×": a * b, "÷": a // (b or 1)}[symbol]
    return Calculation(f"{a}{symbol}{b}", str(answer), ("All Clear", *str(a), key, *str(b), "Equals"))


def keypad(elements, keys, size):
    if any(e.get("layer") or e.get("dialog") for e in elements):
        return None
    points = {}
    for e in elements:
        if e.get("role") != "AXButton" or e.get("enabled") is False:
            continue
        names = {e.get("title"), e.get("label")}.intersection(keys)
        if not names:
            continue
        if len(names) != 1:
            return None
        name = names.pop()
        if name in points:
            return None
        x, y, w, h = (e.get(k) for k in ("x", "y", "w", "h"))
        if not all(type(i) is int for i in (x, y, w, h)) or min(w, h) < 4:
            return None
        point = x + w // 2, y + h // 2
        if not (0 <= point[0] < size[0] and 0 <= point[1] < size[1]) or point in points.values():
            return None
        points[name] = point
    if set(keys) <= points.keys():
        return [f"click {points[k][0]} {points[k][1]}" for k in keys]
    return None


def verified(elements, calc):
    # macOS inserts directional marks and thousands separators. Require
    # both the last expression and its display value, never a predicted answer.
    if any(e.get("layer") or e.get("dialog") for e in elements):
        return False
    values = []
    for e in elements:
        if e.get("role") == "AXStaticText":
            value = e.get("value") or e.get("title") or e.get("label") or ""
            values.append(re.sub(r"[\s,\u200e\u200f]", "", value).replace("−", "-"))
    # An open history sidebar or multiple displays could contain old answers.
    # Never accept loose matches from a larger collection of static text.
    return len(values) == 2 and calc.expression.replace("−", "-") in values and calc.result in values


async def _read(session, check, seconds, failure):
    deadline = asyncio.get_running_loop().time() + seconds
    while True:
        key = "ax_" + uuid.uuid4().hex
        reply = await session.request(key, "ax.query", 1.0, query_id=key)
        frame = session.ring.newest()
        if frame and reply and reply.get("app") == "Calculator" and reply.get("frame") == [frame.width, frame.height]:
            elements = [e for e in reply.get("elements", []) if isinstance(e, dict)]
            if result := check(elements, reply["frame"]):
                return result
        if asyncio.get_running_loop().time() >= deadline:
            raise InstantError(failure)
        await asyncio.sleep(0.06)


def initial_keys(elements, calc, size):
    if lines := keypad(elements, calc.keys, size):
        return lines, calc.keys
    # A partially typed expression shows C instead of AC. C clears just
    # the current entry. Re-read the keypad after that single click before
    # attempting AC or any arithmetic. Never blindly double-click C.
    if lines := keypad(elements, ("Clear", *calc.keys[1:]), size):
        return lines[:1], ("Clear",)
    return None


async def _checked_keys(brain, lines, keys):
    start = len(brain.timings)
    await brain.raw(lines, calculator_keys=keys)
    if len(brain.timings) != start + len(keys) or any(
        t.extra.get("error") or t.extra.get("verdict") == "deny" for t in brain.timings[start:]
    ):
        raise InstantError("Calculator stopped. Check the keypad and keep the window in front.")


async def run(session, brain, calc):
    # A streamed first clause may have already opened the app. Skip the
    # duplicate launch, but still require the live AX app, keypad and display.
    if session.state.get("frontmost_app") != "Calculator":
        await brain.raw(['open "Calculator"'])
        if (
            not brain.timings
            or brain.timings[-1].extra.get("error")
            or brain.timings[-1].extra.get("verdict") == "deny"
        ):
            raise InstantError("Could not open Calculator.")
    lines, keys = await _read(
        session,
        lambda els, size: initial_keys(els, calc, size),
        2.5,
        "Keep Calculator visible in Basic mode with the history sidebar closed, then try again.",
    )
    if keys == ("Clear",):
        await _checked_keys(brain, lines, keys)
        lines = await _read(
            session,
            lambda els, size: keypad(els, calc.keys, size),
            1.2,
            "Calculator did not show All Clear after clearing the last entry.",
        )
    await _checked_keys(brain, lines, calc.keys)
    await _read(
        session,
        lambda els, _: verified(els, calc),
        1.2,
        "Could not verify the expression and answer in Calculator. Check the display.",
    )
    summary = f"{calc.expression} = {calc.result}"
    await brain.raw([f'done "{summary}"'])
    return summary
