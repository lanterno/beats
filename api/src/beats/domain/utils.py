"""Domain utilities.

Datetime convention: all datetimes in the domain layer are UTC-aware.
MongoDB returns naive datetimes; the TzNormalizedModel base class adds
UTC tzinfo on construction. Code should use ``datetime.now(UTC)`` freely
and never need to call ``normalize_tz()`` manually — it's applied
automatically by the model validator.
"""

import re
import unicodedata
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from bson import ObjectId
from pydantic import BaseModel, model_validator

UTC_TZ = ZoneInfo("UTC")


def local_dt(dt: datetime, tz: ZoneInfo) -> datetime:
    """Convert an aware-or-naive-UTC datetime to a localized datetime in ``tz``.

    Naive datetimes are treated as UTC (the DB stores UTC; Mongo may return
    naive datetimes). Use this for ``.hour`` slot math and cross-midnight
    splitting that must run in the user's local wall clock.

    Args:
        dt: A datetime, either UTC-aware or naive (interpreted as UTC).
        tz: The target timezone.

    Returns:
        The same instant expressed in ``tz``.
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(tz)


def local_date(dt: datetime, tz: ZoneInfo) -> date:
    """Convert an aware-or-naive-UTC datetime to the local calendar date in ``tz``.

    Naive datetimes are treated as UTC. Use this for day-bucketing so a
    late-evening session lands on the correct local calendar day.

    Args:
        dt: A datetime, either UTC-aware or naive (interpreted as UTC).
        tz: The target timezone.

    Returns:
        The local calendar date in ``tz``.
    """
    return local_dt(dt, tz).date()


def created_on(document_id: str | None, tz: ZoneInfo) -> date | None:
    """The local day in ``tz`` a stored document was made on, which its
    ObjectId carries. None for an id that is no ObjectId."""
    if not ObjectId.is_valid(document_id):
        return None
    return local_date(ObjectId(document_id).generation_time, tz)


def normalize_tz(dt: datetime) -> datetime:
    """Ensure datetime is timezone-aware (UTC if naive).

    Args:
        dt: A datetime that may or may not have timezone info.

    Returns:
        The same datetime with UTC timezone if it was naive,
        or unchanged if it already had timezone info.
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MILLISECOND = timedelta(milliseconds=1)


def epoch_ms(instant: datetime) -> int:
    """An instant in milliseconds since 1970, which is how exactly Mongo keeps
    one: what a list's position is written with."""
    return (normalize_tz(instant) - _EPOCH) // _MILLISECOND


def from_epoch_ms(milliseconds: int) -> datetime:
    """`epoch_ms` read back. OverflowError for one no date can hold."""
    return _EPOCH + milliseconds * _MILLISECOND


UNSEEN = re.compile(
    "[\u00ad\u200b\u200e\u200f\u202a-\u202e\u2060-\u206f\ufeff\U000e0000-\U000e01ef]"
)
"""Characters an app draws nothing for and a model still reads: the tag block,
which can spell a sentence, the marks that reorder text, and the zero-width
ones. The joiners stay (U+200C, U+200D): Persian and emoji are written with
them."""


def plain_text(text: str) -> str:
    """Text an assistant wrote, as it is kept: without what the person could
    not see in it (`UNSEEN`), so that they read what the next assistant does,
    and without the control characters nothing it writes needs. Line breaks and
    tabs stay. Half a surrogate pair goes too, which the database could not
    store."""
    lines = UNSEEN.sub("", text).replace("\r\n", "\n").replace("\r", "\n")
    kept = (c for c in lines if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cs"))
    return "".join(kept).strip()


class TzNormalizedModel(BaseModel):
    """Pydantic base model that normalizes all datetime fields to UTC-aware.

    Inherit from this instead of ``BaseModel`` for any domain model that
    may be constructed from MongoDB documents (which return naive datetimes).
    """

    @model_validator(mode="after")
    def _normalize_datetimes(self):
        for field_name in type(self).model_fields:
            value = getattr(self, field_name)
            if isinstance(value, datetime) and value.tzinfo is None:
                object.__setattr__(self, field_name, value.replace(tzinfo=UTC))
        return self
