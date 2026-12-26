"""What the month sheet beside the app and the Obsidian plug-in take from this code is what
this code gives: the holidays, which move with the library, and the balances their own
arithmetic is held to.
"""

import runpy
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.mark.parametrize("script", ["dump_month_sheet.py", "dump_obsidian.py"])
def test_the_files_are_current(script: str):
    for path, text in runpy.run_path(str(SCRIPTS / script))["files"]().items():
        stale = f"{path.name} is stale: uv run python scripts/{script}"
        assert path.read_text() == text, stale
