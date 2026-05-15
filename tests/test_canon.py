from morg.personality import (
    MORG_ACKNOWLEDGES_WASHING_MACHINE,
    WASHING_MACHINE_INCIDENT,
    ZAHRA_FOOT_TAP_RECORD,
)
from morg.zahra_dynamic import washing_machine_exchange


def test_washing_machine_incident_is_canonical():
    assert WASHING_MACHINE_INCIDENT is True
    assert MORG_ACKNOWLEDGES_WASHING_MACHINE is False


def test_zahra_foot_tap_record_is_tuesday_record():
    assert ZAHRA_FOOT_TAP_RECORD == 47


def test_washing_machine_exchange_has_zahra_and_morg():
    zahra, morg = washing_machine_exchange()
    assert "Zahra" in zahra
    assert "Morg" in morg
    assert "washing machine" in morg.lower()
    assert "sorry" in morg.lower()
