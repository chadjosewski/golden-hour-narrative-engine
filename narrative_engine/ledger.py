"""The facts ledger: schema, defaults, and the deterministic merge/validate.

This module never imports ``anthropic`` and never touches the network. That
is the point — the ledger is the one thing in this project that must be
trustworthy independent of what a model call returns, so the whitelist of
paths a ``LedgerDelta`` may touch, the type each path coerces to, and the
merge itself all live here as plain, unit-tested Python.

Ledger shape (see README "What the ledger tracks" for the player-facing
version of this):

    scene: {location, time_elapsed_min, threat_level}
    casualty: {name, bleeding_controlled, tourniquet_applied, conscious,
               assessed, condition_notes[]}
    inventory: {tourniquets, bandages, morphine, radio_working}
    npc_trust: {reyes: -3..+3 int}
    promises: [str, ...]
    flags: {str: bool|str, ...}   # open map for emergent, non-schema facts
    history: [str, ...]           # one-line action summary, every turn
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .schema import LedgerDelta

Ledger = dict[str, Any]

# --------------------------------------------------------------------------
# Whitelist: the only dotted paths an interpreter delta may SET or APPEND to.
# Anything else — including a plausible-looking but unlisted path like
# "casualty.pulse_rate" — is dropped by merge_delta rather than trusted.
# --------------------------------------------------------------------------

KNOWN_SET_PATHS: dict[str, type] = {
    "scene.location": str,
    "scene.time_elapsed_min": int,
    "scene.threat_level": str,
    "casualty.bleeding_controlled": bool,
    "casualty.tourniquet_applied": bool,
    "casualty.conscious": bool,
    "casualty.assessed": bool,
    "inventory.tourniquets": int,
    "inventory.bandages": int,
    "inventory.morphine": int,
    "inventory.radio_working": bool,
    "npc_trust.reyes": int,
}

KNOWN_APPEND_PATHS: dict[str, type] = {
    "casualty.condition_notes": str,
    "promises": str,
}

# Facts under "flags." are an intentionally open map for emergent facts the
# scenario schema didn't anticipate (e.g. "flags.ambush_direction"). The key
# after the prefix is free-form; the value must still be a plain bool or str
# (never a list/dict) so the ledger stays flat and JSON-printable.
FLAG_PREFIX = "flags."

NPC_TRUST_MIN = -3
NPC_TRUST_MAX = 3


def new_ledger() -> Ledger:
    """A fresh, independent copy of the starting ledger.

    A function rather than a shared module-level constant on purpose: a
    module-level mutable dict would let one test's (or one session's) in-place
    edits bleed into the next caller's "fresh" ledger.
    """
    return {
        "scene": {
            "location": (
                "Crossroads Aid Station — a roadside culvert 40m off the "
                "ambush kill zone"
            ),
            "time_elapsed_min": 0,
            "threat_level": "high",
        },
        "casualty": {
            "name": "Dane",
            "bleeding_controlled": False,
            "tourniquet_applied": False,
            "conscious": True,
            "assessed": False,
            "condition_notes": [],
        },
        "inventory": {
            "tourniquets": 2,
            "bandages": 3,
            "morphine": 1,
            "radio_working": True,
        },
        "npc_trust": {"reyes": 0},
        "promises": [],
        "flags": {},
        "history": [],
    }


def _coerce(value: Any, target_type: type) -> Any:
    """Coerce a JSON-ish scalar to ``target_type``, or raise ValueError/TypeError."""
    if target_type is bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"true", "yes", "1"}:
                return True
            if lowered in {"false", "no", "0"}:
                return False
        raise ValueError(f"cannot coerce {value!r} to bool")

    if target_type is int:
        # Reject bool explicitly — bool is a subclass of int in Python, and a
        # stray True/False slipping into e.g. inventory.tourniquets would be
        # a silent, confusing corruption rather than a caught error.
        if isinstance(value, bool):
            raise ValueError(f"cannot coerce bool {value!r} to int")
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(round(value))
        if isinstance(value, str):
            return int(round(float(value.strip())))
        raise TypeError(f"cannot coerce {value!r} to int")

    if target_type is str:
        if isinstance(value, str):
            return value
        if isinstance(value, bool):
            # Avoid Python's "True"/"False" capitalization leaking into
            # prose-facing ledger strings from a stray type mismatch.
            return "true" if value else "false"
        return str(value)

    raise TypeError(f"unsupported target type {target_type!r}")


def _apply_set(ledger: Ledger, path: str, raw_value: Any, rejected: list[str]) -> None:
    if path.startswith(FLAG_PREFIX):
        key = path[len(FLAG_PREFIX) :]
        if not key or "." in key:
            rejected.append(f"{path}: invalid flag key")
            return
        if isinstance(raw_value, (list, dict)):
            rejected.append(f"{path}: flags may only hold bool or str values")
            return
        # FactWrite.value always arrives as a plain string (the wire schema
        # has no bool type — see schema.py). Flags are documented as
        # bool|str, so recognize the canonical boolean spellings and store a
        # real Python bool; anything else stays a free-text string.
        if isinstance(raw_value, str) and raw_value.strip().lower() in ("true", "false"):
            ledger["flags"][key] = raw_value.strip().lower() == "true"
            return
        ledger["flags"][key] = raw_value
        return

    target_type = KNOWN_SET_PATHS.get(path)
    if target_type is None:
        rejected.append(f"{path}: unknown fact path")
        return

    try:
        coerced = _coerce(raw_value, target_type)
    except (TypeError, ValueError) as exc:
        rejected.append(f"{path}: {exc}")
        return

    if path == "npc_trust.reyes":
        coerced = max(NPC_TRUST_MIN, min(NPC_TRUST_MAX, coerced))
    if path in ("scene.time_elapsed_min", "inventory.tourniquets", "inventory.bandages", "inventory.morphine"):
        coerced = max(0, coerced)

    section, field = path.split(".", 1)
    ledger[section][field] = coerced


def _apply_append(ledger: Ledger, path: str, raw_value: Any, rejected: list[str]) -> None:
    if path not in KNOWN_APPEND_PATHS:
        rejected.append(f"{path}: unknown append path")
        return

    try:
        item = _coerce(raw_value, str).strip()
    except (TypeError, ValueError) as exc:
        rejected.append(f"{path}: {exc}")
        return
    if not item:
        rejected.append(f"{path}: empty append item")
        return

    if "." in path:
        section, field = path.split(".", 1)
        ledger[section][field].append(item)
    else:
        ledger[path].append(item)


def merge_delta(ledger: Ledger, delta: LedgerDelta) -> tuple[Ledger, list[str]]:
    """Apply a validated, coerced ``delta`` to a copy of ``ledger``.

    Pure and deterministic: same ``(ledger, delta)`` in, same
    ``(ledger_after, rejected)`` out, no model call, no I/O. Unknown paths
    (a top-level key the schema doesn't define, or a known section with an
    undefined field) and values that cannot be coerced to the target type
    are dropped rather than applied, and are returned in ``rejected`` as
    "path: reason" strings for the caller to log — a malformed field in an
    otherwise-good delta should not throw away the rest of the turn.

    ``delta.was_action`` is enforced here, not just requested in the prompt:
    the ActionInterpreter is instructed to leave ``facts_set``/
    ``facts_appended`` empty on a pure dialogue/question turn, but code must
    not trust that instruction — a misbehaving model turn that answers a
    question yet also proposes facts must not mutate the ledger. When
    ``was_action`` is False, every entry in ``facts_set``/``facts_appended``
    is dropped and reported in ``rejected`` instead of applied.

    ``history`` gets exactly one new entry every call, from
    ``delta.action_summary`` — this is what makes "history[] appended every
    turn" true even for a pure-dialogue turn that sets and appends nothing,
    and it happens regardless of ``was_action``.
    """
    new_ledger = deepcopy(ledger)
    rejected: list[str] = []

    if delta.was_action:
        for fact in delta.facts_set:
            _apply_set(new_ledger, fact.path, fact.value, rejected)

        for fact in delta.facts_appended:
            _apply_append(new_ledger, fact.path, fact.item, rejected)
    else:
        for fact in delta.facts_set:
            rejected.append(f"{fact.path}: ignored — was_action is False")
        for fact in delta.facts_appended:
            rejected.append(f"{fact.path}: ignored — was_action is False")

    summary = (delta.action_summary or "").strip() or "(no action recorded)"
    new_ledger["history"].append(summary)

    return new_ledger, rejected
