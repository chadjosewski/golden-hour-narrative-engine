"""Pure ledger merge tests — no network, no model, fully deterministic."""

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
    kwargs.setdefault("action_summary", "The medic did something.")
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


def test_new_ledger_has_all_top_level_sections():
    ledger = new_ledger()
    assert set(ledger) == {
        "scene",
        "casualty",
        "inventory",
        "npc_trust",
        "promises",
        "flags",
        "history",
    }
    assert ledger["casualty"]["name"] == "Dane"
    assert ledger["history"] == []


def test_new_ledger_returns_independent_copies():
    a = new_ledger()
    b = new_ledger()
    a["casualty"]["bleeding_controlled"] = True
    assert b["casualty"]["bleeding_controlled"] is False


def test_merge_delta_sets_nested_scalar_fact():
    ledger = new_ledger()
    delta = _delta(
        facts_set={"casualty.tourniquet_applied": True, "casualty.bleeding_controlled": True},
        action_summary="Applied a tourniquet above the wound.",
    )
    after, rejected = merge_delta(ledger, delta)
    assert after["casualty"]["tourniquet_applied"] is True
    assert after["casualty"]["bleeding_controlled"] is True
    assert rejected == []
    # Original ledger untouched — merge_delta is pure.
    assert ledger["casualty"]["tourniquet_applied"] is False


def test_merge_delta_appends_to_list_paths():
    ledger = new_ledger()
    delta = _delta(
        facts_appended={
            "promises": "Not leaving you behind.",
            "casualty.condition_notes": "Pale, diaphoretic.",
        },
        action_summary="Made a promise and noted Dane's color.",
    )
    after, rejected = merge_delta(ledger, delta)
    assert after["promises"] == ["Not leaving you behind."]
    assert after["casualty"]["condition_notes"] == ["Pale, diaphoretic."]
    assert rejected == []


def test_merge_delta_appends_history_every_turn_regardless_of_other_changes():
    ledger = new_ledger()
    delta = _delta(facts_set={}, facts_appended={}, action_summary="Asked a question.", was_action=False)
    after, rejected = merge_delta(ledger, delta)
    assert after["history"] == ["Asked a question."]
    assert rejected == []

    delta2 = _delta(action_summary="Asked a second question.", was_action=False)
    after2, _ = merge_delta(after, delta2)
    assert after2["history"] == ["Asked a question.", "Asked a second question."]


def test_merge_delta_blank_action_summary_gets_a_placeholder():
    ledger = new_ledger()
    delta = _delta(action_summary="   ")
    after, _ = merge_delta(ledger, delta)
    assert after["history"] == ["(no action recorded)"]


def test_npc_trust_clamped_to_bounds():
    ledger = new_ledger()
    high = _delta(facts_set={"npc_trust.reyes": 99})
    after, rejected = merge_delta(ledger, high)
    assert after["npc_trust"]["reyes"] == 3
    assert rejected == []

    low = _delta(facts_set={"npc_trust.reyes": -99})
    after2, rejected2 = merge_delta(ledger, low)
    assert after2["npc_trust"]["reyes"] == -3
    assert rejected2 == []


def test_negative_counts_clamp_to_zero():
    ledger = new_ledger()
    delta = _delta(facts_set={"inventory.tourniquets": -5})
    after, rejected = merge_delta(ledger, delta)
    assert after["inventory"]["tourniquets"] == 0
    assert rejected == []


def test_flags_open_map_accepts_arbitrary_keys():
    ledger = new_ledger()
    delta = _delta(facts_set={"flags.ambush_direction": "north tree line"})
    after, rejected = merge_delta(ledger, delta)
    assert after["flags"]["ambush_direction"] == "north tree line"
    assert rejected == []


def test_history_and_flags_survive_across_sequential_turns():
    ledger = new_ledger()
    ledger, _ = merge_delta(ledger, _delta(facts_set={"flags.ambush_direction": "north tree line"}, action_summary="Asked about the ambush direction."))
    ledger, _ = merge_delta(ledger, _delta(action_summary="Applied a tourniquet.", facts_set={"casualty.tourniquet_applied": True}))
    ledger, _ = merge_delta(ledger, _delta(action_summary="Asked again about the ambush direction.", was_action=False))
    assert ledger["flags"]["ambush_direction"] == "north tree line"
    assert ledger["casualty"]["tourniquet_applied"] is True
    assert len(ledger["history"]) == 3
