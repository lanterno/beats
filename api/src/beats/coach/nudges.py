"""Pete speaks first: what Pete would tell the person right now, decided by
rules over figures the API already has — never by a model call.

`GET /api/coach/nudges` answers a list of nudges; the devices poll it and
raise each one as a notification, once per `key`. A key is new exactly when
the nudge is: the kind, the subject's id and the period it is about, so a
goal slipping on Wednesday and still slipping on Friday is one notification.

The rules are pure functions of the figures and "now" (`goal_nudges`,
`balance_nudge`, `late_timer_nudge`), so every boundary is tested without
Mongo. `gather_nudges` reads the figures through the narrow ports
(`NudgeRepos`: the project list, the project page's ledger and current
week, the open beat) and drops what fails to read, one project at a time,
as the brief's sections do.

Every day and week is the request timezone's, the week Monday to Sunday as
everywhere else. The figures are the project page's:

- a week's goal is what the page sets this week's hours against
  (`weekGoalView` in the SPA's `entities/project/model/weekGoal.ts`): on a
  day job the contract governs, its expectation after holidays and days off
  (the ledger's `contract_expected`), so a vacation week owes nothing and
  nags about nothing; elsewhere the goal resolved for the Monday
  (`Project.effective_goal`). Only a target is a goal to slip or meet; a cap
  is a ceiling, and says nothing here;
- the hours are the ledger's: every beat by the local day it started on, a
  running timer up to now; against a contract's expectation, all that the
  contract counts (`contract_worked`), those on the organisation's other
  projects included, and then the words are about the contract and not about
  hours on the project (docs/organisations.md, decision 39);
- the pace is what the week asked of the days before today: under a contract
  what it expects of each of them, so a contract that began mid-week, a
  holiday or a day off asks nothing for those days; elsewhere a seventh of
  the goal a day, and nothing in the week the project was made or the person
  was assigned to it;
- a day job's projection is `_by_sunday`, the twin of the SPA's
  `projection()`, under the contract section's rules: not in the contract's
  first week (`_is_first_week`), not once it has ended.

The words are templates in Pete's voice (`COACH_PERSONA`): first person,
real figures, no emoji. Nothing here leaves the server except to the
person's own devices.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from beats.coach.contract_section import _by_sunday, _is_first_week, _one_decimal
from beats.coach.repos import NudgeRepos, fmt_hours, fmt_minutes
from beats.domain.contracts import round_hours
from beats.domain.ledger import began_on
from beats.domain.models import (
    Contract,
    ContractWeek,
    GoalType,
    LedgerWeek,
    Project,
    ProjectKind,
)
from beats.domain.utils import normalize_tz

logger = logging.getLogger(__name__)


# ── Thresholds ───────────────────────────────────────────────────────
#
# Each says why it is where it is; a change is made here and nowhere else.

# Wednesday (Monday is 0). Before it, the week is two days old and one good
# day closes any gap, so being behind the pace is not news yet.
SLIPPING_FROM_WEEKDAY = 2

# Sunday. On the week's last day nothing can be caught up by a day still to
# come, so a slipping nudge would only be a reproach.
LAST_WEEKDAY = 6

# Behind the pace by more than this many hours, at the least: under an hour
# is one session's difference, and a small goal would otherwise fire on
# minutes.
SLIPPING_MIN_HOURS = 1.0

# ... or by more than this share of the goal, whichever is larger: on a 40 h
# week, 6 h behind is a real gap, and 1 h never is.
SLIPPING_GOAL_SHARE = 0.15

# A day job's by-Sunday projection past this many hours either way. Ten
# hours is more than a long day over or a day off owed: a balance that far
# out is one to plan for, not one a normal week evens out by itself.
BALANCE_HOURS = 10.0

# A timer still running from this local time on is a late one. A timer that
# runs past midnight is later still: the evening lasts until
# `LATE_UNTIL`, and the nudge is the evening's, so one night is one nudge.
LATE_FROM = time(22, 0)
LATE_UNTIL = time(5, 0)

# A timer started this long ago, at least. One started at 21:50 for a short
# evening task is the person's choice; one that has run an hour into the
# late evening is worth a word.
LATE_TIMER_RUNNING = timedelta(hours=1)


class NudgeKind(StrEnum):
    GOAL_SLIPPING = "goal_slipping"
    GOAL_MET = "goal_met"
    BALANCE_HIGH = "balance_high"
    BALANCE_OWED = "balance_owed"
    LATE_TIMER = "late_timer"


class PeteMood(StrEnum):
    """Pete's face, as the art draws it (docs/pete.md, *The character*)."""

    HAPPY = "happy"
    THINKING = "thinking"
    JOY = "joy"
    WORRIED = "worried"
    SLEEPY = "sleepy"


@dataclass(frozen=True, slots=True)
class Nudge:
    key: str
    kind: NudgeKind
    mood: PeteMood
    title: str
    body: str
    project_id: str | None = None


