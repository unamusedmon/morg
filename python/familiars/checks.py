"""Deterministic review checks.

"verified" means the defect is objectively present in the staged content.
"suspected" means a pattern worth asking about. Only verified findings can ever gate.
"""

from __future__ import annotations

import ast
import fnmatch
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import PurePosixPath

from . import gitio
from .gitio import Changes, FileChange

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib


@dataclass
class Finding:
    rule: str
    lens: str  # morg | zahra
    severity: str  # error | warning | note
    confidence: str  # verified | suspected
    message: str
    path: str = ""
    line: int = 0
    source: str = "deterministic"

    def to_dict(self) -> dict:
        return asdict(self)


SECRET_PATTERNS = [
    re.compile(p)
    for p in (
        r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----",
        r"\bAKIA[0-9A-Z]{16}\b",
        r"\bgh[pousr]_[A-Za-z0-9]{36,}\b",
        r"\bgithub_pat_[A-Za-z0-9_]{40,}\b",
        r"\bglpat-[A-Za-z0-9_-]{20,}\b",
        r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{24,}\b",
        r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b",
    )
]
# Looks like a credential assignment, but could be a fixture or placeholder.
ASSIGNED_SECRET = re.compile(
    r"""(?i)(?:password|passwd|secret|api_?key|access_?token|auth_?token)["']?\s*[:=]\s*"""
    r"""["'][^"'\s${}<>]{8,}["']"""
)
SENSITIVE_NAMES = (
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*",
    ".netrc", ".npmrc", ".pypirc", "credentials*", "*.kdbx",
)
SAFE_NAMES = ("*.example", "*.sample", "*.template", "*.pub")
CODE_SUFFIXES = {
    ".py", ".rs", ".js", ".jsx", ".ts", ".tsx", ".go", ".c", ".cc", ".cpp", ".h", ".java",
    ".kt", ".rb", ".sh", ".lua", ".swift", ".cs", ".php",
}
DOC_SUFFIXES = {".md", ".rst", ".adoc", ".txt"}
# A "credentials" file of these kinds only talks about them. Its lines are still scanned.
ABOUT_CREDENTIALS = (CODE_SUFFIXES - {".sh"}) | {
    ".md", ".rst", ".adoc", ".html", ".css", ".vue", ".svelte",
}
# A test being declared, in the languages where that has a recognisable form.
TEST_DECLARATION = re.compile(
    r"^\s*(?:(?:async\s+)?def\s+test_\w|func\s+[Tt]est\w*\(|#\[(?:\w+::)*test\b|@Test\b|"
    r"""x?(?:it|test)(?:\.(?:skip|only))?\s*\(\s*["'`])"""
)
SKIPPED_TEST = (
    r"^\s*(?:@(?:pytest\.mark\.(?:skip|xfail)|(?:unittest\.)?skip(?:If|Unless)?\(|Ignore\b|"
    r"Disabled\b)|pytest\.skip\(|pytestmark\s*=.*\bskip|self\.skipTest\(|#\[ignore\b|"
    r"x(?:it|test|describe)\s*\(|(?:it|test|describe)\.(?:skip|only)\s*\(|t\.Skip(?:f|Now)?\()"
)
SWALLOWED = "Broad or silent except. What failure does this hide?"


def is_sensitive(path: str) -> bool:
    p = PurePosixPath(path)
    name = p.name.lower()
    if any(fnmatch.fnmatch(name, pattern) for pattern in SAFE_NAMES):
        return False
    if name.startswith("credentials") and p.suffix.lower() in ABOUT_CREDENTIALS:
        return False
    return any(fnmatch.fnmatch(name, pattern) for pattern in SENSITIVE_NAMES)


def is_excluded(path: str, patterns: list[str] | None) -> bool:
    return any(fnmatch.fnmatch(path, p) for p in patterns or [])


def has_secret(text: str) -> bool:
    return any(p.search(text) for p in SECRET_PATTERNS) or bool(ASSIGNED_SECRET.search(text))


def is_test(path: str) -> bool:
    p = PurePosixPath(path)
    name = p.name.lower()
    return (
        any(part.lower() in ("test", "tests", "__tests__", "spec") for part in p.parts[:-1])
        or name.startswith("test_")
        or bool(re.search(r"(_test|\.test|\.spec)\.[a-z]+$", name))
    )


def is_doc(path: str) -> bool:
    p = PurePosixPath(path)
    if p.name in ("requirements.txt", "CMakeLists.txt"):
        return False
    return p.suffix.lower() in DOC_SUFFIXES or "docs" in p.parts[:-1]


def is_code(path: str) -> bool:
    return PurePosixPath(path).suffix.lower() in CODE_SUFFIXES and not is_test(path)


