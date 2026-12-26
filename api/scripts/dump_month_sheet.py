#!/usr/bin/env python
"""Write what the month sheet beside the app (`ui/client/month/`) takes from this code:

- `holidays.json`: the public holidays of every canton and German state, in English and
  German, from the one module that may import the calendars;
- `parity.json`: three made-up months of one contract with a holiday, a day and half a day
  off in them, and the balance this code closes each day at. The sheet works balances out
  a second time, in TypeScript, and its tests hold it to these.

    uv run python scripts/dump_month_sheet.py

`src/test_dumped_files.py` fails when either is stale, as after an update of the library.
Raise `LAST` once a year: past it the page says that it knows no holidays.
"""

import json
from datetime import date, timedelta
from pathlib import Path

from beats.domain.contracts import running_balance
from beats.domain.holidays import holidays_in_language, regions
from beats.domain.models import Absence, AbsenceType, Contract, ContractTerm, ScheduleType

SHEET = Path(__file__).resolve().parents[2] / "ui" / "client" / "month"
FIRST, LAST = 2025, 2030
# The German states where one more day is off in the mostly Catholic towns alone: Assumption
# Day in Bavaria, Corpus Christi in the other two. Each is offered with it and without.
TOWNS_APART = {"BY", "SN", "TH"}


def holidays() -> dict:
    """Each region's days by the place of their name in `names`. A Swiss canton goes by its
    two letters and a German state by "DE-" and its own, since BE is Bern and Berlin."""
    by_code = {region.code: region for region in regions()}
    names: list[list[str]] = []

    def place(pair: list[str]) -> int:
        if pair not in names:
            names.append(pair)
        return names.index(pair)

    def days_of(country: str, region: str, catholic: bool = False) -> dict[str, int]:
        days: dict[str, int] = {}
        for year in range(FIRST, LAST + 1):
            english = holidays_in_language(country, region, year, "en_US", catholic=catholic)
            german = holidays_in_language(country, region, year, "de", catholic=catholic)
            for day, name in sorted(german.items()):
                days[day.isoformat()] = place([english[day], name])
        return days

    cantons = [
        {"code": canton.code, "name": canton.name, "days": days_of("CH", canton.code)}
        for canton in sorted(by_code["CH"].subdivisions, key=lambda one: one.name)
        if len(canton.code) == 2  # Not the city of Zurich, which the library has beside them.
    ]
    states: list[dict] = []
    for state in sorted(by_code["DE"].subdivisions, key=lambda one: one.name):
        code = f"DE-{state.code}"
        days = days_of("DE", state.code)
        states.append({"code": code, "name": state.name, "days": days})
        if state.code in TOWNS_APART:
            more = days_of("DE", state.code, catholic=True)
            [extra] = {name for day, name in more.items() if day not in days}
            states.append({"code": f"{code}-C", "name": state.name, "with": extra, "days": more})
    countries = [{"code": "CH", "regions": cantons}, {"code": "DE", "regions": states}]
    return {"first": FIRST, "last": LAST, "names": names, "countries": countries}


def parity() -> dict:
    """80% of 42 hours in Zurich, from November 2026 through January 2027."""
    first, through = date(2026, 11, 1), date(2027, 1, 31)
    contract = Contract(
        terms=[
            ContractTerm(
                effective_from=first,
                schedule_type=ScheduleType.PART_TIME,
                full_time_hours=42,
                percentage=0.8,
            )
        ],
        holiday_country="CH",
        holiday_subdivision="ZH",
        opening_balance_hours=3.5,
    )
    off = {
        date(2026, 11, 12): ("vacation", False),
        date(2026, 12, 23): ("vacation", False),
        date(2026, 12, 24): ("vacation", True),
        date(2027, 1, 13): ("sick", False),
        date(2027, 1, 14): ("other", True),
    }
    calendar: set[date] = set()
    for year in (2026, 2027):
        calendar |= set(holidays_in_language("CH", "ZH", year, "de"))
    worked: dict[date, int] = {}  # minutes
    for n in range((through - first).days + 1):
        day = first + timedelta(days=n)
        kind, half = off.get(day, (None, False))
        # Four days a week of varying length, Fridays off, and one Saturday of work.
        if day == date(2026, 11, 21):
            worked[day] = 95
        elif day.weekday() < 4 and day not in calendar and (kind is None or half):
            worked[day] = 245 if half else 480 + (n * 7) % 41
    hours = {day: minutes / 60 for day, minutes in worked.items()}
    absences = [
        Absence(project_id="-", date=day, type=AbsenceType(kind), half_day=half)
        for day, (kind, half) in off.items()
    ]
    days = [first + timedelta(days=n) for n in range((through - first).days + 1)]
    closes = running_balance(contract, absences, calendar, hours, [], through, days).closes
    return {
        "full_week": 42,
        "percent": 80,
        "canton": "ZH",
        "opening": 3.5,
        "from": first.isoformat(),
        "worked": {day.isoformat(): minutes for day, minutes in worked.items()},
        "off": {day.isoformat(): {"kind": kind, "half": half} for day, (kind, half) in off.items()},
        "closes": {day.isoformat(): round(closes[day], 4) for day in days},
    }


def files() -> dict[Path, str]:
    return {
        SHEET / name: json.dumps(content, ensure_ascii=False, separators=(",", ":")) + "\n"
        for name, content in (("holidays.json", holidays()), ("parity.json", parity()))
    }


if __name__ == "__main__":
    for path, text in files().items():
        path.write_text(text)
        print(f"wrote {path.name}, {len(text)} bytes")
