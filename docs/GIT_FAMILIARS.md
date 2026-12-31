# Git Familiars

Morg and Zahra accompany your commits. They comment; by default they never block.

## Install

```bash
uv tool install /path/to/morg          # or: pipx install /path/to/morg
familiars git install-hooks            # this repository
familiars git install-hooks --global   # every repository
familiars git install-hooks --pre-push # optional publication review
familiars git uninstall-hooks [--global]
```

Hooks record the Python that installed them. Install from a lasting location, not a
temporary worktree.

- **Repository install:** an existing hook is renamed to `<name>.pre-familiars`, runs
  first, and is restored on uninstall. All worktrees of the repository share it.
- **Global install:** sets `core.hooksPath` to a private directory that forwards to your
  previous global path, or to each repository's `.git/hooks`.
- A repository that sets its own `core.hooksPath` (husky and similar) is left alone:
  global hooks do not run there, and repository install refuses. Call
  `familiars git hook pre-commit` from its hooks by hand if you want it.
- `push-to-checkout`, `proc-receive` and `fsmonitor-watchman` are not forwarded.

## Commands

| Command | Effect |
|---|---|
| `familiars git review --staged` | Review the index. `--llm`, `--no-llm`, `--json`, `--plain` |
| `familiars git review --range BASE HEAD` | Review committed changes on `HEAD` since its merge base with `BASE` |
| `familiars git message` | Print a suggestion. `--style`, `--subject "feat: ..."` |
| `familiars git reflect HEAD` | Record experiences from a commit |
| `familiars git status` / `history` | Setup, memory and competencies |

To use a suggestion, opening it in your editor first:

```bash
familiars git message --style duo --subject "fix: handle empty input" | git commit -e -F -
```

Without `--subject`, the deterministic subject describes only the files (`docs:`,
`test:` or `chore:`). It does not guess `feat` or `fix`.

## GitHub Actions

`.github/workflows/familiars.yml` runs an advisory Morg and Zahra review on pull requests
to `main`. It forces advisory mode and disables the LLM, so findings appear in the check
log without blocking the pull request. The workflow has read-only contents permission and
does not persist Git credentials, post comments, or change branch protection.

`.github/workflows/tests.yml` runs the test suite on pull requests and pushes to `main`,
on Python 3.10 and 3.14. It deselects the one known failure below.

The `--range` form reviews the committed head from its merge base with the base revision;
it does not read the index or working tree. This is the form used by the Actions workflow.

## Configuration

`~/.config/familiars/config.toml`:

```toml
mode = "advisory"            # advisory | gate | manual
style = "standard"           # standard | annotated | morg | zahra | duo
characters = ["morg", "zahra"]
banter = true
portraits = true
color = true
gate_rules = ["secret", "conflict-marker", "syntax-error"]
exclude = ["vendor/*"]       # secret checks still apply

[colors]                     # SGR codes
error = "31"
warning = "33"
note = "36"

[llm]
enabled = false
endpoint = "http://127.0.0.1:11434"
model = ""                   # e.g. "qwen3:1.7b"
timeout = 20.0               # seconds, wall clock
max_diff_bytes = 20000
depth = "standard"           # quick | standard | deep
# think = false              # where the model supports it
allow_remote = false
```

Per repository (local, never committed): `git config familiars.mode gate`; also
`familiars.style`, `familiars.llm`, `familiars.model`, `familiars.depth`.

An unreadable config file, or an unknown or invalid setting, is warned about by `review`,
`pre-commit`, `pre-push` and `status`. The rest still applies, so a broken file can leave
gate mode off: the warning names the mode in use.

`FAMILIARS_SKIP=1 git commit` skips one run. `git commit --no-verify` skips the review
hooks, though `post-commit` still reflects.

## Findings and gates

- **verified:** objectively present (credential format, sensitive file, conflict marker,
  Python or TOML that does not parse).
- **suspected:** a pattern worth a question, including silent excepts, skipped or narrowed
  tests, and tests removed without replacement. Text patterns can match inside strings.

A repository's `.gitattributes` cannot hide text from the checks. Files with binary content
are scanned for credentials only. A `credentials*` file counts as sensitive unless it is
source or prose (`credentials.py`, `credentials.md`); its lines are scanned either way.

Gate mode blocks only verified, deterministic findings listed in `gate_rules`. Model
opinions and character reactions never block. A crash or missing installation lets the
commit through, so a gate is a safety net, not a security control. Secret detection
covers common formats only.

## Unknown author

Git cannot say who wrote a change, so review and hooks give no praise, amber eyes,
"last time" reminders or "familiars remember" lines. Findings and gates are unchanged.
Experiences are still recorded, without attribution, and `history` lists them.

To say a change is yours, declare it for that one command:

```bash
FAMILIARS_AUTHOR=me git commit
```

That commit can earn praise and amber eyes, is recorded as yours, and only findings
recorded that way are remembered against you. Do not export the variable: agents started
from the same shell would inherit it. No config file or git setting can declare it.

## Completed, skipped, failed

| Output | Meaning |
|---|---|
| `pre-commit completed, ...` | The review ran to the end |
| `pre-push PARTIAL, ...` | More than 50 commits were outgoing and only 50 were reviewed |
| `pre-commit SKIPPED, ...` | It did not run: Python is missing or `FAMILIARS_SKIP` is set |
| `pre-commit FAILED ...` | It started and broke; treat the change as unreviewed |

`git commit --no-verify` and `mode = "manual"` print no review line at all.

## Known expected test failure

`tests/test_canon.py::test_washing_machine_exchange_has_zahra_and_morg` fails: it expects
"Zahra" in her washing machine line, and the owner chose not to add her name to it. The
incident remains canon. Any other failure needs investigation.

## Privacy and trust

- No tracked file configures the familiars.
- The endpoint and `allow_remote` come only from your user config. Non-loopback hosts and
  Ollama `*:cloud` models are refused unless authorized. Proxies and redirects are off.
- Files that are sensitive, excluded or contain credential shapes are withheld from the
  model. Model replies are treated as untrusted text.

## Memory

`~/.local/share/familiars/experiences.db` (mode 0600), outside every repository. It holds
repository directory names, commit ids, experience kinds, evidence levels and whether you
declared the commit yours. It holds no diffs, file names, messages or values.

| Experience | Evidence |
|---|---|
| tests with code, documentation, ADR, revert | observed |
| fix with test changes (only the subject says it is a fix) | claimed |
| accessibility (the message says so) | claimed |
| review finding committed anyway | verified or suspected |

"Observed" means the commit has that shape; tests are not run. A revert marks the earlier
experiences as superseded. Amends and rebases of the same patch are not counted twice; an
amend that changes content counts as new.

### Shared architecture

No shared familiar experience service existed when this was written. `familiars.store.Store`
(`record`, `supersede`, `history`, `competencies`) and `PRAGMA user_version = 2` are the
seam for one.
