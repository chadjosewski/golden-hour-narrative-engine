"""Transcript writer: unique per-session filenames, one JSON object per line."""

from __future__ import annotations

from pathlib import Path

from narrative_engine.transcript import append_turn, new_transcript_path, read_turns


def test_new_transcript_path_matches_naming_convention(tmp_path: Path):
    path = new_transcript_path(tmp_path)
    assert path.parent == tmp_path
    assert path.name.startswith("session-")
    assert path.name.endswith(".jsonl")
    # No file created until the first write.
    assert not path.exists()


def test_append_turn_creates_parent_dirs_and_writes_one_line(tmp_path: Path):
    path = tmp_path / "nested" / "session-test.jsonl"
    append_turn(path, {"turn": 1, "player_input": "hello", "ledger_after": {"a": 1}})
    assert path.exists()
    records = read_turns(path)
    assert len(records) == 1
    assert records[0]["turn"] == 1
    assert records[0]["ledger_after"] == {"a": 1}


def test_append_turn_accumulates_multiple_records_in_order(tmp_path: Path):
    path = tmp_path / "session-test.jsonl"
    for turn in range(1, 4):
        append_turn(path, {"turn": turn, "player_input": f"turn {turn}"})
    records = read_turns(path)
    assert [r["turn"] for r in records] == [1, 2, 3]


def test_read_turns_on_missing_file_returns_empty_list(tmp_path: Path):
    assert read_turns(tmp_path / "does-not-exist.jsonl") == []


def test_append_turn_handles_non_ascii_narration(tmp_path: Path):
    path = tmp_path / "session-test.jsonl"
    append_turn(path, {"turn": 1, "narration": "Reyes says: “stay low.”"})
    records = read_turns(path)
    assert records[0]["narration"] == "Reyes says: “stay low.”"


def test_new_transcript_path_is_distinct_for_two_calls_in_the_same_second(tmp_path: Path):
    """Second-precision timestamps alone would collide for two sessions
    started back to back (exactly what running the README's live-run
    commands in a row invites) and silently interleave their turns into one
    file. The uniqueness suffix must prevent that even when both calls land
    in the same wall-clock second, which two calls made this close together
    always will.
    """
    first = new_transcript_path(tmp_path)
    second = new_transcript_path(tmp_path)
    assert first != second
