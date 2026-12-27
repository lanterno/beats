"""Pete's nudges (coach/nudges.py): the rules at their boundaries, on fixed
dates and without Mongo, and the gather step over in-memory reads.

The week of 2026-12-07 is ISO week 50; its Wednesday is the 9th, its Sunday
the 13th.
"""

import builtins
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from bson import ObjectId

from beats.coach.nudges import (
    GoalWeek,
    NudgeKind,
    PeteMood,
    RunningTimer,
    balance_nudge,
    gather_nudges,
    goal_nudges,
    late_timer_nudge,
)
from beats.coach.repos import NudgeRepos
from beats.domain.models import (
    Beat,
    Contract,
    ContractDay,
    ContractTerm,
    ContractWeek,
    GoalType,
    Ledger,
    LedgerWeek,
    Project,
    ProjectKind,
    ProjectOrganisation,
    ScheduleType,
)

UTC_TZ = ZoneInfo("UTC")
BERLIN = ZoneInfo("Europe/Berlin")
TOKYO = ZoneInfo("Asia/Tokyo")
MONDAY = date(2026, 12, 7)


def _at(day: date, hour: int, minute: int = 0, tz: ZoneInfo = UTC_TZ) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz)


def _day(offset: int) -> date:
    return MONDAY + timedelta(days=offset)


def _week(goal: float | None, worked: float, goal_type: GoalType = GoalType.TARGET) -> GoalWeek:
    return GoalWeek(
        project_id="p1",
        name="Acme",
        week_of=MONDAY,
        goal=goal,
        goal_type=goal_type,
        worked=worked,
        due=None if goal is None else [goal / 7] * 7,
    )


def _kinds(nudges) -> list[NudgeKind]:
    return [n.kind for n in nudges]


class TestGoalSlipping:
    def test_from_wednesday_and_not_before(self):
        week = _week(14, 0)
        assert goal_nudges(week, _at(_day(1), 23, 59), UTC_TZ) == []
        [nudge] = goal_nudges(week, _at(_day(2), 0, 0), UTC_TZ)
        assert nudge.kind is NudgeKind.GOAL_SLIPPING
        assert nudge.mood is PeteMood.WORRIED
        assert nudge.key == "goal_slipping:p1:2026-W50"
        assert nudge.project_id == "p1"

    def test_saturday_still_but_not_on_the_last_day(self):
        week = _week(40, 0)
        assert _kinds(goal_nudges(week, _at(_day(5), 12), UTC_TZ)) == [NudgeKind.GOAL_SLIPPING]
        assert goal_nudges(week, _at(_day(6), 12), UTC_TZ) == []

    def test_exactly_at_fifteen_percent_is_not_behind(self):
        # Wednesday, 14 h: the pace is 14 × 2/7 = 4 h, the threshold 2.1 h.
        now = _at(_day(2), 9)
        assert goal_nudges(_week(14, 1.9), now, UTC_TZ) == []
        assert _kinds(goal_nudges(_week(14, 1.89), now, UTC_TZ)) == [NudgeKind.GOAL_SLIPPING]

    def test_the_one_hour_floor_on_a_small_goal(self):
        # Saturday, 3.5 h: the pace is 2.5 h; 15% is 0.525 h, so the floor rules.
        now = _at(_day(5), 9)
        assert goal_nudges(_week(3.5, 1.5), now, UTC_TZ) == []
        assert _kinds(goal_nudges(_week(3.5, 1.49), now, UTC_TZ)) == [NudgeKind.GOAL_SLIPPING]

    def test_the_body_carries_the_figures(self):
        # Thursday, 35 h: the pace is 15 h; 4.5 h worked leaves 30.5 h over four days.
        [nudge] = goal_nudges(_week(35, 4.5), _at(_day(3), 10), UTC_TZ)
        assert "4h 30m" in nudge.body
        assert "35h" in nudge.body
        assert "near 15h by now" in nudge.body
        assert "7h 38m" in nudge.body  # 30.5 h ÷ 4 days, rounded up from 457.5 minutes
        assert "Acme" in nudge.title

    def test_the_timezone_decides_which_day_today_is(self):
        # Tuesday 23:30 in UTC is Wednesday 08:30 in Tokyo.
        now = datetime(2026, 12, 8, 23, 30, tzinfo=UTC)
        assert goal_nudges(_week(40, 0), now, UTC_TZ) == []
        assert _kinds(goal_nudges(_week(40, 0), now, TOKYO)) == [NudgeKind.GOAL_SLIPPING]

    def test_across_a_dst_change(self):
        # Berlin falls back on Sunday 2026-10-25. Wednesday the 28th starts at
        # 23:00 UTC on the 27th in CET; an hour earlier it is still Tuesday.
        week = GoalWeek("p1", "Acme", date(2026, 10, 26), 40, GoalType.TARGET, 0, [40 / 7] * 7)
        assert goal_nudges(week, datetime(2026, 10, 27, 22, 59, tzinfo=UTC), BERLIN) == []
        on_wednesday = goal_nudges(week, datetime(2026, 10, 27, 23, 0, tzinfo=UTC), BERLIN)
        assert [n.key for n in on_wednesday] == ["goal_slipping:p1:2026-W44"]

    def test_no_goal_a_zero_goal_and_a_cap_never_slip(self):
        now = _at(_day(4), 9)
        assert goal_nudges(_week(None, 0), now, UTC_TZ) == []
        assert goal_nudges(_week(0, 0), now, UTC_TZ) == []
        assert goal_nudges(_week(40, 0, GoalType.CAP), now, UTC_TZ) == []

    def test_another_week_says_nothing(self):
        # The ledger's week read a moment before midnight on Sunday.
        assert goal_nudges(_week(40, 0), _at(_day(9), 9), UTC_TZ) == []


