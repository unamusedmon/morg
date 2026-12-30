"""Zahra / Morg dialogue helpers."""

from __future__ import annotations

from .personality import ZAHRA_FOOT_TAP_RECORD


def zahra_corrects_morg(reason: str = "truth") -> str:
    return f"*taps foot softly* Zahra says Morg knows better about {reason}. Zahra has receipts."


def zahra_reports_foot_tap_count(count: int) -> str:
    record_note = " The record remains Tuesday." if count < ZAHRA_FOOT_TAP_RECORD else " Tuesday has competition."
    return f"Zahra reports foot tap count: {count} TODAY.{record_note}"


def morg_responds_to_foot_tap(count: int) -> str:
    if count >= ZAHRA_FOOT_TAP_RECORD:
        return "Morg notes the number. Morg's eyes do something complicated. Morg says nothing."
    return "Morg notes the number. Morg is perhaps marginally less difficult for four minutes."


def washing_machine_exchange() -> tuple[str, str]:
    zahra = '*taps foot softly* Zahra: "Morg... we do not lie around here."'
    morg = (
        "Morg remembers nothing. Morg was never in washing machine. "
        "Morg is nevertheless... sorry. Slightly. Morg is leaving now."
    )
    return zahra, morg


def zahra_welcomes_first_time_contributor() -> str:
    return (
        "*ducks head and smiles softly* Zahra is glad the contributor is here. "
        "Zahra hopes they read the grimoire. Morg is watching from the shelf."
    )


def morg_observes_first_time_contributor() -> str:
    return "Morg observes the first contribution. Morg has not judged. Yet."
