"""engine.run_turn wiring, proven with fake interpret/narrate callables — no network."""

from __future__ import annotations

from narrative_engine.engine import run_turn
from narrative_engine.ledger import new_ledger
from narrative_engine.schema import LedgerDelta


def test_run_turn_merges_delta_before_narrating():
    """The narrator must see the POST-merge ledger, not the pre-turn one."""
    ledger = new_ledger()
    seen_by_narrator = {}

    def fake_interpret(current_ledger, player_input):
        assert current_ledger is ledger
        return LedgerDelta(
            facts_set=[
                {"path": "casualty.tourniquet_applied", "value": "true"},
                {"path": "casualty.bleeding_controlled", "value": "true"},
            ],
            facts_appended=[],
            action_summary="Applied a tourniquet.",
            was_action=True,
        )

    def fake_narrate(post_merge_ledger, window, player_input):
        seen_by_narrator["ledger"] = post_merge_ledger
        seen_by_narrator["window"] = window
        return "Dane's breathing eases as the bleeding slows."

    result = run_turn(
        turn_number=1,
        ledger=ledger,
        transcript_window=[],
        player_input="I apply a tourniquet.",
        interpret=fake_interpret,
        narrate=fake_narrate,
    )

    assert seen_by_narrator["ledger"]["casualty"]["tourniquet_applied"] is True
    assert result.ledger_after["casualty"]["tourniquet_applied"] is True
    assert result.narration == "Dane's breathing eases as the bleeding slows."
    assert result.ledger_after["history"] == ["Applied a tourniquet."]
    # The pre-turn ledger passed in must be untouched (pure merge).
    assert ledger["casualty"]["tourniquet_applied"] is False


def test_run_turn_passes_transcript_window_through_to_narrator():
    ledger = new_ledger()
    fake_window = ["stand-in for a TurnResult"]
    received = {}

    def fake_interpret(current_ledger, player_input):
        return LedgerDelta(facts_set=[], facts_appended=[], action_summary="Asked a question.", was_action=False)

    def fake_narrate(post_merge_ledger, window, player_input):
        received["window"] = window
        return "..."

    run_turn(
        turn_number=2,
        ledger=ledger,
        transcript_window=fake_window,
        player_input="What did I promise Dane?",
        interpret=fake_interpret,
        narrate=fake_narrate,
    )
    assert received["window"] is fake_window


def test_run_turn_surfaces_rejected_facts():
    ledger = new_ledger()

    def fake_interpret(current_ledger, player_input):
        return LedgerDelta(
            facts_set=[{"path": "player.gold", "value": "5"}],
            facts_appended=[],
            action_summary="Did something odd.",
            was_action=True,
        )

    def fake_narrate(post_merge_ledger, window, player_input):
        return "..."

    result = run_turn(
        turn_number=1,
        ledger=ledger,
        transcript_window=[],
        player_input="input",
        interpret=fake_interpret,
        narrate=fake_narrate,
    )
    assert any("player.gold" in r for r in result.rejected)