class TestGoalMet:
    def test_reaching_the_goal_any_day(self):
        [nudge] = goal_nudges(_week(10, 10), _at(_day(0), 18), UTC_TZ)
        assert nudge.kind is NudgeKind.GOAL_MET
        assert nudge.mood is PeteMood.JOY
        assert nudge.key == "goal_met:p1:2026-W50"
        assert _kinds(goal_nudges(_week(10, 12.25), _at(_day(6), 23), UTC_TZ)) == [
            NudgeKind.GOAL_MET
        ]

    def test_a_minute_short_is_not_met(self):
        assert goal_nudges(_week(10, 9.98), _at(_day(0), 18), UTC_TZ) == []

    def test_a_met_week_does_not_also_slip(self):
        assert _kinds(goal_nudges(_week(4, 5), _at(_day(4), 9), UTC_TZ)) == [NudgeKind.GOAL_MET]

    def test_a_cap_reached_is_not_a_goal_met(self):
        assert goal_nudges(_week(10, 11, GoalType.CAP), _at(_day(2), 9), UTC_TZ) == []


def _ledger_week(
    effective_goal: float | None,
    contract_expected: float | None,
    worked: float,
    goal_type: GoalType = GoalType.TARGET,
) -> LedgerWeek:
    return LedgerWeek(
        week_of=MONDAY,
        worked=worked,
        days=[0.0] * 7,
        effective_goal=effective_goal,
        effective_goal_type=goal_type,
        effective_goal_overridden=False,
        contract_expected=contract_expected,
        contract_worked=worked if contract_expected is not None else None,
        contract_days=[0.0] * 7 if contract_expected is not None else None,
        balance_end=None,
        balance_moved=None,
        notes=[],
        adjustments=[],
    )


