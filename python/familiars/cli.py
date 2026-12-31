"""`familiars git ...`"""

from __future__ import annotations

import argparse
import json
import os
import sys

from morg.voice import morg_commit_message_comment, morg_ollama_missing
from morg.zahra_voice import zahra_leaves_a_note, zahra_model_is_quiet

from . import __version__, checks, config, gitio, hooks, llm, messages
from .checks import Finding
from .reflect import reflect
from .render import Painter, clean, stderr_painter
from .store import Store, data_dir

ZERO = set("0")
MAX_PUSH_COMMITS = 50


def blocking(findings: list[Finding], cfg: config.Config) -> list[Finding]:
    if cfg.mode != "gate":
        return []
    return [
        f for f in findings
        if f.rule in cfg.gate_rules and f.confidence == "verified" and f.source == "deterministic"
    ]


def model_review(changes: gitio.Changes, cfg: config.Config) -> tuple[list[Finding], str]:
    if not cfg.llm.enabled:
        return [], ""
    try:
        return llm.review(changes, cfg), ""
    except llm.Unavailable as exc:
        return [], str(exc)


def repeated(findings: list[Finding], ignore: list[str] | None = None) -> set[str]:
    rules = {f.rule for f in findings if f.severity != "note"}
    if not rules:
        return set()
    try:
        store = Store()
        try:
            return {r for r in rules if store.prior_findings(r, ignore)}
        finally:
            store.close()
    except Exception:  # memory is a nicety; review must not depend on it
        return set()


def accomplishments(changes: gitio.Changes) -> list[str]:
    done = []
    if any(checks.is_test(f.path) and f.added for f in changes.files):
        done.append("worked on tests")
    if any(checks.is_doc(f.path) and f.added for f in changes.files):
        done.append("wrote documentation")
    return done


def quiet_model(paint: Painter, cfg: config.Config, problem: str) -> None:
    if problem:
        line = morg_ollama_missing() if "morg" in cfg.characters else zahra_model_is_quiet()
        paint.say(f"{line} ({clean(problem)})")


def cmd_review(args: argparse.Namespace, cfg: config.Config) -> int:
    changes = gitio.staged() if args.staged else gitio.range_changes(*args.revisions)
    if args.llm:
        cfg.llm.enabled = True
    if args.no_llm:
        cfg.llm.enabled = False
    findings = checks.review(changes, cfg.exclude)
    extra, problem = model_review(changes, cfg)
    findings += extra
    blocked = bool(blocking(findings, cfg))
    for issue in cfg.problems:
        print(f"familiars: warning, {clean(issue)}", file=sys.stderr)
    if args.json:
        print(json.dumps({
            "files": len(changes.files), "mode": cfg.mode, "blocked": blocked,
            "findings": [f.to_dict() for f in findings], "model_error": problem,
        }, indent=2))
    else:
        paint = Painter(cfg, sys.stdout, args.plain)
        if not changes.files:
            paint.say("Nothing is staged." if args.staged else "No changes in range.")
            return 0
        mine = config.author_declared()
        paint.review(findings, blocked=blocked, repeated=repeated(findings) if mine else None,
                     accomplishments=accomplishments(changes), seed=changes.diff,
                     earned=checks.earned(changes), credit=mine)
        quiet_model(paint, cfg, problem)
    return 1 if blocked else 0


def cmd_message(args: argparse.Namespace, cfg: config.Config) -> int:
    changes = gitio.staged()
    if not changes.files:
        print("Nothing is staged.", file=sys.stderr)
        return 1
    style = args.style or cfg.style
    message, warning = messages.compose(changes, cfg, style, args.subject)
    if warning:
        print(warning, file=sys.stderr)
    if args.json:
        print(json.dumps({"style": style, "message": message}))
    else:
        print(message)
    return 0


def cmd_reflect(args: argparse.Namespace, cfg: config.Config) -> int:
    recorded = reflect(args.rev, cfg)
    if args.json:
        print(json.dumps({"recorded": recorded}))
    else:
        paint = Painter(cfg, sys.stdout, args.plain)
        if not recorded:
            paint.say("Nothing new to remember.")
        for item in recorded:
            paint.say(f"+ {item['summary']}  ({item['competency']}, {item['evidence']})")
    return 0


def cmd_install(args: argparse.Namespace, cfg: config.Config) -> int:
    install = hooks.install_global if args.is_global else hooks.install_repo
    done = install(pre_push=args.pre_push)
    scope = "globally" if args.is_global else "in this repository"
    print(f"Installed {scope}: {', '.join(done)}. Mode: {cfg.mode}.")
    return 0


