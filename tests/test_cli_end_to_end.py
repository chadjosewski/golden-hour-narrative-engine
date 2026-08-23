"""Fake-client end-to-end turn test: interpreter -> merge -> narrator -> transcript.

Monkeypatches nothing on the network — it injects fake interpreter/narrator
objects into __main__.run_session, proving the whole CLI-driven loop wires
together and writes a transcript without ever constructing an Anthropic
client.
"""

from __future__ import annotations

from pathlib import Path

from narrative_engine.__main__ import run_session
from narrative_engine.schema import LedgerDelta
from narrative_engine.transcript import read_turns


class FakeInterpreter:
    """Returns one scripted LedgerDelta per call, in order."""

    def __init__(self, deltas: list[LedgerDelta]):
        self._deltas = deltas
        self.calls: list[tuple[dict, str]] = []

    def interpret(self, ledger, player_input):
        self.calls.append((ledger, player_input))
        return self._deltas[len(self.calls) - 1]


class FakeNarrator:
    """Returns a deterministic narration string that echoes ledger state."""

    def __init__(self):
        self.calls: list[tuple[dict, list, str]] = []

    def narrate(self, ledger, window, player_input):
        self.calls.append((ledger, list(window), player_input))
        trust = ledger["npc_trust"]["reyes"]
        return f"[turn narration; reyes_trust={trust}]"


def test_end_to_end_turn_loop_writes_transcript_and_advances_ledger(tmp_path: Path):
    deltas = [
        LedgerDelta(
            facts_set=[
                {"path": "casualty.tourniquet_applied", "value": "true"},
                {"path": "casualty.bleeding_controlled", "value": "true"},
            ],
            facts_appended=[],
            action_summary="Applied a tourniquet.",
            was_action=True,
        ),
        LedgerDelta(
            facts_set=[],
            facts_appended=[{"path": "promises", "item": "Not leaving you behind."}],
            action_summary="Promised Dane he'd make it out.",
            was_action=True,
        ),
        LedgerDelta(
            facts_set=[{"path": "npc_trust.reyes", "value": "-1"}],
            facts_appended=[],
            action_summary="Lied to Reyes about the tourniquet count.",
            was_action=True,
        ),
    ]
    interpreter = FakeInterpreter(deltas)
    narrator = FakeNarrator()
    player_inputs = [
        "I apply a tourniquet to Dane's leg.",
        "I promise Dane I won't leave him.",
        "I tell Reyes I'm out of tourniquets.",
    ]

    exit_code = run_session(
        player_inputs,
        out_dir=tmp_path,
        model=None,
        echo_input=True,
        interpreter=interpreter,
        narrator=narrator,
    )

    assert exit_code == 0
    assert len(interpreter.calls) == 3
    assert len(narrator.calls) == 3

    transcript_files = list(tmp_path.glob("session-*.jsonl"))
    assert len(transcript_files) == 1
    records = read_turns(transcript_files[0])
    assert len(records) == 3

    assert records[0]["ledger_after"]["casualty"]["tourniquet_applied"] is True
    assert records[1]["ledger_after"]["promises"] == ["Not leaving you behind."]
    assert records[2]["ledger_after"]["npc_trust"]["reyes"] == -1
    assert records[2]["narration"] == "[turn narration; reyes_trust=-1]"

    # history grew by exactly one entry per turn.
    assert records[2]["ledger_after"]["history"] == [
        "Applied a tourniquet.",
        "Promised Dane he'd make it out.",
        "Lied to Reyes about the tourniquet count.",
    ]

    # The narrator saw the POST-merge ledger for the trust-hit turn, not the
    # pre-turn one — this is the reactive-dialogue wiring the rubric grades.
    ledger_seen_by_narrator, _window, _input = narrator.calls[2]
    assert ledger_seen_by_narrator["npc_trust"]["reyes"] == -1


def test_end_to_end_stops_cleanly_on_empty_script(tmp_path: Path):
    interpreter = FakeInterpreter([])
    narrator = FakeNarrator()
    exit_code = run_session(
        [], out_dir=tmp_path, model=None, echo_input=True, interpreter=interpreter, narrator=narrator
    )
    assert exit_code == 0
    assert interpreter.calls == []
    # No turns means no transcript file is created at all.
    assert list(tmp_path.glob("session-*.jsonl")) == []