@dataclass(frozen=True, slots=True)
class GoalWeek:
    """A project's current week as the ledger reads it."""

    project_id: str
    name: str
    week_of: date
    goal: float | None
    goal_type: GoalType
    worked: float
    due: Sequence[float] | None
    """Hours asked of each day, Monday to Sunday. None when there is no pace
    to be behind."""
    elsewhere: float = 0.0
    """How much of `worked` was on other projects that the contract counts."""

    @property
    def where(self) -> str:
        """What the hours are said to be on."""
        return f"under your contract on {self.name}" if self.elsewhere > 0 else f"on {self.name}"

    @classmethod
    def from_ledger(
        cls, project: Project, week: LedgerWeek, contract_week: ContractWeek | None, tz: ZoneInfo
    ) -> GoalWeek:
        """The goal the page sets the week's hours against: the contract's
        adjusted expectation where it governs, else the resolved goal.
        `contract_week` is the same week against the contract, None without
        one or when it could not be read."""
        due: list[float] | None = None
        worked = week.contract_worked if week.contract_worked is not None else week.worked
        if week.contract_expected is not None:
            goal, goal_type = week.contract_expected, GoalType.TARGET
            if contract_week is not None:
                due = [day.expected for day in contract_week.days]
        else:
            goal, goal_type = week.effective_goal, week.effective_goal_type
            began = began_on(project, tz)
            if goal is not None and (began is None or began < week.week_of):
                due = [goal / 7] * 7
        return cls(
            project_id=project.id or "",
            name=project.name,
            week_of=week.week_of,
            goal=goal,
            goal_type=goal_type,
            worked=worked,
            due=due,
            elsewhere=round_hours(worked - week.worked),
        )


@dataclass(frozen=True, slots=True)
class RunningTimer:
    project_id: str
    name: str
    start: datetime


# ── Rules ────────────────────────────────────────────────────────────


def _iso_week(monday: date) -> str:
    """ "2026-W50": the Monday-to-Sunday week, which is the ISO week."""
    year, week, _ = monday.isocalendar()
    return f"{year}-W{week:02d}"


def _worked(hours: float) -> str:
    return fmt_minutes(hours * 60) if hours * 60 >= 1 else "nothing yet"


def _balance(hours: float) -> str:
    """A balance's size at the tenth the page shows (`hours1`)."""
    return f"{_one_decimal(abs(hours))}h"


def goal_nudges(week: GoalWeek, now: datetime, tz: ZoneInfo) -> list[Nudge]:
    """`goal_met` once the week's hours reach its goal, any day; else
    `goal_slipping` from Wednesday to Saturday when the hours are behind the
    pace by more than max(1 h, 15% of the goal), the pace being the hours
    due on the days before today. Nothing without a target goal above
    zero, or for a week that is not this one."""
    today = now.astimezone(tz).date()
    weekday = today.weekday()
    if week.week_of != today - timedelta(days=weekday):
        return []
    goal = week.goal
    if not goal or goal <= 0 or week.goal_type is not GoalType.TARGET:
        return []
    period = _iso_week(week.week_of)
    name = week.name

    if round_hours(week.worked) >= round_hours(goal):
        return [
            Nudge(
                key=f"{NudgeKind.GOAL_MET}:{week.project_id}:{period}",
                kind=NudgeKind.GOAL_MET,
                mood=PeteMood.JOY,
                title=f"{name}: week's goal met",
                body=(
                    f"{_worked(week.worked)} {week.where} this week, and the goal was"
                    f" {fmt_hours(goal)}h. That's the week in. Anything more is a bonus,"
                    " so I'd take the rest of it gently."
                ),
                project_id=week.project_id,
            )
        ]

    if week.due is None or not SLIPPING_FROM_WEEKDAY <= weekday < LAST_WEEKDAY:
        return []
    pace = sum(week.due[:weekday])
    behind = round_hours(pace - week.worked)
    if behind <= round_hours(max(SLIPPING_MIN_HOURS, SLIPPING_GOAL_SHARE * goal)):
        return []
    days_left = 7 - weekday  # today through Sunday
    per_day = (goal - week.worked) / days_left
    return [
        Nudge(
            key=f"{NudgeKind.GOAL_SLIPPING}:{week.project_id}:{period}",
            kind=NudgeKind.GOAL_SLIPPING,
            mood=PeteMood.WORRIED,
            title=f"{name} is slipping behind",
            body=(
                f"I make it {_worked(week.worked)} {week.where} so far this week. On pace for"
                f" {fmt_hours(goal)}h you'd be near {fmt_minutes(pace * 60)} by now. About"
                f" {fmt_minutes(per_day * 60)} a day from here to Sunday still makes it."
            ),
            project_id=week.project_id,
        )
    ]


