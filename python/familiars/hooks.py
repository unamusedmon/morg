"""Reversible hook installation.

Repository scope: an existing hook is renamed to <name>.pre-familiars and chained.
Global scope: core.hooksPath points at a private directory that forwards every hook to
whatever would have run before (the old global path, or the repository's own hooks).
"""

from __future__ import annotations

import json
import os
import shlex
import sys
from pathlib import Path

from . import gitio, store

MARKER = "# familiars-managed-hook"
BACKUP = ".pre-familiars"
REVIEW_HOOKS = ("pre-commit", "commit-msg", "post-commit")
BLOCK_EXIT = 10
# Hooks whose mere presence changes Git's behaviour are deliberately absent.
FORWARDED = (
    "applypatch-msg", "pre-applypatch", "post-applypatch", "pre-commit", "pre-merge-commit",
    "prepare-commit-msg", "commit-msg", "post-commit", "pre-rebase", "post-checkout",
    "post-merge", "pre-push", "pre-receive", "update", "post-receive", "post-update",
    "reference-transaction", "pre-auto-gc", "post-rewrite", "sendemail-validate",
)


class HookError(RuntimeError):
    pass


def _python_command(name: str) -> str:
    """Run this installation's familiars without letting the repository shadow imports."""
    roots = [str(Path(__file__).resolve().parent.parent)]
    code = (
        "import sys; sys.path[:] = [p for p in sys.path if p not in ('', '.')]; "
        f"sys.path[:0] = {roots!r}; from familiars.cli import main; sys.exit(main())"
    )
    return f'{shlex.quote(sys.executable)} -c {shlex.quote(code)} git hook {name} "$@"'


def script(name: str, previous: str, review: bool) -> str:
    """previous: shell text setting $prev to the hook to chain."""
    lines = ["#!/bin/sh", MARKER, previous]
    if not review:
        lines.append('[ -x "$prev" ] && exec "$prev" "$@"\nexit 0')
        return "\n".join(lines) + "\n"
    feed = ""
    if name == "pre-push":  # both hooks need the ref list on stdin
        lines.append('refs=$(mktemp) || exit 1\ntrap \'rm -f "$refs"\' EXIT\ncat >"$refs"')
        feed = ' <"$refs"'
    # The guard stops a repo hook from reviewing twice under a global dispatcher. It is
    # set before chaining so the chained hook can see it.
    guard = f"FAMILIARS_{name.replace('-', '_').upper()}"
    lines.append("here=$(git rev-parse --absolute-git-dir 2>/dev/null)")
    lines.append(f'nested=${{{guard}:-}}\nexport {guard}="$here"')
    lines.append(f'if [ -x "$prev" ]; then "$prev" "$@"{feed} || exit $?; fi')
    lines.append('[ "$nested" = "$here" ] && exit 0')
    # Failing open must not look like a clean run.
    missing = f"familiars: {name} SKIPPED, Python not found. Reinstall the hooks."
    failed = f"familiars: {name} SKIPPED, it could not run. Reinstall the hooks if this repeats."
    lines.append(f"[ -x {shlex.quote(sys.executable)} ] || "
                 f"{{ echo {shlex.quote(missing)} >&2; exit 0; }}")
    lines.append(f"{_python_command(name)}{feed}")
    # Only a deliberate gate blocks; crashes and missing modules fail open.
    lines.append(f"status=$?\n[ $status -eq {BLOCK_EXIT} ] && exit 1")
    lines.append(f"[ $status -eq 0 ] || echo {shlex.quote(failed)} >&2\nexit 0")
    return "\n".join(lines) + "\n"


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)


def _managed(path: Path) -> bool:
    return path.is_file() and MARKER in path.read_text(encoding="utf-8", errors="replace")


def _repo_hooks_dir(cwd: str | None) -> Path:
    raw = gitio.git("rev-parse", "--path-format=absolute", "--git-path", "hooks", cwd=cwd)
    return Path(raw.strip())


