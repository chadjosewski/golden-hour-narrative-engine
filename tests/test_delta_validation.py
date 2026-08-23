"""Delta validation: unknown-path rejection and type coercion.

merge_delta never trusts an unknown or malformed field — it drops it and
reports why in ``rejected`` rather than applying it or crashing the turn.
"""

from __future__ import annotations

from narrative_engine.ledger import merge_delta, new_ledger
from narrative_engine.schema import LedgerDelta


def _stringify(value) -> str:
    """Wire-format a Python literal the way the live interpreter would.

    Test bodies below still write the old, readable shorthand
    (facts_set={"casualty.tourniquet_applied": True}); this converts it to
    the real wire shape (a list of {"path", "value"} objects with a STRING
    value) so every existing test assertion keeps testing the same thing
    after schema.py moved from an open dict to a closed list.
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _delta(**kwargs) -> LedgerDelta:
    facts_set_shorthand = kwargs.pop("facts_set", {})
    facts_appended_shorthand = kwargs.pop("facts_appended", {})
    kwargs.setdefault("action_summary", "turn")
    kwargs.setdefault("was_action", True)
    return LedgerDelta(
        facts_set=[
            {"path": path, "value": _stringify(value)}
            for path, value in facts_set_shorthand.items()
        ],
        facts_appended=[
            {"path": path, "item": item}
            for path, item in facts_appended_shorthand.items()
        ],
        **kwargs,
    )


def test_unknown_top_level_key_is_rejected_not_applied():
    ledger = new_ledger()
    delta = _delta(facts_set={"player.gold": 5})
    after, rejected = merge_delta(ledger, delta)
    assert "player" not in after
    assert any("player.gold" in r for r in rejected)


def test_unknown_field_on_known_section_is_rejected():
    ledger = new_ledger()
    delta = _delta(facts_set={"casualty.pulse_rate": 110})
    after, rejected = merge_delta(ledger, delta)
    assert "pulse_rate" not in after["casualty"]
    assert any("casualty.pulse_rate" in r for r in rejected)


def test_unknown_append_path_is_rejected():
    ledger = new_ledger()
    delta = _delta(facts_appended={"casualty.allergies": "penicillin"})
    after, rejected = merge_delta(ledger, delta)
    assert "allergies" not in after["casualty"]
    assert any("casualty.allergies" in r for r in rejected)


def test_valid_facts_still_apply_alongside_a_rejected_one():
    ledger = new_ledger()
    delta = _delta(
        facts_set={"player.gold": 5, "casualty.tourniquet_applied": True}
    )
    after, rejected = merge_delta(ledger, delta)
    assert after["casualty"]["tourniquet_applied"] is True
    assert any("player.gold" in r for r in rejected)


def test_string_bool_is_coerced():
    ledger = new_ledger()
    delta = _delta(facts_set={"casualty.tourniquet_applied": "true"})
    after, rejected = merge_delta(ledger, delta)
    assert after["casualty"]["tourniquet_applied"] is True
    assert rejected == []


def test_string_int_is_coerced():
    ledger = new_ledger()
    delta = _delta(facts_set={"inventory.tourniquets": "1"})
    after, rejected = merge_delta(ledger, delta)
    assert after["inventory"]["tourniquets"] == 1
    assert rejected == []


def test_float_is_coerced_to_int_with_rounding():
    ledger = new_ledger()
    delta = _delta(facts_set={"scene.time_elapsed_min": 4.7})
    after, rejected = merge_delta(ledger, delta)
    assert after["scene"]["time_elapsed_min"] == 5
    assert rejected == []


def test_uncoercible_value_is_rejected_not_applied():
    ledger = new_ledger()
    delta = _delta(facts_set={"casualty.tourniquet_applied": "banana"})
    after, rejected = merge_delta(ledger, delta)
    assert after["casualty"]["tourniquet_applied"] is False
    assert any("casualty.tourniquet_applied" in r for r in rejected)


def test_bool_is_rejected_for_int_field():
    ledger = new_ledger()
    delta = _delta(facts_set={"inventory.bandages": True})
    after, rejected = merge_delta(ledger, delta)
    assert after["inventory"]["bandages"] == 3  # unchanged from default
    assert any("inventory.bandages" in r for r in rejected)


def test_flag_key_with_dot_is_rejected():
    ledger = new_ledger()
    delta = _delta(facts_set={"flags.nested.key": "value"})
    after, rejected = merge_delta(ledger, delta)
    assert after["flags"] == {}
    assert any("flags.nested.key" in r for r in rejected)


def test_empty_appended_string_is_rejected():
    ledger = new_ledger()
    delta = _delta(facts_appended={"promises": "   "})
    after, rejected = merge_delta(ledger, delta)
    assert after["promises"] == []
    assert any("promises" in r for r in rejected)


def test_non_action_turn_ignores_facts_set_and_facts_appended():
    """was_action=False must be enforced in code, not merely requested in the
    prompt — a misbehaving model turn that answers a question but also
    proposes facts must not be able to mutate the ledger through them.
    History still gets its one entry per turn either way (unchanged design).
    """
    ledger = new_ledger()
    delta = _delta(
        facts_set={"casualty.tourniquet_applied": True, "npc_trust.reyes": 3},
        facts_appended={"promises": "I will not leave you."},
        action_summary="Asked what happened to Reyes.",
        was_action=False,
    )
    after, rejected = merge_delta(ledger, delta)

    # Nothing from facts_set/facts_appended is applied.
    assert after["casualty"]["tourniquet_applied"] is False
    assert after["npc_trust"]["reyes"] == 0
    assert after["promises"] == []

    # History behavior is unchanged: exactly one entry, every turn.
    assert after["history"] == ["Asked what happened to Reyes."]

    # Every ignored field is reported, not silently dropped.
    assert any(
        "casualty.tourniquet_applied" in r and "was_action" in r for r in rejected
    )
    assert any("npc_trust.reyes" in r and "was_action" in r for r in rejected)
    assert any("promises" in r and "was_action" in r for r in rejected)


def test_action_turn_still_applies_facts_normally():
    """Sanity check alongside the was_action=False guard above: a real
    action turn (was_action=True) must be unaffected by the new gate.
    """
    ledger = new_ledger()
    delta = _delta(
        facts_set={"casualty.tourniquet_applied": True},
        action_summary="Applied a tourniquet.",
        was_action=True,
    )
    after, rejected = merge_delta(ledger, delta)
    assert after["casualty"]["tourniquet_applied"] is True
    assert rejected == []