def balance_nudge(
    project_id: str, name: str, contract: Contract, week: ContractWeek, today: date
) -> Nudge | None:
    """`balance_high` when even stopping now would close the week more than
    10 h over; `balance_owed` when even meeting the rest of the week would
    close it more than 10 h owed. Each reads the projection's figure that
    makes the claim hold whatever the person does next — the other one swings
    with the week still to work. Nothing in the contract's first week, once
    it has ended, or without a balance today, as the contract section and
    the page leave the projection out then."""
    if contract.ended_on is not None and contract.ended_on < today:
        return None
    if week.balance is None or week.balance_as_of != today:
        return None
    if _is_first_week(contract, today):
        return None
    projected = _by_sunday(week, today)
    if projected is None:
        return None
    stop_now, met = projected
    period = _iso_week(week.week_of)
    if stop_now > BALANCE_HOURS:
        return Nudge(
            key=f"{NudgeKind.BALANCE_HIGH}:{project_id}:{period}",
            kind=NudgeKind.BALANCE_HIGH,
            mood=PeteMood.WORRIED,
            title=f"{name}: well over this week",
            body=(
                f"Even if you stopped right now, {name} would close the week"
                f" {_balance(stop_now)} over. That's time you've already given;"
                " I'd let the rest of the week be a light one."
            ),
            project_id=project_id,
        )
    if met < -BALANCE_HOURS:
        return Nudge(
            key=f"{NudgeKind.BALANCE_OWED}:{project_id}:{period}",
            kind=NudgeKind.BALANCE_OWED,
            mood=PeteMood.WORRIED,
            title=f"{name}: hours owed",
            body=(
                f"Even meeting the rest of this week, {name} would close it"
                f" {_balance(met)} owed. A few longer days, planned ahead, would bring"
                " it back without a crunch."
            ),
            project_id=project_id,
        )
    return None


def late_timer_nudge(timer: RunningTimer, now: datetime, tz: ZoneInfo) -> Nudge | None:
    """`late_timer` when a timer is running at 22:00 local or later (until
    05:00) and started at least an hour ago. Keyed on the evening's date, so
    a night is one nudge however many timers run in it."""
    local = now.astimezone(tz)
    clock = local.time()
    if not (clock >= LATE_FROM or clock < LATE_UNTIL):
        return None
    running = now - normalize_tz(timer.start)
    if running < LATE_TIMER_RUNNING:
        return None
    evening = local.date() if clock >= LATE_FROM else local.date() - timedelta(days=1)
    return Nudge(
        key=f"{NudgeKind.LATE_TIMER}:{evening.isoformat()}",
        kind=NudgeKind.LATE_TIMER,
        mood=PeteMood.SLEEPY,
        title=f"Still going on {timer.name}?",
        body=(
            f"It's {local.strftime('%H:%M')} and your {timer.name} timer has been running"
            f" for {fmt_minutes(running.total_seconds() / 60)}. If you're done for the night,"
            " stop it and I'll call it a day too."
        ),
        project_id=timer.project_id,
    )


# ── Gather ───────────────────────────────────────────────────────────


def _may_have_goal(project: Project, monday: date) -> bool:
    """Whether the ledger is worth reading for a goal: a day job with a
    contract (its expectation may govern), or a target resolved above zero.
    Only a filter; the ledger's own figures decide."""
    if project.kind is ProjectKind.DAY_JOB and project.contract is not None:
        return True
    goal, goal_type = project.effective_goal(monday)
    return bool(goal) and goal_type is GoalType.TARGET


async def gather_nudges(repos: NudgeRepos, tz: ZoneInfo, now: datetime) -> list[Nudge]:
    """Every nudge for now in `tz`: each active project's goal, each day
    job's balance, then the late timer. A read that fails costs its own
    nudge, logged, never the response. Archived projects are not listed,
    and a timer on a project the person no longer sees is not theirs to be
    told about."""
    today = now.astimezone(tz).date()
    monday = today - timedelta(days=today.weekday())
    projects = [p for p in await repos.project.list() if p.id and not p.archived]
    nudges: list[Nudge] = []

    for project in projects:
        pid = project.id or ""
        contract_week: ContractWeek | None = None
        balance: Nudge | None = None
        if project.kind is ProjectKind.DAY_JOB and project.contract is not None:
            try:
                weeks = await repos.contracts.current_weeks([project], tz, today)
                contract_week = weeks.get(pid)
                if contract_week is not None:
                    balance = balance_nudge(
                        pid, project.name, project.contract, contract_week, today
                    )
            except Exception:
                logger.warning("nudges: balance unreadable for project %s", pid, exc_info=True)
        if _may_have_goal(project, monday):
            try:
                ledger = await repos.contracts.ledger(pid, 1, tz)
                if ledger.weeks:
                    week = GoalWeek.from_ledger(project, ledger.weeks[0], contract_week, tz)
                    nudges += goal_nudges(week, now, tz)
            except Exception:
                logger.warning("nudges: goal unreadable for project %s", pid, exc_info=True)
        if balance is not None:
            nudges.append(balance)

    try:
        active = await repos.timer.get_active()
        names = {p.id: p.name for p in projects}
        if active is not None and active.project_id in names:
            timer = RunningTimer(active.project_id, names[active.project_id], active.start)
            nudge = late_timer_nudge(timer, now, tz)
            if nudge is not None:
                nudges.append(nudge)
    except Exception:
        logger.warning("nudges: running timer unreadable", exc_info=True)

    return nudges