def cmd_uninstall(args: argparse.Namespace, cfg: config.Config) -> int:
    done = hooks.uninstall_global() if args.is_global else hooks.uninstall_repo()
    print(f"Removed: {', '.join(done) or 'nothing'}.")
    return 0


def cmd_status(args: argparse.Namespace, cfg: config.Config) -> int:
    database = data_dir() / "experiences.db"
    count = 0
    if database.is_file():
        store = Store()
        count = store.count()
        store.close()
    data = {
        "version": __version__, "mode": cfg.mode, "style": cfg.style,
        "characters": cfg.characters, "hooks": hooks.status(),
        "llm": {"enabled": cfg.llm.enabled, "model": cfg.llm.model,
                "endpoint": cfg.llm.endpoint.split("@")[-1], "timeout": cfg.llm.timeout},
        "config_file": str(config.config_path()), "database": str(database),
        "experiences": count, "problems": cfg.problems,
    }
    if args.json:
        print(json.dumps(data, indent=2))
        return 0
    h = data["hooks"]
    print(f"mode {cfg.mode} | style {cfg.style} | {', '.join(cfg.characters) or 'no characters'}")
    print(f"hooks: repository {', '.join(h['repository']) or 'none'} | "
          f"global {'installed' if h['global'] else 'not installed'}")
    if h.get("global_shadowed"):
        print("  this repository sets core.hooksPath, so the global hooks do not run here")
    state = f"on, {cfg.llm.model or 'no model set'}" if cfg.llm.enabled else "off"
    print(f"local model: {state}")
    print(f"memory: {data['experiences']} experiences in {data['database']}")
    for problem in cfg.problems:
        print(f"warning: {problem}")
    return 0


def cmd_history(args: argparse.Namespace, cfg: config.Config) -> int:
    store = Store()
    rows, skills = store.history(args.limit), store.competencies()
    store.close()
    if args.json:
        print(json.dumps({"experiences": rows, "competencies": skills}, indent=2))
        return 0
    if not rows:
        print("No experiences yet.")
        return 0
    for row in rows:
        mark = " (yours)" if row["author"] == "me" else ""
        mark += " (later reverted)" if row["superseded_by"] else ""
        print(f"{row['recorded_at'][:10]}  {clean(row['repo_label'])} {row['commit_sha'][:8]}  "
              f"{row['summary']} [{row['evidence']}]{mark}")
    print("\nCompetencies")
    for skill in skills:
        print(f"  {skill['competency']}: {skill['experiences']} across "
              f"{skill['repositories']} repo(s)")
    return 0


def pushed_commits(stdin: str, remote: str) -> tuple[list[str], bool]:
    """The outgoing commits to review, and whether the cap left some out."""
    commits: list[str] = []
    for line in stdin.splitlines():
        parts = line.split()
        if len(parts) != 4 or set(parts[1]) == ZERO:
            continue
        local, remote_sha = parts[1], parts[3]
        args = ["rev-list", f"--max-count={MAX_PUSH_COMMITS + 1}", "--no-merges", local]
        if set(remote_sha) != ZERO and gitio.run(["cat-file", "-e", remote_sha])[0] == 0:
            args.append(f"^{remote_sha}")
        else:
            args += ["--not", f"--remotes={remote}"]
        commits += gitio.git(*args).split()
    commits = list(dict.fromkeys(commits))
    return commits[:MAX_PUSH_COMMITS], len(commits) > MAX_PUSH_COMMITS


