"""The compliance warnings on their interesting inputs (#350).

`PersonDays` is pure arithmetic over one person's entries, so the boundaries
are tested here: exactly at a limit is lawful, each country has its own, and a
week is judged once. The CSV and the month's edges are in
`src/test_employment_compliance.py`.
"""

from datetime import UTC, date, datetime, timedelta

from beats.domain.compliance import PersonDays, limits_for
from beats.domain.organisation_record import RecordEntry


def _entry(day: int, start_hour: float, hours: float) -> RecordEntry:
    start = datetime(2026, 3, day, tzinfo=UTC) + timedelta(hours=start_hour)
    return RecordEntry(
        id="e",
        day=date(2026, 3, day),
        start=start,
        end=start + timedelta(hours=hours),
        hours=hours,
        note=None,
    )


def _warnings(country: str | None, *entries: RecordEntry) -> dict[int, list[str]]:
    found = PersonDays(entries).warnings(limits_for(country))
    return {day.day: lines for day, lines in found.items()}


class TestTheDay:
    def test_exactly_at_the_limit_is_lawful(self):
        assert _warnings("DE", _entry(3, 8, 10)) == {}

    def test_over_it_warns_with_the_days_total_and_the_rule(self):
        # Two lawful halves are one long day.
        assert _warnings("DE", _entry(3, 6, 6), _entry(3, 13, 4.5)) == {
            3: ["day over 10 h under §3 ArbZG (10.50 h)"]
        }

    def test_each_country_has_its_own(self):
        long_day = _entry(3, 7, 11)
        assert _warnings("AT", long_day) == {}
        assert _warnings("CH", long_day) == {}
        assert _warnings(None, long_day) == {}
        assert _warnings("ES", long_day) == {
            3: [
                "day over 9 h under art. 34.3 ET (11.00 h), check for overtime or an agreement",
            ]
        }


class TestTheRest:
    def test_exactly_the_rest_owed_is_lawful(self):
        # Ends 18:00, resumes 05:00.
        assert _warnings("DE", _entry(3, 10, 8), _entry(4, 5, 4)) == {}

    def test_the_same_night_is_short_in_spain(self):
        assert _warnings("ES", _entry(3, 10, 8), _entry(4, 5, 4)) == {
            4: ["rest under 12 h under art. 34.3 ET (11.00 h after 2026-03-03)"]
        }

    def test_a_country_not_listed_is_held_to_the_directive(self):
        assert _warnings("IT", _entry(3, 14, 8), _entry(4, 6, 2)) == {
            4: ["rest under 11 h under Directive 2003/88/EC art. 3 (8.00 h after 2026-03-03)"]
        }

    def test_it_is_against_the_nearest_earlier_working_day(self):
        assert _warnings("DE", _entry(6, 10, 8), _entry(8, 6, 2)) == {}


class TestTheWeek:
    # The 2nd is a Monday.
    def test_exactly_at_the_limit_is_lawful(self):
        assert _warnings("CH", *(_entry(d, 8, 9) for d in range(2, 7))) == {}

    def test_it_is_said_once_on_the_last_day_worked(self):
        assert _warnings("CH", *(_entry(d, 8, 9.5) for d in range(2, 7))) == {
            6: [
                "week over 45 h under ArG art. 9 (47.50 h),"
                " the limit for office staff, others have 50"
            ]
        }

    def test_monday_starts_another(self):
        days = (*range(4, 7), *range(9, 12))
        assert _warnings("CH", *(_entry(d, 8, 9) for d in days)) == {}


def test_a_break_is_where_nothing_was_worked():
    """An entry inside another, as two projects make, opens no break after it."""
    person = PersonDays([_entry(3, 8, 4), _entry(3, 9, 1), _entry(3, 12.5, 2)])
    [(start, end)] = person.breaks(date(2026, 3, 3))
    assert (start.hour, start.minute, end.hour, end.minute) == (12, 0, 12, 30)
