"""How a list too long for one answer goes on: the cursor a page ends with.

It says where the page ended and which list it was a page of, so that one sent
back with other arguments is refused rather than read as a place in a list it
was never in.
"""

from __future__ import annotations

import base64
import hashlib
import re
from datetime import datetime
from typing import Any

from beats.coach.reads.base import ToolInputError
from beats.domain.ports import PagePosition
from beats.domain.utils import epoch_ms, from_epoch_ms


def cursor_schema(what: str) -> dict[str, Any]:
    return {
        "type": "string",
        "description": "The next_cursor of the previous answer, with the same other "
        f"arguments, for the {what} after it.",
    }


_CURSOR = re.compile(r"(-?\d{1,15})\.([0-9a-f]{24})\.([0-9a-f]{8})")


def _fingerprint(asked: object) -> str:
    return hashlib.sha256(repr(asked).encode()).hexdigest()[:8]


def cursor_after(at: datetime, last_id: str | None, asked: object) -> str:
    """Where the page ended, the instant and the id of its last entry, and
    what list was asked for. `asked` is whatever decides that, with a `repr`
    that says all of it."""
    raw = f"{epoch_ms(at)}.{last_id}.{_fingerprint(asked)}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def position(cursor: str, asked: object) -> PagePosition | None:
    """The position a cursor names, None for no cursor. Refused when it is not
    one of ours, or is of another list: its place would mean nothing in this
    one, and the answer would look whole while it was not."""
    if not cursor:
        return None
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
    except ValueError:
        raw = ""
    parts = _CURSOR.fullmatch(raw)
    if parts is None:
        raise ToolInputError(
            "cursor could not be read: send the next_cursor of the last answer as it was given"
        )
    if parts[3] != _fingerprint(asked):
        raise ToolInputError(
            "cursor is from a list with other arguments: send the ones it came with, "
            "or leave it out to start again"
        )
    try:
        return PagePosition(from_epoch_ms(int(parts[1])), parts[2])
    except OverflowError:
        raise ToolInputError("cursor could not be read: its date is out of range") from None


def the_rest(next_cursor: str | None) -> str:
    """How a list that stopped short goes on."""
    if next_cursor is None:
        return ", which is the last of them."
    return f'; for the rest, ask again with the same arguments and cursor "{next_cursor}".'