def earned(changes: Changes) -> bool:
    """Tests moved with the code."""
    return (any(is_test(f.path) and f.added for f in changes.files)
            and any(is_code(f.path) and f.added for f in changes.files))


def _silent_handlers(change: FileChange, tree: ast.AST, flagged: set[int]) -> list[Finding]:
    """`except ...:` whose body on the following lines does nothing."""
    added = {number for number, _ in change.added}
    return [
        Finding("swallowed-error", "morg", "warning", "suspected", SWALLOWED,
                change.path, node.lineno)
        for node in ast.walk(tree)
        if isinstance(node, ast.ExceptHandler) and node.lineno not in flagged
        and all(
            isinstance(s, ast.Pass)
            or (isinstance(s, ast.Expr) and getattr(s.value, "value", None) is Ellipsis)
            for s in node.body)
        and not added.isdisjoint((node.lineno, *(s.lineno for s in node.body)))
    ]


def _whole_file(change: FileChange, flagged: set[int]) -> list[Finding]:
    """Checks that need the whole new file: does it parse, is a Python handler silent."""
    text, suffix = change.content, PurePosixPath(change.path).suffix.lower()
    if text is None:
        return []
    severity, confidence = "error", "verified"
    try:
        if suffix == ".py":
            return _silent_handlers(change, ast.parse(text), flagged)
        if suffix == ".toml":
            tomllib.loads(text)
        elif suffix == ".json":
            # Many tools accept comments in .json, so this is only a question.
            severity, confidence = "warning", "suspected"
            json.loads(text)
    except (SyntaxError, ValueError, RecursionError) as exc:
        version = f" (Python {sys.version_info.major}.{sys.version_info.minor})"
        return [Finding(
            "syntax-error", "morg", severity, confidence,
            f"Does not parse{version if suffix == '.py' else ''}.",
            change.path, getattr(exc, "lineno", 0) or 0,
        )]
    return []


def _removed_tests(files: list[FileChange]) -> Finding | None:
    """Tests that disappear. One that moved to another file is not lost."""
    lost, where = 0, ""
    for change in files:
        # Rust keeps unit tests beside the code.
        if not (is_test(change.path) or change.path.endswith(".rs")):
            continue
        gone = sum(bool(TEST_DECLARATION.match(line)) for line in change.removed)
        lost += gone - sum(bool(TEST_DECLARATION.match(line)) for _, line in change.added)
        where = where or (change.path if gone else "")
    if lost <= 0:
        # A deleted test file that declares nothing recognisable, with no test lines added.
        if any(is_test(f.path) and f.added for f in files):
            return None
        where = next((
            f.path for f in files if f.status == "D" and is_test(f.path)
            and PurePosixPath(f.path).suffix.lower() in CODE_SUFFIXES), "")
        if not where:
            return None
    what = f"{lost} test(s) removed and not replaced." if lost > 0 else "A test file was deleted."
    return Finding("removed-test", "morg", "warning", "suspected",
                   f"{what} What covers that behaviour now?", where)


# rule, lens, severity, suffixes, pattern, question
LINE_RULES = [
    ("debug-leftover", "morg", "warning", {".py"},
     r"^\s*(breakpoint\(\)|import i?pdb|i?pdb\.set_trace|from\s+i?pdb\s+import\s+)",
     "Debugger call added. Is it meant to ship?"),
    ("debug-leftover", "morg", "warning", {".js", ".jsx", ".ts", ".tsx"}, r"^\s*(debugger\b|console\.log\()",
     "Debug statement added. Is it meant to ship?"),
    ("debug-leftover", "morg", "warning", {".rs"}, r"\bdbg!\(", "dbg! added. Is it meant to ship?"),
    ("swallowed-error", "morg", "warning", {".py"}, r"^\s*except\s*:|^\s*except\b.*:\s*pass\s*$",
     SWALLOWED),
    ("skipped-test", "morg", "warning", CODE_SUFFIXES, SKIPPED_TEST,
     "A test was skipped or narrowed. What is no longer proven?"),
    ("panic-path", "zahra", "note", {".rs"}, r"\.unwrap\(\)",
     "unwrap() added. What would the person see if this failed?"),
    ("shell-or-eval", "morg", "warning", {".py"}, r"shell\s*=\s*True|(?<![\w.])(eval|exec)\(",
     "shell=True or eval/exec added. Where does the input come from?"),
    ("todo", "morg", "note", CODE_SUFFIXES, r"\b(TODO|FIXME|XXX)\b",
     "A promise was added. Who keeps it?"),
    ("missing-alt", "zahra", "warning", {".html", ".jsx", ".tsx", ".vue", ".svelte"},
     r"(?i)<img\b(?![^>]*\balt=)[^>]*>",
     "Image without alt text. A screen reader gets nothing."),
    ("focus-hidden", "zahra", "warning", {".css", ".scss", ".tsx", ".jsx", ".html"},
     r"(?i)outline\s*:\s*(none|0)\b",
     "Focus outline removed. How does a keyboard user know where they are?"),
]


