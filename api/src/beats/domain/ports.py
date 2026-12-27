"""The persistence shapes the domain asks for, declared where they are used.

Two things follow from putting them here rather than importing repository
interfaces from `beats.infrastructure`. The dependency points inward — domain
code no longer reaches out to the layer that is supposed to implement it — and
each protocol lists only the methods its consumer actually calls, so a service
that reads completed beats cannot quietly start writing them.

That narrowness is also what lets the test suite's in-memory fakes stand in.
`AnalyticsService` needs two methods; asking for a whole `BeatRepository` meant
every fake either implemented twelve or lied about its type.

`MongoBeatRepository` and `MongoProjectRepository` satisfy these structurally —
there is nothing to register.
"""

import builtins
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import NamedTuple, Protocol
from zoneinfo import ZoneInfo

from beats.domain.billing import BilledProject, BillingPeriod
from beats.domain.billing_budgets import BillingBudgetStatus
from beats.domain.contract_reach import Assigned
from beats.domain.holidays import Holiday
from beats.domain.mails import Mail
from beats.domain.models import (
    Absence,
    AssistantChange,
    AssistantNote,
    AssistantRequest,
    AssistantRequestState,
    BalanceAdjustment,
    Beat,
    BillableOverride,
    BillingBudget,
    BillingBudgetScope,
    CarriedBalance,
    Client,
    Contract,
    ContractReach,
    ContractWeek,
    CountedDays,
    CountedProjects,
    FlowWindow,
    FrozenMonth,
    JoinDecision,
    Ledger,
    MembershipEnd,
    MemberTotals,
    OrgAbsenceRequest,
    Organisation,
    OrgAssignment,
    OrgAuditEvent,
    OrgInvite,
    OrgJoinRequest,
    OrgMembership,
    OrgProject,
    OrgRole,
    OrgTeam,
    OrgTimesheet,
    Project,
    ProjectBilling,
    ReportLink,
    RequestStatus,
    TimesheetStatus,
    User,
    VacationStanding,
    WeeklyPlan,
)
from beats.domain.project_places import PlacedProjects
from beats.domain.timesheet import Timesheet
from beats.domain.utils import UTC_TZ


class CompletedBeatReader(Protocol):
    """Read access to finished beats. Used by analytics and intelligence."""

    async def list_all_completed(self) -> list[Beat]: ...
    async def list_completed_in_range(self, start: date, end: date) -> list[Beat]: ...


@dataclass(frozen=True, slots=True)
class BeatSearch:
    """Which finished beats a list is read from, and in what order. `since`
    and `until` are instants, [since, until); `text` matches a note or a tag,
    whatever the case, with any run of whitespace standing for any other."""

    since: datetime | None = None
    until: datetime | None = None
    project_ids: tuple[str, ...] | None = None
    text: str | None = None
    newest_first: bool = False


class PagePosition(NamedTuple):
    """Where a page ended: the instant its list is ordered by, a beat's start
    or when a note was left, and the id, since two can have one instant and a
    page may end between them."""

    at: datetime
    id: str


@dataclass(frozen=True, slots=True)
class BeatPage:
    """One page of a `BeatSearch`, and the size of the whole of it."""

    beats: list[Beat]
    more: bool
    count: int  # every beat the search matches, not this page's
    hours: float  # theirs, likewise


class PagedBeatReader(Protocol):
    """Finished beats a page at a time: those that come after `after` in the
    search's order, `limit` at most."""

    async def completed_page(
        self, search: BeatSearch, *, after: PagePosition | None, limit: int
    ) -> BeatPage: ...


class BeatByIdReader(Protocol):
    """Beats by their ids, running ones included; one that is not there is
    left out."""

    async def list_by_ids(self, beat_ids: Collection[str]) -> list[Beat]: ...


class CoachBeatReader(CompletedBeatReader, PagedBeatReader, BeatByIdReader, Protocol):
    """What the coach reads of beats: the reads the domain services it calls
    need, and the pages its own tools list."""

    async def get_active(self) -> Beat | None: ...


class RangeBeatReader(Protocol):
    """The date-range read and what runs now — all the intelligence services need."""

    async def list_completed_in_range(self, start: date, end: date) -> list[Beat]: ...
    async def get_active(self) -> Beat | None: ...


class ProjectLister(Protocol):
    """Read access to the project list."""

    # builtins.list because this class defines a method called `list`, which
    # would otherwise shadow the builtin in the annotation.
    async def list(self, archived: bool = False) -> builtins.list[Project]: ...


class ProjectPlaceReader(Protocol):
    """Which active projects a directory or a git repository belongs to."""

    async def find(self, path: str, repository: str) -> PlacedProjects: ...


