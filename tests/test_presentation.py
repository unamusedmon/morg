"""Shared presentation templates preserve canon and the deterministic boundary."""

import re

import pytest
from familiars.llm import FIRST_PERSON
from morg.presentation import PRESENTATION_TEMPLATES
from morg.zahra_voice import ZAHRA_CONCERN_CUE, ZAHRA_NOTE_CUE


def rendered(lens, template):
    return PRESENTATION_TEMPLATES[lens][template].format(
        rule="syntax-error", message="Does not parse.",
    )


def test_template_catalog_is_finite_and_accepts_only_finding_text():
    assert {lens: set(templates) for lens, templates in PRESENTATION_TEMPLATES.items()} == {
        "morg": {"question", "statement"},
        "zahra": {"question", "note"},
    }
    for templates in PRESENTATION_TEMPLATES.values():
        for template in templates.values():
            assert set(re.findall(r"\{(\w+)\}", template)) == {"rule", "message"}


@pytest.mark.parametrize("template", ["question", "statement"])
def test_morg_presentation_remains_third_person(template):
    text = rendered("morg", template)
    assert "Morg" in text and not FIRST_PERSON.search(text)
    assert "syntax-error" in text and "Does not parse." in text


@pytest.mark.parametrize("template,cue", [("question", ZAHRA_CONCERN_CUE), ("note", ZAHRA_NOTE_CUE)])
def test_zahra_presentation_reuses_canonical_cues(template, cue):
    text = rendered("zahra", template)
    assert text.startswith(cue)
    assert re.match(r"^\*[^*]+\*", text)
    assert "Zahra" not in text
    assert "syntax-error" in text and "Does not parse." in text
