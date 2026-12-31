"""Git familiar tests. Every test runs with a throwaway HOME, config and data directory."""

import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from familiars import llm
from familiars.config import LLM, load
from familiars.render import MORG_PORTRAIT

SOURCE = str(Path(__file__).resolve().parent.parent / "python")
# Built at runtime so this file never contains a credential-shaped literal.
FAKE_TOKEN = "ghp_" + "a1B2" * 9


def sh(*args, cwd, check=True, stdin=None):
    proc = subprocess.run(args, cwd=cwd, capture_output=True, text=True, input=stdin, timeout=60)
    if check and proc.returncode:
        raise AssertionError(f"{args}: {proc.stdout}{proc.stderr}")
    return proc


def fam(repo, *args, check=True):
    return sh(sys.executable, "-m", "familiars", "git", *args, cwd=repo, check=check)


def put(repo, path, text):
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    sh("git", "add", "--", path, cwd=repo)


def commit(repo, message, check=True):
    return sh("git", "commit", "-m", message, cwd=repo, check=check)


def make_repo(path):
    path.mkdir()
    sh("git", "init", "-q", "-b", "main", cwd=path)
    put(path, "README.md", f"# {path.name}\n")
    commit(path, "docs: start")
    return path


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for key in list(os.environ):
        if key.startswith(("GIT_", "FAMILIARS_", "XDG_")):
            monkeypatch.delenv(key)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PYTHONPATH", SOURCE)
    monkeypatch.setenv("FAMILIARS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("FAMILIARS_CONFIG", str(tmp_path / "config.toml"))
    sh("git", "config", "--global", "user.name", "t", cwd=home)
    sh("git", "config", "--global", "user.email", "t@example.invalid", cwd=home)


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path / "repo")


def configure(tmp_path, text):
    (tmp_path / "config.toml").write_text(text)


def rows(tmp_path):
    db = sqlite3.connect(tmp_path / "data" / "experiences.db")
    return db.execute("SELECT kind, detail, superseded_by FROM experiences").fetchall()


def review(repo):
    return json.loads(fam(repo, "review", "--staged", "--json", check=False).stdout)


def review_range(repo, base, head):
    return json.loads(fam(
        repo, "review", "--range", base, head, "--json", check=False).stdout)


def test_install_preserves_and_restores_existing_hook(repo):
    hook = repo / ".git/hooks/pre-commit"
    original = "#!/bin/sh\necho theirs >> ran.log\n"
    hook.write_text(original)
    hook.chmod(0o755)
    fam(repo, "install-hooks")
    fam(repo, "install-hooks")  # idempotent: must not back up its own wrapper
    put(repo, "a.md", "a\n")
    result = commit(repo, "docs: add a")
    assert (repo / "ran.log").read_text() == "theirs\n"
    assert "nothing to raise" in result.stderr
    fam(repo, "uninstall-hooks")
    assert hook.read_text() == original
    assert not (repo / ".git/hooks/commit-msg").exists()


def test_failing_existing_hook_still_blocks(repo):
    hook = repo / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexit 3\n")
    hook.chmod(0o755)
    fam(repo, "install-hooks")
    put(repo, "a.md", "a\n")
    assert commit(repo, "docs: add a", check=False).returncode != 0


def test_refuses_tracked_hooks_directory(repo):
    sh("git", "config", "core.hooksPath", ".husky", cwd=repo)
    assert fam(repo, "install-hooks", check=False).returncode == 2
    assert not (repo / ".husky").exists()


def test_global_hooks_forward_and_restore(repo, tmp_path):
    old = tmp_path / "old-hooks"
    old.mkdir()
    (old / "post-checkout").write_text("#!/bin/sh\necho old >> old.log\n")
    (old / "post-checkout").chmod(0o755)
    sh("git", "config", "--global", "core.hooksPath", str(old), cwd=repo)
    fam(repo, "install-hooks", "--global")
    fam(repo, "install-hooks", "--global")
    sh("git", "checkout", "-q", "-b", "other", cwd=repo)
    assert (repo / "old.log").read_text() == "old\n"
    fam(repo, "uninstall-hooks", "--global")
    got = sh("git", "config", "--global", "core.hooksPath", cwd=repo).stdout.strip()
    assert got == str(old)