class TestTheWeeksGoal:
    """The goal the page sets the week against (`weekGoalView`)."""

    project = Project(id="p1", name="Acme")

    def test_the_contracts_expectation_where_it_governs(self):
        # 40 h nominal, 32 h after a holiday: 32 h worked is the week met.
        week = GoalWeek.from_ledger(self.project, _ledger_week(40, 32, 32), None, UTC_TZ)
        assert (week.goal, week.goal_type) == (32, GoalType.TARGET)
        assert _kinds(goal_nudges(week, _at(_day(4), 9), UTC_TZ)) == [NudgeKind.GOAL_MET]

    def test_a_vacation_week_owes_nothing_and_nags_about_nothing(self):
        week = GoalWeek.from_ledger(self.project, _ledger_week(40, 0, 0), None, UTC_TZ)
        assert goal_nudges(week, _at(_day(4), 9), UTC_TZ) == []

    def test_an_objective_term_without_a_personal_goal_has_none(self):
        week = GoalWeek.from_ledger(self.project, _ledger_week(None, None, 0), None, UTC_TZ)
        assert goal_nudges(week, _at(_day(4), 9), UTC_TZ) == []

    def test_the_resolved_goal_elsewhere_with_its_type(self):
        ledger_week = _ledger_week(5, None, 6, GoalType.CAP)
        week = GoalWeek.from_ledger(self.project, ledger_week, None, UTC_TZ)
        assert (week.goal, week.goal_type) == (5, GoalType.CAP)

    def test_a_contract_is_behind_only_on_days_that_asked_for_hours(self):
        # The contract began on Thursday: nothing was due before it, and on
        # Friday Thursday's 8 h are.
        contract_week = _contract_week(0, 16)
        for day in contract_week.days[:3]:
            day.expected = 0.0
        week = GoalWeek.from_ledger(self.project, _ledger_week(40, 16, 0), contract_week, UTC_TZ)
        assert goal_nudges(week, _at(THURSDAY, 9), UTC_TZ) == []
        [nudge] = goal_nudges(week, _at(_day(4), 9), UTC_TZ)
        assert nudge.kind is NudgeKind.GOAL_SLIPPING
        assert "near 8h by now" in nudge.body

    def test_a_personal_goal_does_not_slip_in_the_week_the_project_was_made(self):
        def kinds(created: datetime, tz: ZoneInfo) -> list[NudgeKind]:
            project = Project(id=str(ObjectId.from_datetime(created)), name="Acme")
            week = GoalWeek.from_ledger(project, _ledger_week(40, None, 0), None, tz)
            return _kinds(goal_nudges(week, _at(_day(4), 9), tz))

        assert kinds(_at(_day(4), 8), UTC_TZ) == []
        # 23:30 UTC on the Sunday before is Monday in Berlin.
        sunday_night = _at(_day(-1), 23, 30)
        assert kinds(sunday_night, UTC_TZ) == [NudgeKind.GOAL_SLIPPING]
        assert kinds(sunday_night, BERLIN) == []

    def test_nor_in_the_week_the_person_was_assigned_to_it(self):
        def kinds(assigned: datetime, connected: datetime | None = None) -> list[NudgeKind]:
            project = Project(
                id=str(ObjectId.from_datetime(_at(_day(-300), 9))),
                name="Acme",
                organisation=ProjectOrganisation(
                    id="o1", name="Acme", shared_from=assigned, private_before=connected
                ),
            )
            week = GoalWeek.from_ledger(project, _ledger_week(40, None, 0), None, UTC_TZ)
            return _kinds(goal_nudges(week, _at(_day(4), 9), UTC_TZ))

        assert kinds(_at(_day(2), 9)) == []
        assert kinds(_at(_day(-1), 9)) == [NudgeKind.GOAL_SLIPPING]
        # Their own project before they connected it: it did not begin then.
        assert kinds(_at(_day(2), 9), connected=_at(_day(2), 0)) == [NudgeKind.GOAL_SLIPPING]


# ── Balance ──────────────────────────────────────────────────────────

THURSDAY = _day(3)


def _contract(starts_on: date = date(2026, 1, 5), ended_on: date | None = None) -> Contract:
    return Contract(
        terms=[
            ContractTerm(
                effective_from=starts_on,
                schedule_type=ScheduleType.FULL_TIME,
                full_time_hours=40,
            )
        ],
        ended_on=ended_on,
    )


def _contract_week(balance: float | None, remaining: float, today: date = THURSDAY):
    """A 40 h week, 8 h a weekday: from Thursday, 16 h are still ahead."""
    days = [
        ContractDay(date=_day(i), expected=8.0 if i < 5 else 0.0, worked=0.0, worked_elsewhere=0.0)
        for i in range(7)
    ]
    return ContractWeek(
        week_of=MONDAY,
        expected=40.0,
        worked=40.0 - remaining,
        worked_elsewhere=0.0,
        remaining=remaining,
        balance=balance,
        days=days,
        balance_as_of=today if balance is not None else None,
        # The proof under the balance; the rules read only the sum.
        balance_opening=balance,
        balance_worked=0.0 if balance is not None else None,
        balance_worked_elsewhere=0.0 if balance is not None else None,
        balance_expected_through=0.0 if balance is not None else None,
        balance_adjusted=0.0 if balance is not None else None,
    )


