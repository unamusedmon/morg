"""Commit message suggestions. Printed only; nothing here writes to a commit."""

from __future__ import annotations

from morg import zahra_voice
from morg.voice import morg_found_defect, morg_nothing_found, morg_success, morg_suspects

from . import checks, llm
from .config import Config
from .gitio import Changes

VERBS = {"A": "add", "D": "remove"}


def technical_subject(changes: Changes) -> str:
    """Only what the file list proves; intent (feat, fix) is not guessed."""
    paths = changes.paths
    if all(checks.is_doc(p) for p in paths):
        kind = "docs"
    elif all(checks.is_test(p) for p in paths):
        kind = "test"
    else:
        kind = "chore"
    statuses = {f.status for f in changes.files}
    verb = VERBS.get(statuses.pop(), "update") if len(statuses) == 1 else "update"
    what = paths[0].rsplit("/", 1)[-1] if len(paths) == 1 else f"{len(paths)} files"
    return f"{kind}: {verb} {what}"


def _facts(changes: Changes) -> str:
    added = sum(len(f.added) for f in changes.files)
    removed = sum(len(f.removed) for f in changes.files)
    return f"{len(changes.files)} file(s), +{added} -{removed}"


def _morg_note(findings: list[checks.Finding], changes: Changes) -> str:
    own = [f for f in findings if f.lens == "morg" and f.severity != "note"]
    if any(f.confidence == "verified" for f in own):
        return morg_found_defect()
    if own:
        return morg_suspects()
    if checks.earned(changes) and all(f.severity == "note" for f in findings):
        return morg_success()
    return morg_nothing_found(changes.diff)


def compose(changes: Changes, cfg: Config, style: str, subject: str = "") -> tuple[str, str]:
    """Return (message, warning)."""
    warning = ""
    if not subject and cfg.llm.enabled:
        try:
            subject = llm.summarize(changes, cfg)
            warning = "subject written by the local model; check it against the diff"
        except llm.Unavailable as exc:
            warning = f"local model unavailable ({exc}); used the file list"
    subject = subject or technical_subject(changes)
    if checks.has_secret(subject):
        subject, warning = technical_subject(changes), "discarded a subject with a credential shape"
    if style == "standard":
        return subject, warning
    findings = checks.review(changes, cfg.exclude)
    note = _morg_note(findings, changes)
    morg = note if "morg" in cfg.characters else ""
    zahra = zahra_voice.zahra_comments_on_commit() if "zahra" in cfg.characters else ""
    facts = _facts(changes)
    if style == "annotated":
        parts = [subject, facts, "\n".join(filter(None, [morg, zahra]))]
    elif style == "morg":
        parts = [f"Morg notes: {subject}", f"Morg counts {facts}.", note]
    elif style == "zahra":
        parts = [subject, zahra_voice.zahra_comments_on_commit(), facts]
    else:  # duo
        parts = [subject, facts,
                 "\n".join(filter(None, [morg and f"Morg: {morg}", zahra and f"Zahra: {zahra}"]))]
    return "\n\n".join(p for p in parts if p), warning
