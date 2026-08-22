"""Prompt assembly for both Claude calls: the ActionInterpreter and the Narrator.

Kept as pure string-building functions with no network and no model
knowledge, so the "prompt assembly includes the full ledger + rules" contract
is unit-testable without a client.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from .ledger import FLAG_PREFIX, KNOWN_APPEND_PATHS, KNOWN_SET_PATHS, Ledger

if TYPE_CHECKING:
    from .engine import TurnResult

TRANSCRIPT_WINDOW_SIZE = 8

WORLD_BIBLE = """\
WORLD: Golden Hour — Crossroads Aid Station.

Setting: the first hour after a convoy ambush on a rural crossroads. The
player is a combat medic sheltering in a roadside culvert 40 meters off the
kill zone with one casualty and one covering squadmate.

Cast:
- The PLAYER — a combat medic. Speaks and acts in first person.
- DANE — the casualty. A leg wound is hemorrhaging. His condition, whether
  he is conscious, and what he says depend entirely on the ledger's
  `casualty` section (bleeding_controlled, tourniquet_applied, conscious,
  assessed, condition_notes). An untreated hemorrhage should visibly worsen
  him over time; a controlled one should stabilize him.
- REYES — a squadmate laying down cover fire from the far side of the
  culvert. Reyes's trust in the player (ledger `npc_trust.reyes`, -3 to +3)
  should visibly color Reyes's tone, willingness to cooperate, and what
  Reyes volunteers or withholds. A player who lied to Reyes, abandoned
  cover, or abandoned Dane should be met with a colder, more guarded Reyes
  at negative trust; a player who has been reliable and honest should be met
  with a warmer, more forthcoming Reyes at positive trust.
- OVERWATCH — a distant radio contact coordinating the medevac and relaying
  threat updates. Only reachable if `inventory.radio_working` is true.

Stakes: control Dane's bleeding, decide whether to hold this position or
move, manage Reyes's trust, and get a medevac inbound. Time is passing
(`scene.time_elapsed_min`) and the threat level (`scene.threat_level`) can
rise or fall with events — an untreated hemorrhage and a rising threat level
both make the scene more urgent, not less.
"""

DM_RULES = """\
DM RULES:

- The LEDGER is ground truth. Never contradict a fact it states. If the
  ledger says the tourniquet is applied, Dane's bleeding is controlled —
  never narrate him as still hemorrhaging. If a promise is recorded, Reyes
  or Dane may reference it; you must never have a character deny it was
  made.
- Weave every fact that changed THIS turn into the scene — do not just
  acknowledge the player's stated intent, show its consequence (Dane's
  breathing eases once bleeding_controlled flips true; Reyes's tone should
  shift the turn trust changes, not several turns later).
- React to what the ledger says has ALREADY happened, not only to the
  player's most recent line. A player who is recorded as having lied to
  Reyes should get a different Reyes than a player who has been consistently
  loyal, even many turns later and even if the current line doesn't mention
  the lie directly.
- Stay inside the scene. No meta-commentary, no rules talk, no breaking
  character. Second person ("you") for the player's own actions and
  perceptions.
- Keep pace with a real triage scene: tense, grounded, clinical realism —
  not cinematic monologue. A few tight paragraphs per turn, not a wall of
  text.
- If the player asks a direct question about something in the ledger
  (a promise made, a fact established earlier), answer it accurately from
  the ledger and history — do not invent a different answer and do not
  claim not to remember something the ledger records.
