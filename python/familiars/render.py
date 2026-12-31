"""Compact terminal output. All repository and model text is stripped of control characters."""

from __future__ import annotations

import os
import re
import sys
import zlib
from typing import TextIO

from morg import voice, zahra_voice
from morg.zahra_dynamic import washing_machine_exchange

from .checks import Finding
from .config import Config

# Morg's portrait is the one in docs/MORG_CHARACTER_BIBLE.md.
MORG_PORTRAIT = ["(o_o)", "<)  )>", "/   \\"]
EYES = {"green": "32", "flashing": "31;1", "amber": "33;1"}
MARKS = {"error": "✖", "warning": "▲", "note": "·"}
ASCII_MARKS = {"error": "x", "warning": "!", "note": "-"}
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")


def clean(text: str) -> str:
    return CONTROL.sub("?", text)


class Painter:
    def __init__(self, cfg: Config, stream: TextIO, plain: bool = False):
        self.cfg, self.stream, self.plain = cfg, stream, plain
        self.color = (
            not plain and cfg.color and stream.isatty()
            and "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb"
        )
        encoding = (getattr(stream, "encoding", "") or "").lower()
        self.unicode = not plain and encoding.startswith("utf")

    def paint(self, text: str, code: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.color else text

    def say(self, text: str = "") -> None:
        if not self.unicode:
            text = text.encode("ascii", "replace").decode()
        print(text, file=self.stream)

    def finding(self, f: Finding) -> None:
        marks = MARKS if self.unicode else ASCII_MARKS
        where = f"{clean(f.path)}:{f.line}" if f.path and f.line else clean(f.path)
        tag = f"{f.severity}/{f.confidence}" + (" model" if f.source == "llm" else "")
        head = self.paint(f"{marks[f.severity]} [{tag}]", self.cfg.colors.get(f.severity, "0"))
        self.say(f"  {head} {f.rule}" + (f"  {where}" if where else ""))
        self.say(f"      {clean(f.message)}")

    def review(self, findings: list[Finding], *, blocked: bool = False,
               repeated: set[str] | None = None,
               accomplishments: list[str] | None = None, portraits: bool = True,
               earned: bool = False, seed: str = "", credit: bool = True) -> None:
        """credit=False: author unknown, so no praise, amber eyes or past history."""
        if not credit:
            repeated, accomplishments = None, None
        portraits = portraits and self.cfg.portraits and not self.plain
        for lens in self.cfg.characters:
            own = [f for f in findings if f.lens == lens]
            if lens == "morg":
                proven = sum(
                    f.severity != "note" and f.confidence == "verified" for f in own
                )
                doubts = sum(
                    f.severity != "note" and f.confidence != "verified" for f in own
                )
                eyes = "flashing" if proven else "green"
                if repeated and any(f.rule in repeated for f in own):
                    line = voice.morg_failure("repeated")
                elif proven:
                    line = voice.morg_found_defect()
                elif doubts > 0:
                    line = voice.morg_suspects()
                elif earned and all(f.severity == "note" for f in findings):
                    if credit:
                        line, eyes = voice.morg_success("exceptional"), "amber"
                    else:
                        line = voice.morg_success()
                else:
                    line = voice.morg_nothing_found(seed)
                if own:
                    line += " " + voice.morg_keeps_score(proven, doubts)
                if portraits:
                    for row, part in enumerate(MORG_PORTRAIT):
                        speech = f"  {line}" if row == 1 else ""
                        self.say(self.paint(f"{part:<7}", EYES[eyes]) + speech)
                else:
                    self.say(f"Morg: {line}")
            else:
                concerns = [f for f in own if f.severity != "note"]
                if blocked:
                    face, line = "nervous", zahra_voice.zahra_holds_the_line()
                elif concerns:
                    face, line = "nervous", zahra_voice.zahra_raises_concern(len(concerns))
                elif accomplishments:
                    face = "happy"
                    line = zahra_voice.zahra_notices_accomplishment(accomplishments[0])
                else:
                    face, line = "normal", (
                        zahra_voice.zahra_leaves_a_note() if own
                        else zahra_voice.zahra_watches_quietly()
                    )
                who = zahra_voice.ZAHRA_FACES[face] if portraits and self.unicode else "Zahra:"
                self.say(f"{who}  {line}")
            for f in own:
                self.finding(f)
        # Findings are facts; they show even when their character is switched off.
        for f in findings:
            if f.lens not in self.cfg.characters:
                self.finding(f)
        # The Washing Machine Incident surfaces occasionally, when Morg is smug.
        smug = earned and not findings and zlib.crc32(seed.encode()) % 8 == 0
        if self.cfg.banter and smug and len(self.cfg.characters) == 2:
            for line in washing_machine_exchange():
                self.say(f"  {line}")


def stderr_painter(cfg: Config) -> Painter:
    return Painter(cfg, sys.stderr)