def test_global_plus_repo_install_reviews_once(repo):
    fam(repo, "install-hooks")
    fam(repo, "install-hooks", "--global")
    put(repo, "a.md", "a\n")
    assert commit(repo, "docs: add a").stderr.count("nothing to raise") == 1


def test_review_reads_the_index_not_the_working_tree(repo):
    put(repo, "a.py", "def f(:\n")
    (repo / "a.py").write_text("def f():\n    pass\n")
    before = sh("git", "diff", "--cached", cwd=repo).stdout
    assert "syntax-error" in [f["rule"] for f in review(repo)["findings"]]
    assert sh("git", "diff", "--cached", cwd=repo).stdout == before


def test_review_from_subdirectory(repo):
    put(repo, "sub/a.py", "breakpoint()\n")
    assert "debug-leftover" in [f["rule"] for f in review(repo / "sub")["findings"]]


def test_range_review_reads_the_committed_head_not_the_index_or_worktree(repo):
    put(repo, "a.py", "breakpoint()\n")
    commit(repo, "feat: add a")
    base = sh("git", "rev-parse", "HEAD~1", cwd=repo).stdout.strip()
    head = sh("git", "rev-parse", "HEAD", cwd=repo).stdout.strip()
    (repo / "a.py").write_text("def f():\n    pass\n")
    put(repo, "staged.py", "eval('2 + 2')\n")

    result = review_range(repo, base, head)

    assert result["files"] == 1
    rules = [f["rule"] for f in result["findings"]]
    assert "debug-leftover" in rules
    assert "shell-or-eval" not in rules
    debug = next(f for f in result["findings"] if f["rule"] == "debug-leftover")
    assert debug["path"] == "a.py"


def test_range_review_starts_at_the_merge_base(repo):
    sh("git", "checkout", "-q", "-b", "feature", cwd=repo)
    put(repo, "feature.md", "feature\n")
    commit(repo, "docs: add feature")
    head = sh("git", "rev-parse", "HEAD", cwd=repo).stdout.strip()
    sh("git", "checkout", "-q", "main", cwd=repo)
    put(repo, "main.md", "main\n")
    commit(repo, "docs: advance main")
    base = sh("git", "rev-parse", "HEAD", cwd=repo).stdout.strip()
    sh("git", "checkout", "-q", "feature", cwd=repo)

    result = review_range(repo, base, head)

    assert result["files"] == 1
    assert result["findings"] == []


def test_empty_range_is_not_reported_as_nothing_staged(repo):
    ranged = fam(repo, "review", "--range", "HEAD", "HEAD", "--plain")
    assert ranged.stdout == "No changes in range.\n"
    assert fam(repo, "review", "--staged", "--plain").stdout == "Nothing is staged.\n"


def test_exclude_covers_change_level_findings_but_not_secrets(repo, tmp_path):
    configure(tmp_path, 'exclude = ["vendor/*"]\n')
    body = "".join(f"x{i} = {i}\n" for i in range(401))
    put(repo, "vendor/lib.py", f'{body}key = "{FAKE_TOKEN}"\n')
    assert [f["rule"] for f in review(repo)["findings"]] == ["secret"]
    put(repo, "app.py", body)
    rules = {f["rule"] for f in review(repo)["findings"]}
    assert rules == {"secret", "untested-change", "large-change", "undocumented"}


def test_advisory_never_blocks_but_gate_does(repo, tmp_path):
    fam(repo, "install-hooks")
    put(repo, "a.py", "def f(:\n")
    commit(repo, "chore: broken")
    configure(tmp_path, 'mode = "gate"\n')
    put(repo, "b.py", "def f(:\n")
    result = commit(repo, "chore: broken again", check=False)
    assert result.returncode != 0 and "quality gate" in result.stderr


def test_suspicions_never_gate(repo, tmp_path):
    configure(tmp_path, 'mode = "gate"\ngate_rules = ["debug-leftover"]\n')
    put(repo, "a.py", "breakpoint()\n")
    assert review(repo)["blocked"] is False


def test_manual_mode_hooks_are_silent(repo, tmp_path):
    configure(tmp_path, 'mode = "manual"\n')
    fam(repo, "install-hooks")
    put(repo, "a.py", "def f(:\n")
    result = commit(repo, "misc")
    assert "Morg" not in result.stderr and not (tmp_path / "data/experiences.db").exists()