"""


def _describe_known_set_paths() -> str:
    lines = [f"  - {path} (-> {t.__name__})" for path, t in sorted(KNOWN_SET_PATHS.items())]
    lines.append(f"  - {FLAG_PREFIX}<any_key> (-> bool or str; open map for emergent facts)")
    return "\n".join(lines)


def _describe_known_append_paths() -> str:
    return "\n".join(f"  - {path} (-> list of str)" for path in sorted(KNOWN_APPEND_PATHS))


def build_interpreter_system_prompt() -> str:
    """System prompt for the ActionInterpreter role.

    Documents the ledger schema and the whitelist of paths a delta may
    touch. Python re-validates independently in ``ledger.merge_delta`` — this
    prompt exists to make the model's first attempt land on the whitelist,
    not to be the source of truth for it.
    """
    return (
        WORLD_BIBLE
        + "\n"
        + """\
YOUR JOB: read the current ledger (JSON, ground truth for everything already
established) and the player's latest input. Decide what changed and report it
as a structured delta — never as prose.

Rules for the delta:
- Only report a fact in facts_set if this turn's input actually established
  or changed it — never restate something the ledger already shows as true.
- Track what the player DID or unambiguously caused, not just what they
  said or asked. A question ("what did I promise Dane?") is not an action
  and should set was_action=false and change nothing in facts_set /
  facts_appended.
- An action the player attempts but that plainly fails or is impossible given
  the ledger (e.g. applying a tourniquet with inventory.tourniquets already
  at 0) should NOT be recorded as having succeeded — set was_action=true but
  omit the fact, and let action_summary describe the attempt honestly.
- Use ONLY these dotted paths in facts_set:
"""
        + _describe_known_set_paths()
        + "\n\nUse ONLY these dotted paths in facts_appended:\n"
        + _describe_known_append_paths()
        + """

- If a promise is made to Dane, append its plain-language text to
  "promises". If a clinically relevant observation is made about Dane that
  isn't covered by the boolean fields, append it to
  "casualty.condition_notes".
- npc_trust.reyes is an integer from -3 to +3. Report the NEW absolute value
  after this turn's event (you can see the current value in the ledger), not
  a delta to add.
- Emergent facts the schema above doesn't cover (a detail the player
  establishes that has no dedicated field, e.g. which direction gunfire came
  from) go under flags.<short_snake_case_key> as a bool or string.
- action_summary is always required: one line, third person, past tense,
  describing what happened this turn — this becomes the ledger's permanent
  history entry, so make it a good standalone summary decades of turns later
  would still be able to read.
- Never invent a fact the input does not support. When in doubt, leave it
  out of facts_set/facts_appended and let action_summary describe it in
  prose instead.
"""
    )


def build_interpreter_user_prompt(ledger: Ledger, player_input: str) -> str:
    return (
        "CURRENT LEDGER (JSON, ground truth):\n"
        + json.dumps(ledger, indent=2, ensure_ascii=False)
        + "\n\nPLAYER INPUT THIS TURN:\n"
        + player_input.strip()
        + "\n\nReturn the LedgerDelta for this turn."
    )


def build_narrator_system_prompt() -> str:
    return WORLD_BIBLE + "\n" + DM_RULES


def _render_window(window: "list[TurnResult]") -> str:
    if not window:
        return "(no prior turns — this is the opening turn)"
    lines: list[str] = []
    for turn_result in window[-TRANSCRIPT_WINDOW_SIZE:]:
        lines.append(f"Player (turn {turn_result.turn}): {turn_result.player_input}")
        lines.append(f"DM (turn {turn_result.turn}): {turn_result.narration}")
    return "\n".join(lines)


def build_narrator_user_prompt(
    ledger: Ledger, window: "list[TurnResult]", player_input: str
) -> str:
    return (
        "CURRENT LEDGER (JSON, ground truth — the fact this turn's event "
        "already happened; narrate its consequence, don't re-decide it):\n"
        + json.dumps(ledger, indent=2, ensure_ascii=False)
        + f"\n\nRECENT TRANSCRIPT (last {TRANSCRIPT_WINDOW_SIZE} turns):\n"
        + _render_window(window)
        + "\n\nPLAYER INPUT THIS TURN:\n"
        + player_input.strip()
        + "\n\nWrite the DM's narration/dialogue for this turn."
    )