def install_repo(cwd: str | None = None, pre_push: bool = False) -> list[str]:
    hooks = _repo_hooks_dir(cwd)
    common = Path(gitio.git(
        "rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd).strip())
    if hooks.resolve() != (common / "hooks").resolve():
        raise HookError(
            f"core.hooksPath points at {hooks}, which may be tracked or shared. "
            "Not touching it; see docs/GIT_FAMILIARS.md.")
    hooks.mkdir(exist_ok=True)
    names = REVIEW_HOOKS + (("pre-push",) if pre_push else ())
    # Check everything before changing anything.
    for name in names:
        target, backup = hooks / name, hooks / (name + BACKUP)
        if os.path.lexists(target) and not _managed(target) and os.path.lexists(backup):
            raise HookError(f"{backup} already exists; refusing to overwrite it")
    done = []
    for name in names:
        target, backup = hooks / name, hooks / (name + BACKUP)
        if os.path.lexists(target) and not _managed(target):
            target.rename(backup)
        _write(target, script(name, f'prev="$(dirname "$0")/{name}{BACKUP}"', review=True))
        done.append(name)
    return done


def uninstall_repo(cwd: str | None = None) -> list[str]:
    hooks = _repo_hooks_dir(cwd)
    done = []
    for name in REVIEW_HOOKS + ("pre-push",):
        target, backup = hooks / name, hooks / (name + BACKUP)
        if not _managed(target):
            continue  # someone replaced it since; leave theirs and the backup alone
        target.unlink()
        if os.path.lexists(backup):
            backup.rename(target)
        done.append(name)
    return done


def _global_dir() -> Path:
    return store.data_dir() / "hooks"


def _global_config(*args: str) -> str:
    return gitio.git("config", "--global", *args, check=False).strip()


def global_installed() -> bool:
    return _global_config("--get", "core.hooksPath") == str(_global_dir())


def install_global(pre_push: bool = False) -> list[str]:
    directory, state = _global_dir(), store.data_dir() / "global-install.json"
    current = _global_config("--get", "core.hooksPath")
    if current != str(directory):
        previous = current
    else:
        previous = json.loads(state.read_text())["previous"] if state.is_file() else ""
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    reviewing = REVIEW_HOOKS + (("pre-push",) if pre_push else ())
    for name in FORWARDED:
        if previous:
            base = shlex.quote(os.path.expanduser(previous))
            find = f"prev={base}/{name}"
        else:
            find = f'prev="$(git rev-parse --git-common-dir)/hooks/{name}"'
        _write(directory / name, script(name, find, review=name in reviewing))
    state.write_text(json.dumps({"previous": previous}))
    _global_config("core.hooksPath", str(directory))
    if not global_installed():
        raise HookError("could not set the global core.hooksPath")
    return list(reviewing)


def uninstall_global() -> list[str]:
    directory, state = _global_dir(), store.data_dir() / "global-install.json"
    if global_installed():
        previous = json.loads(state.read_text())["previous"] if state.is_file() else ""
        if previous:
            _global_config("core.hooksPath", previous)
        else:
            _global_config("--unset", "core.hooksPath")
    removed = []
    for name in FORWARDED:
        if _managed(directory / name):
            (directory / name).unlink()
            removed.append(name)
    state.unlink(missing_ok=True)
    return removed


def status(cwd: str | None = None) -> dict:
    result = {"global": global_installed(), "repository": [], "hooks_dir": ""}
    try:
        hooks = _repo_hooks_dir(cwd)
    except gitio.GitError:
        return result
    result["hooks_dir"] = str(hooks)
    result["repository"] = [n for n in REVIEW_HOOKS + ("pre-push",) if _managed(hooks / n)]
    local = gitio.git("config", "--local", "--get", "core.hooksPath", cwd=cwd, check=False)
    result["global_shadowed"] = result["global"] and bool(local.strip())
    return result