class TestBalance:
    def test_over_when_even_stopping_now_closes_past_ten(self):
        # Stopping now charges Thursday and Friday: 26 − 16 = 10.
        contract = _contract()
        assert balance_nudge("p1", "Acme", contract, _contract_week(26, 16), THURSDAY) is None
        nudge = balance_nudge("p1", "Acme", contract, _contract_week(26.01, 16), THURSDAY)
        assert nudge is not None
        assert nudge.kind is NudgeKind.BALANCE_HIGH
        assert nudge.mood is PeteMood.WORRIED
        assert nudge.key == "balance_high:p1:2026-W50"
        assert "10.0h over" in nudge.body

    def test_owed_when_even_meeting_the_week_closes_past_ten(self):
        # −10 − 16 + 16 = −10 if the rest of the week is met.
        contract = _contract()
        assert balance_nudge("p1", "Acme", contract, _contract_week(-10, 16), THURSDAY) is None
        nudge = balance_nudge("p1", "Acme", contract, _contract_week(-12.46, 16), THURSDAY)
        assert nudge is not None
        assert nudge.kind is NudgeKind.BALANCE_OWED
        assert nudge.key == "balance_owed:p1:2026-W50"
        assert "12.5h owed" in nudge.body

    def test_an_even_balance_early_in_the_week_is_not_owed(self):
        # Stopping now would owe 16 h, but that is only the week still to work.
        assert balance_nudge("p1", "Acme", _contract(), _contract_week(0, 16), THURSDAY) is None

    def test_not_in_the_contracts_first_week(self):
        week = _contract_week(-30, 16)
        assert balance_nudge("p1", "Acme", _contract(starts_on=MONDAY), week, THURSDAY) is None
        week_after = _contract(starts_on=MONDAY - timedelta(days=7))
        assert balance_nudge("p1", "Acme", week_after, week, THURSDAY) is not None

    def test_not_once_the_contract_has_ended_but_on_its_last_day(self):
        week = _contract_week(-30, 16)
        ended = _contract(ended_on=THURSDAY - timedelta(days=1))
        assert balance_nudge("p1", "Acme", ended, week, THURSDAY) is None
        last_day = _contract(ended_on=THURSDAY)
        assert balance_nudge("p1", "Acme", last_day, week, THURSDAY) is not None

    def test_no_balance_today_says_nothing(self):
        assert balance_nudge("p1", "Acme", _contract(), _contract_week(None, 16), THURSDAY) is None
        yesterdays = _contract_week(-30, 16, today=THURSDAY - timedelta(days=1))
        assert balance_nudge("p1", "Acme", _contract(), yesterdays, THURSDAY) is None


# ── Late timer ───────────────────────────────────────────────────────


def _timer(start: datetime) -> RunningTimer:
    return RunningTimer(project_id="p1", name="Acme", start=start)


class TestLateTimer:
    def test_from_ten_in_the_evening(self):
        timer = _timer(_at(_day(3), 19))
        assert late_timer_nudge(timer, _at(_day(3), 21, 59), UTC_TZ) is None
        nudge = late_timer_nudge(timer, _at(_day(3), 22, 0), UTC_TZ)
        assert nudge is not None
        assert nudge.kind is NudgeKind.LATE_TIMER
        assert nudge.mood is PeteMood.SLEEPY
        assert nudge.key == "late_timer:2026-12-10"
        assert nudge.project_id == "p1"
        assert "22:00" in nudge.body
        assert "running for 3h." in nudge.body

    def test_started_at_least_an_hour_before(self):
        now = _at(_day(3), 22, 30)
        assert late_timer_nudge(_timer(now - timedelta(minutes=59)), now, UTC_TZ) is None
        assert late_timer_nudge(_timer(now - timedelta(minutes=60)), now, UTC_TZ) is not None

    def test_after_midnight_is_still_the_evenings(self):
        timer = _timer(_at(_day(3), 20))
        nudge = late_timer_nudge(timer, _at(_day(4), 0, 30), UTC_TZ)
        assert nudge is not None
        assert nudge.key == "late_timer:2026-12-10"
        assert late_timer_nudge(timer, _at(_day(4), 4, 59), UTC_TZ) is not None
        assert late_timer_nudge(timer, _at(_day(4), 5, 0), UTC_TZ) is None

    def test_the_timezone_decides_the_hour(self):
        timer = _timer(datetime(2026, 12, 10, 18, 0, tzinfo=UTC))
        now = datetime(2026, 12, 10, 21, 30, tzinfo=UTC)
        assert late_timer_nudge(timer, now, UTC_TZ) is None
        nudge = late_timer_nudge(timer, now, BERLIN)
        assert nudge is not None
        assert "22:30" in nudge.body

    def test_an_hour_is_an_hour_across_spring_forward(self):
        # Berlin skips 02:00–03:00 on 2026-03-29: 01:30 to 03:20 on the clock
        # is fifty minutes.
        start = datetime(2026, 3, 29, 0, 30, tzinfo=UTC)  # 01:30 CET
        now = datetime(2026, 3, 29, 1, 20, tzinfo=UTC)  # 03:20 CEST
        assert late_timer_nudge(_timer(start), now, BERLIN) is None

    def test_an_hour_is_an_hour_across_fall_back(self):
        # Berlin repeats 02:00–03:00 on 2026-10-25: started 02:30 CEST, it is
        # 02:20 CET fifty minutes later and 02:31 CET an hour and one later.
        start = datetime(2026, 10, 25, 0, 30, tzinfo=UTC)
        assert late_timer_nudge(_timer(start), start + timedelta(minutes=50), BERLIN) is None
        nudge = late_timer_nudge(_timer(start), start + timedelta(minutes=61), BERLIN)
        assert nudge is not None
        assert nudge.key == "late_timer:2026-10-24"

    def test_a_naive_start_is_utc(self):
        # Mongo hands datetimes back naive.
        timer = _timer(datetime(2026, 12, 10, 21, 0))
        assert late_timer_nudge(timer, _at(_day(3), 22, 30), UTC_TZ) is not None


