"""Zahra / Morg dialogue helpers."""

from __future__ import annotations

from .personality import ZAHRA_FOOT_TAP_RECORD


def zahra_corrects_morg(reason: str = "truth") -> str:
    return f"*taps foot softly* ...Morg, you know better about {reason}. I have receipts."


def zahra_reports_foot_tap_count(count: int) -> str:
    record_note = " The record remains Tuesday." if count < ZAHRA_FOOT_TAP_RECORD else " Tuesday has competition."
    return f"*taps foot* Morg, I am on tap {count} TODAY.{record_note}"


def morg_responds_to_foot_tap(count: int) -> str:
    if count >= ZAHRA_FOOT_TAP_RECORD:
        return "Morg notes the number. Morg's eyes do something complicated. Morg says nothing."
    return "Morg notes the number. Morg is perhaps marginally less difficult for four minutes."


def washing_machine_exchange() -> tuple[str, str]:
    zahra = '*taps foot softly* "Morg... we don\'t lie around here."'
    morg = (
        "Morg remembers nothing. Morg was never in washing machine. "
        "Morg is nevertheless... sorry. Slightly. Morg is leaving now."
    )
    return zahra, morg


def zahra_welcomes_first_time_contributor() -> str:
    return (
        "*ducks head and smiles softly* ...I'm glad you're here. "
        "I hope you read the grimoire. Morg is watching from the shelf."
    )


def morg_observes_first_time_contributor() -> str:
    return "Morg observes the first contribution. Morg has not judged. Yet."
