"""Shared repository construction for coach modules.

Both context builders and tool implementations need the same set of repos.
Centralizing here avoids duplicating the constructor calls.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from beats.domain.contract_service import ContractService
from beats.domain.models import ContractTerm, ScheduleType
from beats.domain.ports import (
    AssistantNoteReader,
    CoachBeatReader,
    CoachContractReader,
    FlowWindowReader,
    NudgeContractReader,
    OwnApprovalsReader,
    ProjectLister,
    ProjectPlaceReader,
    RunningBeatReader,
    WeeklyPlanReader,
)
from beats.domain.project_places import PlacedProjects, projects_of_place
from beats.infrastructure.assistant_notes import MongoAssistantNoteRepository
from beats.infrastructure.contract_repositories import (
    MongoAbsenceRepository,
    MongoAdjustmentRepository,
)
from beats.infrastructure.database import Database
from beats.infrastructure.own_approvals import MongoOwnApprovals
from beats.infrastructure.project_repositories import (
    MongoBeatRepository,
    MongoHoursElsewhere,
    project_repository_for,
)
from beats.infrastructure.repositories import MongoWeeklyPlanRepository
from beats.infrastructure.signal_repositories import MongoFlowWindowRepository

# Collection names — single source of truth for all coach Mongo collections.
COACH_MEMORY_COLLECTION = "coach_memory"
DAILY_BRIEFS_COLLECTION = "daily_briefs"
COACH_CONVERSATIONS_COLLECTION = "coach_conversations"
LLM_USAGE_COLLECTION = "llm_usage"


class ProjectPlaces:
    """The places set on the person's active projects. Satisfies
    `ProjectPlaceReader`."""

    def __init__(self, projects: ProjectLister):
        self._projects = projects

    async def find(self, path: str, repository: str) -> PlacedProjects:
        return projects_of_place(await self._projects.list(), path, repository)


@dataclass(frozen=True, slots=True)
class CoachRepos:
    """The user-scoped repositories the coach reads.

    Each field names only what the coach reads: the project list, completed
    beats (directly, a page at a time, and again through IntelligenceService), the open beat,
    flow windows, of the project page its ledger, each day job's current week
    and year of days off and, through IntelligenceService, a week's adjusted
    expectation, the week's plan, the person's own months and requests
    in their organisations, where each project is worked on, and the notes
    assistants left, which only a tool reads: no prompt of Pete's does. Typed by
    protocol rather than by the Mongo classes that satisfy it, so the coach has
    no business knowing where the data lives and the tests' in-memory fakes are
    as valid here as the real thing.

    There was a fourth field, `digest`, that nothing read.

    `withheld` are the projects whose contract's figures are not told, because
    the contract counts hours on projects this reader was not given
    (docs/organisations.md, decision 39): `contracts` leaves the figures out by
    itself, and this is how a tool says so. It has no default, so that whoever
    builds the repositories has to answer it.

    `limited` is True when every reader here answers for some of the person's
    projects only, as for an assistant token given a list of them
    (`coach/reach.py`, which builds those and has to name every field).
    """

    project: ProjectLister
    beat: CoachBeatReader
    timer: RunningBeatReader
    flow: FlowWindowReader
    contracts: CoachContractReader
    plans: WeeklyPlanReader
    approvals: OwnApprovalsReader
    places: ProjectPlaceReader
    notes: AssistantNoteReader
    withheld: frozenset[str]
    limited: bool = False


def fmt_minutes(minutes: float) -> str:
    """A minute count as Pete writes it: "45m", "2h", "2h 15m". Whole minutes,
    rounded half up, so 59.6 reads as "1h"; the twin of the SPA's
    `formatDuration` (shared/lib/format.ts), which people read beside it."""
    h, m = divmod(int(minutes + 0.5), 60)
    if h == 0:
        return f"{m}m"
    return f"{h}h {m}m" if m else f"{h}h"


def fmt_percent(fraction: float) -> str:
    """A stored fraction (0.875) as the page prints it ("87.5"): the SPA's
    `toPercent`, `Math.round(fraction * 10000) / 100`, written out as
    JavaScript writes a number. To the hundredth, a tie rounded up, and no
    trailing zeros, so 0.8 is "80" and 0.6875 "68.75", never "88" or "69"."""
    scaled = fraction * 10000
    whole = math.floor(scaled)
    if scaled - whole >= 0.5:
        whole += 1
    return repr(whole / 100).removesuffix(".0")


def fmt_hours(hours: float) -> str:
    """A term's weekly hours (42 × 0.6875) as the page prints them ("28.88"):
    the SPA's `termHoursPerWeek` and `formatHours`, each
    `Math.round(hours * 100) / 100`, written out as JavaScript writes a
    number. To the hundredth, a tie rounded up, and no trailing zeros, so
    33.6 is "33.6" and 40 "40", never "28.875" or "31.24875"."""
    scaled = hours * 100
    whole = math.floor(scaled)
    if scaled - whole >= 0.5:
        whole += 1
    return repr(whole / 100).removesuffix(".0")


def fmt_contract_goal(term: ContractTerm) -> str:
    """A time-based term as the coach names a goal's origin, in one breath:
    "contract, 80%" for part-time, "contract, full-time", or just "contract"
    for a custom term, whose hours say all there is. The hours themselves are
    the caller's to print — the two coach surfaces lay them out differently."""
    if term.schedule_type is ScheduleType.PART_TIME and term.percentage is not None:
        return f"contract, {fmt_percent(term.percentage)}%"
    if term.schedule_type is ScheduleType.FULL_TIME:
        return "contract, full-time"
    return "contract"


