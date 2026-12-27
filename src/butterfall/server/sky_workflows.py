"""Local, user-authored Opensky workflow templates with Butterfall execution.

An immutable list of at most eight exact commands is validated before any
step runs. Substitutions are data, never parsed as commands. There is no
model fallback for malformed, missing, or unsupported workflows.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .. import instant, sky
from ..instant import InstantError
from . import sky_controls as controls

PREFIX = re.compile(r"^(?:save|delete|run|learn|review|cancel|list)\s+workflows?\b", re.I)
FIELD = re.compile(r"\{\{([a-z][a-z0-9_]{0,31})\}\}", re.I)
STATES = {
    "checked": ({"AXCheckBox", "AXSwitch"}, "1"),
    "unchecked": ({"AXCheckBox", "AXSwitch"}, "0"),
    "selected": ({"AXRadioButton", "AXTab"}, "1"),
    "unselected": ({"AXRadioButton", "AXTab"}, "0"),
    "expanded": ({"AXDisclosureTriangle"}, "1"),
    "collapsed": ({"AXDisclosureTriangle"}, "0"),
}


@dataclass(frozen=True)
class Workflow:
    text: str
    typed: bool
    kind: str = "workflow"


def match(text, typed):
    value = sky.PREFIX.sub("", text.strip())
    if PREFIX.match(value):
        return Workflow(value if typed else value.rstrip(sky.TRAILING), typed)
    return None


def read(path):
    if path.is_symlink():
        raise InstantError("Unsafe workflow path.")
    if not path.exists():
        return {}
    if path.stat().st_size > 262144:
        raise InstantError("Workflow store is too large.")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise InstantError("Invalid workflow store.")
    return data


def write(path, data):
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if len(text.encode()) > 262144:
        raise InstantError("Workflow store is full.")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Windows cannot rename an open temporary file. A sibling temp file
    # keeps replacement atomic, including if the new serialization fails.
    f = tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False)
    try:
        with f:
            f.write(text + "\n")
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def compile_steps(lines):
    if not isinstance(lines, list) or not 1 <= len(lines) <= 8:
        raise InstantError("Use one to eight local steps.")
    steps = []
    fields = set()
    for line in lines:
        if not isinstance(line, str) or not line.isprintable() or not 1 <= len(line) <= 300:
            raise InstantError("Invalid step.")
        line = line.strip()
        how = ""
        arg = line
        state = ""
        field = ""
        if m := re.fullmatch(r"(type|click|expect|wait for) (.+)", line, re.I):
            how = m[1].lower()
            arg = m[2].strip()
            if how in ("expect", "wait for"):
                first, _, rest = arg.partition(" ")
                if first.lower() in STATES or first.lower() == "named":
                    state = first.lower() if first.lower() != "named" else ""
                    arg = rest.strip()
            if not arg or len(arg) > 96:
                raise InstantError("Use a short, exact control name.")
            if variable := FIELD.fullmatch(arg):
                field = variable[1]
                fields.add(field)
            elif how == "type" or "{" in arg or "}" in arg:
                raise InstantError("Use type {{text}} for runtime input.")
        elif line.lower() == "wait":
            how = "wait"
        else:
            item = sky.shortcut(line, None, template=True)
            if not item or item.kind not in ("press", "open", "scroll"):
                raise InstantError("Unsupported workflow step.")
            how = "shortcut"
        steps.append((how, arg, state, field))
    return steps, fields


def bind(lines, single=None, argument=None):
    steps, fields = compile_steps(lines)
    if single is not None and len(fields) == 1:
        args = {next(iter(fields)): single}
    elif single is not None:
        raise InstantError("Check the number of workflow inputs.")
    else:
        args = json.loads(argument) if argument else {}
    if (
        not isinstance(args, dict)
        or args.keys() != fields
        or any(not isinstance(x, str) or not x.strip() or len(x) > 1000 or not x.isprintable() for x in args.values())
    ):
        raise InstantError("Supply exactly the requested workflow fields.")
    return [(op, args[field] if field else value, state) for op, value, state, field in steps]


async def lookup(s, name, state, waiting):
    end = s.clock.now() + (4 if waiting else 0)
    while True:
        choices = await controls.snapshot(s)
        target = next((c for c in choices if sky.normalize(c.name) == sky.normalize(name)), None)
        if target and (not state or (target.role in STATES[state][0] and target.value == STATES[state][1])):
            return target
        if s.clock.now() >= end:
            raise InstantError("Could not verify the requested control.")
        await asyncio.sleep(0.15)


async def replay(s, brain, steps):
    checks = []
    for how, arg, state in steps:
        if s.stopping or s.frame_hold() or s.guard_tripped():
            raise InstantError("Window unavailable.")
        if how == "wait":
            await asyncio.sleep(0.4)
            continue
        if how in ("expect", "wait for"):
            target = await lookup(s, arg, state, how == "wait for")
            if checks and checks[0].token != target.token:
                raise InstantError("Window changed.")
            checks.append(target)
            continue
        if how == "click":
            target = await lookup(s, arg, "", False)
            await controls.click(s, brain, target, checks)
        else:
            app = s.state.get("frontmost_app")
            it = instant.Intent("type", text=arg) if how == "type" else sky.shortcut(arg, app)
            if not it:
                raise InstantError("This shortcut needs a different app.")
            if it.kind in ("type", "press"):
                await controls.approve(
                    s, f"Workflow in {app}: " + ("type the supplied text" if it.kind == "type" else arg)
                )
                if not app or s.state.get("frontmost_app") != app:
                    raise InstantError("App changed.")
            if checks:
                fresh = await controls.snapshot(s)
                if not all(c in fresh for c in checks):
                    raise InstantError("A required condition changed.")
            f = s.ring.newest()
            await controls.execute(brain, instant.plan(it, f.width, f.height, s.pointer_px(f)))
            if it.kind == "open":
                end = s.clock.now() + 3
                while s.state.get("frontmost_app") != it.text and s.clock.now() < end:
                    await asyncio.sleep(0.1)
                if s.state.get("frontmost_app") != it.text and it.text not in (
                    "desktop",
                    "downloads",
                    "documents",
                    "pictures",
                    "Movies",
                ):
                    raise InstantError("Could not verify the foreground app.")
        checks = []
    return "Workflow finished."


def record(s, intent, text):
    if not s.sky_lesson:
        return
    name, when, steps = s.sky_lesson
    if len(steps) >= 8 or s.clock.now() - when > 300:
        s.sky_lesson = None
        return
    if intent.kind in ("type", "click"):
        key = "text" if intent.kind == "type" else "control"
        n = sum(x.startswith(intent.kind + " ") for x in steps) + 1
        line = intent.kind + " {{" + key + ("" if n == 1 else str(n)) + "}}"
    elif intent.kind == "open" and intent.text in sky.DATA["apps"].values():
        line = "open " + next(k for k, v in sky.DATA["apps"].items() if v == intent.text)
    elif sky.clean(text) in sky.DATA["keys"] or sky.clean(text) in ("scroll up", "scroll down"):
        line = sky.clean(text)
    else:
        s.sky_lesson = None
        return
    steps.append(line)
    s.sky_lesson = name, s.clock.now(), steps


async def run(s, brain, request):
    if not s.owner or s.mode != "drive" or s.target_app:
        raise InstantError("Use the local Mac app in whole-screen Drive.")
    raw = request.text
    path = Path(s.cfg.data_dir) / "opensky-workflows.json"
    try:
        data = read(path)
        if re.fullmatch(r"list workflows(?:,? please)?[.!?]?", raw, re.I):
            return ", ".join(sorted(data)) or "No saved workflows."
        if not request.typed and not re.match("run workflow ", raw, re.I):
            raise InstantError("Type workflow changes in Butterfall.")
        if raw.lower() == "cancel workflow":
            s.sky_lesson = None
            return "Draft discarded."
        if raw.lower() == "review workflow":
            if not s.sky_lesson or s.clock.now() - s.sky_lesson[1] > 300:
                raise InstantError("No current draft.")
            name, _, lines = s.sky_lesson
            compile_steps(lines)
            s.sky_lesson = None
            return "save workflow " + name + " " + json.dumps(lines)
        m = re.fullmatch(
            r"(save|delete|run|learn) workflow ([a-z][a-z0-9 -]{0,47}?)(?: (?:with (.+)|([\[{].*)))?", raw, re.I
        )
        if not m:
            raise InstantError("Check the workflow name and inputs.")
        op, words, single, argument = m.groups()
        name = "-".join(words.lower().split())
        if op.lower() in ("save", "learn"):
            if name in data:
                raise InstantError("That name is already in use.")
            if op.lower() == "learn":
                if single or argument:
                    raise InstantError("Enter a name only.")
                s.sky_lesson = (name, s.clock.now(), [])
                return "Learning typed shortcuts. Type review workflow when ready."
            lines = json.loads(argument or "null")
            compile_steps(lines)
            data[name] = lines
            write(path, data)
            s.sky_lesson = None
            return f"Saved workflow {name}."
        if name not in data:
            raise InstantError("No saved workflow with that name.")
        if op.lower() == "delete":
            if single or argument:
                raise InstantError("Enter a name only.")
            await controls.approve(s, f"Delete the local workflow {name}?")
            del data[name]
            write(path, data)
            return "Workflow deleted."
        steps = bind(data[name], single, argument)
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        raise InstantError("Check the local workflow file or input format.") from exc
    return await replay(s, brain, steps)
