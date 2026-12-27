"""The day job read against its contract — the project page's one service.

Split out of `services.py` at the size ceiling (CLAUDE.md § Conventions); it sits
beside the `contracts.py` arithmetic it reads. The shared project guards
(`refuse_locked`, `_refuse_managed`, `organisation_stamp_for_day`) stay in
`services.py`, which also writes contracts (`ProjectService.replace_contract`),
so the dependency runs one way.
"""

import logging
from collections.abc import Callable, Collection, Iterable, Mapping
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from beats.domain.contract_reach import (
    ContractCountsOtherProjects,
    DayOffOnContract,
    counted_elsewhere,
    holder_of,
    reaches_from,
)
from beats.domain.contracts import (
    absences_by_day,
    balance_terms,
    counts_worked,
    expected_on,
    hours_together,
    owes,
    round_hours,
    term_on,
    week_expectation,
    worked_by_local_day,
    worked_through,
)
from beats.domain.exceptions import (
    AbsenceNotFound,
    AdjustmentNotFound,
    AdjustmentOutsideBalance,
    ContractManaged,
    MonthOutsideContract,
    NoContract,
    NotADayJob,
    NoVacationEntitlement,
    ProjectNotFound,
    UnknownHolidayRegion,
    VacationYearOutOfRange,
)
from beats.domain.holidays import (
    Holiday,
    contract_calendar,
    contract_holidays,
)
from beats.domain.ledger import assemble_ledger, first_week, without_contract_figures
from beats.domain.models import (
    Absence,
    AbsenceType,
    BalanceAdjustment,
    Beat,
    Contract,
    ContractDay,
    ContractWeek,
    DayAbsence,
    Ledger,
    OrgAssignment,
    Project,
    ProjectKind,
    VacationStanding,
    VacationYear,
)
from beats.domain.month_sheet import MonthSheet, SheetCountedBy, day_clocks, sheet_counted_by
from beats.domain.ports import (
    AbsenceStore,
    AdjustmentStore,
    HoursElsewhere,
    OrganisationBeatReader,
    PeriodLocks,
    ProjectBeatReader,
    ProjectReader,
)
from beats.domain.services import (
    _is_managed,
    _refuse_managed,
    organisation_stamp_for_day,
    refuse_locked,
)
from beats.domain.timesheet import (
    COMPANY_HOLIDAY,
    Timesheet,
    assemble_timesheet,
    timesheet_range,
)
from beats.domain.utils import local_date
from beats.domain.vacation import vacation_days, vacation_year

logger = logging.getLogger(__name__)


def _instant_before(day: date) -> datetime:
    """An instant no session of `day` started before, whatever the timezone it
    is a day in: a session is bucketed by its local start day, and a timezone
    ahead of UTC puts one on the day after its UTC date."""
    return datetime.combine(
        max(day, date.min + timedelta(days=1)) - timedelta(days=1), time.min, tzinfo=UTC
    )


def _told(elsewhere: Mapping[str, list[Beat] | None], project_id: str | None) -> list[Beat]:
    """What a project's contract counts on others, or the refusal of a reader
    that may not tell of them."""
    counted = elsewhere.get(project_id or "", [])
    if counted is None:
        raise ContractCountsOtherProjects()
    return counted


