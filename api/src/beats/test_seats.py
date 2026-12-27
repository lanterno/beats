"""The seats of an organisation at the end of each month, on fixed dates."""

from datetime import UTC, datetime

from beats.domain.models import Stay
from beats.domain.seats import seats_at, seats_by_month


def _on(year: int, month: int, day: int, hour: int = 0) -> datetime:
    return datetime(year, month, day, hour, tzinfo=UTC)


def _shown(stays: list[Stay], now: datetime) -> list[tuple[str, int]]:
    return [(f"{m.month:%Y-%m}", m.seats) for m in seats_by_month(stays, now)]


def test_a_seat_is_held_from_joining_until_leaving():
    stay = Stay(joined_at=_on(2026, 3, 1), left_at=_on(2026, 4, 1))
    before, after = _on(2026, 2, 28, 23), _on(2026, 4, 1)
    assert [seats_at([stay], at) for at in (before, stay.joined_at, after)] == [0, 1, 0]


def test_months_end_with_who_is_in_then():
    stays = [
        Stay(joined_at=_on(2026, 1, 31)),
        # In and out within one month: no month ends with them.
        Stay(joined_at=_on(2026, 2, 3), left_at=_on(2026, 2, 20)),
        # Left at the instant March began, so February ends with them.
        Stay(joined_at=_on(2026, 2, 3), left_at=_on(2026, 3, 1)),
        # The same person, back again.
        Stay(joined_at=_on(2026, 4, 2)),
    ]
    assert _shown(stays, _on(2026, 4, 2, 12)) == [
        ("2026-04", 2),
        ("2026-03", 1),
        ("2026-02", 2),
        ("2026-01", 1),
    ]


def test_a_year_is_shown_over_the_turn_of_one():
    shown = _shown([Stay(joined_at=_on(2024, 5, 1))], _on(2026, 3, 31, 23))
    assert (len(shown), shown[0], shown[-1]) == (12, ("2026-03", 1), ("2025-04", 1))


def test_nobody_yet_is_no_month():
    assert _shown([], _on(2026, 3, 1)) == []
