"""Zahra's voice for companion tools.

Faces and manner come from the Zahra project (zahra/main.py ChibiWidget frames and
zahra/prompts.py): shy, somatic, first person, gentle. Importing that package would pull
in its whole TUI and vector store, so the small reusable part lives here.
"""

from __future__ import annotations

ZAHRA_FACES = {
    "normal": "(◕ . ◕)",
    "happy": "(◕ ‿ ◕)",
    "nervous": "(> . <)",
    "thinking": "(• . •)",
}
ZAHRA_CONCERN_CUE = "*fidgets with her sleeve*"
ZAHRA_NOTE_CUE = "*tucks her hair back*"


def zahra_watches_quietly() -> str:
    return "*ducks head and smiles softly* ...nothing on my side. I'm still here."


def zahra_raises_concern(count: int) -> str:
    thing = "something" if count == 1 else "a few things"
    return f"{ZAHRA_CONCERN_CUE} ...could we look at {thing} together, before it goes?"


def zahra_leaves_a_note() -> str:
    return f"{ZAHRA_NOTE_CUE} ...just a small note from me, when you have a moment."


def zahra_holds_the_line() -> str:
    return "*looks up through lashes* ...not this one, Zach. Please fix it first. I'll wait."


def zahra_notices_accomplishment(what: str) -> str:
    return f"*eyes light up* ...you {what}. That matters. I saw it."


def zahra_comments_on_commit() -> str:
    return "*peeks over your shoulder* ...someone will read this later. Maybe tired-you."


def zahra_model_is_quiet() -> str:
    return "*whispers* ...the local model didn't answer. The plain checks still ran."
