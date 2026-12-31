"""Read-only Git access. External diff drivers and textconv are always disabled."""

from __future__ import annotations

import hashlib
import subprocess
from dataclasses import dataclass, field

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
DIFF_OPTS = ["--no-ext-diff", "--no-textconv", "--no-color", "--src-prefix=a/", "--dst-prefix=b/"]
MAX_BLOB = 1_000_000


class GitError(RuntimeError):
    pass


def run(args: list[str], cwd: str | None = None, data: bytes | None = None) -> tuple[int, bytes]:
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", *args],
            cwd=cwd,
            input=data,
            capture_output=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitError(f"git {args[0]} failed: {type(exc).__name__}") from exc
    return proc.returncode, proc.stdout


def git(*args: str, cwd: str | None = None, check: bool = True) -> str:
    code, out = run(list(args), cwd)
    if code != 0:
        if check:
            raise GitError(f"git {args[0]} exited {code}")
        return ""
    return out.decode("utf-8", "replace")


@dataclass
class FileChange:
    path: str
    status: str
    added: list[tuple[int, str]] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    content: str | None = None  # new version of files we can parse
    patch: str = ""
    binary_added: list[tuple[int, str]] = field(default_factory=list)


@dataclass
class Changes:
    files: list[FileChange]
    diff: str

    @property
    def paths(self) -> list[str]:
        return [f.path for f in self.files]


def _parse_hunks(patch: str) -> tuple[list[tuple[int, str]], list[str]]:
    added: list[tuple[int, str]] = []
    removed: list[str] = []
    line_no = 0
    in_hunk = False
    for line in patch.split("\n"):
        if line.startswith("@@"):
            in_hunk = True
            line_no = int(line.split("+", 1)[1].split(" ", 1)[0].split(",")[0])
        elif not in_hunk:
            continue
        elif line.startswith("+"):
            added.append((line_no, line[1:]))
            line_no += 1
        elif line.startswith("-"):
            removed.append(line[1:])
        elif line.startswith(" "):
            line_no += 1
    return added, removed


def _collect(base: list[str], blob_prefix: str, cwd: str | None) -> Changes:
    names = git(*base, *DIFF_OPTS, "--name-status", "--no-renames", "-z", cwd=cwd).split("\0")
    files: list[FileChange] = []
    patches: list[str] = []
    for status, path in zip(names[0::2], names[1::2]):
        change = FileChange(path=path, status=status[:1])
        # --text: a committed .gitattributes must not be able to hide lines from the checks.
        patch = git(*base, *DIFF_OPTS, "--no-renames", "--text", "-p", "--",
                    f":(top,literal){path}", cwd=cwd)
        added, removed = _parse_hunks(patch)
        if "\0" in patch:
            # Really binary: look for credentials, but do not lint, count or send it.
            change.binary_added = added
        else:
            change.added, change.removed, change.patch = added, removed, patch
            patches.append(patch)
        if change.status != "D" and path.lower().endswith((".py", ".toml", ".json")):
            spec = f"{blob_prefix}:{path}"
            size = git("cat-file", "-s", spec, cwd=cwd, check=False).strip()
            if size and int(size) <= MAX_BLOB:
                raw = run(["cat-file", "blob", spec], cwd)[1]
                if b"\0" not in raw:
                    change.content = raw.decode("utf-8", "replace")
        files.append(change)
    return Changes(files, "".join(patches))


def staged(cwd: str | None = None) -> Changes:
    return _collect(["diff", "--cached"], "", cwd)


def resolve(rev: str, cwd: str | None = None) -> str:
    return git("rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}", cwd=cwd).strip()


def range_changes(base: str, head: str, cwd: str | None = None) -> Changes:
    """Changes on head since it diverged from base, like a three-dot Git diff."""
    base_sha, head_sha = resolve(base, cwd), resolve(head, cwd)
    merge_base = git("merge-base", base_sha, head_sha, cwd=cwd, check=False).strip()
    if not merge_base:
        raise GitError("git merge-base found no common ancestor")
    return _collect(["diff", merge_base, head_sha], head_sha, cwd)


def commit_changes(rev: str, cwd: str | None = None) -> Changes:
    sha = resolve(rev, cwd)
    parent = git("rev-parse", "--verify", "-q", f"{sha}^", cwd=cwd, check=False).strip()
    return _collect(["diff-tree", "-r", "--root", parent or EMPTY_TREE, sha], sha, cwd)


def commit_message(sha: str, cwd: str | None = None) -> str:
    return git("log", "-1", "--format=%B", sha, cwd=cwd).strip()


def repo_identity(cwd: str | None = None) -> tuple[str, str]:
    """Stable opaque id (root commit) and a directory label. No remote URLs are stored."""
    roots = git("rev-list", "--max-parents=0", "HEAD", cwd=cwd, check=False).split()
    top = git("rev-parse", "--show-toplevel", cwd=cwd, check=False).strip()
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd).strip()
    seed = sorted(roots)[0] if roots else common
    label = (top or common).rstrip("/").rsplit("/", 1)[-1]
    return hashlib.sha256(seed.encode()).hexdigest()[:16], label


def patch_id(sha: str, cwd: str | None = None) -> str:
    """Identifies a change across amends of the message, rebases and cherry-picks."""
    patch = run(["diff-tree", "-p", "--root", *DIFF_OPTS, sha], cwd)[1]
    out = run(["patch-id", "--stable"], cwd, data=patch)[1].decode()
    return out.split()[0] if out.strip() else sha