class FlowWindowReader(Protocol):
    """Flow windows over a time range."""

    async def list_by_range(self, start: datetime, end: datetime) -> list[FlowWindow]: ...


class TimerBeatStore(Protocol):
    """The four beat operations running a timer needs: open one, find the
    open one, find the last one, close it. `close` writes only the fields
    named, as `BeatStore.update` does, and only while the session is still
    open: None when another stop got there first. `create` raises
    `TimerAlreadyRunning` for a second open session, which only two starts at
    once get as far as."""

    async def create(self, beat: Beat) -> Beat: ...
    async def get_active(self) -> Beat | None: ...
    async def get_last(self) -> Beat: ...
    async def close(self, beat: Beat, fields: Collection[str]) -> Beat | None: ...


class TimerProjectReader(Protocol):
    """What the timer asks about a project before starting against it."""

    async def get_by_id(self, project_id: str) -> Project: ...


class BeatStore(Protocol):
    """CRUD over beats — what `BeatService` needs, not the twelve methods
    the Mongo repository happens to offer.

    `update` writes the named `fields` of `beat` onto the stored beat with its
    id and nothing else, and returns the beat as stored: a field the write
    does not name (the note an import brought) is never rebuilt from a
    partial model, nor reverted to what was read before an await. It raises
    `BeatNotFound` when the user has no beat with that id.

    `get_active` is here for the one rule a write shares with the timer: at
    most one session may be open at a time, so a create or an edit that
    leaves `end` unset has to look for the open one first."""

    async def get_by_id(self, beat_id: str) -> Beat: ...
    async def get_active(self) -> Beat | None: ...
    async def create(self, beat: Beat) -> Beat: ...
    async def update(self, beat: Beat, fields: Collection[str]) -> Beat: ...
    async def delete(self, beat_id: str) -> bool: ...
    # builtins.list because this class defines a method called `list`.
    async def list(
        self,
        project_id: str | None = None,
        date_filter: date | None = None,
        tz: ZoneInfo = UTC_TZ,
        week_of: date | None = None,
    ) -> builtins.list[Beat]: ...


class ProjectStore(Protocol):
    """CRUD over projects, plus the list read `ProjectLister` also offers."""

    async def get_by_id(self, project_id: str) -> Project: ...
    async def create(self, project: Project) -> Project: ...
    async def update(self, project: Project) -> Project: ...
    async def list(self, archived: bool = False) -> builtins.list[Project]: ...


class ProjectBeatReader(Protocol):
    """One project's beats, optionally only those from an instant on, and when
    the first one started. All `ProjectService` asks of beat storage."""

    async def list_by_project(
        self, project_id: str, since: datetime | None = None
    ) -> list[Beat]: ...
    async def first_start(self, project_id: str) -> datetime | None: ...


class HoursElsewhere(Protocol):
    """What a contract that counts the hours on all of an organisation's
    projects needs beside its own project's beats (docs/organisations.md,
    decision 39), bound to one person where it is built. Raw rows: which of
    them count is `domain/contract_reach.py`'s to say.

    `assigned` is the person's assignments in an organisation, ended ones
    included, and its timezone. `sessions` is their sessions on some projects,
    archived ones and ones they were taken off included, the running one too.
    `name_of` is what a project whose contract has a reach is called.
    `given` is whether this reader may tell of hours on all of these projects:
    always for the person, and for an assistant or a key limited to a list only
    where every one is on it. Asked of the projects with counted hours, once
    they are known; where it says no, no figure of the contract is told."""

    async def assigned(self, organisation_id: str) -> Assigned: ...
    async def name_of(self, project_id: str) -> str: ...
    async def sessions(self, project_ids: Collection[str], since: datetime) -> list[Beat]: ...
    def given(self, project_ids: Collection[str]) -> bool: ...


class ProjectReader(Protocol):
    """One project by id. What the contract service asks before doing anything
    to a project: it reads the kind and the contract, and never writes."""

    async def get_by_id(self, project_id: str) -> Project: ...


class AbsenceStore(Protocol):
    """Absences on one project: the range read the arithmetic needs, and the
    two writes a calendar makes. Upsert is keyed on (project, date) — a
    second absence on a day replaces the first. Delete is by id within the
    project, so False means "not on this project". `day_of` is the one
    field a delete has to read first: the day, to judge it against an
    approved month."""

    async def list_by_project(self, project_id: str, start: date, end: date) -> list[Absence]: ...
    async def upsert(self, absence: Absence) -> Absence: ...
    async def delete(self, project_id: str, absence_id: str) -> bool: ...
    async def day_of(self, project_id: str, absence_id: str) -> date | None: ...


