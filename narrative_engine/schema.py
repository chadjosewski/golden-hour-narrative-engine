"""The structured-output contract for the ActionInterpreter role.

``LedgerDelta`` is deliberately small and generic — it does not know the
ledger's schema. ``ledger.py`` owns the whitelist of paths a delta is allowed
to touch and the types each path coerces to; this module only shapes what the
model is allowed to hand back so ``client.messages.parse()`` can validate the
JSON shape before Python ever sees it.

Facts are a LIST of ``{path, value}`` / ``{path, item}`` objects, not an open
dict. This is deliberate, and replaced an earlier ``dict[str, FactValue]``
design after the first live runs exposed it as broken: a dict with no fixed
key set compiles to a JSON schema with free-form keys
(``additionalProperties``), and the API's structured-output enforcement is
built around CLOSED schemas — a fixed, required set of property names. Under
that constraint, an open-keyed object degenerated to an empty object on every
observed live turn regardless of token budget or model effort (see
README "A moment that surprised us"). A closed list-of-objects schema has no
open keys anywhere: every object has exactly the same REQUIRED fields, so the
model cannot satisfy the schema by omitting them, and an intentionally-empty
turn is expressed with an empty list rather than an omitted key.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class FactWrite(BaseModel):
    """One fact to SET at a dotted ledger path.

    ``value`` is always a string — ``ledger.py``'s existing per-path
    coercion (``_coerce`` in ledger.py) already turns "true"/"false" into
    bool and a numeric string like "2" into int for every whitelisted path,
    so a single-typed string field here costs nothing at the merge layer and
    removes another place (a ``str | int | float | bool`` union) where an
    open/ambiguous field type could tempt constrained decoding toward the
    empty-output case.
    """

    path: str = Field(
        description=(
            "Dotted ledger path this fact belongs to, e.g. "
            "'casualty.tourniquet_applied' or 'npc_trust.reyes'."
        )
    )
    value: str = Field(
        description=(
            "The new value as a string, e.g. 'true', 'false', '-1', "
            "'high'. ledger.py coerces it to the path's real type "
            "(bool/int/str)."
        )
    )


class FactAppend(BaseModel):
    """One item to APPEND to a dotted list-valued ledger path."""

    path: str = Field(
        description=(
            "Dotted list-valued ledger path, e.g. 'promises' or "
            "'casualty.condition_notes'."
        )
    )
    item: str = Field(description="The string to append to that list.")


class LedgerDelta(BaseModel):
    """What the ActionInterpreter is allowed to report changed this turn.

    ``facts_set`` and ``facts_appended`` are read by ``ledger.merge_delta``,
    which is the sole authority on which dotted paths exist and what they
    coerce to — an unknown or malformed path here is dropped there, not
    trusted. ``action_summary`` is appended to the ledger's ``history`` list
    every turn regardless of whether anything else changed, so the ledger
    always has a full action log even for pure dialogue/question turns.

    ``facts_set`` and ``facts_appended`` are REQUIRED (no default) so an
    intentionally-empty turn must be an explicit ``[]`` in the reply — the
    model can never satisfy the schema by omitting the key entirely.
    """

    facts_set: list[FactWrite] = Field(
        description=(
            "Facts the player's turn established or changed this turn, "
            "e.g. [{'path': 'casualty.tourniquet_applied', 'value': "
            "'true'}, {'path': 'npc_trust.reyes', 'value': '-1'}]. Empty "
            "list ([]) if nothing changed. Only include a fact if this "
            "turn actually changed or newly established it — never "
            "restate something the ledger already shows as true."
        )
    )
    facts_appended: list[FactAppend] = Field(
        description=(
            "Items to append to list-valued ledger paths this turn, e.g. "
            "[{'path': 'promises', 'item': 'Not leaving you behind.'}]. "
            "Empty list ([]) if nothing was appended."
        )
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
