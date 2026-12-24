"""The clock of a month to print: first start, last end, breaks."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from beats.domain.models import Beat
from beats.domain.month_sheet import Break, day_clocks

UTC_ZONE = ZoneInfo("UTC")
DAY = date(2026, 3, 10)


def _at(clock: str, day: int = 10) -> datetime:
    hour, minute, *second = (int(part) for part in clock.split(":"))
    return datetime(2026, 3, day, hour, minute, *second, tzinfo=UTC)


def _beat(start: str, end: str | None, project: str = "job") -> Beat:
    return Beat(project_id=project, start=_at(start), end=_at(end) if end else None)


def _clock(*beats: Beat, elsewhere: tuple[Beat, ...] = ()):
    return day_clocks(beats, UTC_ZONE, elsewhere)[DAY]


class TestDayClocks:
    def test_every_gap_between_two_entries_is_a_break(self):
        clock = _clock(_beat("13:00", "15:00"), _beat("08:30", "12:00"), _beat("15:20", "17:00"))
        assert (clock.first_start, clock.last_end) == (_at("8:30"), _at("17:00"))
        assert clock.breaks == [
            Break(_at("12:00"), _at("13:00")),
            Break(_at("15:00"), _at("15:20")),
        ]

    def test_entries_that_overlap_or_touch_leave_no_break(self):
        clock = _clock(
            _beat("8:00", "12:00"),
            _beat("9:00", "10:00"),
            _beat("12:00", "13:00"),
            _beat("13:00:40", "14:00"),
        )
        assert clock.breaks == []
        assert clock.last_end == _at("14:00")

    def test_time_on_the_organisations_other_project_is_no_break(self):
        clock = _clock(
            _beat("9:00", "11:00"),
            _beat("15:00", "17:00"),
            elsewhere=(
                _beat("7:00", "8:00", "other"),
                _beat("11:00", "12:30", "other"),
                _beat("13:00", "15:30", "other"),
                _beat("18:00", "19:00", "other"),
            ),
        )
        assert (clock.first_start, clock.last_end) == (_at("9:00"), _at("17:00"))
        assert clock.breaks == [Break(_at("12:30"), _at("13:00"))]

    def test_a_running_entry_has_no_last_end_and_the_break_before_it(self):
        clock = _clock(_beat("9:00", "12:00"), _beat("13:00", None))
        assert clock.last_end is None
        assert clock.breaks == [Break(_at("12:00"), _at("13:00"))]

    def test_a_day_is_where_the_entry_started(self):
        late = Beat(project_id="job", start=_at("23:30"), end=_at("1:00", day=11))
        assert list(day_clocks([late], UTC_ZONE)) == [DAY]
        assert list(day_clocks([late], ZoneInfo("Europe/Zurich"))) == [date(2026, 3, 11)]
