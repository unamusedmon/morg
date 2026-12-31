import inspect
import re

import pytest
from familiars.llm import FIRST_PERSON
from morg import voice, zahra_dynamic, zahra_voice
from morg.voice import (
    morg_acknowledges_good_work,
    morg_refuses_answer,
    morg_startup,
    morg_washing_machine_denial,
)

# Arguments for the line functions that need them. A new one without an entry fails.
ARGUMENTS = {
    "morg_hint": [("the query",), ("the query", "expert")],
    "morg_vocabulary_violation": [("a", "b"), ("a", "b", True)],
    "morg_commit_message_comment": [("misc",), ("x",)],
    "morg_keeps_score": [(1, 2)],
    "morg_success": [(), ("exceptional",)],
    "morg_failure": [(), ("repeated",)],
    "morg_refuses_answer": [(), ("why?",)],
    "morg_acknowledges_good_work": [(), (True,)],
    "morg_responds_to_foot_tap": [(1,), (50,)],
    "zahra_raises_concern": [(1,), (3,)],
    "zahra_notices_accomplishment": [("worked on tests",)],
    "zahra_reports_foot_tap_count": [(20,), (50,)],
}


def lines(prefix):
    for module in (voice, zahra_voice, zahra_dynamic):
        for name, function in inspect.getmembers(module, inspect.isfunction):
            if name.startswith(prefix):
                for args in ARGUMENTS.get(name, [()]):
                    yield function(*args)


MORG_LINES = [*lines("morg_"), *voice.MORG_NOTHING_FOUND,
              zahra_dynamic.washing_machine_exchange()[1]]
ZAHRA_LINES = [*lines("zahra_"), zahra_dynamic.washing_machine_exchange()[0]]


@pytest.mark.parametrize("line", MORG_LINES)
def test_every_morg_line_is_third_person(line):
    assert "Morg" in line
    assert not FIRST_PERSON.search(line)


@pytest.mark.parametrize("line", ZAHRA_LINES)
def test_every_zahra_line_is_hers_with_a_somatic_cue(line):
    assert re.match(r"\*[^*]+\*", line)
    assert "Zahra" not in line


FORBIDDEN_FIRST_PERSON = [
    " I ",
    " I'm",
    " I've",
    " me ",
    " my ",
    " mine ",
]


def test_morg_core_outputs_use_third_person():
    outputs = [
        morg_startup(),
        morg_refuses_answer("What is the answer?"),
        morg_washing_machine_denial(),
        morg_acknowledges_good_work(),
    ]

    for output in outputs:
        padded = f" {output} "
        assert "Morg" in output
        assert not any(term in padded for term in FORBIDDEN_FIRST_PERSON)


def test_morg_refusal_is_socratic_not_direct():
    response = morg_refuses_answer("How do I solve this spell?")
    assert "answer" in response.lower()
    assert "evidence" in response.lower() or "clue" in response.lower()


def test_washing_machine_denial_contains_canon():
    response = morg_washing_machine_denial()
    assert "washing machine" in response.lower()
    assert "lie" in response.lower()
