"""Allow one verified foreground switch during a local hands-free request."""

import asyncio
import re
from dataclasses import dataclass

from .. import sky
from ..audio.stt import make_stt, voice_stays_local
from ..audio.utterance import clean_transcript, heard_speech
from . import calculator, sky_controls

# A full imperative and the beginning of another are required. In particular
# "open Finder" on its own could still become "open Finder preferences".
_FIRST = re.compile(
    r"^(?:open|launch|switch to) (?:the )?(calculator|text ?edit|finder|preview)(?: app)?"
    r",? (?:and then|then|and) (open|launch|switch to|calculate|compute)\b(.*)$"
)
_NAMES = {"calculator": "Calculator", "textedit": "TextEdit", "finder": "Finder", "preview": "Preview"}


def prefix(text):
    if len(text) > 240 or not text.isprintable():
        return None
    m = _FIRST.match(sky.clean(text))
    if not m or re.search(
        r"\b(no|not|never|stop|cancel|instead|except|unless|if|before|after|wait|actually|but)\b", m[3]
    ):
        return None
    name = _NAMES[m[1].replace(" ", "")]
    if m[2] in ("calculate", "compute") and name != "Calculator":
        return None
    return name, m[2]


def remainder(text, first, capabilities):
    """Reconcile the final recognition. Never replay the first switch or
    route changed, incomplete or unrestricted tails to the general planner."""
    if prefix(text) != first:
        return None
    name, verb = first
    if verb in ("calculate", "compute"):
        match = _FIRST.match(sky.clean(text))
        task = verb + match[3]
        if {"calculator.keys", "ax.query"}.issubset(capabilities) and calculator.match(task):
            return task
        return None
    sequence = sky_controls.app_sequence(text)
    if sequence and sequence.names[0] == name and all(n in _NAMES.values() for n in sequence.names):
        return " then ".join("Open " + n for n in sequence.names[1:])
    return None


def eligible(s):
    return (
        s.owner
        and not s.local
        and s.platform == "macos"
        and s.consent
        and s.mode == "drive"
        and not s.target_app
        and s.capture_mode == "screen"
        and not s.live
        and not s.standby
        and not s.sky_lesson
        and not s.routines
        and not s.turn_busy()
        and not s.guard_tripped()
        and not s.frame_hold()
        and s.ring.newest() is not None
        and (s.fresh_after is None or s.ring.newest().t > s.fresh_after)
        and s.status in ("Listening", "Paused")
        and not s.followups
        and not s.voice_clips
        and (not s.transcription or s.transcription.done())
        and {"audio.cancel", "audio.clauses"} <= s.capabilities
        and s.cfg.stt == "parakeet:v3"
        and voice_stays_local(s.cfg)
    )


@dataclass
class Switch:
    epoch: int
    candidate: tuple[str, str] | None = None
    launched: tuple[str, str] | None = None
    pending: asyncio.Task | None = None
    next_size: int = 30 * 1920  # 1.2 s, 24 kHz mono PCM16

    def cancel(self):
        if self.pending and not self.pending.done():
            self.pending.cancel()

    def feed(self, s):
        size = len(s.audio)
        if self.launched or size < self.next_size or size > 48000 * 5 or (self.pending and not self.pending.done()):
            return
        self.next_size = size + 9 * 1920
        if self.epoch == s.voice_epoch and eligible(s):
            self.pending = asyncio.create_task(self.read(s, bytes(s.audio)))

    async def read(self, s, pcm):
        if not heard_speech(pcm, 24000):
            return
        try:
            # Never use the speech fallback or a remote provider for a partial.
            text = await make_stt("parakeet:v3", s.cfg).transcribe(pcm, 24000)
            current = prefix(clean_transcript(text))
        except Exception:
            self.candidate = None
            return  # normal recognition still runs at the endpoint
        if s.switch is not self or self.epoch != s.voice_epoch or not eligible(s):
            return
        if not current or self.candidate != current:
            self.candidate = current
            return
        # One synchronous turn reservation, same gate, focus check and
        # cancellation as a completed app sequence. No typing or clicks.
        self.launched = current
        name = current[0]
        s.request_pointer = None
        s.start_instant("Open " + name, sky_controls.AppSequence((name,)), user=True)
        s.voice_turn = s.current