async def build_repos(user_id: str) -> CoachRepos:
    """Build user-scoped repositories for the coach."""
    db = Database.get_db()
    # With the member's organisation projects merged in, as every read the
    # person makes: the coach is the member's, and names their day job. Of an
    # organisation it is given the person's own approvals, bound to them
    # here, and no port that could read another member.
    projects = project_repository_for(db, user_id)
    beats = MongoBeatRepository(db.timeLogs, user_id=user_id)
    return CoachRepos(
        project=projects,
        beat=beats,
        timer=beats,
        flow=MongoFlowWindowRepository(db.flow_windows, user_id=user_id),
        contracts=ContractService(
            project_repo=projects,
            beat_repo=beats,
            absence_repo=MongoAbsenceRepository(db.absences, user_id=user_id),
            adjustment_repo=MongoAdjustmentRepository(db.balance_adjustments, user_id=user_id),
            elsewhere=MongoHoursElsewhere(projects, beats, given=None),
        ),
        plans=MongoWeeklyPlanRepository(db.weekly_plans, user_id=user_id),
        approvals=MongoOwnApprovals(db, user_id),
        places=ProjectPlaces(projects),
        notes=MongoAssistantNoteRepository(db.assistant_notes, user_id=user_id),
        withheld=frozenset(),
    )


@dataclass(frozen=True, slots=True)
class NudgeRepos:
    """What Pete's nudges read (coach/nudges.py): the project list, the
    project page's ledger and current week, and the open beat. Typed by the
    narrow ports, so the path that decides a nudge cannot write."""

    project: ProjectLister
    contracts: NudgeContractReader
    timer: RunningBeatReader


def build_nudge_repos(
    user_id: str, now: Callable[[ZoneInfo], datetime] = datetime.now
) -> NudgeRepos:
    """The nudges' user-scoped reads. `now` is the contract service's clock;
    the route hands it the request's instant, so the ledger's week, the
    current week's gate and the rules all read one today."""
    db = Database.get_db()
    # The member's organisation projects merged in, as every read the person
    # makes: an assigned project's goal is the member's own (PERSONAL_FIELDS).
    projects = project_repository_for(db, user_id)
    beats = MongoBeatRepository(db.timeLogs, user_id=user_id)
    return NudgeRepos(
        project=projects,
        contracts=ContractService(
            project_repo=projects,
            beat_repo=beats,
            absence_repo=MongoAbsenceRepository(db.absences, user_id=user_id),
            adjustment_repo=MongoAdjustmentRepository(db.balance_adjustments, user_id=user_id),
            elsewhere=MongoHoursElsewhere(projects, beats, given=None),
            now=now,
        ),
        timer=beats,
    )
