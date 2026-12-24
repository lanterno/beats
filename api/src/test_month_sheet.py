"""What the month sheet beside the app takes from this code is what this code gives: the
holidays, which move with the library, and the balances its own arithmetic is held to.
"""

import runpy
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "dump_month_sheet.py"


def test_the_sheets_files_are_current():
    for path, text in runpy.run_path(str(SCRIPT))["files"]().items():
        stale = f"{path.name} is stale: uv run python scripts/dump_month_sheet.py"
        assert path.read_text() == text, stale
