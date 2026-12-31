"""Blind spots in review, silent degradation, and what a declared author earns."""

# ruff: noqa: F811

import io
import json
import sqlite3

from familiars import cli
from familiars.checks import is_sensitive
from familiars.config import Config
from familiars.store import Store
from morg import voice
from test_git_familiars import (  # noqa: F401
    FAKE_TOKEN,
    commit,
    configure,
    fam,
    isolated,
    put,
    repo,
    review,
    sh,
)


def rules(repo):
    return [f["rule"] for f in review(repo)["findings"]]


def test_gitattributes_cannot_hide_lines(repo):
    put(repo, ".gitattributes", "*.py -diff\n*.cfg binary\n")
    put(repo, "a.py", f"breakpoint()\nx = '{FAKE_TOKEN}'\n")
    put(repo, "b.cfg", f"{FAKE_TOKEN}\n")
    found = [(f["rule"], f["path"]) for f in review(repo)["findings"]]
    assert {("secret", "a.py"), ("secret", "b.cfg"), ("debug-leftover", "a.py")} <= set(found)


def test_binary_content_is_searched_for_credentials_only(repo):
    put(repo, "a.bin", f"\0\n<<<<<<< x\n{FAKE_TOKEN}\n")
    assert rules(repo) == ["secret"]
    assert "+0 -0" in fam(repo, "message", "--style", "duo").stdout


def test_credential_source_is_not_a_credential_store():
    assert not any(map(is_sensitive, ["src/credentials.py", "docs/credentials.md"]))
    assert all(map(is_sensitive, [
        "credentials", "a/credentials.json", "credentials.txt", "credentials.sh"]))


def test_config_problems_are_said_out_loud(repo, tmp_path):
    fam(repo, "install-hooks")
    configure(tmp_path, 'mode = "gate"\nbroken = [\n')
    put(repo, "a.md", "a\n")
    err = commit(repo, "docs: a").stderr
    assert "could not read" in err and "(mode is advisory)" in err
    configure(tmp_path, 'gate_rule = ["secret"]\n[llm]\nmode = "gate"\n')
    out = fam(repo, "review", "--staged", "--json").stderr
    assert "'gate_rule'" in out and "'llm.mode'" in out


def test_silent_except_across_lines(repo):
    put(repo, "a.py", "try:\n    f()\nexcept Exception:\n    pass\n"
                      "try:\n    f()\nexcept OSError:\n    ...\n"
                      "try:\n    f()\nexcept ValueError:\n    log()\n"
                      "try:\n    f()\nexcept: pass\n")
    found = [f["line"] for f in review(repo)["findings"] if f["rule"] == "swallowed-error"]
    assert found == [3, 7, 15]


def test_handling_replaced_by_pass(repo):
    put(repo, "a.py", "try:\n    f()\nexcept OSError:\n    log()\n")
    commit(repo, "chore: a")
    put(repo, "a.py", "try:\n    f()\nexcept OSError:\n    pass\n")
    assert rules(repo) == ["swallowed-error"]


def test_deleting_tests_is_not_testing(repo):
    put(repo, "tests/test_a.py", "def test_a():\n    assert True\n")
    commit(repo, "test: a")
    sh("git", "rm", "-q", "tests/test_a.py", cwd=repo)
    put(repo, "a.py", "x = 1\n" * 20)
    found = rules(repo)
    assert "untested-change" in found and "removed-test" in found


def test_moved_test_is_not_removed_but_dropped_one_is(repo):
    body = "def test_a():\n    assert True\n\n\ndef test_b():\n    assert True\n"
    put(repo, "tests/test_a.py", body)
    commit(repo, "test: a")
    sh("git", "mv", "tests/test_a.py", "tests/test_moved.py", cwd=repo)
    assert "removed-test" not in rules(repo)
    put(repo, "tests/test_moved.py", "def test_a():\n    assert True\n")
    assert "removed-test" in rules(repo)


