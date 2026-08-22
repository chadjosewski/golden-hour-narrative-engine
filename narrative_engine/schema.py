"""The structured-output contract for the ActionInterpreter role.

``LedgerDelta`` is deliberately small and generic — it does not know the
ledger's schema. ``ledger.py`` owns the whitelist of paths a delta is allowed
to touch and the types each path coerces to; this module only shapes what the
model is allowed to hand back so ``client.messages.parse()`` can validate the
JSON shape before Python ever sees it.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

# A fact value the interpreter can SET at a dotted ledger path. Deliberately
# excludes list/dict so a delta can never smuggle a whole sub-object into one
# field — appends go through facts_appended, and any single field write must
# resolve to one scalar.
FactValue = str | int | float | bool


class LedgerDelta(BaseModel):
    """What the ActionInterpreter is allowed to report changed this turn.

    ``facts_set`` and ``facts_appended`` are read by ``ledger.merge_delta``,
    which is the sole authority on which dotted paths exist and what they
    coerce to — an unknown or malformed path here is dropped there, not
    trusted. ``action_summary`` is appended to the ledger's ``history`` list
    every turn regardless of whether anything else changed, so the ledger
    always has a full action log even for pure dialogue/question turns.
    """

    facts_set: dict[str, FactValue] = Field(
        default_factory=dict,
        description=(
            "Dotted-path -> new value for facts the player's turn "
            "established or changed, e.g. {'casualty.tourniquet_applied': "
            "true, 'npc_trust.reyes': -1}. Only include a path if this turn "
            "actually changed or newly established it — never restate facts "
            "that were already true before this turn."
        ),
    )
    facts_appended: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Dotted-path -> single string item to append to a ledger list "
            "this turn, e.g. {'promises': \"Not leaving you behind.\"}. Only "
            "for list-valued paths (promises, casualty.condition_notes)."
        ),
    )
    action_summary: str = Field(
        description=(
            "One line, third person, past tense summary of what the player "
            "did or said this turn — becomes the ledger's history "
            "entry for this turn. Always required, even for pure dialogue "
            "or questions with no world-state change."
        )
    )
    was_action: bool = Field(
        description=(
            "True if the player's input performed or attempted a concrete "
            "action in the world (treating a wound, moving, giving an "
            "order, lying to an NPC, etc). False if the turn was purely "
            "speech, a question, or an in-character remark with no "
            "attempted world effect."
        )
    )