class ContractService:
    """A day job read against its contract, its absences and its balance
    adjustments.

    Writing the contract is `ProjectService.replace_contract`, a project write
    with the region check; this service only reads projects, through a
    user-scoped repository, so someone else's project is not found (404)
    rather than forbidden — the same answer as for a project that does not
    exist. Absences and balance adjustments are kept here because their only
    readers are the week, the ledger and the vacation year.

    Where an employer's contract counts the hours on all of the organisation's
    projects (docs/organisations.md, decision 39), every figure about the
    contract takes those hours as its own, and every read here fetches them
    itself (`_elsewhere`): a caller that holds the project's beats does not
    hold them. A reader that may not tell of one of those projects is told no
    figure of the contract at all.
    """

    def __init__(
        self,
        project_repo: ProjectReader,
        beat_repo: ProjectBeatReader,
        absence_repo: AbsenceStore,
        adjustment_repo: AdjustmentStore,
        elsewhere: HoursElsewhere,
        now: Callable[[ZoneInfo], datetime] = datetime.now,
        locks: PeriodLocks | None = None,
    ):
        self.project_repo = project_repo
        self.beat_repo = beat_repo
        self.absence_repo = absence_repo
        self.adjustment_repo = adjustment_repo
        # Required, so that a service built without it is a type error and not
        # a balance short of hours.
        self.elsewhere = elsewhere
        # Stage 3: absence and adjustment writes dated inside an approved
        # timesheet month are refused, like a beat's.
        self.locks = locks
        # The one clock every read here uses: which week is open, which day
        # the balance is as of, which year the calendar defaults to are all
        # "today in the request timezone", and a test hands in a fixed instant
        # to pin that it is the request's and not the server's.
        self._now = now

    async def week(self, project_id: str, week_of: date | None, tz: ZoneInfo) -> ContractWeek:
        """The week starting `week_of` (a Monday; None for the current week in
        `tz`) against the contract, with the balance as of today in `tz`."""
        project = await self._day_job(project_id)
        beats = await self.beat_repo.list_by_project(project_id)
        return await self.week_for(project, beats, week_of, tz)

    async def _holders(
        self, projects: Iterable[Project]
    ) -> list[tuple[OrgAssignment, list[OrgAssignment], ZoneInfo]]:
        """Of these projects, those whose contract counts hours on others: the
        person's assignment to each, all they have in its organisation, and
        its timezone. No read beyond the project list's own."""
        holders = []
        for project in projects:
            owner = project.organisation
            if project.contract is None or owner is None or owner.reach is None:
                continue
            assignments, zone = await self.elsewhere.assigned(owner.id)
            holders += [(a, assignments, zone) for a in assignments if a.project_id == project.id]
        return holders

    async def counted_of(
        self, projects: Iterable[Project], beats: Iterable[Beat], tz: ZoneInfo
    ) -> dict[str, list[Beat]]:
        """Of `beats`, those on other projects that each of these projects'
        contracts counts, by the project's id: for a reader that holds every
        session of its span already and adds the hours up itself. A contract
        that counts its own project alone is not in the answer."""
        beats = list(beats)
        return {
            holder.project_id: counted_elsewhere(holder, assignments, beats, tz, zone)
            for holder, assignments, zone in await self._holders(projects)
        }

    async def withheld(self, projects: Iterable[Project], tz: ZoneInfo) -> frozenset[str]:
        """The projects whose contract counts hours on one this reader was not
        given, by id. Nothing here tells such a contract's figures."""
        elsewhere = await self._elsewhere(projects, tz)
        return frozenset(pid for pid, counted in elsewhere.items() if counted is None)

    async def _elsewhere(
        self, projects: Iterable[Project], tz: ZoneInfo
    ) -> dict[str, list[Beat] | None]:
        """The sessions on other projects that each of these projects'
        contracts counts, by the project's id: none where the contract counts
        its own project alone, which costs nothing to say, and None where this
        reader was not given one of the projects they are on.

        One read of sessions for all of `projects`, over every project the
        person was ever assigned to in those organisations: an archived one,
        and one they were taken off, count as the others do."""
        holders = await self._holders(projects)
        if not holders:
            return {}
        first = min(reaches_from(holder) or date.max for holder, _, _ in holders)
        beats = await self.elsewhere.sessions(
            {
                a.project_id
                for holder, assignments, _ in holders
                for a in assignments
                if a.project_id != holder.project_id
            },
            _instant_before(first),
        )
        found: dict[str, list[Beat] | None] = {}
        for holder, assignments, zone in holders:
            counted = counted_elsewhere(holder, assignments, beats, tz, zone)
            given = self.elsewhere.given({beat.project_id for beat in counted})
            found[holder.project_id] = counted if given else None
        return found

    async def week_for(
        self, project: Project, beats: list[Beat], week_of: date | None, tz: ZoneInfo
    ) -> ContractWeek:
        """`week` for a project whose own beats the caller already holds."""
        elsewhere = await self._elsewhere([project], tz)
        return await self._week_for(project, beats, _told(elsewhere, project.id), week_of, tz)

    async def _week_for(
        self,
        project: Project,
        beats: list[Beat],
        elsewhere: list[Beat],
        week_of: date | None,
        tz: ZoneInfo,
    ) -> ContractWeek:
        """The week from the project's own beats and those its contract counts
        on others. The project index loads every listed project's beats in one
        query, and must not load them again per day job.

        One absence read, one adjustment read and one calendar build per
        call, over the union of the week and the contract's life so far: the
        week needs its own days, the balance needs every day since the
        contract started. Adjustments before the first day count for
        nothing, so they are not read.
        """
        if project.kind is not ProjectKind.DAY_JOB:
            raise NotADayJob()
        if project.contract is None:
            raise NoContract()
        if project.id is None:
            raise ProjectNotFound()
        contract = project.contract
        today = self._now(tz).date()
        if week_of is None:
            week_of = today - timedelta(days=today.weekday())
        start = min(contract.starts_on, week_of)
        end = max(today, week_of + timedelta(days=6))
        absences = await self.absence_repo.list_by_project(project.id, start, end)
        adjustments = await self.adjustment_repo.list_by_project(
            project.id, contract.starts_on, end
        )
        holidays = contract_holidays(contract, start, end)
        other = worked_by_local_day(elsewhere, tz)
        worked = hours_together(worked_by_local_day(beats, tz), other)
        return self._assemble(
            contract, absences, holidays, worked, other, adjustments, week_of, today
        )

    async def ledger(self, project_id: str, weeks: int, tz: ZoneInfo) -> Ledger:
        """The last `weeks` weeks of any project, newest first, ending with the
        current week in `tz`, and the balance as of today in `tz` with the
        terms that make it — the project page's one read for every week
        figure (`domain/ledger.py`).

        One beats read, the start of the project's first beat, and on a day
        job with a contract one absence read, one adjustment read and one
        calendar build, over the union of the weeks shown and the contract's
        life so far: each week's closing balance needs every day since the
        contract started. A project of another kind, or a day job without a
        contract, gets its goal and its hours and nothing is read for a
        contract. One that counts hours on other projects reads those too; a
        reader that may not tell of them gets the project's own hours and no
        figure of the contract (`without_contract_figures`). A region the
        calendar library has stopped knowing is this project's own error (400),
        as it is on the week route.
        """
        project = await self.project_repo.get_by_id(project_id)
        today = self._now(tz).date()
        monday = today - timedelta(days=today.weekday())
        contract = project.contract if project.kind is ProjectKind.DAY_JOB else None
        # Only the sessions that can reach a day the ledger shows: from the
        # contract's first day, since every close needs every day since then,
        # or from the oldest week shown when nothing governs. A day before
        # that is in no figure, and reading every session a project ever had
        # was the API's slowest read (#376). The extra day is for the
        # timezone: a session is bucketed by its local start day, and a tz
        # behind UTC can pull a UTC instant back onto the day before.
        first_day = monday - timedelta(weeks=weeks - 1)
        if contract is not None:
            first_day = min(contract.starts_on, first_day)
        beats = await self.beat_repo.list_by_project(project_id, _instant_before(first_day))
        elsewhere = await self._elsewhere([project] if contract is not None else [], tz)
        counted = elsewhere.get(project_id, [])
        absences: list[Absence] = []
        adjustments: list[BalanceAdjustment] = []
        holidays: dict[date, str] = {}
        if contract is not None and project.id is not None:
            start = min(contract.starts_on, monday - timedelta(weeks=weeks - 1))
            end = max(today, monday + timedelta(days=6))
            absences = await self.absence_repo.list_by_project(project.id, start, end)
            adjustments = await self.adjustment_repo.list_by_project(
                project.id, contract.starts_on, end
            )
            holidays = contract_holidays(contract, start, end)
        worked = worked_by_local_day(beats, tz)
        first_beat = await self.beat_repo.first_start(project_id)
        first = first_week(project, contract, first_beat, today, tz)
        ledger = assemble_ledger(
            project,
            contract,
            absences,
            holidays,
            worked,
            worked_by_local_day(counted or [], tz),
            adjustments,
            today,
            weeks,
            first,
        )
        return ledger if counted is not None else without_contract_figures(ledger)

    async def timesheet(self, project_id: str, month: date, tz: ZoneInfo) -> Timesheet:
        """The finished days of `month` (its 1st) inside the contract, a row
        each, with the balance brought forward and carried forward
        (`domain/timesheet.py`). Today is the request's, in `tz`: the sheet
        runs through yesterday, and a running timer counts up to now on the
        day it started, as on the ledger.

        One beats read, one absence read, one adjustment read and one
        calendar build, over the contract's life through the sheet's last
        day: every close needs every day since the contract started, not
        only the month's. A company holiday goes by `COMPANY_HOLIDAY`, not
        the name typed for it. 409 on a project that is not a day job
        (NOT_A_DAY_JOB), without a contract (NO_CONTRACT), or for a month
        with no finished day inside the contract (OUTSIDE_CONTRACT).
        """
        return (await self._sheet(project_id, month, tz))[1]

    async def month_sheet(
        self,
        project_id: str,
        month: date,
        tz: ZoneInfo,
        organisations_beats: OrganisationBeatReader,
    ) -> MonthSheet:
        """`timesheet`, off the same reads and refused alike, with each day's
        first start, last end and breaks, over all the sessions its hours are
        of: the month to print (`domain/month_sheet.py`). On an organisation's
        project the person's own time on its other projects is read too, since
        it is no break where the contract does not count it either."""
        project, sheet, beats = await self._sheet(project_id, month, tz)
        days = {row.date for row in sheet.days}
        others: list[Beat] = []
        counted_by: list[SheetCountedBy] = []
        if project.organisation is not None:
            assignments, zone = await self.elsewhere.assigned(project.organisation.id)
            counted_by = await sheet_counted_by(
                project_id, assignments, sheet, zone, self.elsewhere.name_of
            )
            on_sheet = {beat.id for beat in beats}
            others = [
                beat
                for beat in await organisations_beats.list_for_organisation(project.organisation.id)
                if beat.project_id != project_id and beat.id not in on_sheet
            ]
        clocks = day_clocks((b for b in beats if local_date(b.start, tz) in days), tz, others)
        return MonthSheet(
            project_id=project_id,
            project=project.name,
            organisation=project.organisation.name if project.organisation else None,
            user_id=None,
            person=None,
            timezone=tz.key,
            sheet=sheet,
            clocks=clocks,
            counted_by=counted_by,
        )

    async def _sheet(
        self, project_id: str, month: date, tz: ZoneInfo
    ) -> tuple[Project, Timesheet, list[Beat]]:
        """The sheet, and every session its contract counted hours of."""
        project = await self._day_job(project_id)
        contract = project.contract
        if contract is None:
            raise NoContract()
        span = timesheet_range(contract, month, self._now(tz).date())
        if span is None:
            raise MonthOutsideContract()
        first, last = span
        elsewhere = _told(await self._elsewhere([project], tz), project_id)
        beats = await self.beat_repo.list_by_project(project_id)
        absences = await self.absence_repo.list_by_project(project_id, contract.starts_on, last)
        adjustments = await self.adjustment_repo.list_by_project(
            project_id, contract.starts_on, last
        )
        holidays = contract_holidays(
            contract, contract.starts_on, last, company_name=COMPANY_HOLIDAY
        )
        sheet = assemble_timesheet(
            contract,
            absences,
            holidays,
            worked_by_local_day(beats, tz),
            worked_by_local_day(elsewhere, tz),
            adjustments,
            first,
            last,
        )
        return project, sheet, [*beats, *elsewhere]

    async def weeks_for(
        self, projects: Iterable[Project], beats_by_pid: Mapping[str, list[Beat]], tz: ZoneInfo
    ) -> dict[str, ContractWeek]:
        """The current week of every day job with a contract among `projects`,
        by project id — the project index's read, over beats it already holds.
        Those hold the listed projects' sessions alone, so what a contract
        counts on others is read here, once for all of them (`_elsewhere`).

        A project of another kind, or without a contract, is simply absent
        from the result. So is one whose region the calendar library has
        stopped knowing: that makes one contract unreadable — its own week
        route says so — not the whole project list, so it is logged and
        skipped. And so is one that counts hours on a project this reader was
        not given.
        """
        weeks: dict[str, ContractWeek] = {}
        day_jobs = [p for p in projects if p.id and p.kind is ProjectKind.DAY_JOB and p.contract]
        elsewhere = await self._elsewhere(day_jobs, tz)
        for project in day_jobs:
            counted = elsewhere.get(project.id or "", [])
            if project.id is None or counted is None:
                continue
            try:
                weeks[project.id] = await self._week_for(
                    project, beats_by_pid.get(project.id, []), counted, None, tz
                )
            except UnknownHolidayRegion:
                logger.warning("project %s: contract region unknown, week skipped", project.id)
        return weeks

    async def current_weeks(
        self, projects: Iterable[Project], tz: ZoneInfo, as_of: date
    ) -> dict[str, ContractWeek]:
        """The current week of every day job with a contract among `projects`,
        by project id, provided `as_of` is today in `tz` — the coach's read,
        which holds no beats of its own.

        Empty for any other day: the figures are today's (the balance is as
        of today, the week is today's), and this service's clock is the one
        that says which day that is, so a backdated brief does not quote
        today's balance as its own and a test that fixes the clock fixes
        both sides. Otherwise one beats read per day job — a running beat
        counts, as on the project page — and then the index's read
        (`weeks_for`), so the figures are the week route's to the decimal
        and a region the library has stopped knowing skips that project.
        """
        if as_of != self._now(tz).date():
            return {}
        day_jobs = [p for p in projects if p.id and p.kind is ProjectKind.DAY_JOB and p.contract]
        beats_by_pid = {p.id: await self.beat_repo.list_by_project(p.id) for p in day_jobs if p.id}
        return await self.weeks_for(day_jobs, beats_by_pid, tz)

    async def expected_for_week(self, project: Project, week_of: date) -> float | None:
        """What the contract expects of the week starting `week_of` — the week
        route's `expected` on its own, for the readers that quote a figure
        beside it: the Inbox's planning line, the pacing card, the
        stale-project card. None on anything but a day job with a
        contract, and under the null rule (`week_expectation`).

        One absence read and one calendar build, over the week alone — the
        balance is not wanted here, so nothing before the week is. A region
        the calendar library has stopped knowing costs the figure, not the
        reader: logged and None, as the index does. The hours to set against
        it are the contract's, which may be on other projects too.
        """
        if not (project.id and project.kind is ProjectKind.DAY_JOB and project.contract):
            return None
        contract = project.contract
        end = week_of + timedelta(days=6)
        absences = await self.absence_repo.list_by_project(project.id, week_of, end)
        try:
            holidays = set(contract_holidays(contract, week_of, end))
        except UnknownHolidayRegion:
            logger.warning("project %s: contract region unknown, expectation skipped", project.id)
            return None
        return week_expectation(contract, absences, holidays, week_of)

    @staticmethod
    def _assemble(
        contract: Contract,
        absences: Iterable[Absence],
        holidays: Mapping[date, str],
        worked: Mapping[date, float],
        elsewhere: Mapping[date, float],
        adjustments: Iterable[BalanceAdjustment],
        week_of: date,
        today: date,
    ) -> ContractWeek:
        """`worked` is every hour the contract is read with, and `elsewhere`
        the part of it on other projects."""
        by_day = absences_by_day(absences)
        holiday_days = set(holidays)
        days: list[ContractDay] = []
        expected_raw = 0.0
        worked_raw = 0.0
        elsewhere_raw = 0.0
        counted_raw = 0.0  # worked as the balance counts it (`counts_worked`)
        for offset in range(7):
            day = week_of + timedelta(days=offset)
            expected_day = expected_on(contract, day, holiday_days, by_day)
            worked_day = worked.get(day, 0.0)
            expected_raw += expected_day
            worked_raw += worked_day
            elsewhere_raw += elsewhere.get(day, 0.0)
            if counts_worked(contract, day):
                counted_raw += worked_day
            absence = by_day.get(day)
            days.append(
                ContractDay(
                    date=day,
                    expected=round_hours(expected_day),
                    worked=round_hours(worked_day),
                    worked_elsewhere=round_hours(elsewhere.get(day, 0.0)),
                    holiday=holidays.get(day),
                    absence=(
                        DayAbsence(type=absence.type, half_day=absence.half_day, note=absence.note)
                        if absence is not None
                        else None
                    ),
                )
            )
        # The same function every other reader of the figure goes through,
        # so the card, the history row and the planning line cannot drift.
        expected = week_expectation(contract, absences, holiday_days, week_of)
        # Rounded from the raw sums, as every other figure here is: 8.545 h
        # of a 40 h week reads 8.54 worked and 31.45 remaining, which the
        # page shows as 8.5 and 31.4 and the coach says as the page does.
        # The page's figures need not add up at the decimal it shows.
        remaining = round_hours(expected_raw - counted_raw) if expected is not None else None
        running = (
            balance_terms(contract, absences, holiday_days, worked, adjustments, today)
            if owes(term_on(contract, today))
            else None
        )
        return ContractWeek(
            week_of=week_of,
            expected=expected,
            worked=round_hours(worked_raw),
            worked_elsewhere=round_hours(elsewhere_raw),
            remaining=remaining,
            balance=round_hours(running.balance) if running else None,
            days=days,
            balance_as_of=today if running else None,
            balance_opening=round_hours(running.opening) if running else None,
            balance_worked=round_hours(running.worked) if running else None,
            balance_worked_elsewhere=(
                round_hours(worked_through(elsewhere, today)) if running else None
            ),
            balance_expected_through=(round_hours(running.expected_through) if running else None),
            balance_adjusted=round_hours(running.adjusted) if running else None,
        )

    async def holidays(
        self, project_id: str, year: int | None, tz: ZoneInfo, *, include_not_given: bool = False
    ) -> list[Holiday]:
        """The contract's holidays in `year` (None for the current year in
        `tz`), by date, for the calendar: the region's the employer gives and
        the company's own, and with `include_not_given` the region's it does
        not give as well. Empty when there is no contract."""
        project = await self._day_job(project_id)
        contract = project.contract
        if contract is None:
            return []
        if year is None:
            year = self._now(tz).year
        return contract_calendar(
            contract, date(year, 1, 1), date(year, 12, 31), include_not_given=include_not_given
        )

    async def vacation(self, project_id: str, year: int | None, tz: ZoneInfo) -> VacationYear:
        """One year of the contract's vacation entitlement: the year alone of
        `vacation_standing`."""
        return (await self.vacation_standing(project_id, year, tz)).year

    async def vacation_standing(
        self, project_id: str, year: int | None, tz: ZoneInfo
    ) -> VacationStanding:
        """One year of the contract's vacation entitlement (None for the
        current year in `tz`) and how much of it is taken by today, from
        the opening on: `domain/vacation.py` chains every year before it.

        One absence read, from the opening through the end of `year` (or
        `ended_on`), and one calendar build over the span of the vacation
        days in it alone, so a chain of many years does not build a
        calendar for each. 409 without a contract, without an entitlement,
        or for a year before the opening's or after the one the contract
        ends in.
        """
        project = await self._day_job(project_id)
        contract = project.contract
        if contract is None:
            raise NoContract()
        entitlement = contract.vacation
        if entitlement is None:
            raise NoVacationEntitlement()
        today = self._now(tz).date()
        if year is None:
            year = today.year
        first = entitlement.opening_on.year
        last = contract.ended_on.year if contract.ended_on is not None else None
        if year < first or (last is not None and year > last):
            raise VacationYearOutOfRange(first, last)
        end = date(year, 12, 31)
        if contract.ended_on is not None:
            end = min(end, contract.ended_on)
        absences = await self.absence_repo.list_by_project(project_id, entitlement.opening_on, end)
        days_off = [a.date for a in absences if a.type is AbsenceType.VACATION]
        holidays = (
            set(contract_holidays(contract, min(days_off), max(days_off))) if days_off else set()
        )
        days = vacation_days(contract, absences, holidays)
        in_year = {day: cost for day, cost in days.items() if day.year == year}
        return VacationStanding(
            year=vacation_year(contract, absences, holidays, year),
            taken=sum(cost for day, cost in in_year.items() if day <= today),
            planned=sum(cost for day, cost in in_year.items() if day > today),
        )

    async def list_absences(
        self, project_id: str, start: date | None, end: date | None, tz: ZoneInfo
    ) -> list[Absence]:
        """Absences in [start, end], by date; each bound left None defaults on
        its own to the current calendar year in `tz`."""
        await self._day_job(project_id)
        today = self._now(tz).date()
        return await self.absence_repo.list_by_project(
            project_id, start or date(today.year, 1, 1), end or date(today.year, 12, 31)
        )

    async def check_absences(self, project_id: str, days: Collection[date]) -> Project:
        """What recording an absence on any of these days refuses, asked
        without writing: the project, or the refusal. A day whose hours here
        another project's contract counts is refused (409 DAY_OFF_ON_CONTRACT):
        that contract is owed less by its own project's days off alone. One
        that is there already may still be taken away."""
        project = await self._day_job(project_id)
        _refuse_managed(project)
        if project.organisation is not None:
            assignments, zone = await self.elsewhere.assigned(project.organisation.id)
            for day in days:
                if holder := holder_of(project_id, day, assignments, zone):
                    raise DayOffOnContract(holder)
        for day in days:
            await refuse_locked(self.locks, project, None, day)
        return project

    async def record_absence(self, absence: Absence) -> Absence:
        """Record an absence; one already on that date is replaced. On an
        organisation's project it is stamped as that organisation's record,
        as a beat there is — and, as a beat is, only from the day the member
        shares from. Where the employer manages the contract the member asks
        instead (409 CONTRACT_MANAGED), and a date inside an approved month
        is refused."""
        project = await self.check_absences(absence.project_id, [absence.date])
        absence.organisation_id = organisation_stamp_for_day(project, absence.date)
        return await self.absence_repo.upsert(absence)

    async def remove_absence(self, project_id: str, absence_id: str) -> None:
        """Remove an absence; one that is not on this project is not found.
        On a managed assignment the days off are the employer's to change,
        and one dated inside an approved month is refused — removing a day
        off moves the month's expectation exactly as booking one does."""
        project = await self._day_job(project_id)
        _refuse_managed(project)
        day = await self.absence_repo.day_of(project_id, absence_id)
        if day is not None:
            await refuse_locked(self.locks, project, None, day)
        if not await self.absence_repo.delete(project_id, absence_id):
            raise AbsenceNotFound(absence_id)

    async def record_adjustment(
        self, adjustment: BalanceAdjustment, tz: ZoneInfo
    ) -> BalanceAdjustment:
        """Record a balance adjustment; one already on that date is replaced
        and keeps its id. It needs a contract (without one there is no
        balance to adjust) and a date from the contract's first day through
        today in `tz`: before the first day it would count for nothing, and a
        future one would move a balance nobody can see yet. After `ended_on`
        is allowed: that is how a final balance is paid out.

        Where the employer manages the contract the member may still change
        their own adjustment — what they wrote is theirs to change — but not
        make a new one, nor touch one the employer entered: 409
        CONTRACT_MANAGED. The member's write is never `entered_by`, whatever
        it carried (a backup's restore comes through here)."""
        adjustment = adjustment.model_copy(update={"entered_by": None})
        project = await self._day_job(adjustment.project_id)
        await refuse_locked(self.locks, project, None, adjustment.date)
        contract = project.contract
        if contract is None:
            raise NoContract()
        today = self._now(tz).date()
        if not contract.starts_on <= adjustment.date <= today:
            raise AdjustmentOutsideBalance()
        if _is_managed(project):
            saved = await self.adjustment_repo.replace_own(adjustment)
            if saved is None:
                raise ContractManaged()
            return saved
        return await self.adjustment_repo.upsert(adjustment)

    async def remove_adjustment(self, project_id: str, adjustment_id: str) -> None:
        """Remove a balance adjustment; one that is not on this project is
        not found. On a managed assignment only the member's own goes, one
        the employer entered answering 409 CONTRACT_MANAGED; and one dated
        inside an approved month is refused: the frozen balance was taken
        with it counted."""
        project = await self._day_job(project_id)
        managed = _is_managed(project)
        stored = await self.adjustment_repo.get(project_id, adjustment_id)
        if stored is None:
            raise AdjustmentNotFound(adjustment_id)
        if managed and stored.entered_by is not None:
            raise ContractManaged()
        await refuse_locked(self.locks, project, None, stored.date)
        if not await self.adjustment_repo.delete(project_id, adjustment_id, own_only=managed):
            raise AdjustmentNotFound(adjustment_id)

    async def _day_job(self, project_id: str) -> Project:
        """The project, provided it is a day job — with or without a contract:
        leave can be recorded before the contract is written, and the holidays
        of a job without one are simply none. Only the week needs a contract."""
        project = await self.project_repo.get_by_id(project_id)
        if project.kind is not ProjectKind.DAY_JOB:
            raise NotADayJob()
        return project