class AdjustmentStore(Protocol):
    """Balance adjustments on one project: the range read the balance needs,
    and the two writes the ledger makes. Upsert is keyed on (project, date),
    as an absence's is — a second adjustment on a day replaces the first.
    `replace_own` is the write a member makes under a managed contract: it
    replaces their own adjustment on the day and nothing else, None when
    there is none. Delete is by id within the project, so False means "not
    on this project" (or, with `own_only`, not the member's own), and `get`
    reads what it would delete: the day, to judge it against an approved
    month, and who entered it."""

    async def list_by_project(
        self, project_id: str, start: date, end: date
    ) -> list[BalanceAdjustment]: ...
    async def upsert(self, adjustment: BalanceAdjustment) -> BalanceAdjustment: ...
    async def replace_own(self, adjustment: BalanceAdjustment) -> BalanceAdjustment | None: ...
    async def delete(
        self, project_id: str, adjustment_id: str, *, own_only: bool = False
    ) -> bool: ...
    async def get(self, project_id: str, adjustment_id: str) -> BalanceAdjustment | None: ...


class ContractAdjustments(Protocol):
    """What a contract write asks of the balance adjustments: whether one
    sits at or after a day — so moving the first day later past it is
    refused rather than silently dropping it from the balance — and the
    purge when the contract goes, since an adjustment only means something
    against the balance of the contract it was made on."""

    async def earliest(self, project_id: str, on_or_after: date) -> date | None: ...
    async def delete_by_project(self, project_id: str) -> int: ...


class WeekExpectationReader(Protocol):
    """What a reader that quotes a week's figure needs of the contract: the
    hours it expects of that week after holidays and absences, or None when
    it expects nothing by nature (`ContractService.expected_for_week`), and
    which of the sessions at hand it counts though they are on other projects,
    by the project it is on (`counted_of`). The Inbox's readers — the planning
    line, the pacing card, the stale-project card — read this and nothing else
    of a contract, and so do the score, the health rail and, through
    `CoachContractReader`, the coach's tools for them."""

    async def expected_for_week(self, project: Project, week_of: date) -> float | None: ...
    async def counted_of(
        self, projects: Iterable[Project], beats: Iterable[Beat], tz: ZoneInfo
    ) -> dict[str, list[Beat]]: ...


class ContractWeeksReader(Protocol):
    """What the coach's day context reads of a contract: the current week of
    each day job among `projects`, by project id, the same figures the page shows
    — and nothing unless `as_of` is today in `tz` by the reader's own clock
    (`ContractService.current_weeks`)."""

    async def current_weeks(
        self, projects: Iterable[Project], tz: ZoneInfo, as_of: date
    ) -> dict[str, ContractWeek]: ...


class LedgerReader(Protocol):
    """A project's last `weeks` weeks as the project page reads them
    (`ContractService.ledger`): each week's goal, its expectation on a day
    job, and the hours worked, a running timer included."""

    async def ledger(self, project_id: str, weeks: int, tz: ZoneInfo) -> Ledger: ...


class DaysOffReader(Protocol):
    """A year of a day job's days off, as the project page's calendar and
    vacation line read them: the contract's holidays, the absences booked,
    and the vacation entitlement with what of it is taken by today
    (`ContractService`)."""

    async def holidays(
        self, project_id: str, year: int | None, tz: ZoneInfo, *, include_not_given: bool = False
    ) -> list[Holiday]: ...
    async def list_absences(
        self, project_id: str, start: date | None, end: date | None, tz: ZoneInfo
    ) -> list[Absence]: ...
    async def vacation_standing(
        self, project_id: str, year: int | None, tz: ZoneInfo
    ) -> VacationStanding: ...


class TimesheetReader(Protocol):
    """A day job's month, a row per finished day, as the page's CSV holds it
    (`ContractService.timesheet`)."""

    async def timesheet(self, project_id: str, month: date, tz: ZoneInfo) -> Timesheet: ...


class CoachContractReader(
    ContractWeeksReader,
    WeekExpectationReader,
    LedgerReader,
    DaysOffReader,
    TimesheetReader,
    Protocol,
):
    """What the coach reads of the project page: the current weeks for the
    day context, each week's adjusted expectation for the pattern tool,
    whose pacing and stale-project cards quote it as the Inbox's do, the
    ledger's weeks for the week, ledger and nudge tools, a year's days off
    for theirs, and a month's timesheet for an assistant that attaches one.
    `ContractService` is all five, and nothing here writes."""


class NudgeContractReader(ContractWeeksReader, LedgerReader, Protocol):
    """What Pete's nudges read of the project page (coach/nudges.py): this
    week's goal and hours from the ledger, and a day job's current week for
    its by-Sunday projection. `ContractService` is both, and nothing here
    writes."""


