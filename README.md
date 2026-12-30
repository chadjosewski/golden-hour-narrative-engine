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
Sibling repos: [`golden-hour-agent-crew`](https://github.com/chadjosewski/golden-hour-agent-crew) (A#3),
[`golden-hour-ger-pipeline`](https://github.com/chadjosewski/golden-hour-ger-pipeline) (A#6),
[`golden-hour-style-agent`](https://github.com/chadjosewski/golden-hour-style-agent) (A#7).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/charts/narrative-dark.svg">
  <img alt="Line chart of Reyes's trust over five turns in two sessions: both at 0 through turn 3, then the loyal session rises to +1 and the betrayal session falls to -2." src="docs/charts/narrative-light.svg" width="800">
</picture>

*From the two committed transcripts for [`fixtures/session-02-loyal.txt`](fixtures/session-02-loyal.txt) and [`fixtures/session-03-betrayal.txt`](fixtures/session-03-betrayal.txt): the same inputs through turn 3, one different choice at turn 4.*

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
| `promises` | promises the player has made, verbatim, when the interpreter judges the line to be an action rather than pure speech (see "What is verified vs. not" — this is currently not 100% reliable) |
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

This project shipped its ledger twice. The story of why is the honest
answer to this section.

**First live run** (archived at
[`transcripts/archive-first-run-starved/`](transcripts/archive-first-run-starved/)):
all three fixtures ran clean, but every turn's `facts_set`/`facts_appended`
came back empty — no tourniquet, no promise, no trust change ever reached
the structured ledger, even on turns whose narration described exactly
those events.

**First diagnosis (wrong)**: claude-opus-5's adaptive thinking is on by
default and counts inside `max_tokens`, and the interpreter's original
budget was a lowball 1000 — the textbook "don't starve max_tokens" trap. A
probe raised both budgets to `MAX_TOKENS_DELTA` budget (8000) and set
`output_config={"effort": "low"}` on the interpreter call, then re-ran
`fixtures/session-02-loyal.txt` alone
([`transcripts/archive-first-run-starved/session-20260822-204101-909603-e5a6.jsonl`](transcripts/archive-first-run-starved/session-20260822-204101-909603-e5a6.jsonl)).
Deltas were STILL empty — and the newly-added usage capture proved the
starvation theory wrong on contact: every interpreter call across all 5
turns returned `stop_reason: "end_turn"` (never `max_tokens`) with
`output_tokens` of only 40-87, nowhere near the cap. The model wasn't being
cut off; with budget to spare it was choosing to emit almost nothing.

**Second diagnosis (right)**: `LedgerDelta.facts_set`/`facts_appended` were
an open `dict[str, FactValue]` with no fixed key set — a JSON schema shape
that compiles to free-form `additionalProperties`, and the API's
structured-output enforcement is built around CLOSED schemas. Under that
constraint an open-keyed object degenerates to `{}`. Both fields also
carried Python defaults, so they weren't even `required` in the schema —
two independent reasons for the model/grammar to land on empty. `effort:
"low"` likely made it worse by rewarding the cheapest valid completion.

**The fix**: `schema.py`'s `LedgerDelta` now uses `facts_set: list[FactWrite]`
/ `facts_appended: list[FactAppend]` — closed, fully-required objects (a
`path` string plus a `value`/`item` string, no optional fields, no open
keys) — and `effort: "low"` was removed. A single standalone probe call
proved it immediately: given "I kneel next to Dane, get the tourniquet from
my kit high on his thigh and crank the windlass until the bleeding stops.",
the interpreter returned `facts_set` containing
`casualty.tourniquet_applied`, `casualty.bleeding_controlled`, AND
`inventory.tourniquets` (it inferred the kit count dropped by one), with a
complete real sentence for `action_summary` — 222 output tokens,
`stop_reason: "end_turn"`. All three fixtures were then re-run in full
against the fixed schema; those transcripts are what the rest of this
README, and the rubric map above, describe.

**The moment itself** — turn 6 of
[`transcripts/session-20260822-205553-959736-ef4f.jsonl`](transcripts/session-20260822-205553-959736-ef4f.jsonl)
(`fixtures/session-01.txt`): the player re-asks Reyes a question already
answered at turn 1. Reyes answers it, then adds, unprompted: *"I'm not
going to pretend that didn't cost me something. If you're asking because
you didn't write it down, write it down. If you're asking because you're
checking whether I'll say the same thing twice... then you got your
answer."* In the same turn, Dane — who wasn't the one asked — independently
notices the repetition too: *"You already knew that. [...] You asked her
that when we got in here."* — and pivots to a second, separate open thread
(the promise from turn 3) that neither character was prompted to revisit.
Two characters, in one turn, both catching the same continuity detail from
different angles, entirely from the rolling transcript window.

**One more honest thing this run exposed**: the turn-3 promise ("I'm not
leaving you behind...") was classified `was_action: false` (the
ActionInterpreter treats speaking a promise as dialogue, not a world
action) in BOTH `fixtures/session-01.txt` and
`fixtures/session-03-betrayal.txt` — so cycle 1's `was_action` guard (built
for the opposite failure mode: stopping a misbehaving turn from mutating
facts) correctly rejected the append, and `ledger.promises` ends the
session empty in both of those transcripts, even though the promise is
real, repeated, and the DM never contradicts it.
`fixtures/session-02-loyal.txt` happened to restate the same promise text
on a later turn that WAS classified as an action, so that one transcript's
`promises` list is non-empty. The turn-6 callback above still works —
because it comes from the transcript window, not from `ledger.promises` —
but the `promises` field itself is not yet reliably populated. Flagged
here rather than smoothed over; not fixed in this pass.

## What is verified vs. not

- **Verified offline** (pytest, no key, no network): ledger merge for
  nested-scalar sets and list appends against the closed list-of-objects
  delta shape (`FactWrite`/`FactAppend`); that `history` gains exactly one
  entry every turn regardless of whether anything else changed; unknown
  top-level and unknown-field paths are dropped and reported rather than
  applied; type coercion (string→bool, string→int, float→int) and rejection
  of values that don't coerce; `npc_trust.reyes` clamping to [-3, 3]; that a
  non-action turn (`was_action=false`) cannot mutate facts even if the model
  populates them; that both system prompts carry the ledger schema/rules and
  both user prompts carry the full current ledger; the transcript writer's
  naming, uniqueness, and append-only JSONL behavior; and a fake-client run
  of the full interpret→merge→narrate→transcript loop through the CLI's own
  `run_session`.
- **Verified by the live run** (three fixtures, re-run against the fixed
  schema — see "A moment that surprised us"): the ActionInterpreter reliably
  writes real facts to the ledger — tourniquet application, inventory
  decrements, `npc_trust` movement, and emergent `flags` all appear across
  every transcript on a `was_action: true` turn. The loyalty/betrayal
  divergence is now attributable to the LEDGER itself, not just prose:
  `fixtures/session-02-loyal.txt` ends with `npc_trust.reyes = 1` and flags
  `carrying_casualty`/`left_culvert_cover`
  ([`transcripts/session-20260822-205317-756760-2c38.jsonl`](transcripts/session-20260822-205317-756760-2c38.jsonl)),
  while `fixtures/session-03-betrayal.txt` ends with `npc_trust.reyes = -2`
  and flags `proposed_abandoning_dane`/`dane_heard_abandonment`
  ([`transcripts/session-20260822-205900-787266-f31c.jsonl`](transcripts/session-20260822-205900-787266-f31c.jsonl))
  — genuinely different ledger state, and Reyes's final-turn dialogue
  diverges to match it: cooperative-but-measured in the loyal transcript
  versus openly refusing and naming the broken promise in the betrayal
  transcript. The turn-6 consistency callback
  ([`transcripts/session-20260822-205553-959736-ef4f.jsonl`](transcripts/session-20260822-205553-959736-ef4f.jsonl))
  holds, and no `sk-ant` string appears in any committed transcript
  (checked before every commit, first run and re-run alike).
- **Not verified / a known gap, stated honestly**: `ledger.promises` is not
  reliably populated — see the closing item of "A moment that surprised
  us". Two of the three re-run transcripts end the session with an empty
  `promises` list despite a real promise being made, because the
  ActionInterpreter classified that turn as `was_action: false`. The
  Narrator still recalls the promise correctly (from the transcript window,
  not the ledger), so Reactive Dialogue and Consistency are unaffected, but
  the `promises` field of State Tracking specifically is not yet reliable —
  a candidate for a future pass, not fixed here. Also unverified: any turn
  beyond the ones actually played; three fixtures, once each, is evidence,
  not a guarantee.
