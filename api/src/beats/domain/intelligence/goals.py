"""The goal a project's week is measured against, for the readers that quote the week's figure.

`Project.effective_goal` is nominal by decision (docs/work-contracts.md,
"The goal"): on a day job the contract governs it is the term's plain weekly
hours, before holidays and absences, and the score, the health rail and the
coach's goal line want exactly that. Three readers quote the week's figure —
the Inbox's planning line, the pacing card and the stale-project card, the
last two in the coach's `get_patterns` too — and there it must be what the
week actually expects, or the Inbox contradicts the week card beside it on a
week with a vacation booked. Those three take a map built here:
for a governed week the contract's adjusted expectation, read through
`WeekExpectationReader`; for every other project the nominal goal, exactly as
before.

The hours counted against a governed week's figure are the ones the week card
subtracts for its Remaining: worked on a day the balance counts
(`counts_worked`), inside the contract's dates under a term that owes hours.
On a week a term that owes nothing begins or ends, the hours worked under it
are tracked, and owe the week's figure nothing.

A contract that counts the hours on all of the organisation's projects
(docs/organisations.md, decision 39) is met by those too. The readers here hold
every session of their span, so `counted_elsewhere` asks which of them each
contract counts from other projects, and `hours_in_week` adds them to the
project's own; the score and the health rail add up through the same. The hours
are then in two sums, the project's they were worked on and the contract's, so
nothing here is for adding up over projects.

A contract read that raises (Mongo gone, say) costs that project its adjusted
figure and nothing more: `week_goals` logs it by project id and keeps the
project's nominal entry. It is caught here, once, and not in each reader,
because all three take this map: the Inbox's planning line and the pattern
refresh would otherwise fail whole, and `get_patterns` would hand the coach
no patterns at all, for one day job's read. The nominal goal over no line: it
is the term's plain hours, the figure the score already quotes, and off only
by the week's holidays and absences. A None from the reader is an answer —
the week expects nothing — and is kept as one.
"""

import logging
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from beats.domain.contracts import counts_worked
from beats.domain.models import Beat, GoalType, Project
from beats.domain.ports import WeekExpectationReader
from beats.domain.utils import local_date

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WeekGoal:
    """Hours a project's week asks for — None when nothing sets a goal — and
    whose figure it is, which decides the wording: a contract is not "hit".

    `counted_days` are the days of the week whose hours count against
    `hours`, or None for every day: on a governed week, the days the balance
    counts (`counts_worked`), so the hours to go are the week card's
    Remaining."""

    hours: float | None
    goal_type: GoalType
    source: Literal["contract", "personal"]
    counted_days: frozenset[date] | None = None

    def counts(self, day: date) -> bool:
        """Whether hours worked on `day` count against the week's figure."""
        return self.counted_days is None or day in self.counted_days


def nominal_week_goals(projects: Iterable[Project], monday: date) -> dict[str, WeekGoal]:
    """`effective_goal` per project id: the contract's plain hours on a week it
    governs, with the days whose hours count against them, the personal goal
    as overridden everywhere else."""
    goals: dict[str, WeekGoal] = {}
    for project in projects:
        if not project.id:
            continue
        hours, goal_type = project.effective_goal(monday)
        contract = project.contract
        if project.goal_term(monday) is not None and contract is not None:
            week = (monday + timedelta(days=offset) for offset in range(7))
            counted = frozenset(day for day in week if counts_worked(contract, day))
            goals[project.id] = WeekGoal(hours, goal_type, "contract", counted)
        else:
            goals[project.id] = WeekGoal(hours=hours, goal_type=goal_type, source="personal")
    return goals


async def week_goals(
    projects: Iterable[Project], monday: date, contracts: WeekExpectationReader | None
) -> dict[str, WeekGoal]:
    """`nominal_week_goals`, with each governed week's hours replaced by what
    the contract expects of it after holidays and absences. Without a reader
    the nominal map is the answer, and a project whose read raises keeps its
    nominal entry, logged."""
    projects = list(projects)
    goals = nominal_week_goals(projects, monday)
    if contracts is None:
        return goals
    for project in projects:
        if project.id and goals[project.id].source == "contract":
            try:
                expected = await contracts.expected_for_week(project, monday)
            except Exception:
                logger.warning(
                    "project %s: week expectation unavailable, nominal goal kept",
                    project.id,
                    exc_info=True,
                )
                continue
            goals[project.id] = replace(goals[project.id], hours=expected)
    return goals


async def counted_elsewhere(
    projects: Iterable[Project],
    beats: Iterable[Beat],
    tz: ZoneInfo,
    contracts: WeekExpectationReader | None,
) -> dict[str, list[Beat]]:
    """Of `beats`, those on other projects that each project's contract counts,
    by its id (`ContractService.counted_of`); nothing without a reader. A read
    that fails is not caught here: without those hours a week that is met would
    be told as hours to go."""
    return await contracts.counted_of(projects, beats, tz) if contracts is not None else {}


def hours_in_week(
    beats: Iterable[Beat],
    elsewhere: Mapping[str, Iterable[Beat]],
    monday: date,
    tz: ZoneInfo,
    goals: Mapping[str, WeekGoal] | None = None,
) -> dict[str, float]:
    """The hours to set against each project's week starting `monday`: those
    worked on it, and those on other projects that its contract counts. With
    `goals`, its own only on the days that count against the goal, which is
    asked already of the others."""
    sunday = monday + timedelta(days=6)
    hours: dict[str, float] = defaultdict(float)
    for beat in beats:
        day, goal = local_date(beat.start, tz), goals.get(beat.project_id) if goals else None
        if monday <= day <= sunday and (goal is None or goal.counts(day)):
            hours[beat.project_id] += beat.duration.total_seconds() / 3600
    for project_id, counted in elsewhere.items():
        for beat in counted:
            if monday <= local_date(beat.start, tz) <= sunday:
                hours[project_id] += beat.duration.total_seconds() / 3600
    return hours