def review(changes: Changes, exclude: list[str] | None = None) -> list[Finding]:
    findings: list[Finding] = []
    for change in changes.files:
        path, suffix = change.path, PurePosixPath(change.path).suffix.lower()
        if change.status == "D":
            continue
        # Secrets are checked even in excluded files; the matched text is never kept.
        if is_sensitive(path):
            findings.append(Finding(
                "secret", "morg", "error", "verified",
                "A file that normally holds credentials is being committed.", path))
        for number, line in change.added or change.binary_added:
            if any(p.search(line) for p in SECRET_PATTERNS):
                findings.append(Finding(
                    "secret", "morg", "error", "verified",
                    "Credential-shaped value added (value withheld).", path, number))
            elif ASSIGNED_SECRET.search(line):
                findings.append(Finding(
                    "possible-secret", "morg", "warning", "suspected",
                    "Looks like a hardcoded credential (value withheld). Is it real?", path, number))
        if is_excluded(path, exclude):
            continue
        flagged: set[int] = set()
        for number, line in change.added:
            if line.startswith(("<<<<<<< ", ">>>>>>> ")):
                findings.append(Finding(
                    "conflict-marker", "morg", "error", "verified",
                    "Merge conflict marker.", path, number))
            for rule, lens, severity, suffixes, pattern, question in LINE_RULES:
                if suffix not in suffixes or (rule == "panic-path" and is_test(path)):
                    continue
                if re.search(pattern, line):
                    findings.append(
                        Finding(rule, lens, severity, "suspected", question, path, number))
                    if rule == "swallowed-error":
                        flagged.add(number)
        findings += _whole_file(change, flagged)

    kept = [f for f in changes.files if not is_excluded(f.path, exclude)]
    removed = _removed_tests(kept)
    if removed:
        findings.append(removed)
    code = [f for f in kept if is_code(f.path) and f.status != "D"]
    added = sum(len(f.added) for f in code)
    if added >= 15 and not any(is_test(f.path) and f.added for f in changes.files):
        findings.append(Finding(
            "untested-change", "morg", "warning", "suspected",
            f"{added} lines of code added, no test files changed. What shows it works?"))
    if added > 400:
        findings.append(Finding(
            "large-change", "zahra", "note", "suspected",
            "This is a lot to hold in one head. Could it be smaller commits?"))
    new_code = any(f.status == "A" for f in code)
    if new_code and not any(is_doc(p) for p in changes.paths):
        findings.append(Finding(
            "undocumented", "zahra", "note", "suspected",
            "New code, no documentation changed. Would future you know why it exists?"))
    order = {"error": 0, "warning": 1, "note": 2}
    return sorted(findings, key=lambda f: (order[f.severity], f.path, f.line))


def review_message(message: str, changes: Changes) -> list[Finding]:
    lines = [line for line in message.split("\n") if not line.startswith("#")]
    text = "\n".join(lines).strip()
    if not text:
        return []  # git aborts an empty message itself
    subject = text.split("\n")[0]
    if subject.startswith(("Merge ", "Revert ", "fixup! ", "squash! ")):
        return []
    found: list[Finding] = []

    def add(rule: str, severity: str, note: str, lens: str = "morg") -> None:
        found.append(Finding(rule, lens, severity, "suspected", note))

    if re.fullmatch(r"(?i)\W*(misc|wip|update|updates|fix|fixes|changes|stuff|tmp|test)\W*", subject):
        add("vague-message", "warning", "What changed? The subject does not say.")
    if len(subject) > 72:
        add("long-subject", "note", f"Subject is {len(subject)} characters. 72 reads better.", "zahra")
    if len(text.split("\n")) > 1 and text.split("\n")[1].strip():
        add("crowded-message", "note", "A blank line after the subject would help readers.", "zahra")
    paths = changes.paths
    claim = subject.lower()
    if re.search(r"\b(add|adds|added|write|writes)\b.*\btests?\b|\btests? (pass|passing)\b", claim):
        if paths and not any(is_test(f.path) and f.added for f in changes.files):
            add("unsupported-claim", "warning",
                "The message speaks of tests. No test file changed. Where is the evidence?")
    if re.match(r"docs?(\(.*?\))?:", claim) and paths and not any(is_doc(p) for p in paths):
        add("unsupported-claim", "warning",
            "The message says docs. No documentation file changed.")
    if has_secret(text):
        found.append(Finding("secret", "morg", "error", "verified",
                             "Credential-shaped value in the commit message (value withheld)."))
    return found


def staged_review(cwd: str | None, exclude: list[str]) -> tuple[Changes, list[Finding]]:
    changes = gitio.staged(cwd)
    return changes, review(changes, exclude)
