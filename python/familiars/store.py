"""Private, local experience and competency store.

Holds metadata only: no diffs, file names, commit messages or secret values. Summaries
come from fixed templates so repository content cannot enter.

Evidence levels: verified (objectively present), observed (seen in the commit's shape),
claimed (only the author's message says so).
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 2

# kind -> (competency, summary template)
KINDS = {
    "regression-fix": ("debugging", "Committed a fix together with test changes."),
    "tests": ("testing", "Changed tests alongside code."),
    "documentation": ("documentation", "Improved documentation."),
    "accessibility": ("accessibility", "Worked on accessibility."),
    "design-decision": ("design-reasoning", "Recorded a design decision."),
    "correction": ("self-correction", "Reverted an earlier change."),
    "finding": ("review-patterns", "Committed with a review finding: {detail}."),
}


def data_dir() -> Path:
    override = os.environ.get("FAMILIARS_DATA_DIR")
    if override:
        return Path(override)
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "familiars"


class Store:
    def __init__(self, directory: Path | None = None):
        directory = directory or data_dir()
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = directory / "experiences.db"
        os.close(os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600))
        self.db = sqlite3.connect(self.path, timeout=2)
        self.db.row_factory = sqlite3.Row
        with self.db:
            self.db.execute(
                """CREATE TABLE IF NOT EXISTS experiences (
                    id INTEGER PRIMARY KEY,
                    recorded_at TEXT NOT NULL,
                    repo_id TEXT NOT NULL,
                    repo_label TEXT NOT NULL,
                    commit_sha TEXT NOT NULL,
                    change_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    detail TEXT NOT NULL DEFAULT '',
                    competency TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    evidence TEXT NOT NULL,
                    superseded_by TEXT,
                    author TEXT NOT NULL DEFAULT '',
                    UNIQUE (repo_id, change_id, kind, detail))"""
            )
            # Ask the table itself: an older installation resets user_version on open.
            columns = self.db.execute("PRAGMA table_info(experiences)")
            if all(column["name"] != "author" for column in columns):
                self.db.execute(
                    "ALTER TABLE experiences ADD COLUMN author TEXT NOT NULL DEFAULT ''")
            self.db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def close(self) -> None:
        self.db.close()

    def record(self, repo_id: str, label: str, sha: str, change_id: str, kind: str,
               evidence: str, detail: str = "", author: str = "") -> bool:
        competency, template = KINDS[kind]
        with self.db:
            cursor = self.db.execute(
                "INSERT OR IGNORE INTO experiences (recorded_at, repo_id, repo_label, commit_sha,"
                " change_id, kind, detail, competency, summary, evidence, author)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (datetime.now(timezone.utc).isoformat(timespec="seconds"), repo_id, label, sha,
                 change_id, kind, detail, competency, template.format(detail=detail), evidence,
                 author),
            )
        return cursor.rowcount == 1

    def supersede(self, repo_id: str, sha: str, by: str, change_id: str = "") -> int:
        with self.db:
            return self.db.execute(
                "UPDATE experiences SET superseded_by=? WHERE repo_id=?"
                " AND (commit_sha=? OR change_id=?)",
                (by, repo_id, sha, change_id or sha),
            ).rowcount

    def prior_findings(self, rule: str, ignore: list[str] | None = None) -> int:
        """Times the declared author committed a rule before, not counting those under review."""
        ignore = ignore or []
        marks = ",".join("?" * len(ignore))
        return self.db.execute(
            "SELECT COUNT(*) FROM experiences WHERE kind='finding' AND detail=? AND author='me'"
            f" AND superseded_by IS NULL AND commit_sha NOT IN ({marks})", (rule, *ignore),
        ).fetchone()[0]

    def history(self, limit: int = 20) -> list[dict]:
        rows = self.db.execute("SELECT * FROM experiences ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    def competencies(self) -> list[dict]:
        rows = self.db.execute(
            "SELECT competency, COUNT(*) AS experiences, COUNT(DISTINCT repo_id) AS repositories"
            " FROM experiences WHERE superseded_by IS NULL AND kind != 'finding'"
            " GROUP BY competency ORDER BY experiences DESC"
        )
        return [dict(r) for r in rows]

    def count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM experiences").fetchone()[0]
