# Golden Hour — Crossroads Aid Station: Narrative Engine

A virtual Dungeon Master agent that roleplays the first hour after a convoy
ambush: the player is a combat medic sheltering in a roadside culvert with a
hemorrhaging casualty (**Dane**), a covering squadmate whose trust rises and
falls with what the player actually does (**Reyes**), and a distant radio
contact coordinating the medevac (**Overwatch**). The agent tracks what the
player DOES — not just what they say — in a JSON **facts ledger**, and every
turn's narration is generated from that ledger rather than from the
conversation alone, so the DM stays consistent and reactive across a session
instead of drifting or contradicting itself.

Built for **ELVTR "Multi-Agent AI for Game Development", Assignment #8**.
Sibling repos: [`golden-hour-agent-crew`](https://github.com/cjosewski/golden-hour-agent-crew) (A#3),
[`golden-hour-ger-pipeline`](https://github.com/cjosewski/golden-hour-ger-pipeline) (A#6),
[`golden-hour-style-agent`](https://github.com/cjosewski/golden-hour-style-agent) (A#7).

## Architecture

Two Claude calls per player turn, with the ledger merge as plain,
unit-tested Python in between — never a model call:

```
player input ──> [ ActionInterpreter ] ──LedgerDelta (structured)──> ledger.merge_delta()
                    sees: ledger + input                                  │  (pure Python,
                                                                            │   whitelist +
                                                                            │   type coercion,
                                                                            v   no network)
                                                                     ledger_after
                                                                            │
player input ──────────────────────────────────────> [ Narrator ] <───────┘
                    sees: rules + ledger_after + last 8 turns + input
                            │
                            v
                       DM narration
                            │
                            v
              printed to stdout + appended to transcripts/session-*.jsonl
```

- `narrative_engine/schema.py` — `LedgerDelta`, the structured-output
  contract the ActionInterpreter must return.
- `narrative_engine/ledger.py` — the ledger schema, defaults, and
  `merge_delta()`: the whitelist of dotted paths a delta may touch, type
  coercion, and the deterministic merge. No `anthropic` import, no network —
  this is the part that makes the ledger trustworthy.
- `narrative_engine/prompts.py` — the world bible, DM rules, and the prompt
  assembly for both roles.
- `narrative_engine/client.py` — the two live Anthropic roles
  (`ActionInterpreter`, `Narrator`), a thin wrapper around
  `anthropic.Anthropic()`.
- `narrative_engine/engine.py` — `run_turn()`: wires interpret → merge →
  narrate for one turn. Interpreter/narrator are injected callables, so this
  is testable with fakes and no network.
- `narrative_engine/transcript.py` — the JSONL writer.
- `narrative_engine/__main__.py` — the CLI (interactive REPL or
  `--script`).

## What the ledger tracks

| Section | Tracks |
|---|---|
| `scene` | location, minutes elapsed, current threat level |
| `casualty` | Dane's name, whether his bleeding is controlled, whether a tourniquet is applied, whether he's conscious, whether he's been assessed, and a running list of condition notes |
| `inventory` | tourniquets, bandages, morphine doses on hand, whether the radio is working |
| `npc_trust` | Reyes's trust in the player, an integer from -3 to +3 |
| `promises` | every promise the player has made, verbatim |
| `flags` | an open bool/str map for emergent facts the fixed schema above doesn't anticipate (e.g. which direction the ambush fire came from) |
| `history` | one line per turn, every turn, summarizing what happened — the permanent action log |

The ActionInterpreter may only write to a whitelisted set of dotted paths
inside these sections (see `KNOWN_SET_PATHS` / `KNOWN_APPEND_PATHS` in
`narrative_engine/ledger.py`); anything else — an unknown path, or a value
that can't be coerced to the right type — is dropped by `merge_delta()` and
reported rather than silently trusted. `npc_trust.reyes` is clamped to
[-3, 3]; count fields never go negative.

## How to run

Prerequisites: [uv](https://docs.astral.sh/uv/), Python 3.13 (uv fetches or
finds it).

```powershell
uv sync

# Interactive REPL — type 'quit' or 'exit' to end the session.
$env:ANTHROPIC_API_KEY = "sk-ant-..."
uv run python -m narrative_engine

# Scripted session — reads one player turn per line from a fixture file.
uv run python -m narrative_engine --script fixtures/session-01.txt

# Useful variants:
uv run python -m narrative_engine --script fixtures/session-01.txt --out transcripts   # transcript dir (default: transcripts)
uv run python -m narrative_engine --model claude-opus-5                                # override the model
```

Every turn prints the updated ledger to stdout between `----- LEDGER -----`
delimiter lines, and appends one JSON record — `turn`, `player_input`,
`delta`, `ledger_after`, `narration` — to a timestamped
`transcripts/session-<timestamp>.jsonl` file. Both are the ledger "visible
in the output or logs."

### Offline tests (no API key, no network)

```powershell
uv run pytest -q
```

## Fixtures

| Fixture | Turns | Purpose |
|---|---|---|
| `fixtures/session-01.txt` | 7 | Full scripted demo: an emergent fact (turn 1), tourniquet application, a promise to Dane, a Reyes trust hit (a lie), a consistency probe at turn 6 recalling the turn-1 fact, and a loyalty-branch action at turn 7 |
| `fixtures/session-02-loyal.txt` | 5 | Short contrast pair — identical to session-03 through turn 3, then the player stays with Dane |
| `fixtures/session-03-betrayal.txt` | 5 | Short contrast pair — identical to session-02 through turn 3, then the player abandons Dane |

The turn counts above are guarded by `tests/test_readme_counts.py`, which
counts each fixture's actual player-turn lines and fails the build if this
table drifts from the files on disk.

## Rubric map

| Deliverable | Points | Where |
|---|---|---|
| State Tracking | 4.0 | `narrative_engine/ledger.py` (`merge_delta`, whitelist, coercion) + `narrative_engine/schema.py` (`LedgerDelta`). The ledger is printed to stdout every turn and appended to `transcripts/session-*.jsonl` — see "How to run" above. |
| Reactive Dialogue | 3.0 | `narrative_engine/prompts.py` (`DM_RULES` — "react to what the ledger says has ALREADY happened, not only the most recent input") + `narrative_engine/client.py` (`Narrator.narrate` receives the POST-merge ledger and the trust/promise state it carries). Demonstrated by `fixtures/session-02-loyal.txt` vs `fixtures/session-03-betrayal.txt` — the same setup, one choice diverges, and the DM's answer to the identical closing question should diverge with it. |
| Consistency | 2.0 | `narrative_engine/ledger.py`'s `history` list (one entry every turn, never dropped) plus the full ledger being re-sent to the Narrator every turn. `fixtures/session-01.txt` turn 6 is a direct consistency probe — it asks the DM to recall a fact from turn 1. |
| README | 1.0 | This file — world description above, "What the ledger tracks" above, and "A moment that surprised us" below. |

## A moment that surprised us

**Not yet available — no live run has been executed against this build.**

Building this repo, `ant auth status` reported no active credential profile
and `ANTHROPIC_API_KEY` was unset in the environment, so no live session
could be run to observe real model behavior. A fully offline test suite
covers every piece of plumbing that does not require a model call — ledger
merge and validation, prompt assembly, transcript writing, and a fake-client
end-to-end turn (run `uv run pytest -q` for the current count) — but the
fixtures have not yet been played against the real API.

TODO: once `ANTHROPIC_API_KEY` is available, run:

```powershell
uv run python -m narrative_engine --script fixtures/session-01.txt
uv run python -m narrative_engine --script fixtures/session-02-loyal.txt
uv run python -m narrative_engine --script fixtures/session-03-betrayal.txt
```

commit the resulting `transcripts/session-*.jsonl` files as submission
evidence, and replace this section with a true moment quoted from one of
them (cite the transcript file and turn number) — never an invented one.

## What is verified vs. not

- **Verified offline** (pytest, no key, no network): ledger merge for
  nested-scalar sets and list appends; that `history` gains exactly one
  entry every turn regardless of whether anything else changed; unknown
  top-level and unknown-field paths are dropped and reported rather than
  applied; type coercion (string→bool, string→int, float→int) and rejection
  of values that don't coerce; `npc_trust.reyes` clamping to [-3, 3]; that
  both system prompts carry the ledger schema/rules and both user prompts
  carry the full current ledger; the transcript writer's naming and
  append-only JSONL behavior; and a fake-client run of the full
  interpret→merge→narrate→transcript loop through the CLI's own
  `run_session`.
- **Not verified, stated honestly**: that the real model actually produces
  well-formed deltas and reactive, in-character narration turn after turn.
  That claim can only be established by a live run — see "A moment that
  surprised us" above.