def test_skipping_is_flagged_and_is_not_removal(repo):
    put(repo, "a.test.js", "it('a', f)\n")
    commit(repo, "test: a")
    put(repo, "a.test.js", "it.skip('a', f)\n")
    put(repo, "tests/test_b.py", "@pytest.mark.skip\ndef test_b():\n    pass\n")
    found = rules(repo)
    assert found.count("skipped-test") == 2 and "removed-test" not in found


def test_capped_push_says_it_is_partial(repo, tmp_path, monkeypatch, capsys):
    for name in "abc":
        put(repo, f"{name}.md", f"{name}\n")
        commit(repo, f"docs: {name}")
    head = sh("git", "rev-parse", "HEAD", cwd=repo).stdout.strip()
    monkeypatch.chdir(repo)
    monkeypatch.setattr(cli, "MAX_PUSH_COMMITS", 2)
    refs = f"refs/heads/main {head} refs/heads/main {'0' * 40}\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(refs))
    cli.run_hook("pre-push", ["origin"], Config())
    assert "pre-push PARTIAL, only 2 commits" in capsys.readouterr().err


def declared(repo, monkeypatch, name, text):
    monkeypatch.setenv("FAMILIARS_AUTHOR", "me")
    put(repo, name, text)
    err = commit(repo, f"chore: {name}").stderr
    monkeypatch.delenv("FAMILIARS_AUTHOR")
    return err


def test_declared_author_earns_amber(repo, monkeypatch):
    fam(repo, "install-hooks")
    put(repo, "tests/test_a.py", "def test_a():\n    assert True\n")
    err = declared(repo, monkeypatch, "a.py", "x = 1\n")
    assert voice.morg_success("exceptional") in err and "That matters" in err


def test_only_declared_findings_count_against_the_author(repo, monkeypatch):
    fam(repo, "install-hooks")
    bad = "try:\n    f()\nexcept:\n    g()\n"
    put(repo, "a.py", bad)
    commit(repo, "chore: someone else")
    assert voice.morg_failure("repeated") not in declared(repo, monkeypatch, "b.py", bad)
    assert voice.morg_failure("repeated") in declared(repo, monkeypatch, "c.py", bad)
    history = json.loads(fam(repo, "history", "--json").stdout)["experiences"]
    assert sorted(row["author"] for row in history) == ["", "me", "me"]


def test_memory_from_before_authorship_is_kept_and_not_counted(tmp_path):
    db = sqlite3.connect(tmp_path / "experiences.db")
    db.execute(
        "CREATE TABLE experiences (id INTEGER PRIMARY KEY, recorded_at TEXT NOT NULL,"
        " repo_id TEXT NOT NULL, repo_label TEXT NOT NULL, commit_sha TEXT NOT NULL,"
        " change_id TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',"
        " competency TEXT NOT NULL, summary TEXT NOT NULL, evidence TEXT NOT NULL,"
        " superseded_by TEXT, UNIQUE (repo_id, change_id, kind, detail))")
    db.execute("INSERT INTO experiences VALUES (1,'d','r','r','s','c','finding','todo','x','y',"
               "'suspected',NULL)")
    db.execute("PRAGMA user_version = 1")
    db.commit()
    db.close()
    store = Store(tmp_path)
    assert store.count() == 1 and store.prior_findings("todo") == 0
    store.close()


def test_canonical_phrase_is_earned(repo):
    put(repo, "a.py", "x = 1\n")
    plain = fam(repo, "review", "--staged", "--plain").stdout
    assert voice.morg_success() not in plain
    assert any(line in plain for line in voice.MORG_NOTHING_FOUND)
    put(repo, "tests/test_a.py", "def test_a():\n    assert True\n")
    assert voice.morg_success() in fam(repo, "review", "--staged", "--plain").stdout


def test_pdb_from_import_is_flagged(repo):
    put(repo, "a.py", "from pdb import set_trace\n")
    assert "debug-leftover" in rules(repo)


def test_html_accessibility_rules_are_case_insensitive(repo):
    put(repo, "a.html", '<IMG SRC="a.png">\n')
    assert "missing-alt" in rules(repo)


def test_css_accessibility_rules_are_case_insensitive(repo):
    put(repo, "a.css", ".button { OUTLINE: NONE; }\n")
    assert "focus-hidden" in rules(repo)
