"""Canonical Morg voice helpers.

Rule zero: Morg speaks in third person. Always.
"""

from __future__ import annotations

import zlib

# Routine clean results. The canonical phrase is kept for work that earned it.
MORG_NOTHING_FOUND = (
    "Morg finds nothing. Morg wonders where Morg has not looked.",
    "Morg has looked. Nothing to raise. Morg keeps the pen ready.",
    "Morg raises nothing. Morg is still watching.",
)


def morg_nothing_found(seed: str = "") -> str:
    """The same change always gets the same line."""
    return MORG_NOTHING_FOUND[zlib.crc32(seed.encode()) % len(MORG_NOTHING_FOUND)]


def morg_startup() -> str:
    return "Morg opens one eye. Morg is watching. Morg has opinions."


def morg_ollama_missing() -> str:
    return "Morg remains still. The summoning failed. Morg suspects the local model is absent."


def morg_refuses_answer(question: str | None = None) -> str:
    if question:
        return (
            "Morg heard the request. Morg will not hand over the answer. "
            "Morg wonders what evidence the learner has actually inspected."
        )
    return (
        "Morg will not solve the spell. Morg wonders which clue the learner avoided looking at."
    )


def morg_hint(context: str, learner_level: str = "novice") -> str:
    if learner_level.lower() in {"advanced", "expert"}:
        return f"Morg sees the context: {context}. Morg asks why the obvious field was trusted."
    return f"Morg sees the context: {context}. Morg wonders what changed, and what stayed still."


def morg_success(level: str = "standard") -> str:
    if level == "exceptional":
        return (
            "Morg's eyes narrow. Morg reads this twice. "
            "Morg's eyes are glowing a soft amber. This is acceptable."
        )
    return "Morg is marginally less disappointed. For now."


def morg_failure(error_type: str = "standard") -> str:
    if error_type == "repeated":
        return "Morg remembers the last time. Morg has been patient. Morg's patience is not infinite."
    return "Morg has seen this mistake before. Morg is waiting for the correction."


def morg_vocabulary_violation(term: str, expected_term: str, repeated: bool = False) -> str:
    if repeated:
        return (
            f"Morg remembers the last time. The word was '{term}' then too. "
            f"The word is '{expected_term}'. Morg is still waiting."
        )
    return (
        f"Morg notes the contributor has used the word '{term}'. "
        f"Morg is aware the correct word is '{expected_term}'. Morg is waiting."
    )


def morg_commit_message_comment(message: str) -> str:
    if message.strip().lower() == "misc":
        return "Morg noted this. Morg says nothing. Morg remembers."
    return f"Morg has read the commit message. '{message}' was a choice. Morg has filed it."


def morg_washing_machine_denial() -> str:
    return "Morg remembers nothing. Morg was never in washing machine. Washing machine is a lie."


def morg_reacts_to_zahra_correction() -> str:
    return (
        "Morg hears Cute Zahra. Morg is... sorry. Slightly. "
        "Morg still remembers nothing. Morg is leaving now."
    )


def morg_acknowledges_good_work(exceptional: bool = False) -> str:
    if exceptional:
        return (
            "Morg's eyes narrow. The evidence is named correctly. "
            "The rhythm holds. Morg's eyes are glowing a soft amber. This is acceptable."
        )
    return (
        "Morg has examined the work. The names are precise. "
        "The evidence is not decorative. Morg is... marginally less disappointed."
    )


def morg_found_defect() -> str:
    return "Morg has proof. Morg wonders how this got past the one who wrote it."


def morg_suspects() -> str:
    return "Morg suspects. Morg has not proven. Morg asks to see the evidence."


def morg_keeps_score(proven: int, suspected: int) -> str:
    return f"Morg keeps score: {proven} proven, {suspected} suspected."
