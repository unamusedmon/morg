"""Each familiar speaks for its own findings, and memory does not accuse falsely."""

import io
import subprocess

from familiars import cli
from familiars.checks import Finding
from familiars.config import Config
from familiars.render import Painter
from familiars.store import Store
from morg import voice, zahra_voice


def shown(findings, **kwargs):
    stream = io.StringIO()
    Painter(Config(), stream, plain=True).review(findings, **kwargs)
    return stream.getvalue().splitlines()


def finding(rule, lens, severity="warning"):
    return Finding(rule, lens, severity, "suspected", "?")


def test_zahra_note_is_not_announced_as_nothing():
    lines = shown([finding("undocumented", "zahra", "note")])
    assert not any("nothing on my side" in line for line in lines)


def test_repeat_belongs_to_the_familiar_that_raised_it():
    lines = shown([finding("missing-alt", "zahra")], repeated={"missing-alt"})
    assert not any(voice.morg_failure("repeated") in line for line in lines)
    lines = shown([finding("swallowed-error", "morg")], repeated={"swallowed-error"})
    assert any(voice.morg_failure("repeated") in line for line in lines)


def test_a_commit_is_not_its_own_history(tmp_path, monkeypatch):
    monkeypatch.setenv("FAMILIARS_DATA_DIR", str(tmp_path))
    store = Store()
    store.record("repo", "repo", "abc", "change", "finding", "suspected", "swallowed-error", "me")
    store.close()
    found = [finding("swallowed-error", "morg")]
    assert cli.repeated(found) == {"swallowed-error"}
    assert cli.repeated(found, ["abc"]) == set()


def test_commit_message_findings_are_voiced_by_their_owner(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FAMILIARS_CONFIG", str(tmp_path / "none.toml"))
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    monkeypatch.chdir(tmp_path)
    message = tmp_path / "MSG"
    message.write_text("docs: " + "a" * 80 + "\n")  # only Zahra's long-subject note
    cli.run_hook("commit-msg", [str(message)], Config())
    err = capsys.readouterr().err
    assert "Morg has read" not in err
    assert zahra_voice.zahra_leaves_a_note() in err


def test_morg_notes_are_not_defects_in_voice_or_score():
    note = Finding("todo", "morg", "note", "verified", "?")
    lines = shown([note])
    assert not any(voice.morg_found_defect() in line for line in lines)
    assert any(voice.morg_keeps_score(0, 0) in line for line in lines)


def test_morg_score_excludes_verified_notes():
    findings = [
        Finding("syntax-error", "morg", "error", "verified", "?"),
        Finding("todo", "morg", "note", "verified", "?"),
    ]
    lines = shown(findings)
    assert any(voice.morg_keeps_score(1, 0) in line for line in lines)
    assert not any("2 proven" in line for line in lines)


def test_zahra_concern_count_excludes_notes():
    findings = [
        finding("missing-alt", "zahra"),
        finding("undocumented", "zahra", "note"),
        finding("large-change", "zahra", "note"),
    ]
    lines = shown(findings)
    assert any(zahra_voice.zahra_raises_concern(1) in line for line in lines)
    assert not any(zahra_voice.zahra_raises_concern(3) in line for line in lines)
