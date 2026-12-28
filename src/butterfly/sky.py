"""Opensky's exact local grammar adapted to Butterfly's desktop action gate.

The portable tables are built by scripts/import-opensky.cjs from the pinned
Opensky source. See OPENSKY-LICENSE.txt. No JS process runs at speech time.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from . import instant
from .act.keys import parse_combo

DATA = json.loads(Path(__file__).with_name("opensky.json").read_text(encoding="utf-8"))
EDITORS = {"textedit", "notes", "pages", "microsoft word", "keynote", "numbers", "coteditor", "obsidian", "bear"}
FOLDERS = {"downloads", "desktop", "pictures", "documents", "videos"}
BROWSER_CHORDS = {
    "primary+t",
    "ctrl+tab",
    "ctrl+shift+tab",
    "primary+9",
    "primary+shift+t",
    "primary+l",
    "primary+f",
    "primary+[",
    "primary+]",
}
FORMAT = {"primary+b", "primary+i", "primary+u"}
MODIFIERS = {"primary": "cmd", "ctrl": "control", "alt": "option", "meta": "cmd", "shift": "shift"}
TRAILING = "。.!！?？؟۔।።"
PREFIX = re.compile(
    r"^(?:(?:hey,?\s+)?(?:open\s*sky|butterfly)[,.!]?\s+)?(?:(?:please,?\s+)?(?:can|could)\s+you\s+)?(?:please,?\s+)?",
    re.I,
)


def normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).lower().replace("’", "'").split()).rstrip(TRAILING).strip()


def clean(text):
    return re.sub(r",? please$", "", PREFIX.sub("", normalize(text)))


def key(text):
    return re.sub("[\u064b-\u0652\u0640]", "", normalize(text))


WORDS = {key(phrase): intent for phrase, intent in DATA["commands"].items()}
STOPS = {normalize(p).removeprefix("¡") for p in DATA["stops"]}


def stop(text):
    return normalize(text).removeprefix("¡") in STOPS


def chord(raw):
    raw = re.sub(r"(?<=[a-z])-(?=[a-z0-9])", " ", raw.lower())
    raw = re.sub(r"\s*\+\s*", "+", raw.strip())
    aliases = DATA["aliases"]
    if "+" in raw:
        parts = raw.split("+")
    else:
        parts = []
        while " " in raw and len(parts) < 4:
            first, rest = raw.split(" ", 1)
            if aliases.get(first, first) not in MODIFIERS:
                break
            parts.append(first)
            raw = rest
        parts.append(raw)
    if not 1 <= len(parts) <= 5 or not all(parts):
        return None
    mods = [MODIFIERS.get(aliases.get(x, x)) for x in parts[:-1]]
    last = aliases.get(parts[-1], parts[-1])
    if None in mods or len(set(mods)) != len(mods) or last in MODIFIERS or last in ("next", "prior"):
        return None
    if not re.fullmatch(
        r"[a-z0-9,./=\[\]-]|space|enter|tab|escape|backspace|delete|home|end|left|right|up|down|pageup|pagedown", last
    ):
        return None
    last = {"enter": "return", "backspace": "delete", "delete": "forwarddelete"}.get(last, last)
    parsed = parse_combo("+".join([*mods, last]))
    return instant.Intent("press", keys=tuple(parsed)) if parsed else None


def shortcut(text, app, *, template=False):
    """App scope is checked again when executing a stored workflow."""
    if not isinstance(text, str) or len(text) > 500 or not text.replace(chr(0x200C), "").isprintable():
        return None
    phrase = clean(text)
    browser = instant.is_browser(app)
    editor = isinstance(app, str) and app.lower() in EDITORS
    if match := re.fullmatch(r"open (?:up )?(?:(?:my|the) )?([a-z ]+?)(?: (app|folder))?", phrase):
        name, kind = match.groups()
        if name in DATA["apps"] and not (kind == "app" and name in FOLDERS or kind == "folder" and name not in FOLDERS):
            return instant.Intent("open", text=DATA["apps"][name])
    if match := re.fullmatch(r"(?:go|switch) to (?:the )?((?:next|previous|last) tab)", phrase):
        phrase = match[1]
    combo = DATA["keys"].get(phrase)
    if match := re.fullmatch(r"(?:go to |switch to )?tab ([1-9])", phrase):
        if not (browser or template):
            return None
        combo = "primary+" + match[1]
    if combo:
        if not template:
            if combo in BROWSER_CHORDS and not browser:
                return None
            if combo in FORMAT and not editor:
                return None
            if combo in {"primary+0", "primary+=", "primary+-", "primary+up", "primary+down"} and not (
                browser or editor or app == "Preview"
            ):
                return None
            if (
                combo
                in {
                    "primary+left",
                    "primary+right",
                    "primary+shift+left",
                    "primary+shift+right",
                    "alt+shift+left",
                    "alt+shift+right",
                }
                and not editor
            ):
                return None
        return chord(combo)
    if m := re.fullmatch(r"press (?:the )?(left|right|up|down) arrow(?: key)?", phrase):
        return chord(m[1])
    if phrase.startswith("press "):
        raw = PREFIX.sub("", text.strip().lower())
        if raw.endswith(("+.", " .")):
            return chord(raw[6:])
        return chord(phrase[6:])
    if m := re.fullmatch(r"scroll (up|down) (a (?:little(?: bit)?|bit)(?: more)?|more|again|[0-9]{1,4})", phrase):
        amount = int(m[2]) if m[2].isdigit() else 200 if m[2].startswith("a ") else 600
        if 1 <= amount <= 3000:
            return instant.Intent("scroll", dy=amount if m[1] == "down" else -amount)
    if m := re.fullmatch(r"按下?向([左右上下])[键鍵]", phrase):
        return chord(dict(zip("左右上下", ["left", "right", "up", "down"]))[m[1]])
    if re.fullmatch(r"(?:打开|打開|开启|開啟) *(?:google +)?chrome", phrase):
        return instant.Intent("open", text="Google Chrome")
    meaning = WORDS.get(key(phrase))
    if meaning in ("calculator", "browser"):
        return instant.Intent("open", text=DATA["apps"][meaning])
    if meaning in ("up", "down"):
        return instant.Intent("scroll", dy=600 if meaning == "down" else -600)
    return None


# Keep corrections local and tightly scoped. Never rewrite a message, a
# recipient, an arbitrary file, or a clause in a longer request.
ADDRESS = re.compile(r"^(?:hey|hi|hello|okay|ok)[, ]+butter\s*fly\b[,.!? ]*", re.I)
APP_SPEECH = {
    "fender": "Finder",
    "find her": "Finder",
    "fine der": "Finder",
    "pre view": "Preview",
    "text edit": "TextEdit",
    "text editor": "TextEdit",
    "google crome": "Google Chrome",
    "safary": "Safari",
    "calculate er": "Calculator",
    "calcu later": "Calculator",
    "chat gpt": "ChatGPT",
    "chat g p t": "ChatGPT",
}
APP_NAMES = {k: v for k, v in DATA["apps"].items() if k not in FOLDERS}
APP_NAMES.update(
    {
        name.lower(): name
        for name in (
            "Preview",
            "Reminders",
            "Messages",
            "Photos",
            "ChatGPT",
            "Keynote",
            "Pages",
            "Numbers",
            "Maps",
            "FaceTime",
            "Firefox",
            "Visual Studio Code",
            "Terminal",
            "Clock",
        )
    }
)
APP_REQUEST = re.compile(
    r"(open|launch|switch to|go to|bring up|close|quit|exit) (?:the )?([\w][\w .&'-]{0,47}?)(?: app)?"
)


def address(text):
    # Short, standalone greetings sometimes lose their first vowel. Limit
    # these variants to the acknowledgement, never a combined action.
    if re.fullmatch(r"(?:hip|hay|hey|hi)[, ]+butter[ -]?(?:fly|flie|flies)", normalize(text)):
        return True, ""
    m = ADDRESS.match(text)
    return (True, text[m.end() :].strip()) if m else (False, text)


def correct_speech(text):
    m = APP_REQUEST.fullmatch(clean(text))
    if m and m[2] in APP_SPEECH:
        return f"{m[1].capitalize()} {APP_SPEECH[m[2]]}"
    return text


def app_request(text):
    m = APP_REQUEST.fullmatch(clean(text))
    if not m:
        return None
    verb, name = m.groups()
    if name in FOLDERS or name in (
        "app",
        "the app",
        "application",
        "window",
        "tab",
        "this",
        "it",
        "all",
        "all apps",
        "butterfly",
    ):
        return None
    if re.search(
        r"\b(?:then|and|or|except|without|after|before|but|my|this|that|current|other|every|all|window|tab|document|file)\b",
        name,
    ):
        return None
    if verb in ("close", "quit", "exit"):
        return ("close", APP_NAMES.get(name, name))
    if name in APP_NAMES:
        return ("open", APP_NAMES[name])
    return None


def preview_shortcut(text):
    """Exact Windows/Linux dry-run shortcuts, with native PC modifiers."""
    if not isinstance(text, str) or len(text) > 500 or not text.isprintable():
        return None
    phrase = clean(text)
    if nav := instant.browser_navigation(phrase, "windows"):
        return nav
    if combo := DATA["pcKeys"].get(phrase):
        return chord(combo)
    if m := re.fullmatch(r"(?:go to |switch to )?tab ([1-9])", phrase):
        return chord("ctrl+" + m[1])
    if re.fullmatch(r"press primary[+ ](?:shift[+ ])?[a-z0-9]", phrase):
        return chord(phrase[6:].replace("primary", "ctrl", 1))
    return None
