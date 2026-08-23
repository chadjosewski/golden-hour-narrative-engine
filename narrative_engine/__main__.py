"""CLI entry point for the Golden Hour narrative engine DM agent.

    python -m narrative_engine                                  # interactive REPL, 'quit' to end
    python -m narrative_engine --script fixtures/session-01.txt
    python -m narrative_engine --script fixtures/session-01.txt --out transcripts --model claude-opus-5

Every turn prints the updated ledger to stdout between delimiter lines AND
appends a full record (turn, player_input, delta, ledger_after, narration)
to a JSONL transcript file — the two places this project makes the ledger
"visible in the output or logs".
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Iterable, Iterator

from .client import DEFAULT_MODEL, ActionInterpreter, ModelCallError, Narrator
from .engine import TurnResult, run_turn
from .ledger import new_ledger
from .scripts import read_script_lines
from .transcript import DEFAULT_TRANSCRIPT_DIR, append_turn, new_transcript_path

TRANSCRIPT_WINDOW = 8


def _make_console_printable() -> None:
    """Stop an unencodable narration character from killing a run on its way
    to a default Windows console (cp1252). Mirrors the same fix in the
    sibling Assignment #6/#7 pipelines — stdout gets errors="replace";
    transcript files are written UTF-8 explicitly and are never at risk.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")


def _print_ledger(ledger: dict, turn: int) -> None:
    print(f"----- LEDGER (after turn {turn}) -----")
    print(json.dumps(ledger, indent=2, ensure_ascii=False))
    print("-" * 60)


def _interactive_inputs() -> Iterator[str]:
    while True:
        try:
            line = input("\n> ").strip()
        except EOFError:
            return
        if line.lower() in {"quit", "exit"}:
            return
        if not line:
            continue
        yield line


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m narrative_engine",
        description=(
            "Golden Hour — Crossroads Aid Station: a virtual DM that tracks "
            "player actions in a JSON facts ledger and narrates reactively "
            "and consistently from it."
        ),
    )
    parser.add_argument(
        "--script",
        type=Path,
        metavar="FILE",
        help="Read player turns one per line from FILE instead of an interactive REPL.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        metavar="DIR",
        default=DEFAULT_TRANSCRIPT_DIR,
        help=f"Transcript directory (default {DEFAULT_TRANSCRIPT_DIR}).",
    )
    parser.add_argument(
        "--model",
        metavar="MODEL_ID",
        default=None,
        help=f"Override the model (default {DEFAULT_MODEL}).",
    )
    return parser


def run_session(
    player_inputs: Iterable[str],
    *,
    out_dir: Path,
    model: str | None,
    echo_input: bool,
    interpreter: ActionInterpreter | None = None,
    narrator: Narrator | None = None,
) -> int:
    """Drive a full session over ``player_inputs`` to completion or error.

    ``interpreter``/``narrator`` are injectable so tests can pass in fakes
    without touching the network — see tests/test_cli_end_to_end.py.
    """
    ledger = new_ledger()
    window: list[TurnResult] = []
    transcript_path = new_transcript_path(out_dir)
    interpreter = interpreter or ActionInterpreter(model=model)
    narrator = narrator or Narrator(model=model)

    print(f"Transcript: {transcript_path}")
    _print_ledger(ledger, 0)

    turn = 0
    for player_input in player_inputs:
        turn += 1
        if echo_input:
            print(f"\n> {player_input}")

        try:
            result = run_turn(
                turn_number=turn,
                ledger=ledger,
                transcript_window=window,
                player_input=player_input,
                interpret=interpreter.interpret,
                narrate=narrator.narrate,
            )
        except ModelCallError as exc:
            print(f"\nError: {exc}", file=sys.stderr)
            return 1

        ledger = result.ledger_after
        window.append(result)
        del window[:-TRANSCRIPT_WINDOW]

        print()
        print(result.narration)
        if result.rejected:
            print(
                "(dropped facts this turn — unknown/invalid ledger paths: "
                + "; ".join(result.rejected)
                + ")",
                file=sys.stderr,
            )
        _print_ledger(ledger, turn)

        append_turn(
            transcript_path,
            {
                "turn": result.turn,
                "player_input": result.player_input,
                "delta": result.delta.model_dump(),
                "ledger_after": result.ledger_after,
                "narration": result.narration,
                "rejected_facts": result.rejected,
                # Cheap forensic evidence (output_tokens, stop_reason) from
                # each of this turn's two calls. `getattr(..., "last_usage",
                # None)` so an injected fake interpreter/narrator (tests)
                # that has no such attribute doesn't break the write.
                "usage": {
                    "interpreter": getattr(interpreter, "last_usage", None),
                    "narrator": getattr(narrator, "last_usage", None),
                },
            },
        )

    return 0


def main(argv: list[str] | None = None) -> int:
    _make_console_printable()
    args = build_parser().parse_args(argv)

    if args.script:
        inputs = read_script_lines(args.script)
        if not inputs:
            print(f"Error: {args.script} has no player turns.", file=sys.stderr)
            return 2
        return run_session(inputs, out_dir=args.out, model=args.model, echo_input=True)

    print("Golden Hour — Crossroads Aid Station. Type 'quit' to end.")
    return run_session(
        _interactive_inputs(), out_dir=args.out, model=args.model, echo_input=False
    )


def _cli() -> int:
    try:
        return main()
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(_cli())
