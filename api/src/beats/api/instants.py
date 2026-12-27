"""Instants a request sends: refused with a 422 naming the field when a day has
to be read off one and none can be. The calendar ends at years 1 and 9999, in
UTC and in every other timezone."""

from datetime import UTC, date, datetime
from typing import Annotated

from pydantic import AfterValidator

from beats.domain.utils import normalize_tz

# Nothing kept here was worked before it. A date field hands on a year as far as it is
# typed, so that 2026 is the year 2 at its first digit.
_FIRST_WORKED = datetime(1970, 1, 1, tzinfo=UTC)


def in_utc(instant: datetime) -> datetime:
    """The instant in UTC, a naive one being UTC already. 0001-01-01T00:30+05:00
    is in the year before the first, and a ValueError."""
    try:
        return normalize_tz(instant).astimezone(UTC)
    except OverflowError:
        msg = "must have a date in UTC"
        raise ValueError(msg) from None


def dated_everywhere(instant: datetime) -> datetime:
    """The instant as sent, if it has a date in UTC that is not the calendar's
    first or last: one on those can have no date in another timezone."""
    if in_utc(instant).date() in (date.min, date.max):
        msg = "must not be on the calendar's first or last day"
        raise ValueError(msg)
    return instant


def worked(instant: datetime) -> datetime:
    """The instant as sent, if somebody could have worked at it."""
    if in_utc(dated_everywhere(instant)) < _FIRST_WORKED:
        msg = "must not be before 1970"
        raise ValueError(msg)
    return instant


# A bound to read by, which may be the calendar's own.
Bound = Annotated[datetime, AfterValidator(in_utc)]
# An instant to keep, which is later read in any timezone.
Instant = Annotated[datetime, AfterValidator(dated_everywhere)]
# When a person worked.
Worked = Annotated[datetime, AfterValidator(worked)]
