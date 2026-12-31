"""Reading another time tracker's export: a CSV file of time entries
(docs/time-import.md).

Clockify, Harvest and Toggl Track name their columns differently and mean the
same by them, so a file is read by its columns and not by which of them wrote it,
and one from any other tracker with the same columns is read as well. What a file
can't say by itself, and the person is asked: whose rows to take where it holds a
team's, and whether 03/04 is in April or in March.

Pure: what the account holds, and every write, is the router's.
"""

import csv
import hashlib
import io
import math
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from itertools import islice
from zoneinfo import ZoneInfo

from beats.domain.ceilings import MAX_PROJECTS
from beats.domain.exceptions import DomainException

MAX_ROWS = 50_000
MAX_BYTES = 20 * 1024 * 1024
ROW_LENGTH = 200_000
NOTE_LENGTH = 2000
NAME_LENGTH = 120
NO_PROJECT = "No project"
# Where a file has no times of day, a day's entries follow each other from here.
DAY_BEGINS = time(9, 0)

# Each column by the names it goes by, compared without case or spaces around. With its "?"
# where a tracker writes one: Harvest's "Employee?" is yes or no, and nobody's name.
_COLUMNS = {
    "date": ("start date", "date"),
    "start": ("start time", "started at"),
    "end_date": ("end date",),
    "end": ("end time", "ended at"),
    # The exact figure before the one a report rounds or prints as a clock.
    "length": ("hours", "duration (decimal)", "duration (h)", "duration"),
    "client": ("client",),
    "project": ("project",),
    "task": ("task", "activity"),
    "note": ("description", "notes", "note"),
    "tags": ("tags", "tag"),
    "user": ("user", "user name", "username", "member", "team member", "employee", "person"),
    "email": ("email", "user email"),
    "first_name": ("first name",),
    "last_name": ("last name",),
    "billable": ("billable", "billable?"),
    "type": ("type",),
}
_NOT_BILLABLE = {"no", "n", "false", "0", "non-billable", "not billable"}

_DATE = re.compile(r"^(\d{1,4})[./-](\d{1,2})[./-](\d{1,4})$")
_TIME = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([ap])?\.?(?:m\.?)?$", re.IGNORECASE)
_CLOCK = re.compile(r"^(\d{1,5}):([0-5]\d)(?::([0-5]\d))?$")


class NotATimeExport(DomainException):
    status_code = 422
    code = "NOT_A_TIME_EXPORT"

    def __init__(self, why: str):
        super().__init__(why)


@dataclass(frozen=True, slots=True)
class ProjectKey:
    """A project as the file names it. Two clients can each have a "Website"."""

    client: str
    project: str

    @property
    def id(self) -> str:
        """What a choice about it is sent under."""
        return _digest("project", self.client, self.project)


@dataclass(frozen=True, slots=True)
class Entry:
    """One finished entry of the file."""

    project: ProjectKey
    # On the wall clock the file was written in.
    begins: datetime
    length: timedelta
    note: str | None
    tags: tuple[str, ...]
    billable: bool
    # Tells it from every other in the file, and is the same in the next export.
    identity: tuple[str, ...]

    def instants(self, tz: ZoneInfo) -> tuple[datetime, datetime]:
        """Start and end."""
        start = self.begins.replace(tzinfo=tz).astimezone(UTC)
        return start, start + self.length


@dataclass(frozen=True, slots=True)
class Export:
    """What a file says, as far as it can be read."""

    # Everybody whose rows are in it, most first, with how many. One or none asks nothing.
    people: list[tuple[str, int]]
    # Whose were read: None while that is to be asked.
    person: str | None
    # A date that reads two ways, while no other says which.
    unclear_date: str | None
    entries: list[Entry] = field(default_factory=list)
    # How many of them say how long somebody worked and not when, so the time is made up.
    without_times: int = 0
    # Rows with no length, still running, in the future, a break, nobody's, or not readable.
    left_out: int = 0


def _digest(*parts: str) -> str:
    """24 hexadecimal digits, which is what an id is here."""
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:24]


def session_id(user_id: str, entry: Entry) -> str:
    """The id its session gets: the same each time, so that a file read twice, or two
    whose days overlap, leave one session. The account is in it, so no two people's meet."""
    return _digest("session", user_id, *entry.identity)


def project_id(user_id: str, key: ProjectKey, nth: int = 0) -> str:
    """The id its project gets. The next ones are for a project that went to an
    organisation with the ones before."""
    return _digest("project", user_id, key.client, key.project, *([str(nth)] if nth else []))


def client_id(user_id: str, name: str) -> str:
    """The id a client made for the file gets."""
    return _digest("client", user_id, name.casefold())