def run_hook(name: str, rest: list[str], cfg: config.Config) -> int:
    if cfg.mode == "manual":
        return 0
    if os.environ.get("FAMILIARS_SKIP"):
        print(f"familiars: {name} SKIPPED, FAMILIARS_SKIP is set.", file=sys.stderr)
        return 0
    paint = stderr_painter(cfg)
    if name in ("pre-commit", "pre-push"):
        # A config that cannot be read falls back to the defaults, gate mode included.
        for issue in cfg.problems:
            paint.say(f"familiars: warning, {clean(issue)} (mode is {cfg.mode}).")
    findings: list[Finding] = []
    problem = ""
    pushed: list[str] = []
    capped = False
    if name == "pre-commit":
        changes = gitio.staged()
        if not changes.files:
            return 0
        findings = checks.review(changes, cfg.exclude)
        extra, problem = model_review(changes, cfg)
        findings += extra
    elif name == "commit-msg" and rest:
        with open(rest[0], encoding="utf-8", errors="replace") as handle:
            message = handle.read().split("# ------------------------ >8", 1)[0]
        findings = checks.review_message(message, gitio.staged())
        if findings:
            subject = clean(message.strip().split("\n")[0][:72])
            lenses = {f.lens for f in findings} & set(cfg.characters)
            # Never quote a message that may hold a credential.
            if "morg" in lenses and not checks.has_secret(message):
                paint.say(morg_commit_message_comment(subject))
            if "zahra" in lenses:
                paint.say(zahra_leaves_a_note())
            for f in findings:
                paint.finding(f)
    elif name == "post-commit":
        for item in reflect("HEAD", cfg):
            if config.author_declared() and item["kind"] != "finding":
                paint.say(f"familiars remember: {item['summary']} [{item['evidence']}]")
        return 0
    elif name == "pre-push":
        pushed, capped = pushed_commits(sys.stdin.read(), rest[0] if rest else "origin")
        for sha in pushed:
            findings += checks.review(gitio.commit_changes(sha), cfg.exclude)
    else:
        return 0

    blockers = blocking(findings, cfg)
    if name != "commit-msg":
        mine = config.author_declared()
        staged = name == "pre-commit"
        # A declared author hears from the familiars even when there is nothing to raise.
        if findings or (mine and staged):
            paint.review(findings, blocked=bool(blockers),
                         repeated=repeated(findings, pushed) if mine else None,
                         accomplishments=accomplishments(changes) if staged else None,
                         earned=staged and checks.earned(changes),
                         seed=changes.diff if staged else "".join(pushed),
                         portraits=False, credit=mine)
        result = f"{len(findings)} finding(s)" if findings else "nothing to raise"
        outcome = (f"PARTIAL, only {MAX_PUSH_COMMITS} commits were reviewed"
                   if capped else "completed")
        paint.say(f"familiars: {name} {outcome}, {result}.")
        quiet_model(paint, cfg, problem)
    if blockers:
        rules = ", ".join(sorted({f.rule for f in blockers}))
        paint.say(f"Blocked by quality gate: {rules}. Bypass once with git's --no-verify.")
        return hooks.BLOCK_EXIT
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="familiars")
    root.add_argument("--version", action="version", version=__version__)
    groups = root.add_subparsers(dest="group", required=True)
    git = groups.add_parser("git").add_subparsers(dest="command", required=True)
    output = argparse.ArgumentParser(add_help=False)
    output.add_argument("--json", action="store_true")
    output.add_argument("--plain", action="store_true")

    p = git.add_parser("review", parents=[output])
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--staged", action="store_true")
    source.add_argument("--range", dest="revisions", nargs=2, metavar=("BASE", "HEAD"))
    group = p.add_mutually_exclusive_group()
    group.add_argument("--llm", action="store_true")
    group.add_argument("--no-llm", action="store_true")
    p.set_defaults(func=cmd_review)
    p = git.add_parser("message", parents=[output])
    p.add_argument("--style", choices=config.STYLES)
    p.add_argument("--subject", default="", help="your technical summary, kept verbatim")
    p.set_defaults(func=cmd_message)
    p = git.add_parser("reflect", parents=[output])
    p.add_argument("rev", nargs="?", default="HEAD")
    p.set_defaults(func=cmd_reflect)
    for name, func in (("install-hooks", cmd_install), ("uninstall-hooks", cmd_uninstall)):
        p = git.add_parser(name)
        p.add_argument("--global", dest="is_global", action="store_true")
        if name == "install-hooks":
            p.add_argument("--pre-push", action="store_true")
        p.set_defaults(func=func)
    p = git.add_parser("status", parents=[output])
    p.set_defaults(func=cmd_status)
    p = git.add_parser("history", parents=[output])
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_history)
    return root


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:2] == ["git", "hook"] and len(argv) >= 3:
        try:
            return run_hook(argv[2], argv[3:], config.load())
        except Exception as exc:  # fail open
            print(f"familiars: {argv[2]} FAILED ({type(exc).__name__}), incomplete. Not blocked.",
                  file=sys.stderr)
            return 0
    args = parser().parse_args(argv)
    try:
        return args.func(args, config.load())
    except (gitio.GitError, hooks.HookError, OSError) as exc:
        print(f"familiars: {clean(str(exc))}", file=sys.stderr)
        return 2