class RunningBeatReader(Protocol):
    """The open beat, if there is one, and nothing else of the beats: what
    the late-timer nudge reads."""

    async def get_active(self) -> Beat | None: ...


class WeeklyPlanReader(Protocol):
    """The plan made for the week of a Monday, if one was."""

    async def get_by_week(self, week_of: date) -> WeeklyPlan | None: ...


class WeeklyPlanStore(WeeklyPlanReader, Protocol):
    """A week's plan, read and written whole, as the plan page writes it."""

    async def upsert(self, plan: WeeklyPlan) -> WeeklyPlan: ...


@dataclass(frozen=True, slots=True)
class OwnTimesheet:
    """A member's own month, with the names of what it is on. A project
    that is gone has none. `withheld` when what was approved is not for this
    reader, and then the sheet has no `frozen`."""

    organisation: str
    project: str | None
    sheet: OrgTimesheet
    withheld: bool


@dataclass(frozen=True, slots=True)
class OwnAbsenceRequest:
    """A day off a member asked for themselves, named as a month is."""

    organisation: str
    project: str | None
    request: OrgAbsenceRequest


@dataclass(frozen=True, slots=True)
class OwnApprovals:
    """What one person sent their organisations for approval, the latest
    first, and whether there is more than was asked for."""

    organisations: list[str]
    timesheets: list[OwnTimesheet]
    more_timesheets: bool
    requests: list[OwnAbsenceRequest]
    more_requests: bool


class OwnApprovalsReader(Protocol):
    """One person's own months and requests in the organisations they are in,
    `limit` of each at most. Bound to that person where it is built: no
    method takes a user, so a caller cannot ask for another's."""

    async def recent(self, limit: int) -> OwnApprovals: ...


class BillingPresence(Protocol):
    """Whether a project is billed — all `ProjectService` asks of billing,
    so a kind change away from freelance is refused while it is, rather than
    leaving money dormant on a project that cannot read it."""

    async def exists(self, project_id: str) -> bool: ...


@dataclass(frozen=True, slots=True)
class NotesOnBeat:
    """The assistants' notes on one session: the latest of them, newest first,
    and how many there are."""

    latest: list[AssistantNote]
    count: int


class AssistantNoteReader(Protocol):
    """The notes assistants left, newest first (docs/mcp.md): a page of them
    and whether more follow, and the latest `each` of every one of some
    sessions that has any, in one read."""

    async def page(
        self,
        *,
        limit: int,
        project_ids: Collection[str] | None = None,
        since: datetime | None = None,
        after: PagePosition | None = None,
    ) -> tuple[list[AssistantNote], bool]: ...

    async def on_beats(self, beat_ids: Collection[str], each: int) -> dict[str, NotesOnBeat]: ...


class NotesOfBeats(Protocol):
    """What a session's notes do with it: they go when it is deleted, and move
    with it to another project."""

    async def delete_for_beat(self, beat_id: str) -> None: ...
    async def follow_beat(self, beat_id: str, project_id: str) -> None: ...


class AssistantNoteStore(NotesOfBeats, Protocol):
    """What leaving a note needs of the notes there are. `create` answers None
    when the note's id is taken: the same one, sent twice at once."""

    async def create(self, note: AssistantNote) -> AssistantNote | None: ...
    async def same_since(self, note: AssistantNote, since: datetime) -> AssistantNote | None: ...
    async def count_since(self, since: datetime) -> int: ...
    async def delete(self, note_id: str) -> bool: ...


class ChangeRecorder(Protocol):
    """Where the person's record of their assistants' changes is kept."""

    async def create(self, change: AssistantChange) -> AssistantChange: ...


class AssistantRequestStore(Protocol):
    """The changes assistants asked one person for. `create` answers None when
    the request's id is taken: the same one, sent twice at once. `of_token` is
    every one that is kept, newest first. `decide` is the one step out of
    `pending`, and answers None when it is too late for it."""

    async def create(self, request: AssistantRequest) -> AssistantRequest | None: ...
    async def get(self, request_id: str) -> AssistantRequest | None: ...
    async def of_token(self, token_id: str) -> list[AssistantRequest]: ...
    async def pending(self, now: datetime) -> list[AssistantRequest]: ...
    async def decide(
        self, request_id: str, state: AssistantRequestState, at: datetime
    ) -> AssistantRequest | None: ...
    async def reopen(self, request_id: str) -> None: ...
    async def wrote(self, request_id: str, written: list[str]) -> None: ...


class NotedBeatReader(Protocol):
    """The session a note is left on. BeatNotFound for one that is not there,
    or not for this caller."""

    async def get_by_id(self, beat_id: str) -> Beat: ...


