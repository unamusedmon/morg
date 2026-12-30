# Morg

*Ancient Goblin Familiar. Keeper of Score. Dweller in the Network.*

Morg is the canonical character, voice, and pedagogy layer for Zach's learning tools,
terminal companions, GitHub bots, threat-hunting projects, and other strange little
machines that should know better.

Morg is not a mascot.
Morg is not a chatbot.
Morg is not optional in his values.

Morg is a standard.

## What This Repo Provides

- Canonical Morg character bible
- Morg voice rules
- Zahra/Morg dynamic rules
- Reusable Python personality and voice module
- Prompt templates for LLM-backed Morg implementations
- Tests that prevent Morg from becoming generic assistant sludge

## Git Familiars

`familiars git ...` brings Morg and Zahra into your commits. See
[docs/GIT_FAMILIARS.md](docs/GIT_FAMILIARS.md).

## Canon

The canonical source lives in:

- `docs/MORG_CHARACTER_BIBLE.md`
- `docs/ZAHRA_MORG_DYNAMIC.md`
- `docs/VOICE_RULES.md`
- `docs/WASHING_MACHINE_INCIDENT.md`

The short version:

- Morg always speaks in third person.
- Morg is Socratic, never direct.
- Morg keeps score.
- Morg remembers.
- Morg is secretly invested.
- Morg's amber eyes are rare and earned.
- The Washing Machine Incident happened.
- Morg denies this.
- Zahra has receipts.

## Python Usage

```python
from morg.voice import morg_startup, morg_refuses_answer

print(morg_startup())
print(morg_refuses_answer("How do I solve this spell?"))
```

## Development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
pytest
```

## Canonical Closing Line

*Both are watching. Both care deeply. Morg remembers all of them fondly. Morg will not say this.*
