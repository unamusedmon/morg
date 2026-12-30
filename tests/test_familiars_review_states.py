"""Completed, skipped and failed reviews read differently."""

# ruff: noqa: F811

from familiars import checks, cli
from test_git_familiars import commit, fam, isolated, put, repo  # noqa: F401


def test_completed_and_skipped(repo, monkeypatch):
    fam(repo, "install-hooks")
    put(repo, "a.md", "a\n")
    assert "pre-commit completed" in commit(repo, "docs: a").stderr
    monkeypatch.setenv("FAMILIARS_SKIP", "1")
    put(repo, "b.md", "b\n")
    err = commit(repo, "docs: b").stderr
    assert "pre-commit SKIPPED" in err and "completed" not in err


def test_crash_partway_is_failed_and_does_not_block(repo, monkeypatch, capsys):
    def boom(*args):
        raise ValueError("secret detail")

    monkeypatch.chdir(repo)
    monkeypatch.setattr(checks, "review", boom)
    put(repo, "a.md", "a\n")
    assert cli.main(["git", "hook", "pre-commit"]) == 0
    err = capsys.readouterr().err
    assert "pre-commit FAILED (ValueError)" in err
    assert "completed" not in err and "secret detail" not in err