def _text(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _read_rows(text: str, delimiter: str) -> Iterator[list[str]]:
    """The rows that aren't empty, one at a time: a file of nothing but line ends takes
    fifty times its size as lists, and so does one endless row."""
    length = 0

    def lines() -> Iterator[str]:
        nonlocal length
        for line in io.StringIO(text, newline=""):
            length += len(line)
            if length > ROW_LENGTH:
                raise NotATimeExport("This file can't be read as a CSV file.")
            yield line

    reader = csv.reader(lines(), delimiter=delimiter)
    while True:
        length = 0
        try:
            row = next(reader, None)
        except csv.Error:
            raise NotATimeExport("This file can't be read as a CSV file.") from None
        if row is None:
            return
        if any(cell.strip() for cell in row):
            yield row


def _rows(raw: bytes) -> tuple[dict[str, int], list[list[str]]]:
    """Where each column is, and the rows under the headings."""
    text = _text(raw)
    lines = io.StringIO(text[:ROW_LENGTH], newline="")
    first = next((line for line in lines if line.strip()), "")
    reader = _read_rows(text, max(",;\t", key=first.count))
    heads = [cell.strip().lower() for cell in next(reader, [])]
    if not heads:
        raise NotATimeExport("This file is empty.")
    at = {}
    for column, names in _COLUMNS.items():
        found = next((heads.index(name) for name in names if name in heads), None)
        if found is not None:
            at[column] = found
    if (
        "date" not in at
        or "project" not in at
        or not ("length" in at or {"start", "end"} <= set(at))
    ):
        raise NotATimeExport(
            "This isn't a detailed time report: it needs a heading for the date, the project, "
            "and the hours or the start and end. If its headings aren't in English, set your "
            "tracker to English and export it again."
        )
    last = max(at.values()) + 1
    rows = [row[:last] for row in islice(reader, MAX_ROWS + 1)]
    if len(rows) > MAX_ROWS:
        raise NotATimeExport(
            f"This file has more than {MAX_ROWS:,} entries. Export it a year at a time."
        )
    return at, rows


def _day_first(dates: Iterable[str]) -> tuple[bool | None, str | None]:
    """Whether the day stands before the month, and a date that leaves it open."""
    unclear = None
    day = month = dotted = False
    for text in dates:
        found = _DATE.match(text)
        if not found or len(found[1]) == 4:
            continue
        a, b = int(found[1]), int(found[2])
        dotted = dotted or "." in text
        day = day or a > 12
        month = month or b > 12
        if a != b:
            unclear = unclear or text
    if day and month:
        raise NotATimeExport("The dates in this file are written in more than one way.")
    if day or month or dotted:
        return not month, None
    return None, unclear


def _date(text: str, day_first: bool) -> date | None:
    found = _DATE.match(text)
    if not found:
        return None
    a, b, c = found.groups()
    if len(a) == 4:
        year, month, day = int(a), int(b), int(c)
    else:
        month, day = (int(b), int(a)) if day_first else (int(a), int(b))
        year = int(c) if len(c) > 2 else 2000 + int(c)
    # Nobody's hours, but what a tracker may write for no date at all.
    if not 1970 <= year <= 2100:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _time(text: str) -> time | None:
    found = _TIME.match(text)
    if not found:
        return None
    hour, minute, second = int(found[1]), int(found[2]), int(found[3] or 0)
    if half := (found[4] or "").lower():
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if half == "p" else 0)
    try:
        return time(hour, minute, second)
    except ValueError:
        return None


def _length(text: str) -> timedelta | None:
    """Hours, as 1.5 or 1,5, or a clock, as 1:30 or 01:30:00."""
    if found := _CLOCK.match(text):
        length = timedelta(hours=int(found[1]), minutes=int(found[2]), seconds=int(found[3] or 0))
        return length if length <= timedelta(days=366) else None
    try:
        hours = float(text.replace(",", "."))
    except ValueError:
        return None
    if not math.isfinite(hours) or not 0 <= hours <= 24 * 366:
        return None
    return timedelta(seconds=round(hours * 3600))


@dataclass(frozen=True, slots=True)
class _Read:
    on: date
    begins: time | None
    length: timedelta
    key: ProjectKey
    task: str
    note: str | None
    tags: tuple[str, ...]
    billable: bool