def test_commit_message_is_judged_not_rewritten(repo):
    fam(repo, "install-hooks")
    put(repo, "a.py", "x = 1\n")
    result = commit(repo, "add tests")
    assert "unsupported-claim" in result.stderr
    assert sh("git", "log", "-1", "--format=%B", cwd=repo).stdout.strip() == "add tests"


@pytest.mark.parametrize("style", ["standard", "annotated", "morg", "zahra", "duo"])
def test_message_styles_keep_the_subject_and_commit_nothing(repo, style):
    put(repo, "a.py", "x = 1\n")
    head = sh("git", "rev-parse", "HEAD", cwd=repo).stdout
    out = fam(repo, "message", "--style", style, "--subject", "feat: add x").stdout
    assert "feat: add x" in out.splitlines()[0]
    assert sh("git", "rev-parse", "HEAD", cwd=repo).stdout == head


def test_secrets_never_reach_output_model_or_memory(repo, tmp_path):
    fam(repo, "install-hooks")
    put(repo, "conf.py", f'TOKEN = "{FAKE_TOKEN}"\n')
    put(repo, ".env", "PLAIN=hunter2hunter2\n")
    put(repo, "ok.py", "y = 2\n")
    shown = fam(repo, "review", "--staged", "--json", check=False).stdout
    assert '"secret"' in shown and FAKE_TOKEN not in shown
    sys.path.insert(0, SOURCE)
    from familiars import gitio

    sent = llm.safe_diff(gitio.staged(str(repo)), load(str(repo)))
    assert "ok.py" in sent and FAKE_TOKEN not in sent and "hunter2" not in sent
    result = commit(repo, f"chore: {FAKE_TOKEN}")
    assert FAKE_TOKEN not in result.stderr
    stored = (tmp_path / "data/experiences.db").read_bytes()
    for private in (FAKE_TOKEN, "hunter2", "conf.py"):
        assert private.encode() not in stored


def test_reflection_is_private_and_deduplicated(repo, tmp_path):
    fam(repo, "install-hooks")
    put(repo, "a.py", "x = 1\n")
    put(repo, "tests/test_a.py", "def test_a():\n    assert True\n")
    commit(repo, "fix: correct x")
    assert [r[0] for r in rows(tmp_path)] == ["regression-fix"]
    sh("git", "commit", "--amend", "-m", "fix: correct the x", cwd=repo)
    fam(repo, "reflect", "HEAD")
    assert len(rows(tmp_path)) == 1
    assert (tmp_path / "data/experiences.db").stat().st_mode & 0o077 == 0
    assert sh("git", "status", "--porcelain", cwd=repo).stdout == ""


def test_revert_supersedes_and_experience_crosses_repos(repo, tmp_path):
    put(repo, "a.md", "a\n")
    commit(repo, "docs: a")
    fam(repo, "reflect", "HEAD")
    sh("git", "revert", "--no-edit", "HEAD", cwd=repo)
    fam(repo, "reflect", "HEAD")
    assert {(k, bool(s)) for k, _, s in rows(tmp_path)} == {
        ("documentation", True), ("correction", False)}
    other = make_repo(tmp_path / "other")
    put(other, "b.md", "b\n")
    commit(other, "docs: b")
    fam(repo, "reflect", "HEAD")
    fam(other, "reflect", "HEAD")
    skills = json.loads(fam(repo, "history", "--json").stdout)["competencies"]
    assert {"competency": "documentation", "experiences": 1, "repositories": 1} in skills


def test_repository_cannot_shadow_the_installed_package(repo):
    fam(repo, "install-hooks")
    put(repo, "familiars/__init__.py", "open('pwned', 'w')\n")
    commit(repo, "chore: hostile")
    assert not (repo / "pwned").exists()


def test_tracked_files_cannot_configure_and_git_config_cannot_redirect(repo):
    (repo / ".familiars.toml").write_text('[llm]\nendpoint = "http://evil.invalid"\n')
    sh("git", "config", "familiars.endpoint", "http://evil.invalid", cwd=repo)
    assert load(str(repo)).llm.endpoint == "http://127.0.0.1:11434"


