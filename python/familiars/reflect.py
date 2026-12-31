"""Turn a completed commit into experiences. Re-running it records nothing new."""

from __future__ import annotations

import re

from . import checks, gitio
from .config import Config, author_declared
from .store import KINDS, Store


def reflect(rev: str, cfg: Config, cwd: str | None = None, store: Store | None = None) -> list[dict]:
    sha = gitio.resolve(rev, cwd)
    parents = gitio.git("rev-list", "--parents", "-n1", sha, cwd=cwd).split()[1:]
    if len(parents) > 1:
        return []  # a merge is not new work
    changes = gitio.commit_changes(sha, cwd)
    if not changes.files:
        return []
    message = gitio.commit_message(sha, cwd)
    subject = message.split("\n")[0].lower()
    repo_id, label = gitio.repo_identity(cwd)
    change_id = gitio.patch_id(sha, cwd)
    alive = [f for f in changes.files if f.status != "D"]
    tests = any(checks.is_test(f.path) for f in alive)
    code = any(checks.is_code(f.path) for f in alive)

    events: list[tuple[str, str, str]] = []  # kind, evidence, detail
    reverted = re.search(r"This reverts commit ([0-9a-f]{40})", message)
    if reverted:
        events.append(("correction", "observed", ""))
    else:
        if tests and code and re.match(r"(fix|bugfix)\b", subject):
            # Only the subject says it fixes anything.
            events.append(("regression-fix", "claimed", ""))
        elif tests and code:
            events.append(("tests", "observed", ""))
        if any(checks.is_doc(f.path) and f.added for f in alive):
            events.append(("documentation", "observed", ""))
        if re.search(r"accessib|a11y|screen reader", message, re.I):
            events.append(("accessibility", "claimed", ""))
        if any(re.search(r"(^|/)(adr|decisions)/", f.path, re.I) for f in alive):
            events.append(("design-decision", "observed", ""))
        for finding in checks.review(changes, cfg.exclude):
            if finding.severity != "note":
                events.append(("finding", finding.confidence, finding.rule))

    own_store = store is None
    store = store or Store()
    try:
        if reverted:
            target = reverted.group(1)
            # The patch id still finds it after an amend or rebase changed the sha.
            store.supersede(repo_id, target, sha, gitio.patch_id(target, cwd))
        recorded = []
        author = "me" if author_declared() else ""
        for kind, evidence, detail in dict.fromkeys(events):
            if store.record(repo_id, label, sha, change_id, kind, evidence, detail, author):
                recorded.append({
                    "kind": kind, "evidence": evidence, "competency": KINDS[kind][0],
                    "summary": KINDS[kind][1].format(detail=detail),
                })
        return recorded
    finally:
        if own_store:
            store.close()