class BillableOverrideRemover(Protocol):
    """The one billing write a beat's own deletion makes: its override goes
    with it. True when there was one."""

    async def delete(self, beat_id: str) -> bool: ...


class BillingBeatReader(Protocol):
    """What billing reads of beats: those of some projects started in a span
    of instants, running ones included, and whether a beat is the caller's
    at all. Nothing that writes one."""

    async def list_started_between(
        self, project_ids: Iterable[str], start: datetime, end: datetime
    ) -> list[Beat]: ...
    async def exists(self, beat_id: str) -> bool: ...


class BillingProjectReader(ProjectReader, ProjectLister, Protocol):
    """One project by id, for a billing write's kind check, and the list, for
    a report: archived projects included, since an archived project's hours
    in a month are still billed."""


class BillingReader(Protocol):
    """What an outside assistant or a script reads of billing: what each client
    owes for a month or any run of days, which projects are billed, and every
    billing budget as of today. `BillingService` is it, and nothing here writes."""

    async def list_project_billings(self) -> list[BilledProject]: ...
    async def period(self, first: date, last: date, tz: ZoneInfo) -> BillingPeriod: ...
    async def month(self, month: date, tz: ZoneInfo) -> BillingPeriod: ...
    async def billing_budget_statuses(self, tz: ZoneInfo) -> list[BillingBudgetStatus]: ...


class ClientStore(Protocol):
    """Clients: one by id, the list, and the writes the client routes make.
    `get_by_id` raises `ClientNotFound` for one that is not the caller's, a
    malformed id included."""

    async def get_by_id(self, client_id: str) -> Client: ...
    # builtins.list because this class defines a method called `list`.
    async def list(self, archived: bool = False) -> builtins.list[Client]: ...
    async def list_all(self) -> builtins.list[Client]: ...
    async def create(self, client: Client) -> Client: ...
    async def update(self, client: Client) -> Client: ...
    async def delete(self, client_id: str) -> bool: ...
    async def restore(self, client: Client) -> None: ...


class ProjectBillingStore(Protocol):
    """Project billing, one per project: upsert is keyed on the project, so
    a second write replaces the first."""

    async def get(self, project_id: str) -> ProjectBilling | None: ...
    async def list_all(self) -> list[ProjectBilling]: ...
    async def list_by_client(self, client_id: str) -> list[ProjectBilling]: ...
    async def upsert(self, billing: ProjectBilling) -> ProjectBilling: ...
    async def delete(self, project_id: str) -> bool: ...


class BillingBudgetStore(Protocol):
    """Billing budgets, one per scope: upsert is keyed on the scope, so a
    second write replaces the first. `list_all` is a small set, at most one
    per client and billed project."""

    async def list_all(self) -> list[BillingBudget]: ...
    async def get(self, scope: BillingBudgetScope, scope_id: str) -> BillingBudget | None: ...
    async def upsert(self, budget: BillingBudget) -> BillingBudget: ...
    async def delete(self, scope: BillingBudgetScope, scope_id: str) -> bool: ...


class BillableOverrideStore(Protocol):
    """Billable overrides, one per beat: upsert is keyed on the beat."""

    async def list_all(self) -> list[BillableOverride]: ...
    async def list_for(self, beat_ids: Iterable[str]) -> list[BillableOverride]: ...
    async def upsert(self, override: BillableOverride) -> BillableOverride: ...
    async def delete(self, beat_id: str) -> bool: ...


class ReportLinkStore(Protocol):
    """Report links, the owner's side only: list, mint and revoke, each
    keyed on the client the link is for.

    Resolving a token is deliberately absent. That read crosses users — the
    reader has no session — so it lives on its own unscoped lookup in the
    infrastructure layer, and the route hands the resolved link's owner in.
    A service that mints links cannot use one.
    """

    async def list_for_client(self, client_id: str) -> list[ReportLink]: ...
    async def create(self, link: ReportLink) -> ReportLink: ...
    async def delete(self, client_id: str, link_id: str) -> bool: ...
    async def delete_for_client(self, client_id: str) -> int: ...


class UserDirectory(Protocol):
    """What the organisation service asks of accounts: one by id, to take
    the name and address a member joins under, and who has proved an address
    (given in its normal form), since an invitation to it is then theirs
    alone. No account is ever opened by a match: an invitation is accepted by
    the account signed in, whose address it must be."""

    async def get_by_id(self, user_id: str) -> User | None: ...
    async def get_by_proved_address(self, address: str) -> User | None: ...


class OrganisationStamper(Protocol):
    """The two writes connecting a project makes to the member's own
    records, through their own user-scoped repositories: the beats and the
    absences from the day they chose become the organisation's record."""

    async def stamp_organisation(self, project_id: str, organisation_id: str, since) -> int: ...