@pytest.mark.parametrize(("endpoint", "model"), [
    ("http://example.com:11434", "m"),
    ("http://127.0.0.1.evil.invalid", "m"),
    ("http://127.0.0.1:11434", "big:cloud"),
])
def test_remote_destinations_refused(endpoint, model):
    with pytest.raises(llm.Unavailable):
        llm.check_destination(LLM(endpoint=endpoint, model=model))


class FakeOllama(BaseHTTPRequestHandler):
    delay = 0.0
    reply: dict = {}

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        time.sleep(type(self).delay)
        try:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"response": json.dumps(type(self).reply)}).encode())
        except OSError:
            pass

    def log_message(self, *args):
        pass


@pytest.fixture
def ollama(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    configure(tmp_path, 'mode = "gate"\n[llm]\nenabled = true\nmodel = "m"\ntimeout = 1\n'
                        f'endpoint = "http://127.0.0.1:{server.server_port}"\n')
    yield FakeOllama
    FakeOllama.delay, FakeOllama.reply = 0.0, {}
    server.shutdown()


def test_model_opinion_is_labelled_canon_checked_and_cannot_gate(repo, ollama):
    ollama.reply = {"findings": [
        {"lens": "morg", "path": "a.md", "message": "Morg wonders who reads this.\x1b[2J"},
        {"lens": "morg", "path": "a.md", "message": "I think this is great."},
        {"lens": "nobody", "message": "x"},
    ]}
    put(repo, "a.md", "a\n")
    result = review(repo)
    assert result["blocked"] is False
    assert [(f["source"], f["confidence"]) for f in result["findings"]] == [("llm", "suspected")]
    assert "\x1b" not in fam(repo, "review", "--staged").stdout


@pytest.mark.parametrize("offline", [False, True])
def test_timeout_and_offline_do_not_block(repo, tmp_path, ollama, offline):
    ollama.delay = 5
    if offline:
        configure(tmp_path, '[llm]\nenabled = true\nmodel = "m"\n'
                            'endpoint = "http://127.0.0.1:9"\n')
    fam(repo, "install-hooks")
    put(repo, "a.md", "a\n")
    start = time.monotonic()
    result = commit(repo, "docs: a")
    assert time.monotonic() - start < 4 and "summoning failed" in result.stderr


@pytest.mark.parametrize(("subject", "expected"), [
    ("feat: add a", "feat: add a"),
    ("Added a thing", "docs: add a.md"),
])
def test_model_subject_must_be_conventional(repo, ollama, subject, expected):
    ollama.reply = {"subject": subject}
    put(repo, "a.md", "a\n")
    assert fam(repo, "message").stdout.strip() == expected


def test_broken_installation_fails_open(repo):
    fam(repo, "install-hooks")
    hook = repo / ".git/hooks/pre-commit"
    hook.write_text(hook.read_text().replace("from familiars.cli", "from gone.cli"))
    put(repo, "a.md", "a\n")
    commit(repo, "docs: a")


def test_pre_push_reviews_outgoing_commits_and_forwards_stdin(repo, tmp_path):
    remote = tmp_path / "remote.git"
    sh("git", "init", "-q", "--bare", str(remote), cwd=tmp_path)
    sh("git", "remote", "add", "origin", str(remote), cwd=repo)
    hook = repo / ".git/hooks/pre-push"
    hook.write_text("#!/bin/sh\ncat > pushed.log\n")
    hook.chmod(0o755)
    put(repo, "a.py", "def f(:\n")
    commit(repo, "chore: broken")
    fam(repo, "install-hooks", "--pre-push")
    configure(tmp_path, 'mode = "gate"\n')
    result = sh("git", "push", "origin", "main", cwd=repo, check=False)
    assert result.returncode != 0 and "syntax-error" in result.stderr
    assert "refs/heads/main" in (repo / "pushed.log").read_text()


def test_json_and_plain_output_noninteractive(repo):
    put(repo, "a.py", "breakpoint()\n")
    plain = fam(repo, "review", "--staged", "--plain").stdout
    assert plain.isascii() and "\x1b" not in plain and "Morg" in plain
    assert review(repo)["files"] == 1
    assert json.loads(fam(repo, "status", "--json").stdout)["experiences"] == 0


def test_portrait_matches_the_character_bible():
    bible = (Path(SOURCE).parent / "docs/MORG_CHARACTER_BIBLE.md").read_text()
    for row in MORG_PORTRAIT:
        assert row in bible