def read_export(
    raw: bytes,
    *,
    now: datetime,
    tz: ZoneInfo,
    person: str | None = None,
    day_first: bool | None = None,
) -> Export:
    """The file's entries, or what has to be asked before they can be read. The file's
    times are those of a clock in `tz`."""
    at, rows = _rows(raw)

    def cell(row: Sequence[str], column: str) -> str:
        i = at.get(column)
        return row[i].strip() if i is not None and i < len(row) else ""

    def name_of(row: Sequence[str]) -> str:
        name = cell(row, "user") or f"{cell(row, 'first_name')} {cell(row, 'last_name')}"
        return name.strip() or cell(row, "email")

    emails: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        emails[name_of(row)].add(cell(row, "email").lower())

    def who(row: Sequence[str]) -> str:
        """Their name, and their address too where two people have the name."""
        name = name_of(row)
        if name and len(emails[name]) > 1:
            return f"{name} ({cell(row, 'email').lower() or 'no email'})"
        return name

    counted = Counter(name for row in rows if (name := who(row)))
    people = counted.most_common()
    if len(people) == 1 and person is None:
        person = people[0][0]
    if people and person not in counted:
        return Export(people, None, None)
    nobodys = 0
    if people:
        nobodys = sum(not who(row) for row in rows)
        rows = [row for row in rows if who(row) == person]

    # The end's as well: 03/03 to 04/03 is a night, or a month.
    said, unclear = _day_first(cell(row, on) for row in rows for on in ("date", "end_date"))
    if said is None and unclear is not None:
        if day_first is None:
            return Export(people, person, unclear)
        said = day_first

    read: list[_Read] = []
    for row in rows:
        entry = _one(lambda column, row=row: cell(row, column), said is True, tz)
        if entry is not None:
            read.append(entry)
    if len({r.key for r in read}) > MAX_PROJECTS:
        raise NotATimeExport(f"This file has more than {MAX_PROJECTS:,} projects.")

    placed = _placed(read, now.astimezone(tz).replace(tzinfo=None))
    finished = [(r, e) for r, e in zip(read, placed, strict=True) if e.instants(tz)[1] <= now]
    return Export(
        people,
        person,
        None,
        [entry for _, entry in finished],
        sum(r.begins is None for r, _ in finished),
        len(rows) - len(finished) + nobodys,
    )


def _one(cell: Callable[[str], str], day_first: bool, tz: ZoneInfo) -> _Read | None:
    on = _date(cell("date"), day_first)
    if on is None or cell("type").lower() == "break":
        return None
    # Without one it is placed in its day, but one that can't be read is not made up.
    begins = _time(cell("start"))
    if begins is None and cell("start"):
        return None
    written = _length(cell("length"))
    length = None
    ends = _time(cell("end"))
    if begins is not None and ends is not None:
        end_day = _date(cell("end_date"), day_first) or on
        if end_day == on and ends < begins and not cell("end_date"):
            end_day += timedelta(days=1)
        # In UTC, or a night with a clock change would be an hour off.
        end = _instant(end_day, ends, tz)
        length = end - _instant(on, begins, tz)
        # An hour the clock shows twice: the second one, where that is what the file counted.
        again = begins.replace(fold=1)
        minute = timedelta(minutes=1)
        if written and abs(length - written) > minute >= abs(
            end - _instant(on, again, tz) - written
        ):
            begins, length = again, written
    if length is None or length <= timedelta() or (written and _hours_apart(length, written)):
        length = written
    if length is None or length <= timedelta():
        return None
    # The task is what kind of work it was, which a tag says here.
    tags = [t.strip() for t in [cell("task"), *cell("tags").split(",")]]
    return _Read(
        on,
        begins,
        length,
        ProjectKey(cell("client")[:NAME_LENGTH], cell("project")[:NAME_LENGTH] or NO_PROJECT),
        cell("task"),
        cell("note")[:NOTE_LENGTH] or None,
        tuple(dict.fromkeys(t for t in tags if t)),
        cell("billable").lower() not in _NOT_BILLABLE,
    )


def _hours_apart(by_the_clock: timedelta, written: timedelta) -> bool:
    """Whether they differ by whole hours, a minute's rounding aside. A clock that was put
    back shows an hour twice, and the file knows which it was."""
    apart = abs(by_the_clock - written)
    minute = timedelta(minutes=1)
    return apart > minute and (apart + minute) % timedelta(hours=1) <= 2 * minute


def _instant(on: date, at: time, tz: ZoneInfo) -> datetime:
    return datetime.combine(on, at, tzinfo=tz).astimezone(UTC)


def _placed(read: list[_Read], now: datetime) -> list[Entry]:
    """Each entry at its time, or, where it has none, a day's one after another. From nine,
    or earlier where they would run past midnight, or today past `now`, the clock's time, so
    that each stays on its day and is over."""
    worked: Counter[date] = Counter()
    for r in read:
        if r.begins is None:
            worked[r.on] += round(r.length.total_seconds())
    next_at: dict[date, datetime] = {}
    seen: Counter[tuple[str, ...]] = Counter()
    entries = []
    for r in read:
        if r.begins is not None:
            begins = datetime.combine(r.on, r.begins)
        else:
            nine = datetime.combine(r.on, DAY_BEGINS)
            midnight = datetime.combine(r.on, time())
            over = now if r.on == now.date() else midnight + timedelta(days=1)
            latest = max(midnight, over - timedelta(seconds=worked[r.on]))
            begins = next_at.get(r.on, min(nine, latest))
            next_at[r.on] = begins + r.length
        # Never a time that was made up here, nor the note, which may be put right there.
        fact = (
            r.key.client,
            r.key.project,
            begins.isoformat() if r.begins is not None else r.on.isoformat(),
            str(round(r.length.total_seconds())),
            # Without a time, one of another task is another entry, wherever it is listed.
            *([r.task] if r.begins is None and r.task else []),
        )
        seen[fact] += 1
        entries.append(
            Entry(r.key, begins, r.length, r.note, r.tags, r.billable, (*fact, str(seen[fact])))
        )
    return entries