class ConnectedBeats(OrganisationStamper, Protocol):
    """A person's sessions as connecting their project uses them: read first,
    for those that would land in an approved month of another contract
    (docs/organisations.md, decision 39), then stamped."""

    async def list_by_project(
        self, project_id: str, since: datetime | None = None
    ) -> list[Beat]: ...


class LeavingTimers(Protocol):
    """The one write the organisation service makes to a person's timer: when
    their assignments end, the timer they left running on one of those
    projects is stopped at that instant, as their own stop would stop it.
    Returns the stopped beat, or None when nothing was running there. Bound
    per person by the caller, since the service is not scoped by user."""

    async def stop_on(
        self, user_id: str, project_ids: Collection[str], at: datetime
    ) -> Beat | None: ...


class OrganisationBeatReader(Protocol):
    """A person's own finished beats stamped as one organisation's — the
    archive they keep after leaving."""

    async def list_for_organisation(self, organisation_id: str) -> list[Beat]: ...


class OrganisationAbsenceReader(Protocol):
    """A person's own absences stamped as one organisation's, for the same archive."""

    async def list_for_organisation(self, organisation_id: str) -> list[Absence]: ...


class MemberRows(NamedTuple):
    """One person's own rows on a project, whatever their stamp, and their
    sessions on others: what their own page of it is read from."""

    beats: list[Beat]
    elsewhere: list[Beat]
    absences: list[Absence]
    adjustments: list[BalanceAdjustment]


