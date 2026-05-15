"""Canonical Morg familiar package."""

from .personality import (
    DisappointmentLevel,
    EyeState,
    MorgPersonality,
    MORG_ACKNOWLEDGES_WASHING_MACHINE,
    WASHING_MACHINE_INCIDENT,
    ZAHRA_FOOT_TAP_RECORD,
)
from .voice import (
    morg_acknowledges_good_work,
    morg_failure,
    morg_hint,
    morg_ollama_missing,
    morg_refuses_answer,
    morg_startup,
    morg_success,
    morg_washing_machine_denial,
)

__all__ = [
    "DisappointmentLevel",
    "EyeState",
    "MorgPersonality",
    "MORG_ACKNOWLEDGES_WASHING_MACHINE",
    "WASHING_MACHINE_INCIDENT",
    "ZAHRA_FOOT_TAP_RECORD",
    "morg_acknowledges_good_work",
    "morg_failure",
    "morg_hint",
    "morg_ollama_missing",
    "morg_refuses_answer",
    "morg_startup",
    "morg_success",
    "morg_washing_machine_denial",
]
