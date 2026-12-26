#!/usr/bin/env python
"""Write what the Obsidian plug-in (`integrations/obsidian/`) takes from this code:

- `src/holidays.json`: the public holidays of every country and region the app knows, in
  English, and in German where the calendars have it;
- `test/parity.json`: three made-up months of a contract whose hours change in the middle,
  and the balance this code closes each day at. The plug-in works balances out by itself,
  in TypeScript, and its tests hold it to these.

    uv run python scripts/dump_obsidian.py

`src/test_dumped_files.py` fails when either is stale, as after an update of the library.
Raise `LAST` once a year and release the plug-in: past it, it says that it knows no holidays.

A country is `{"names": …, "all": days, "regions": [[code, name, days], …]}`. `days` is six
characters for each holiday, by year: month and day, then the name's place in `names` in
base 36, or `--` for a holiday of the country's that the region has not.
"""

import json
from datetime import date, timedelta
from pathlib import Path

from beats.domain.contracts import running_balance
from beats.domain.holidays import holidays_in_language, named_holidays_between, regions
from beats.domain.models import Absence, AbsenceType, Contract, ContractTerm, ScheduleType

PLUGIN = Path(__file__).resolve().parents[2] / "integrations" / "obsidian"
# Nobody can start counting before `FIRST`: the holidays would be missing.
FIRST, LAST = 2020, 2031
# Where people read German, and the calendars name the days in it.
GERMAN = {"AT", "BE", "CH", "DE", "LI", "LU"}
DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"

Days = dict[date, str | tuple[str, str]]


def days_of(country: str, region: str | None) -> Days:
    english = named_holidays_between(country, region, date(FIRST, 1, 1), date(LAST, 12, 31))
    if country not in GERMAN:
        return {**english}
    found: Days = {}
    for year in range(FIRST, LAST + 1):
        for day, name in holidays_in_language(country, region, year, "de").items():
            found[day] = (english[day], name)
    return found


def packed(days: Days, names: list, country: Days | None = None) -> dict[str, str]:
    """The days by year, or with `country` only those that differ from its."""
    rows: dict[str, str] = {}
    for day in sorted({**days, **(country or {})}):
        name = days.get(day)
        if country is not None and country.get(day) == name:
            continue
        if name is not None and name not in names:
            names.append(name)
        at = 0 if name is None else names.index(name)
        place = "--" if name is None else DIGITS[at // 36] + DIGITS[at % 36]
        rows[str(day.year)] = rows.get(str(day.year), "") + f"{day:%m%d}{place}"
    return rows


def holidays() -> dict:
    countries = {}
    for region in regions():
        names: list = []
        everywhere = days_of(region.code, None)
        countries[region.code] = {
            "all": packed(everywhere, names),
            "regions": [
                [one.code, one.name, packed(days_of(region.code, one.code), names, everywhere)]
                for one in sorted(region.subdivisions, key=lambda one: one.name)
            ],
            "names": names,
        }
    return {"first": FIRST, "last": LAST, "countries": countries}


def parity() -> dict:
    """42 hours a week in Zurich, 80% of them and from mid-December all."""
    first, through = date(2026, 11, 1), date(2027, 1, 31)
    changed = date(2026, 12, 14)
    contract = Contract(
        terms=[
            ContractTerm(
                effective_from=first,
                schedule_type=ScheduleType.PART_TIME,
                full_time_hours=42,
                percentage=0.8,
            ),
            ContractTerm(
                effective_from=changed, schedule_type=ScheduleType.FULL_TIME, full_time_hours=42
            ),
        ],
        holiday_country="CH",
        holiday_subdivision="ZH",
        opening_balance_hours=-3.5,
    )
    off = {
        date(2026, 11, 12): ("vacation", False),
        date(2026, 12, 23): ("vacation", False),
        date(2026, 12, 24): ("vacation", True),
        date(2027, 1, 13): ("sick", False),
        date(2027, 1, 14): ("other", True),
    }
    calendar = set(named_holidays_between("CH", "ZH", first, through))
    days = [first + timedelta(days=n) for n in range((through - first).days + 1)]
    worked: dict[date, int] = {}  # minutes
    for n, day in enumerate(days):
        kind, half = off.get(day, (None, False))
        # One Saturday of work, and Fridays off, which are owed all the same.
        if day == date(2026, 11, 21):
            worked[day] = 95
        elif day.weekday() < 4 and day not in calendar and (kind is None or half):
            worked[day] = 245 if half else 480 + (n * 7) % 41
    hours = {day: minutes / 60 for day, minutes in worked.items()}
    absences = [
        Absence(project_id="-", date=day, type=AbsenceType(kind), half_day=half)
        for day, (kind, half) in off.items()
    ]
    closes = running_balance(contract, absences, calendar, hours, [], through, days).closes
    return {
        "terms": [
            {"from": first.isoformat(), "hours": 42, "percent": 80},
            {"from": changed.isoformat(), "hours": 42, "percent": 100},
        ],
        "country": "CH",
        "region": "ZH",
        "opening": -3.5,
        "worked": {day.isoformat(): minutes for day, minutes in worked.items()},
        "off": {day.isoformat(): {"kind": kind, "half": half} for day, (kind, half) in off.items()},
        "closes": {day.isoformat(): round(closes[day], 4) for day in days},
    }


def files() -> dict[Path, str]:
    return {
        PLUGIN / name: json.dumps(content, ensure_ascii=False, separators=(",", ":")) + "\n"
        for name, content in (("src/holidays.json", holidays()), ("test/parity.json", parity()))
    }


if __name__ == "__main__":
    for path, text in files().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print(f"wrote {path.name}, {len(text)} bytes")
