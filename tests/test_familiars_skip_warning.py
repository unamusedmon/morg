"""A hook that cannot run says so, and still lets the commit through."""

# ruff: noqa: F811

import shlex
import sys

import pytest
from test_git_familiars import commit, fam, isolated, put, repo  # noqa: F401


@pytest.mark.parametrize(("old", "new", "expected"), [
    (shlex.quote(sys.executable), "/nonexistent/python", "Python not found"),
    ("from familiars.cli", "from gone.cli", "could not run"),
])
def test_skipped_review_warns_and_fails_open(repo, old, new, expected):
    fam(repo, "install-hooks")
    hook = repo / ".git/hooks/pre-commit"
    hook.write_text(hook.read_text().replace(old, new))
    put(repo, "a.md", "a\n")
    err = commit(repo, "docs: a").stderr
    state = "FAILED" if expected == "could not run" else "SKIPPED"
    assert f"pre-commit {state}" in err and expected in err


def test_healthy_hook_does_not_warn(repo):
    fam(repo, "install-hooks")
    put(repo, "a.md", "a\n")
    assert "SKIPPED" not in commit(repo, "docs: a").stderr
