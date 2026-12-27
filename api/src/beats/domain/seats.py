"""The seats of an organisation over time (docs/pricing.md, *What a seat is*):
everybody who has joined and not left, whatever their role.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime

from beats.domain.models import Stay

MONTHS_SHOWN = 12


@dataclass(frozen=True)
class MonthSeats:
    """The seats at the end of a month, or now in the month that runs."""

    month: date
    seats: int


def seats_at(stays: Iterable[Stay], at: datetime) -> int:
    """A stay begins at the instant of joining, and is over at that of leaving."""
    return sum(s.joined_at <= at and (s.left_at is None or s.left_at > at) for s in stays)


def seats_by_month(stays: Iterable[Stay], now: datetime) -> list[MonthSeats]:
    """The last twelve months, newest first, from the first in which anybody was
    in. Months are UTC's, as every date of the back office is."""
    stays = list(stays)
    if not stays:
        return []
    first = min(s.joined_at for s in stays)
    months: list[MonthSeats] = []
    at = now
    while len(months) < MONTHS_SHOWN and at >= first:
        begins = datetime(at.year, at.month, 1, tzinfo=UTC)
        months.append(MonthSeats(begins.date(), seats_at(stays, at)))
        # The last instant before this month, which a stay can still end on.
        at = begins - datetime.resolution
    return months
