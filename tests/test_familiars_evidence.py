"""Evidence, memory and voice: what the familiars may claim."""

# ruff: noqa: F811

import io

import pytest
from familiars import checks, llm
from familiars.config import Config
from familiars.reflect import reflect
from familiars.render import Painter
from familiars.store import Store
from test_git_familiars import commit, isolated, put, repo, sh  # noqa: F401


def finding(rule, lens, severity, confidence):
    return checks.Finding(rule, lens, severity, confidence, "?")


def spoken(findings, **kwargs):
    out = io.StringIO()
    Painter(Config(), out, plain=True).review(findings, **kwargs)
    return out.getvalue()


def test_fix_is_only_claimed_by_the_subject(repo):
    put(repo, "a.py", "x = 1\n")
    put(repo, "tests/test_a.py", "def test_a():\n    pass\n")
    commit(repo, "fix: x")
    assert reflect("HEAD", Config(), str(repo))[0]["evidence"] == "claimed"


def test_revert_after_amend_supersedes(repo, tmp_path):
    store = Store(tmp_path / "data")
    put(repo, "a.md", "a\n")
    commit(repo, "docs: a")
    reflect("HEAD", Config(), str(repo), store)
    sh("git", "commit", "--amend", "-m", "docs: a, again", cwd=repo)
    reflect("HEAD", Config(), str(repo), store)
    sh("git", "revert", "--no-edit", "HEAD", cwd=repo)
    reflect("HEAD", Config(), str(repo), store)
    old = [r for r in store.history() if r["kind"] == "documentation"]
    assert old and all(r["superseded_by"] for r in old)


def test_no_amber_while_anything_is_open():
    assert "amber" not in spoken(
        [finding("missing-alt", "zahra", "warning", "suspected")], earned=True)


@pytest.mark.parametrize("text", ["I'd ship it, says Morg.", "Morg: I'll fix it.", "My view. Morg."])
def test_first_person_morg_is_refused(text):
    assert not llm.keeps_canon("morg", text)


def test_io_is_not_first_person():
    assert llm.keeps_canon("morg", "Morg asks where the I/O error goes.")
