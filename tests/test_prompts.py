"""Prompt assembly: system prompts carry the rules, user prompts carry the full ledger."""

from __future__ import annotations

import json

from narrative_engine.engine import TurnResult
from narrative_engine.ledger import new_ledger
from narrative_engine.prompts import (
    build_interpreter_system_prompt,
    build_interpreter_user_prompt,
    build_narrator_system_prompt,
    build_narrator_user_prompt,
)
from narrative_engine.schema import LedgerDelta


def test_interpreter_system_prompt_documents_the_whitelist():
    prompt = build_interpreter_system_prompt()
    assert "casualty.tourniquet_applied" in prompt
    assert "npc_trust.reyes" in prompt
    assert "flags." in prompt
    assert "Dane" in prompt and "Reyes" in prompt


def test_interpreter_user_prompt_contains_full_ledger_and_input():
    ledger = new_ledger()
    ledger["casualty"]["tourniquet_applied"] = True
    prompt = build_interpreter_user_prompt(ledger, "I check on Dane.")
    assert json.dumps(ledger, indent=2, ensure_ascii=False) in prompt
    assert "I check on Dane." in prompt


def test_narrator_system_prompt_states_ledger_is_ground_truth():
    prompt = build_narrator_system_prompt()
    assert "LEDGER is ground truth" in prompt
    upper = prompt.upper()
    assert "DANE" in upper and "REYES" in upper and "OVERWATCH" in upper


def test_narrator_user_prompt_contains_full_ledger_window_and_input():
    ledger = new_ledger()
    ledger["npc_trust"]["reyes"] = -2
    delta = LedgerDelta(facts_set=[], facts_appended=[], action_summary="Lied to Reyes.", was_action=True)
    window = [
        TurnResult(
            turn=1,
            player_input="I lie to Reyes.",
            delta=delta,
            rejected=[],
            ledger_after=ledger,
            narration="Reyes's jaw tightens.",
        )
    ]
    prompt = build_narrator_user_prompt(ledger, window, "What now?")
    assert json.dumps(ledger, indent=2, ensure_ascii=False) in prompt
    assert "I lie to Reyes." in prompt
    assert "Reyes's jaw tightens." in prompt
    assert "What now?" in prompt


def test_narrator_user_prompt_windows_to_last_eight_turns():
    ledger = new_ledger()
    window = [
        TurnResult(
            turn=n,
            player_input=f"input {n}",
            delta=LedgerDelta(facts_set=[], facts_appended=[], action_summary=f"summary {n}", was_action=False),
            rejected=[],
            ledger_after=ledger,
            narration=f"narration {n}",
        )
        for n in range(1, 11)  # 10 turns of history
    ]
    prompt = build_narrator_user_prompt(ledger, window, "current input")
    assert "Player (turn 1):" not in prompt
    assert "Player (turn 2):" not in prompt
    assert "Player (turn 3):" in prompt  # turn 3 is the oldest kept (last 8 of 10)
    assert "Player (turn 10):" in prompt


def test_narrator_user_prompt_handles_empty_window():
    ledger = new_ledger()
    prompt = build_narrator_user_prompt(ledger, [], "opening move")
    assert "opening turn" in prompt
    assert "opening move" in prompt
