"""Git cannot say who wrote a change: no praise or history, but findings still show."""

# ruff: noqa: F811

from test_git_familiars import commit, fam, isolated, put, repo  # noqa: F401

from morg import voice


def test_clean_commit_earns_no_praise_or_memory_line(repo):
    fam(repo, "install-hooks")
    put(repo, "a.py", "x = 1\n")
    put(repo, "tests/test_a.py", "def test_a():\n    assert True\n")
    put(repo, "docs/a.md", "a\n")
    out = fam(repo, "review", "--staged", "--plain").stdout
    err = commit(repo, "fix: a").stderr
    for text in (out, err):
        assert "That matters" not in text and "amber" not in text
        assert "familiars remember" not in text


def test_repeated_finding_still_shows_without_history(repo):
    fam(repo, "install-hooks")
    for name in ("a.py", "b.py"):
        put(repo, name, "try:\n    pass\nexcept:\n    pass\n")
        err = commit(repo, f"chore: {name}").stderr
        assert "swallowed-error" in err
    assert voice.morg_failure("repeated") not in err