class OrganisationStore(Protocol):
    """Organisations, members, invites, join requests, projects, assignments
    and the audit log — every read and write `OrganisationService` makes,
    each scoped by organisation except the two that are a person's own
    (`memberships_of`) or a token's (`invite_by_token`)."""

    async def create_organisation(self, organisation: Organisation) -> Organisation: ...
    async def get_organisation(self, organisation_id: str) -> Organisation | None: ...
    async def get_organisations(self, ids: Iterable[str]) -> dict[str, Organisation]: ...
    async def update_organisation(self, organisation: Organisation) -> Organisation: ...
    async def membership(self, organisation_id: str, user_id: str) -> OrgMembership | None: ...
    async def memberships_of(self, user_id: str) -> list[OrgMembership]: ...
    async def list_members(
        self, organisation_id: str, *, active_only: bool = True
    ) -> list[OrgMembership]: ...
    async def count_owners(self, organisation_id: str) -> int: ...
    async def open_membership(self, membership: OrgMembership) -> OrgMembership: ...
    async def set_role(
        self, organisation_id: str, user_id: str, role: OrgRole
    ) -> OrgMembership | None: ...
    async def end_membership(
        self, organisation_id: str, user_id: str, reason: MembershipEnd, at: datetime
    ) -> OrgMembership | None: ...
    async def create_invite(self, invite: OrgInvite) -> OrgInvite: ...
    async def list_invites(self, organisation_id: str) -> list[OrgInvite]: ...
    async def invite_by_token(self, token: str) -> OrgInvite | None: ...
    async def invites_for(self, addresses: Collection[str]) -> list[OrgInvite]: ...
    async def get_invite(self, organisation_id: str, invite_id: str) -> OrgInvite | None: ...
    async def mark_invite_accepted(self, invite_id: str, user_id: str, at: datetime) -> None: ...
    async def revoke_invite(self, organisation_id: str, invite_id: str, at: datetime) -> bool: ...
    async def create_request(self, request: OrgJoinRequest) -> OrgJoinRequest: ...
    async def pending_request(
        self, organisation_id: str, user_id: str
    ) -> OrgJoinRequest | None: ...
    async def list_requests(self, organisation_id: str) -> list[OrgJoinRequest]: ...
    async def decide_request(
        self,
        organisation_id: str,
        request_id: str,
        decision: JoinDecision,
        decided_by: str,
        at: datetime,
    ) -> OrgJoinRequest | None: ...
    async def create_project(self, organisation_id: str, fields: dict) -> OrgProject: ...
    async def list_projects(
        self, organisation_id: str, archived: bool | None = None
    ) -> list[OrgProject]: ...
    async def get_project(self, organisation_id: str, project_id: str) -> OrgProject | None: ...
    async def update_project(
        self, organisation_id: str, project_id: str, fields: dict
    ) -> OrgProject | None: ...
    async def personal_project(self, project_id: str, user_id: str) -> Project | None: ...
    async def hand_project_to_organisation(
        self, project_id: str, user_id: str, organisation_id: str
    ) -> bool: ...
    async def project_names(
        self, organisation_id: str, project_ids: Iterable[str]
    ) -> dict[str, OrgProject]: ...
    async def assignment(
        self, organisation_id: str, project_id: str, user_id: str
    ) -> OrgAssignment | None: ...
    async def list_assignments(
        self,
        organisation_id: str,
        *,
        project_id: str | None = None,
        user_id: str | None = None,
        active_only: bool = True,
    ) -> list[OrgAssignment]: ...
    async def counting_assignments(
        self, organisation_id: str, *, user_id: str | None = None
    ) -> list[OrgAssignment]: ...
    async def open_assignment(
        self, assignment: OrgAssignment, *, keep_personal: bool, reopen: bool = True
    ) -> OrgAssignment: ...
    async def write_assigned_contract(
        self,
        read: OrgAssignment,
        contract: Contract | None,
        *,
        managed: bool,
        reach: ContractReach | None,
    ) -> OrgAssignment | None: ...
    async def end_assignments(
        self, organisation_id: str, user_id: str, at: datetime, project_id: str | None = None
    ) -> int: ...
    async def drop_days_on_both(
        self, source_id: str, target_id: str, *, source_kept_for: Collection[str]
    ) -> dict[str, int]: ...
    async def repoint_project_rows(
        self, source_id: str, target_id: str, *, members: Collection[str]
    ) -> dict[str, int]: ...
    async def delete_assignments(self, organisation_id: str, project_id: str) -> int: ...
    async def delete_assignment(
        self, organisation_id: str, project_id: str, user_id: str
    ) -> bool: ...
    async def delete_timesheets(self, organisation_id: str, project_id: str) -> int: ...
    async def delete_project(self, organisation_id: str, project_id: str) -> bool: ...
    async def rows_of_member(
        self,
        user_id: str,
        project_id: str,
        others: Collection[str],
        *,
        since: datetime,
        first: date,
        last: date,
    ) -> MemberRows: ...
    async def write_closing_reset(self, user_id: str, reset: BalanceAdjustment) -> None: ...
    async def clear_reach(self, assignment: OrgAssignment, ended_on: date | None) -> None: ...
    async def row_owner_ids(self, project_id: str) -> set[str]: ...
    async def hand_back_project(
        self, project: OrgProject, user_id: str, assignment: OrgAssignment | None, archived: bool
    ) -> str: ...
    async def repoint_member_rows(
        self, project_id: str, user_id: str, new_project_id: str
    ) -> dict[str, int]: ...
    async def delete_organisation_rows(
        self, organisation_id: str, project_ids: list[str]
    ) -> dict[str, int]: ...
    async def record(self, event: OrgAuditEvent) -> None: ...
    async def list_audit(
        self,
        organisation_id: str,
        *,
        before: datetime | None = None,
        limit: int = 100,
        subject_user_id: str | None = None,
    ) -> list[OrgAuditEvent]: ...
    async def create_team(self, team: OrgTeam) -> OrgTeam: ...
    async def list_teams(self, organisation_id: str) -> list[OrgTeam]: ...
    async def get_team(self, organisation_id: str, team_id: str) -> OrgTeam | None: ...
    async def update_team(self, organisation_id: str, team: OrgTeam) -> OrgTeam | None: ...
    async def delete_team(self, organisation_id: str, team_id: str) -> bool: ...
    async def manager_scope(self, organisation_id: str, user_id: str) -> set[str]: ...
    async def remove_from_teams(self, organisation_id: str, user_id: str) -> None: ...
    async def create_absence_request(self, request: OrgAbsenceRequest) -> OrgAbsenceRequest: ...
    async def get_absence_request(
        self, organisation_id: str, request_id: str
    ) -> OrgAbsenceRequest | None: ...
    async def list_absence_requests(
        self,
        organisation_id: str,
        *,
        user_id: str | None = None,
        pending_only: bool = False,
    ) -> list[OrgAbsenceRequest]: ...
    async def decide_absence_request(
        self,
        organisation_id: str,
        request_id: str,
        status: RequestStatus,
        decided_by: str,
        at: datetime,
        comment: str | None,
    ) -> OrgAbsenceRequest | None: ...
    async def withdraw_absence_request(
        self, organisation_id: str, request_id: str, user_id: str
    ) -> bool: ...
    async def upsert_timesheet(self, sheet: OrgTimesheet) -> OrgTimesheet: ...
    async def get_timesheet(self, organisation_id: str, sheet_id: str) -> OrgTimesheet | None: ...
    async def find_timesheet(
        self, project_id: str, user_id: str, month: date
    ) -> OrgTimesheet | None: ...
    async def list_timesheets(
        self,
        organisation_id: str,
        *,
        user_id: str | None = None,
        month: date | None = None,
        project_id: str | None = None,
    ) -> list[OrgTimesheet]: ...
    async def mark_timesheets_superseded(
        self,
        organisation_id: str,
        project_id: str,
        user_id: str,
        *,
        from_day: date,
        by: str,
        at: datetime,
    ) -> int: ...
    async def set_timesheet_state(
        self,
        organisation_id: str,
        sheet_id: str,
        *,
        status: TimesheetStatus,
        only_from: Iterable[TimesheetStatus],
        decided_by: str,
        at: datetime,
        comment: str | None,
        frozen: FrozenMonth | None,
        counted_days: Sequence[CountedDays],
        counted_projects: CountedProjects | None,
        steps: int | None = None,
    ) -> OrgTimesheet | None: ...
    async def correct_approval(
        self, approved: OrgTimesheet, corrected: OrgTimesheet
    ) -> OrgTimesheet | None: ...
    async def withdraw_approval(self, before: OrgTimesheet, *, approved_at: datetime) -> None: ...
    async def mark_moving(self, organisation_id: str, who: Collection[str]) -> None: ...
    async def mark_moved(self, organisation_id: str, who: Collection[str], source: str) -> None: ...
    async def mark_late(self, organisation_id: str, target: str, by: str, at: datetime) -> None: ...
    async def repoint_counted(self, organisation_id: str, source: str, target: str) -> None: ...


