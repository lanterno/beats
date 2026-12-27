"""Whose contract an hour counts for (docs/organisations.md, decision 39), on
fixed dates: the days a project's own contract keeps, the end of an
assignment, a term that owes nothing, two contracts at once, what was kept
back, and which contracts a write moves."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from beats.domain.contract_reach import counted_elsewhere, counting, holder_of, moved
from beats.domain.models import (
    Beat,
    CarriedBalance,
    Contract,
    ContractReach,
    ContractTerm,
    OrgAssignment,
    ScheduleType,
)

UTC_ZONE = ZoneInfo("UTC")
BERLIN = ZoneInfo("Europe/Berlin")
JANUARY = date(2026, 1, 1)
MARCH = date(2026, 3, 1)


def _contract(starts_on: date = JANUARY, ended_on: date | None = None, *more) -> Contract:
    """40 h a week from `starts_on`; `more` are the first days of terms that
    owe nothing, each followed by the day the 40 h come back, if any."""
    terms = [
        ContractTerm(
            effective_from=starts_on, schedule_type=ScheduleType.FULL_TIME, full_time_hours=40
        )
    ]
    for n, day in enumerate(more):
        terms.append(
            ContractTerm(effective_from=day, schedule_type=ScheduleType.OBJECTIVE)
            if n % 2 == 0
            else ContractTerm(
                effective_from=day, schedule_type=ScheduleType.FULL_TIME, full_time_hours=40
            )
        )
    return Contract(terms=terms, ended_on=ended_on)


def _on(project_id: str, contract: Contract | None = None, **fields) -> OrgAssignment:
    return OrgAssignment(
        organisation_id="org",
        project_id=project_id,
        user_id="ada",
        shared_from=datetime(2026, 1, 1, tzinfo=UTC),
        contract=contract,
        **fields,
    )


def _reach(from_day: date | None = None) -> dict:
    return {"reach": ContractReach(from_day=from_day)}


def _held(day: date, *assignments: OrgAssignment, project_id: str = "b", zone=UTC_ZONE):
    holder = holder_of(project_id, day, assignments, zone)
    return holder.project_id if holder else None


def _beat(project_id: str, start: datetime, stamp: str | None = "org") -> Beat:
    return Beat(
        project_id=project_id,
        start=start,
        end=start + timedelta(hours=1),
        organisation_id=stamp,
    )


class TestWhoseContract:
    def test_without_a_reach_a_contract_counts_its_own_project_alone(self):
        assert _held(MARCH, _on("a", _contract()), _on("b")) is None

    def test_a_reach_from_no_day_follows_the_contracts_first(self):
        for starts_on in (JANUARY, MARCH):
            both = (_on("a", _contract(starts_on), **_reach()), _on("b"))
            assert _held(starts_on - timedelta(days=1), *both) is None
            assert _held(starts_on, *both) == "a"

    @pytest.mark.parametrize(("from_day", "first"), [(MARCH, MARCH), (date(2025, 6, 1), JANUARY)])
    def test_a_reach_from_a_day_never_begins_before_the_contract(self, from_day, first):
        both = (_on("a", _contract(), **_reach(from_day)), _on("b"))
        assert _held(first - timedelta(days=1), *both) is None
        assert _held(first, *both) == "a"

    def test_a_projects_own_contract_keeps_its_days_and_gives_back_the_rest(self):
        a = _on("a", _contract(), **_reach())
        b = _on("b", _contract(date(2026, 2, 1), date(2026, 2, 28)))
        assert _held(date(2026, 1, 31), a, b) == "a"
        assert _held(date(2026, 2, 1), a, b) is None
        assert _held(date(2026, 2, 28), a, b) is None
        assert _held(MARCH, a, b) == "a"

    def test_even_one_that_owes_nothing_on_the_day(self):
        b = _on("b", _contract(JANUARY, None, date(2026, 2, 1)))
        assert _held(MARCH, _on("a", _contract(), **_reach()), b) is None

    def test_a_term_that_owes_nothing_takes_nothing_from_another_project(self):
        a = _on("a", _contract(JANUARY, None, date(2026, 2, 1), MARCH), **_reach())
        assert _held(date(2026, 1, 31), a, _on("b")) == "a"
        assert _held(date(2026, 2, 1), a, _on("b")) is None
        assert _held(MARCH, a, _on("b")) == "a"

    def test_a_contract_is_over_on_the_day_its_assignment_ended_there(self):
        # 23:30 UTC on the 28th is the 1st of March in Berlin.
        a = _on("a", _contract(), ended_at=datetime(2026, 2, 28, 23, 30, tzinfo=UTC), **_reach())
        assert _held(MARCH, a, _on("b"), zone=BERLIN) == "a"
        assert _held(MARCH, a, _on("b")) is None
        assert _held(date(2026, 3, 2), a, _on("b"), zone=BERLIN) is None

    def test_hours_on_a_project_somebody_was_taken_off_still_count(self):
        b = _on("b", ended_at=datetime(2026, 2, 10, tzinfo=UTC))
        assert _held(date(2026, 2, 9), _on("a", _contract(), **_reach()), b) == "a"

    def test_of_two_the_one_that_began_to_last_counts_the_day(self):
        old = _on("z", _contract(), **_reach())
        new = _on("a", _contract(), **_reach(MARCH))
        for order in ((old, new), (new, old)):
            assert _held(date(2026, 2, 28), *order, _on("b")) == "z"
            assert _held(MARCH, *order, _on("b")) == "a"

    def test_two_that_began_together_give_one_answer_in_any_order(self):
        a, c = _on("a", _contract(), **_reach()), _on("c", _contract(), **_reach())
        assert _held(MARCH, a, c, _on("b")) == _held(MARCH, c, a, _on("b")) == "c"

    def test_a_contract_never_counts_elsewhere_what_another_contract_covers(self):
        """Two contracts with a reach each keep their own project."""
        a, c = _on("a", _contract(), **_reach()), _on("c", _contract(), **_reach())
        assert _held(MARCH, a, c, project_id="a") is None
        assert _held(MARCH, a, c, project_id="c") is None


class TestSinceWhen:
    """What a project says of the contract that counts its hours."""

    def _since(self, today: date, *assignments: OrgAssignment):
        found = counting("b", assignments, UTC_ZONE, today)
        return (found.holder.project_id, found.from_day) if found else None

    def test_today_or_from_a_day_to_come(self):
        both = (_on("a", _contract(), **_reach(MARCH)), _on("b"))
        assert self._since(date(2026, 2, 1), *both) == ("a", MARCH)
        assert self._since(date(2026, 7, 1), *both) == ("a", MARCH)

    def test_a_new_term_does_not_begin_it_again(self):
        contract = _contract()
        contract.terms.append(
            ContractTerm(
                effective_from=MARCH, schedule_type=ScheduleType.FULL_TIME, full_time_hours=35
            )
        )
        both = (_on("a", contract, **_reach()), _on("b"))
        assert self._since(date(2026, 7, 1), *both) == ("a", JANUARY)

    def test_over_is_not_said(self):
        both = (_on("a", _contract(JANUARY, date(2026, 2, 28)), **_reach()), _on("b"))
        assert self._since(date(2026, 2, 28), *both) == ("a", JANUARY)
        assert self._since(MARCH, *both) is None


class TestWhichSessions:
    holder = _on("a", _contract(), **_reach())

    def _counted(self, beats: list[Beat], b: OrgAssignment, tz: ZoneInfo = UTC_ZONE) -> list[int]:
        found = counted_elsewhere(self.holder, [self.holder, b], beats, tz, UTC_ZONE)
        return [beats.index(beat) for beat in found]

    def test_the_organisations_and_none_that_was_kept_back(self):
        at = datetime(2026, 2, 3, 9, tzinfo=UTC)
        beats = [_beat("b", at), _beat("b", at, None), _beat("b", at, "other"), _beat("a", at)]
        assert self._counted(beats, _on("b")) == [0]

    def test_a_session_whose_stamp_the_purge_took_was_the_organisations(self):
        """By the mark the purge left, whatever day it is dated on and whatever
        the member kept back before."""
        at = datetime(2026, 1, 10, 9, tzinfo=UTC)
        purged = datetime(2026, 2, 1, tzinfo=UTC)
        b = _on(
            "b",
            private_before=datetime(2026, 1, 15, tzinfo=UTC),
            carried=CarriedBalance(before=purged.date(), at=purged, balance=0),
        )
        kept_back = [_beat("b", at, None), _beat("b", at + timedelta(days=9), None)]
        marked = [
            _beat("b", at, None).model_copy(update={"expired_from": by}) for by in ("org", "other")
        ]
        assert self._counted([*kept_back, *marked], b) == [2]

    def test_a_session_is_on_its_own_local_day(self):
        """The contract's days are days as its own project's hours are
        bucketed: in the reader's timezone."""
        late = [_beat("b", datetime(2025, 12, 31, 23, 30, tzinfo=UTC))]
        assert self._counted(late, _on("b")) == []
        assert self._counted(late, _on("b"), BERLIN) == [0]


