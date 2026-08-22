"""JSONL transcript writer — the durable, appended-every-turn session log.

This is the second of the two places a run makes the ledger visible (the
first is the delimited stdout print in __main__.py): after every turn, one
JSON object is appended to a session file, carrying the turn number, the raw
player input, the delta the interpreter proposed, the ledger AFTER merge,
and the DM's narration.
"""

from __future__ import annotations

import json
import secrets
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_TRANSCRIPT_DIR = Path("transcripts")


def new_transcript_path(out_dir: Path = DEFAULT_TRANSCRIPT_DIR) -> Path:
    """A fresh, timestamped ``session-<timestamp>-<unique>.jsonl`` path under ``out_dir``.

    The human-readable second-precision timestamp alone is not unique: two
    sessions started in the same wall-clock second — exactly what running
    the README's three scripted live-run commands back to back invites —
    would collide on the same filename and silently interleave their turns
    into one JSONL file. The suffix (microseconds plus 4 random hex chars)
    makes every path distinct regardless of clock resolution, without losing
    the readable timestamp prefix.

    Does not create the file — ``append_turn`` creates parents and the file
    lazily on first write, so a session that produces zero turns leaves no
    empty transcript behind.
    """
    now = datetime.now()
    timestamp = now.strftime("%Y%m%d-%H%M%S")
    unique_suffix = f"{now.microsecond:06d}-{secrets.token_hex(2)}"
    return out_dir / f"session-{timestamp}-{unique_suffix}.jsonl"


def append_turn(path: Path, record: dict[str, Any]) -> None:
    """Append one JSON-serialized turn record as a line to ``path``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_turns(path: Path) -> list[dict[str, Any]]:
    """Read a transcript back as a list of turn records (used by tests)."""
    if not path.exists():
        return []
    records = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records