# ── Gather ───────────────────────────────────────────────────────────


class _Projects:
    def __init__(self, projects: builtins.list[Project]):
        self.projects = projects

    async def list(self, archived: bool = False) -> builtins.list[Project]:
        return [p for p in self.projects if p.archived == archived]


class _Contracts:
    def __init__(self, ledgers: dict[str, Ledger], weeks: dict[str, ContractWeek]):
        self.ledgers = ledgers
        self.weeks = weeks
        self.asked: list[str] = []

    async def ledger(self, project_id: str, weeks: int, tz: ZoneInfo) -> Ledger:
        self.asked.append(project_id)
        if project_id not in self.ledgers:
            raise RuntimeError("unreadable")
        return self.ledgers[project_id]

    async def current_weeks(self, projects, tz: ZoneInfo, as_of: date):
        out = {}
        for p in projects:
            if p.id == "broken":
                raise RuntimeError("unreadable")
            if p.id in self.weeks:
                out[p.id] = self.weeks[p.id]
        return out


class _Timer:
    def __init__(self, beat: Beat | None):
        self.beat = beat

    async def get_active(self) -> Beat | None:
        return self.beat


def _ledger(week: LedgerWeek) -> Ledger:
    return Ledger(weeks=[week], first_week=MONDAY, since=None, totals=None, ended_balance=None)


class TestGather:
    now = _at(THURSDAY, 22, 30)

    async def test_each_read_fails_alone(self):
        projects = [
            Project(id="met", name="Met", weekly_goal=2),
            Project(id="gone", name="Unreadable", weekly_goal=2),
            Project(
                id="broken",
                name="Broken job",
                kind=ProjectKind.DAY_JOB,
                contract=_contract(),
            ),
            Project(id="job", name="Job", kind=ProjectKind.DAY_JOB, contract=_contract()),
            Project(id="timer", name="Late"),
        ]
        repos = NudgeRepos(
            project=_Projects(projects),
            contracts=_Contracts(
                ledgers={
                    "met": _ledger(_ledger_week(2, None, 3)),
                    "job": _ledger(_ledger_week(40, 40, 40)),
                },
                weeks={"job": _contract_week(-30, 0)},
            ),
            timer=_Timer(Beat(id="b", project_id="timer", start=_at(THURSDAY, 20))),
        )
        nudges = await gather_nudges(repos, UTC_TZ, self.now)
        assert [(n.kind, n.project_id) for n in nudges] == [
            (NudgeKind.GOAL_MET, "met"),
            (NudgeKind.GOAL_MET, "job"),
            (NudgeKind.BALANCE_OWED, "job"),
            (NudgeKind.LATE_TIMER, "timer"),
        ]

    async def test_archived_projects_and_their_timers_never_nudge(self):
        archived = Project(id="old", name="Old", weekly_goal=2, archived=True)
        repos = NudgeRepos(
            project=_Projects([archived]),
            contracts=_Contracts(ledgers={"old": _ledger(_ledger_week(2, None, 3))}, weeks={}),
            timer=_Timer(Beat(id="b", project_id="old", start=_at(THURSDAY, 20))),
        )
        assert await gather_nudges(repos, UTC_TZ, self.now) == []

    async def test_a_project_without_a_goal_is_not_read(self):
        contracts = _Contracts(ledgers={}, weeks={})
        repos = NudgeRepos(
            project=_Projects([Project(id="free", name="Free")]),
            contracts=contracts,
            timer=_Timer(None),
        )
        assert await gather_nudges(repos, UTC_TZ, self.now) == []
        assert contracts.asked == []
