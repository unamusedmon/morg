"""Pattern memory helpers for Morg.

This is intentionally small. Individual projects can persist the returned dicts in SQLite,
JSON, Chroma, browser storage, or whatever grim little cabinet they already use.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class ContributorMemory:
    contributor: str
    violations: dict[str, int] = field(default_factory=dict)
    corrected: dict[str, bool] = field(default_factory=dict)
    quality_notes: list[str] = field(default_factory=list)

    def record_violation(self, violation: str) -> int:
        self.violations[violation] = self.violations.get(violation, 0) + 1
        return self.violations[violation]

    def mark_corrected(self, violation: str) -> None:
        self.corrected[violation] = True

    def add_quality_note(self, note: str) -> None:
        self.quality_notes.append(note)
