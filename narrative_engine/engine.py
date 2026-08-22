"""The per-turn orchestration: interpret -> merge -> narrate.

``run_turn`` takes the interpreter and narrator as injected callables rather
than constructing Anthropic clients itself, so the wiring (does the narrator
see the POST-merge ledger? does the merge apply before narration? does
history grow by exactly one entry?) is provable with fake callables and no
network — see tests/test_engine_turn.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .ledger import Ledger, merge_delta
from .schema import LedgerDelta

InterpretFn = Callable[[Ledger, str], LedgerDelta]
NarrateFn = Callable[[Ledger, "list[TurnResult]", str], str]


@dataclass
class TurnResult:
    """Everything one player turn produced, ready to print and log."""

    turn: int
    player_input: str
    delta: LedgerDelta
    rejected: list[str]
    ledger_after: Ledger
    narration: str


def run_turn(
    *,
    turn_number: int,
    ledger: Ledger,
    transcript_window: list[TurnResult],
    player_input: str,
    interpret: InterpretFn,
    narrate: NarrateFn,
) -> TurnResult:
    """Run one full player turn.

    Order matters: the narrator is called with ``ledger_after`` — the
    ledger AFTER this turn's delta has been merged — never the pre-turn
    ledger. That is what makes the DM's narration describe the consequence
    of what just happened instead of narrating a stale state and letting the
    ledger silently disagree with the prose a turn later.
    """
    delta = interpret(ledger, player_input)
    ledger_after, rejected = merge_delta(ledger, delta)
    narration = narrate(ledger_after, transcript_window, player_input)

    return TurnResult(
        turn=turn_number,
        player_input=player_input,
        delta=delta,
        rejected=rejected,
        ledger_after=ledger_after,
        narration=narration,
    )
