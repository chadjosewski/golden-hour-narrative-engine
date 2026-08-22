"""The two live Anthropic roles: ActionInterpreter and Narrator.

Both are thin wrappers — all scenario/rule content lives in prompts.py, all
ledger trust lives in ledger.py. ``anthropic`` is imported lazily inside
``__init__`` (not at module top) so importing this module, and everything
that transitively imports it, never requires the SDK to be installed or the
network to be reachable — offline tests never construct these classes.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from .ledger import Ledger
from .prompts import (
    build_interpreter_system_prompt,
    build_interpreter_user_prompt,
    build_narrator_system_prompt,
    build_narrator_user_prompt,
)
from .schema import LedgerDelta

if TYPE_CHECKING:
    from .engine import TurnResult

# Exact model string per project direction — no date suffix, overridable via
# --model / NARRATIVE_ENGINE_MODEL. Thinking is ON by default on this model:
# the `thinking` param is deliberately never sent (omitting it runs adaptive
# thinking). temperature/top_p and assistant prefill are removed on this
# model and are never sent either.
DEFAULT_MODEL = "claude-opus-5"

MAX_TOKENS_DELTA = 1000
MAX_TOKENS_NARRATION = 2000


class ModelCallError(RuntimeError):
    """A role call failed or returned nothing usable.

    Covers SDK transport/rate-limit/status errors (caught most-specific-first
    below) and empty-reply cases. The CLI catches this and reports a clean
    message instead of a raw traceback; it never quietly fabricates a delta
    or narration.
    """


def resolve_model(override: str | None = None) -> str:
    """--model flag > NARRATIVE_ENGINE_MODEL env var > DEFAULT_MODEL."""
    return override or os.environ.get("NARRATIVE_ENGINE_MODEL") or DEFAULT_MODEL


def _handle_call_errors(anthropic_module, exc: Exception, *, role: str):
    """Re-raise SDK errors as ModelCallError, most-specific exception first."""
    if isinstance(exc, anthropic_module.RateLimitError):
        raise ModelCallError(f"{role}: rate limited by the Claude API: {exc}") from exc
    if isinstance(exc, anthropic_module.APIStatusError):
        raise ModelCallError(
            f"{role}: Claude API returned status {exc.status_code}: {exc}"
        ) from exc
    if isinstance(exc, anthropic_module.APIConnectionError):
        raise ModelCallError(f"{role}: could not reach the Claude API: {exc}") from exc
    raise ModelCallError(f"{role}: unexpected error calling the Claude API: {exc}") from exc


class ActionInterpreter:
    """Turns (current ledger, raw player input) into a structured LedgerDelta.

    Uses ``client.messages.parse(..., output_format=LedgerDelta)`` — the
    recommended structured-outputs helper, not the deprecated raw
    ``output_format={...}`` dict form (that form is only accepted, in
    deprecated fashion, by ``messages.create``; the helper's
    ``output_format=<PydanticModel>`` argument is the current, supported
    form).
    """

    def __init__(self, *, model: str | None = None) -> None:
        import anthropic  # lazy: keep offline paths free of the SDK import

        self._anthropic = anthropic
        self.model = resolve_model(model)
        self._client = anthropic.Anthropic()

    def interpret(self, ledger: Ledger, player_input: str) -> LedgerDelta:
        try:
            response = self._client.messages.parse(
                model=self.model,
                max_tokens=MAX_TOKENS_DELTA,
                system=build_interpreter_system_prompt(),
                messages=[
                    {
                        "role": "user",
                        "content": build_interpreter_user_prompt(ledger, player_input),
                    }
                ],
                output_format=LedgerDelta,
            )
        except Exception as exc:  # noqa: BLE001 — narrowed to SDK types below
            _handle_call_errors(self._anthropic, exc, role="ActionInterpreter")

        parsed = response.parsed_output
        if parsed is None:
            raise ModelCallError(
                "ActionInterpreter: reply did not parse into a LedgerDelta "
                f"(stop_reason={getattr(response, 'stop_reason', 'unknown')})"
            )
        return parsed


class Narrator:
    """Turns (post-merge ledger, recent-turn window, player input) into DM prose."""

    def __init__(self, *, model: str | None = None) -> None:
        import anthropic  # lazy, same reasoning as ActionInterpreter

        self._anthropic = anthropic
        self.model = resolve_model(model)
        self._client = anthropic.Anthropic()

    def narrate(
        self, ledger: Ledger, window: "list[TurnResult]", player_input: str
    ) -> str:
        try:
            response = self._client.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS_NARRATION,
                system=build_narrator_system_prompt(),
                messages=[
                    {
                        "role": "user",
                        "content": build_narrator_user_prompt(ledger, window, player_input),
                    }
                ],
            )
        except Exception as exc:  # noqa: BLE001 — narrowed to SDK types below
            _handle_call_errors(self._anthropic, exc, role="Narrator")

        parts = [
            block.text
            for block in response.content
            if getattr(block, "type", None) == "text"
        ]
        if not parts:
            raise ModelCallError(
                "Narrator: reply contained no text "
                f"(stop_reason={getattr(response, 'stop_reason', 'unknown')})"
            )
        return "\n".join(parts).strip()
