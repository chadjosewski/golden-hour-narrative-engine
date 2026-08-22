"""Golden Hour — Crossroads Aid Station: a virtual Dungeon Master agent.

Two Claude calls per player turn, ledger authoritative in Python:

1. ``ActionInterpreter`` (client.py) reads the current ledger + the player's
   raw input and returns a structured ``LedgerDelta`` (schema.py).
2. ``ledger.merge_delta`` validates and applies that delta to the ledger.
   This step is pure Python — no model, no network — and is what makes the
   ledger trustworthy rather than merely "what the model said happened".
3. ``Narrator`` (client.py) reads the *post-merge* ledger, a rolling window
   of recent turns, and the player's input, and returns the DM's narration.

See ``engine.run_turn`` for how the two calls and the merge are wired
together, and ``__main__.py`` for the CLI that drives a session.
"""

from __future__ import annotations
