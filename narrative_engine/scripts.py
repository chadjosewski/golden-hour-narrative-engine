"""Reading a scripted-session fixture file into an ordered list of player turns.

A tiny module of its own (rather than a private helper buried in
__main__.py) so both the CLI and the README count-drift test
(tests/test_readme_counts.py) read fixtures the exact same way — the turn
count a fixture "has" is defined once, here.
"""

from __future__ import annotations

from pathlib import Path


def read_script_lines(path: Path) -> list[str]:
    """One player turn per non-blank, non-comment (#) line, in file order."""
    lines: list[str] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        lines.append(line)
    return lines
