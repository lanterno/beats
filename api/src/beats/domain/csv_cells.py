"""Text somebody typed, in a CSV file the API writes."""

import re

_STARTS_A_FORMULA = re.compile(r"[=+\-@\t\r]")


def typed_cell(text: str | None) -> str:
    """A cell of text somebody typed: a note, a tag, a name. An apostrophe goes in
    front of one that a spreadsheet would otherwise run as a formula, since who opens
    the file is often not who typed it: an employer opens the notes of its members.
    The web app's own files have the same rule (`typedCsvCell` in
    ui/client/shared/lib/csv.ts). Never for a figure of ours, which it would make text."""
    if not text:
        return ""
    return f"'{text}" if _STARTS_A_FORMULA.match(text) else text