class TestWhatAWriteMoves:
    def test_a_contract_on_the_other_project_takes_its_days_and_gives_them_back(self):
        a = _on("a", _contract(), **_reach())
        without = [a, _on("b")]
        february = [a, _on("b", _contract(date(2026, 2, 1), date(2026, 2, 28)))]
        assert moved(without, february, UTC_ZONE) == {"a": date(2026, 2, 1)}
        assert moved(february, without, UTC_ZONE) == {"a": date(2026, 2, 1)}

    def test_one_that_ends_sooner_moves_only_the_days_it_lets_go(self):
        a = _on("a", _contract(), **_reach())
        assert moved(
            [a, _on("b", _contract())],
            [a, _on("b", _contract(JANUARY, date(2026, 2, 28)))],
            UTC_ZONE,
        ) == {"a": MARCH}

    def test_a_term_on_a_project_of_its_own_contract_moves_nobody_elses(self):
        a = _on("a", _contract(), **_reach())
        objective = _on("b", _contract(JANUARY, None, MARCH))
        assert moved([a, _on("b", _contract())], [a, objective], UTC_ZONE) == {}

    def test_both_sides_of_a_reach_that_changes_hands(self):
        old, new = _on("a", _contract()), _on("c", _contract(MARCH))
        before = [old.model_copy(update=_reach()), new, _on("b")]
        after = [old, new.model_copy(update=_reach()), _on("b")]
        assert moved(before, after, UTC_ZONE) == {"a": JANUARY, "c": MARCH}

    def test_no_day_before_the_balance_a_purge_carried(self):
        carried = CarriedBalance(before=MARCH, at=datetime(2026, 3, 1, tzinfo=UTC), balance=1)
        a = _on("a", _contract(), carried=carried, **_reach())
        assert moved([a, _on("b")], [a, _on("b", _contract())], UTC_ZONE) == {"a": MARCH}
        until_february = _on("b", _contract(JANUARY, date(2026, 2, 28)))
        assert moved([a, _on("b")], [a, until_february], UTC_ZONE) == {}
