from morg.voice import (
    morg_acknowledges_good_work,
    morg_refuses_answer,
    morg_startup,
    morg_washing_machine_denial,
)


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
