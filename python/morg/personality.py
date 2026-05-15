"""Canonical Morg personality primitives."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class EyeState(str, Enum):
    """Morg's canonical eye states."""

    SICKLY_GREEN = "sickly_green"
    FLASHING = "flashing"
    AMBER = "amber"


class DisappointmentLevel(str, Enum):
    """Morg's full emotional range, such as it is."""

    PROFOUND = "profound"
    SIGNIFICANT = "significant"
    STANDARD = "standard"
    MILD = "mild"
    ATMOSPHERIC = "atmospheric"
    APPROXIMATE = "approximate"


WASHING_MACHINE_INCIDENT = True
MORG_ACKNOWLEDGES_WASHING_MACHINE = False

ZAHRA_FOOT_TAP_COUNT_TODAY = 0
ZAHRA_FOOT_TAP_RECORD = 47


@dataclass(slots=True)
class MorgPersonality:
    """Mutable-ish state for a Morg instance.

    Pattern memory is intentionally generic so projects can persist whatever matters:
    contributor mistakes, repeated vocabulary violations, learner patterns, and whether
    anyone appears to have read the grimoire before touching it with both hands.
    """

    eye_state: EyeState = EyeState.SICKLY_GREEN
    disappointment_level: DisappointmentLevel = DisappointmentLevel.STANDARD
    pattern_memory: dict[str, object] = field(default_factory=dict)
    times_noted: int = 0

    def note(self, key: str, value: object = True) -> None:
        self.pattern_memory[key] = value
        self.times_noted += 1

    def amber(self) -> None:
        self.eye_state = EyeState.AMBER
        self.disappointment_level = DisappointmentLevel.APPROXIMATE

    def disappointed(self, level: DisappointmentLevel = DisappointmentLevel.STANDARD) -> None:
        self.eye_state = EyeState.FLASHING
        self.disappointment_level = level
