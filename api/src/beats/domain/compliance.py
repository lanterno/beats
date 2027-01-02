"""The compliance record: a month per person and day, as CSV, with the
warnings a working-time authority would raise (docs/organisations.md,
decision 26).

The law binds the employer per person, not per project: a day split over two
projects is one working day, and the night between two projects' entries is
one rest. So days, rests, breaks and weeks are taken over every entry the
organisation holds for the person, and the same ones stand on each of that
day's rows. A warning is a line of text derived on every read, never a stored
flag: an edit that repairs the day repairs the record.

A month's edges are not a person's. The night into the 1st and the weeks cut
by the month's ends need the days on the other side, which `read_span` names
and the caller reads; they are judged with and get no row.
"""

import csv
import io
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta
from typing import NamedTuple

from beats.domain.csv_cells import typed_cell
from beats.domain.organisation_record import Record, RecordEntry, organisation_zone

_EPSILON = 1e-9  # exactly at a limit is within the law


class Limit(NamedTuple):
    hours: float
    rule: str
    note: str = ""


class Limits(NamedTuple):
    """What one country's law allows an adult, as far as the entries tell."""

    rest: Limit
    day: Limit | None = None
    week: Limit | None = None


# Where a country's own law is not written down, the rest every member state
# owes is the one limit certain to hold.
_ELSEWHERE = Limits(rest=Limit(11, "Directive 2003/88/EC art. 3"))

LIMITS: dict[str, Limits] = {
    "DE": Limits(rest=Limit(11, "§5 ArbZG"), day=Limit(10, "§3 ArbZG")),
    "AT": Limits(
        rest=Limit(11, "§12 AZG"),
        day=Limit(12, "§9 AZG"),
        week=Limit(60, "§9 AZG"),
    ),
    "CH": Limits(
        rest=Limit(11, "ArG art. 15a"),
        week=Limit(45, "ArG art. 9", "the limit for office staff, others have 50"),
    ),
    # Nine are the ordinary hours: more can be lawful, as overtime or where an
    # agreement spreads the week differently, so the warning says what to check.
    "ES": Limits(
        rest=Limit(12, "art. 34.3 ET"),
        day=Limit(9, "art. 34.3 ET", "check for overtime or an agreement"),
    ),
}


def limits_for(country: str | None) -> Limits:
    return LIMITS.get(country.upper(), _ELSEWHERE) if country else _ELSEWHERE


def read_span(first: date, last: date) -> tuple[date, date]:
    """The days a month is judged with: a week before it, which holds both the
    last night's work and the start of a week the 1st cuts, through the Sunday
    of its last week, as far as the calendar goes."""
    before = min(timedelta(days=7), first - date.min)
    after = min(timedelta(days=6 - last.weekday()), date.max - last)
    return first - before, last + after


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _over(what: str, limit: Limit, hours: float) -> str:
    note = f", {limit.note}" if limit.note else ""
    return f"{what} over {limit.hours:g} h under {limit.rule} ({hours:.2f} h){note}"


def _hours(entry: RecordEntry) -> float:
    """What it lasted. Its own `hours` are rounded, and a sum of those can differ by a
    hundredth from the day on the sheet the organisation prints."""
    return (entry.end - entry.start).total_seconds() / 3600


class PersonDays:
    """One person's entries over every project, by day."""

    def __init__(self, entries: Iterable[RecordEntry]):
        self.days: dict[date, list[RecordEntry]] = defaultdict(list)
        self.weeks: dict[date, float] = defaultdict(float)
        for e in sorted(entries, key=lambda e: e.start):
            self.days[e.day].append(e)
            self.weeks[_monday(e.day)] += _hours(e)

    def week_hours(self, day: date) -> float:
        return self.weeks[_monday(day)]

    def breaks(self, day: date) -> list[tuple[datetime, datetime]]:
        """The stretches between the day's first start and last end in which
        nothing was worked, on any project."""
        found: list[tuple[datetime, datetime]] = []
        entries = self.days[day]
        worked_until = entries[0].end
        for e in entries[1:]:
            if e.start > worked_until:
                found.append((worked_until, e.start))
            worked_until = max(worked_until, e.end)
        return found

    def warnings(self, limits: Limits) -> dict[date, list[str]]:
        """A rest is judged against the nearest earlier day worked, and a week
        on the last day worked in it."""
        out: dict[date, list[str]] = {}
        days = sorted(self.days)
        last_of_week = {_monday(day): day for day in days}
        previous_end: datetime | None = None
        previous_day: date | None = None
        for day in days:
            entries = self.days[day]
            found: list[str] = []
            total = sum(_hours(e) for e in entries)
            if limits.day and total > limits.day.hours + _EPSILON:
                found.append(_over("day", limits.day, total))
            if previous_end is not None:
                rest = (entries[0].start - previous_end).total_seconds() / 3600
                if rest < limits.rest.hours - _EPSILON:
                    found.append(
                        f"rest under {limits.rest.hours:g} h under {limits.rest.rule} "
                        f"({rest:.2f} h after {previous_day})"
                    )
            week = self.week_hours(day)
            if (
                limits.week
                and last_of_week[_monday(day)] == day
                and week > limits.week.hours + _EPSILON
            ):
                found.append(_over("week", limits.week, week))
            if found:
                out[day] = found
            last_end = max(e.end for e in entries)
            previous_end = last_end if previous_end is None else max(previous_end, last_end)
            previous_day = day
        return out


def compliance_csv(record: Record, around: Mapping[str, list[RecordEntry]]) -> str:
    """The record as RFC 4180 CSV: a row per member, project and day. `around`
    is each member's entries in `read_span` outside the month. Clock times are
    the organisation's own, each with its offset."""
    limits = limits_for(record.organisation.holiday_country)
    tz = organisation_zone(record.organisation)

    def clock(instant: datetime) -> str:
        return instant.astimezone(tz).isoformat()

    entries: dict[str, list[RecordEntry]] = defaultdict(list)
    for project in record.projects:
        for member in project.members:
            entries[member.user_id].extend(member.entries)
    people = {uid: PersonDays([*own, *around.get(uid, [])]) for uid, own in entries.items()}
    warnings = {uid: person.warnings(limits) for uid, person in people.items()}

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "member",
            "project",
            "day",
            "first_start",
            "last_end",
            "worked_hours",
            "break_minutes",
            "breaks",
            "week_from",
            "week_hours",
            "warnings",
        ]
    )
    for project in record.projects:
        for member in project.members:
            person = people[member.user_id]
            by_day: dict[date, list[RecordEntry]] = defaultdict(list)
            for e in member.entries:
                by_day[e.day].append(e)
            for day in sorted(by_day):
                own = by_day[day]
                breaks = person.breaks(day)
                minutes = sum((end - start).total_seconds() for start, end in breaks) / 60
                writer.writerow(
                    [
                        typed_cell(member.name),
                        typed_cell(project.project.name),
                        day.isoformat(),
                        clock(min(e.start for e in own)),
                        clock(max(e.end for e in own)),
                        f"{sum(_hours(e) for e in own):.2f}",
                        f"{minutes:.0f}",
                        "; ".join(f"{clock(start)}/{clock(end)}" for start, end in breaks),
                        _monday(day).isoformat(),
                        f"{person.week_hours(day):.2f}",
                        "; ".join(warnings[member.user_id].get(day, [])),
                    ]
                )
    return out.getvalue()
