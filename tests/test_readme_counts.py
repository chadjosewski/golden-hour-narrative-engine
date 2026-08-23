r"""README count-drift guard.

Banked lesson from Assignments #6/#7: never hand-type a count in README
prose and trust it to stay true. This test parses the "Fixtures" table's
`| \`fixtures/x.txt\` | N | ... |` rows out of README.md and checks each N
against the fixture file's ACTUAL player-turn count, so a fixture edit that
changes turn count without updating the README fails the build instead of
shipping a silently wrong claim.

A few more hand-typed numbers in the README describe code constants
rather than fixture data (the npc_trust clamp range, the transcript
window size fed into the Narrator prompt, and the ActionInterpreter's
max_tokens budget cited in "A moment that surprised us") — those are
guarded below the same way, against the actual constants in ledger.py /
prompts.py / client.py, rather than removed, since they are real
documented facts, not incidental prose. The one count
that WAS removed instead of guarded is the offline test count in the "A
moment that surprised us" section — a raw pytest count has no single source
of truth this file can cheaply import without executing the suite from
inside itself, so the README states no number there at all and points the
reader at `uv run pytest -q` instead.
"""

from __future__ import annotations

import re
from pathlib import Path

from narrative_engine.client import MAX_TOKENS_DELTA
from narrative_engine.ledger import NPC_TRUST_MAX, NPC_TRUST_MIN
from narrative_engine.prompts import TRANSCRIPT_WINDOW_SIZE
from narrative_engine.scripts import read_script_lines

REPO_ROOT = Path(__file__).resolve().parent.parent
README_PATH = REPO_ROOT / "README.md"
FIXTURES_DIR = REPO_ROOT / "fixtures"

ROW_PATTERN = re.compile(r"\|\s*`(fixtures/[\w.\-]+\.txt)`\s*\|\s*(\d+)\s*\|")


def _parse_fixture_table(readme_text: str) -> dict[str, int]:
    return {path: int(count) for path, count in ROW_PATTERN.findall(readme_text)}


def test_readme_lists_every_fixture_file():
    readme_text = README_PATH.read_text(encoding="utf-8")
    documented = set(_parse_fixture_table(readme_text))
    on_disk = {f"fixtures/{p.name}" for p in FIXTURES_DIR.glob("*.txt")}
    assert documented == on_disk, (
        "README fixture table and fixtures/ directory disagree on which "
        f"files exist. Documented: {documented}. On disk: {on_disk}."
    )


def test_readme_turn_counts_match_the_fixture_files():
    readme_text = README_PATH.read_text(encoding="utf-8")
    documented = _parse_fixture_table(readme_text)
    assert documented, "No fixture rows parsed out of README.md — table format changed?"

    for rel_path, claimed_count in documented.items():
        actual_count = len(read_script_lines(REPO_ROOT / rel_path))
        assert actual_count == claimed_count, (
            f"README claims {rel_path} has {claimed_count} turn(s), but it "
            f"actually has {actual_count}. Update the README's Fixtures table."
        )


def test_readme_npc_trust_bounds_match_the_ledger_constants():
    readme_text = README_PATH.read_text(encoding="utf-8")
    range_prose = f"{NPC_TRUST_MIN} to +{NPC_TRUST_MAX}"
    range_bracket = f"[{NPC_TRUST_MIN}, {NPC_TRUST_MAX}]"
    assert range_prose in readme_text, (
        f"README should state the npc_trust range as '{range_prose}' to match "
        "ledger.NPC_TRUST_MIN/NPC_TRUST_MAX — update the README or the constants."
    )
    assert range_bracket in readme_text, (
        f"README should state the npc_trust clamp as '{range_bracket}' to match "
        "ledger.NPC_TRUST_MIN/NPC_TRUST_MAX — update the README or the constants."
    )


def test_readme_transcript_window_matches_the_prompts_constant():
    readme_text = README_PATH.read_text(encoding="utf-8")
    window_prose = f"last {TRANSCRIPT_WINDOW_SIZE} turns"
    assert window_prose in readme_text, (
        f"README should state '{window_prose}' to match "
        "prompts.TRANSCRIPT_WINDOW_SIZE — update the README or the constant."
    )


def test_readme_max_tokens_delta_matches_the_client_constant():
    # Whitespace-normalized (single spaces) so a hard line-wrap in the
    # README's prose can't defeat a plain substring check the way it would
    # if the claim happened to wrap across a markdown source line.
    readme_text = " ".join(README_PATH.read_text(encoding="utf-8").split())
    claim = f"MAX_TOKENS_DELTA` budget ({MAX_TOKENS_DELTA})"
    assert claim in readme_text, (
        f"README should cite the ActionInterpreter's max_tokens budget as "
        f"{MAX_TOKENS_DELTA} to match client.MAX_TOKENS_DELTA — update the "
        "README or the constant."
    )
