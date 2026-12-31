"""Configuration.

Sources, lowest to highest: defaults, the user's config.toml, the repository's local
git config. Nothing is read from tracked files: repository content is untrusted. The
endpoint and remote permission come only from the user's config file.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import gitio

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

MODES = ("advisory", "gate", "manual")
STYLES = ("standard", "annotated", "morg", "zahra", "duo")
CHARACTERS = ("morg", "zahra")
DEPTHS = ("quick", "standard", "deep")


@dataclass
class LLM:
    enabled: bool = False
    endpoint: str = "http://127.0.0.1:11434"
    model: str = ""
    timeout: float = 20.0
    max_diff_bytes: int = 20000
    think: bool | str | None = None
    depth: str = "standard"
    allow_remote: bool = False


@dataclass
class Config:
    mode: str = "advisory"
    style: str = "standard"
    characters: list[str] = field(default_factory=lambda: list(CHARACTERS))
    banter: bool = True
    portraits: bool = True
    color: bool = True
    colors: dict[str, str] = field(
        default_factory=lambda: {"error": "31", "warning": "33", "note": "36"}
    )
    gate_rules: list[str] = field(
        default_factory=lambda: ["secret", "conflict-marker", "syntax-error"]
    )
    exclude: list[str] = field(default_factory=list)
    llm: LLM = field(default_factory=LLM)
    problems: list[str] = field(default_factory=list)


def author_declared() -> bool:
    """Git cannot say who wrote a change (agents commit under the same name), so only the
    person's own per-command declaration counts. No file setting can make it."""
    return os.environ.get("FAMILIARS_AUTHOR") == "me"


def config_path() -> Path:
    override = os.environ.get("FAMILIARS_CONFIG")
    if override:
        return Path(override)
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "familiars" / "config.toml"


def _apply(target: object, name: str, value: object, problems: list[str]) -> None:
    current = getattr(target, name)
    if name == "think":
        ok = isinstance(value, (bool, str))
    elif isinstance(current, float):
        ok = isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
    else:
        ok = type(value) is type(current)
    allowed = {"mode": MODES, "style": STYLES, "depth": DEPTHS}.get(name)
    if ok and allowed:
        ok = value in allowed
    if ok:
        setattr(target, name, value)
    else:
        problems.append(f"ignored invalid setting {name!r}")


def load(cwd: str | None = None) -> Config:
    cfg = Config()
    path = config_path()
    if path.is_file():
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            cfg.problems.append(f"could not read {path}: {type(exc).__name__}")
            data = {}
        for key, value in data.items():
            if key == "llm" and isinstance(value, dict):
                for sub, item in value.items():
                    if hasattr(cfg.llm, sub):
                        _apply(cfg.llm, sub, item, cfg.problems)
                    else:
                        cfg.problems.append(f"ignored unknown setting 'llm.{sub}'")
            elif key == "colors" and isinstance(value, dict):
                # SGR parameters only, so a config value cannot inject escape sequences.
                for sev, code in value.items():
                    if isinstance(code, str) and all(c.isdigit() or c == ";" for c in code):
                        cfg.colors[sev] = code
            elif hasattr(cfg, key) and key not in ("llm", "problems"):
                _apply(cfg, key, value, cfg.problems)
            else:
                cfg.problems.append(f"ignored unknown setting {key!r}")

    for target, name, key in (
        (cfg, "mode", "familiars.mode"),
        (cfg, "style", "familiars.style"),
        (cfg.llm, "enabled", "familiars.llm"),
        (cfg.llm, "model", "familiars.model"),
        (cfg.llm, "depth", "familiars.depth"),
    ):
        args = ["config", "--get"] + (["--type=bool"] if name == "enabled" else []) + [key]
        raw = gitio.git(*args, cwd=cwd, check=False).strip()
        if raw:
            _apply(target, name, raw == "true" if name == "enabled" else raw, cfg.problems)
    cfg.characters = [c for c in cfg.characters if c in CHARACTERS]
    return cfg
