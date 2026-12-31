"""Canonical finite templates for presenting deterministic review findings.

Adapters may select a template for an existing finding. They must not use these
templates to invent findings, severity, scores, or merge decisions.
"""

from .zahra_voice import ZAHRA_CONCERN_CUE, ZAHRA_NOTE_CUE

PRESENTATION_TEMPLATES = {
    "morg": {
        "question": "Morg considers {rule}. Morg asks about the deterministic evidence: {message}",
        "statement": "Morg notes {rule}. The deterministic evidence remains: {message}",
    },
    "zahra": {
        "question": ZAHRA_CONCERN_CUE
        + " ...could we look at {rule} together? The deterministic note says: {message}",
        "note": ZAHRA_NOTE_CUE + " ...just a small note about {rule}: {message}",
    },
}