class OrganisationRecords(Protocol):
    """The organisation's read of its working-time record: finished beats
    and absences by the organisation's own stamp over its project ids, and
    one member's adjustments for the balance. Nothing else is reachable
    through it, which is the point (docs/organisations.md, rule 3)."""

    async def beats_between(
        self,
        organisation_id: str,
        project_ids: Iterable[str],
        start: datetime,
        end: datetime,
        *,
        user_id: str | None = None,
    ) -> list[tuple[str, Beat]]: ...
    async def beats_of_member(
        self, organisation_id: str, project_ids: Iterable[str], user_id: str, since: datetime
    ) -> list[Beat]: ...
    async def has_unshared(
        self,
        organisation_id: str,
        project_id: str,
        user_id: str,
        *,
        private_before: datetime | None,
        private_before_day: date | None,
        expired_before: date,
        expired_at: datetime,
        settled: CarriedBalance | None,
    ) -> bool: ...
    async def running_in(
        self,
        organisation_id: str,
        project_ids: Iterable[str],
        user_id: str,
        start: datetime,
        end: datetime,
    ) -> Beat | None: ...
    async def totals(
        self, organisation_id: str, project_ids: Iterable[str], *, user_id: str | None = None
    ) -> dict[tuple[str, str], MemberTotals]: ...
    async def absences_between(
        self,
        organisation_id: str,
        project_ids: Iterable[str],
        start: date,
        end: date,
        *,
        user_id: str | None = None,
    ) -> list[tuple[str, Absence]]: ...
    async def adjustments_of_member(
        self, project_id: str, user_id: str, start: date, end: date
    ) -> list[BalanceAdjustment]: ...


class PeriodLocks(Protocol):
    """Whether an approved timesheet month covers a day or an instant of the
    caller's, on a project (docs/organisations.md, stage 3). What the
    member-side services ask before a write that would move a frozen figure;
    returns the month, so the refusal can name it. `locked_elsewhere` asks it
    of the other projects of the organisation: of the one whose contract counts a
    session here at that instant, and of one whose approved month did when it
    was approved (decision 39)."""

    async def locked_day(self, project_id: str, day: date) -> date | None: ...
    async def locked_instant(self, project_id: str, instant: datetime) -> date | None: ...
    async def locked_elsewhere(
        self, organisation_id: str, project_id: str, instant: datetime
    ) -> date | None: ...


class ApprovalMarks(Protocol):
    """What a member's contract write needs of the approvals it moves
    (docs/organisations.md, decision 23): one write, which marks the caller's
    approved months on a project from a day on, and the day before which none
    moves. `assigned` is what tells whose hours the write moves between
    contracts (decision 39): the caller's own assignments in the
    organisation. Its own port so that `ProjectService` — which writes projects and
    holds no organisation store — gains exactly this and cannot read another
    member."""

    async def settled_before(self, project_id: str) -> date | None:
        """The day a retention purge left the caller's balance as of, before
        which a contract moves no approval (decision 38)."""
        ...

    async def assigned(self, organisation_id: str) -> Assigned: ...
    async def mark_terms_changed(self, project_id: str, from_day: date, at: datetime) -> int: ...


class MailFailed(Exception):
    """A mail that was not taken, with the kind of failure and never whose it was."""


class MailSender(Protocol):
    """Sends a mail. `MailFailed` unless it was taken `within` that many seconds."""

    async def send(self, mail: Mail, within: float = 20) -> None: ...
