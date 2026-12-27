"""API request and response schemas.

One name for the wire vocabulary, however many files it is written in: past
the size ceiling (CLAUDE.md § Conventions) the billing and public-report schemas
moved to `schemas_billing.py` and the organisation schemas to
`schemas_organisations.py`, re-exported here so no router changed.
"""

from datetime import UTC, datetime
from datetime import date as date_type
from typing import Literal

from pydantic import BaseModel, Field

from beats.api.instants import Worked
from beats.api.schemas_billing import (
    BillableOverrideRequest,
    BillableOverrideResponse,
    BillingBudgetRequest,
    BillingBudgetResponse,
    BillingBudgetRunningResponse,
    BillingBudgetStatusResponse,
    BillingEntryResponse,
    BillingLineResponse,
    BillingMonthResponse,
    ClientBillingResponse,
    ClientResponse,
    ClientUpdateRequest,
    ClientWriteRequest,
    CurrencyTotalResponse,
    ProjectBillingRequest,
    ProjectBillingResponse,
    ReportEntryResponse,
    ReportLineResponse,
    ReportLinkRequest,
    ReportLinkResponse,
    ReportResponse,
    UnattachedHoursResponse,
)
from beats.api.schemas_organisations import (
    ArchiveProjectResponse,
    ArchiveResponse,
    AssignmentResponse,
    CloseOrganisationRequest,
    ConnectProjectRequest,
    DecideRequest,
    HoursOnResponse,
    InvitationResponse,
    InvitePreviewResponse,
    InviteRequest,
    InviteResponse,
    JoinRequestResponse,
    JoinResponse,
    MemberBalanceResponse,
    MemberRecordResponse,
    MemberResponse,
    MembershipResponse,
    MergeProjectRequest,
    OrganisationCardResponse,
    OrganisationResponse,
    OrgProjectRequest,
    OrgProjectResponse,
    ProjectRecordResponse,
    RecordAbsenceResponse,
    RecordEntryResponse,
    RecordResponse,
    RoleRequest,
)
from beats.domain.models import (
    AbsenceType,
    AdjustmentKind,
    Beat,
    Contract,
    ExpectedBeat,
    GoalOverrideFields,
    GoalType,
    ProjectBreakdownEntry,
    ProjectKind,
    ProjectOrganisation,
)


class RecordTimeRequest(BaseModel):
    """Request body for recording time (start/stop timer)."""

    time: Worked = Field(default_factory=lambda: datetime.now(UTC))


class StopTimerRequest(RecordTimeRequest):
    """Request body for stopping the timer. `expected` names the running
    session the stop was made against; when another one is running, the stop
    is refused (409 TIMER_CHANGED) rather than stopping it. A client replaying
    a stop it queued offline sends it; one that leaves it out stops whatever
    runs, as ever."""

    expected: ExpectedBeat | None = None


class TimerSwitchResponse(BaseModel):
    """What a switch of the timer did: the session now running (null when the
    start failed after the stop), the one it ended, if any, and whether
    anything changed at all."""

    running: Beat | None
    stopped: Beat | None
    changed: bool


class CreateProjectRequest(BaseModel):
    """Request body for creating a project.

    Accepts every field UpdateProjectRequest does, bar `id` and `archived`.
    A field settable only on update leaves a freshly created project at its
    default until a separate PUT the create form has no way to make: the
    daemon's flow-score category_fit silently could not match work to a new
    project until `category` was added here, and a GitHub repo, autostart
    path or goal type typed at creation was dropped the same way.
    """

    name: str
    description: str | None = None
    color: str | None = None
    weekly_goal: float | None = None  # Weekly goal in hours
    goal_type: GoalType = GoalType.TARGET
    github_repo: str | None = None  # "owner/repo"
    category: str | None = None  # Activity category for flow score matching
    autostart_repos: list[str] = Field(default_factory=list)  # Local repo paths
    kind: ProjectKind = ProjectKind.SIDE_PROJECT
    # The domain Contract itself, so its validators are the request's: a bad
    # term is a 422 whose `fields` name the term (`contract.terms.1`). Only
    # meaningful on a day job; the model does not refuse it elsewhere.
    contract: Contract | None = None


class UpdateProjectRequest(BaseModel):
    """Request body for updating a project.

    Only `id` and `name` are required, and every other field is read by
    presence (`model_fields_set`): left out, the stored value is kept; sent,
    it replaces it. A client sends what it edits, and must not wipe what it
    does not know: the project page's colour picker sends no GitHub repo,
    category or autostart repos, and while "not sent" read as "clear" every
    colour change reset all three. The defaults below are therefore never
    written over a stored value.

    `null` clears `description`, `color`, `weekly_goal`, `github_repo`,
    `category` and `contract`; `[]` clears `autostart_repos`. `archived` and
    `goal_type` have no empty state and refuse null (422); `kind` has none
    either, and reads null as left out. A day job moved to another kind
    loses its contract with it; a contract sent with any other kind is a 409.
    """

    id: str
    name: str
    description: str | None = None
    color: str | None = None
    archived: bool = False
    weekly_goal: float | None = None  # Weekly goal in hours
    # GoalType is a StrEnum so the JSON wire format stays {"goal_type": "target"} —
    # but invalid values now fail at request validation (clean 422 with the
    # allowed list) instead of bubbling up as a 500 from Project() construction.
    goal_type: GoalType = GoalType.TARGET
    github_repo: str | None = None  # "owner/repo"
    category: str | None = None  # Activity category for flow score matching
    autostart_repos: list[str] = Field(default_factory=list)  # Local repo paths
    kind: ProjectKind | None = None
    contract: Contract | None = None


class GoalOverrideRequest(GoalOverrideFields):
    """Request body for a goal override.

    weekly_goal=None means "no goal for this window" (one-off or permanent).
    """

    # No note: overrides carry only structured targets, no free-text reason.


class CreateBeatRequest(BaseModel):
    """Request body for creating a beat.

    No note/tags: the app takes no free-text input. Tags are auto-derived
    server-side from the daemon's flow signals (see BeatService).
    """

    project_id: str
    start: Worked = Field(default_factory=lambda: datetime.now(UTC))
    end: Worked | None = None


class UpdateBeatRequest(BaseModel):
    """Request body for editing a beat: these fields, and only these, change.
    Tags are auto-derived, not sent. The note (#348): a string sets it, an
    empty string clears it, and omitted or null keeps it as stored — so every
    client that never sends one (the daemon, the companion, the extension)
    keeps meaning what it meant. On an organisation's project the note is
    part of the organisation's record (rule 3), which is why the one input
    that writes it carries the marker saying who reads it."""

    id: str
    project_id: str
    start: Worked
    end: Worked | None = None
    note: str | None = Field(default=None, max_length=2000)
    # The session as the edit was made against it. Sent, the edit applies
    # only while the stored session still matches (409 BEAT_CHANGED
    # otherwise): the companion replays edits it queued offline, and another
    # device may have changed the session in between.
    expected: ExpectedBeat | None = None


class GoalOverrideResponse(BaseModel):
    """Response schema for a goal override (mirrors the request shape)."""

    week_of: date_type | None = None
    effective_from: date_type | None = None
    weekly_goal: float | None = None
    goal_type: GoalType | None = None
    note: str | None = None


class ProjectResponse(BaseModel):
    """Canonical response shape for a project — every field of the domain
    Project the API exposes. Previously declared only 6 of 11 fields;
    list/update routes returned `model_dump()` with no response_model
    declared, so the OpenAPI contract was silently widened. Now precise so
    generated clients see the full shape.

    `contract` is the domain model as stored — the terms, region, opening
    balance and end date — and is only meaningful when `kind` is `day_job`.
    """

    id: str
    name: str
    description: str | None = None
    color: str | None = None
    archived: bool = False
    weekly_goal: float | None = None
    goal_type: GoalType = GoalType.TARGET
    goal_overrides: list[GoalOverrideResponse] = Field(default_factory=list)
    github_repo: str | None = None
    category: str | None = None
    autostart_repos: list[str] = Field(default_factory=list)
    kind: ProjectKind = ProjectKind.SIDE_PROJECT
    contract: Contract | None = None
    # The organisation that owns the project, when it is not the caller: its
    # name and logo mark the project in a list, and `shared_from` is the
    # instant from which the caller's hours on it are the organisation's.
    # Null on a personal project (docs/organisations.md).
    organisation: ProjectOrganisation | None = None


class ProjectsListItemResponse(ProjectResponse):
    """The list response shape — same fields as ProjectResponse, plus
    optional aggregations populated when GET /api/projects/ is called
    with `include=totals,this_week,last_tracked`. Each field is None
    when its corresponding include flag wasn't requested. Backward
    compatible because absent values stay None.

    Added in P3.0 of the project-management revamp so the /projects
    index page (P3.1) can load with a single round-trip instead of
    the previous N+1 fan-out the UI did per project.
    """

    total_minutes: float | None = None
    weekly_minutes: float | None = None
    effective_goal: float | None = None
    effective_goal_type: GoalType | None = None
    effective_goal_overridden: bool | None = None
    last_tracked_at: datetime | None = None
    # With `this_week`, on a day job with a contract: the current week
    # against the contract and the balance as of today, both in the request
    # timezone — what GET /{id}/contract/week reports, so the index does not
    # need a request per project. Null on any other project, and — except
    # `contract_worked`, which a day job reports under an objective term too,
    # as the week route does — on a day job whose term this week is objective
    # (see ContractWeek).
    #
    # `contract_worked` is carried even though `weekly_minutes` sits beside
    # it, because the two are not the same figure: `weekly_minutes` is the
    # personal goal's — completed beats only — while the contract counts a
    # running timer too, and may count other projects' hours. Both bucket by
    # local start day in `tz`.
    # A card showing expected · worked · remaining must read all three here.
    contract_expected: float | None = None
    contract_worked: float | None = None
    # The part of `contract_worked` on the organisation's other projects, where
    # the contract counts those too. They are listed as well, so a total over
    # projects adds `weekly_minutes`, never `contract_worked`.
    contract_worked_elsewhere: float | None = None
    contract_remaining: float | None = None
    balance: float | None = None


class AbsenceRequest(BaseModel):
    """Request body for recording an absence.

    One per (project, date): a second one posted for the same date replaces
    the first, so this is also how a half day becomes a full one.
    """

    date: date_type
    type: AbsenceType
    half_day: bool = False
    note: str | None = None


class AbsenceResponse(BaseModel):
    """Response schema for an absence. `organisation_id` is set on one
    recorded on an organisation's project: that organisation's record."""

    id: str
    project_id: str
    date: date_type
    type: AbsenceType
    half_day: bool = False
    note: str | None = None
    organisation_id: str | None = None


class AdjustmentResponse(BaseModel):
    """Response schema for a balance adjustment: the record as stored. What
    it moved the balance by is the ledger's (`applied`), worked out on every
    read. `entered_by` is set on one the organisation managing the contract
    entered for the member; None is the member's own."""

    id: str
    project_id: str
    date: date_type
    kind: AdjustmentKind
    hours: float
    note: str | None = None
    entered_by: str | None = None


class CurrencyResponse(BaseModel):
    """A currency a client may be billed in, and its minor units."""

    code: str
    minor_units: int


class ImportCounts(BaseModel):
    """How many of each record a backup import wrote."""

    projects: int
    beats: int
    absences: int
    balance_adjustments: int
    clients: int
    project_billing: int
    billable_overrides: int
    billing_budgets: int
    assistant_notes: int


class ImportSkip(BaseModel):
    """A record in a backup that the import left out, with the code and
    detail its own route would have answered. An absence on a project that
    is no longer a day job is one; an adjustment dated outside the contract
    the backup restored is another; an organisation's project the account
    is no longer assigned to (ORGANISATION_PROJECT), and every session,
    absence and adjustment on it, is a third — a backup does not restore a
    project the organisation owns (docs/organisations.md) — as is such a
    project whose contract the organisation's rules no longer let the member
    write (CONTRACT_MANAGED) — and so is a
    session that would overwrite an entry in an organisation's record on a
    project the account has left. A session still running in the backup is
    left out while another runs, and an assistant's note whose project or
    session the account does not have after the rest was restored."""

    collection: Literal["projects", "beats", "absences", "balance_adjustments", "assistant_notes"]
    project_id: str
    date: date_type | None
    code: str
    detail: str


class ImportResponse(BaseModel):
    """What `POST /api/export/import` did with a backup."""

    status: Literal["ok"]
    imported: ImportCounts
    skipped: list[ImportSkip]


class TimerStatusResponse(BaseModel):
    """Response schema for timer status."""

    isBeating: bool
    project: ProjectResponse | None = None
    since: str | None = None
    so_far: str | None = None
    last_beat: dict | None = None


class DurationResponse(BaseModel):
    """Response schema for duration queries."""

    duration: str


class MonthlyTotalsResponse(BaseModel):
    """Response schema for monthly totals."""

    durations_per_month: dict[str, float]
    total_minutes: int
    warnings: list[str]


class HeatmapDayResponse(BaseModel):
    """Response schema for a single day in the contribution heatmap."""

    date: str
    total_minutes: int
    session_count: int
    project_count: int


class RhythmSlotResponse(BaseModel):
    """Response schema for a half-hour slot in the daily rhythm chart."""

    slot: int
    minutes: float


class ProductivityScoreResponse(BaseModel):
    """Response schema for productivity score."""

    score: int
    components: dict[str, int]


class ScoreHistoryItem(BaseModel):
    """A single week's productivity score."""

    week_of: str
    score: int


class WeeklyDigestResponse(BaseModel):
    """Response schema for a weekly digest."""

    id: str | None = None
    week_of: date_type
    generated_at: datetime
    total_hours: float
    session_count: int
    active_days: int
    top_project_id: str | None = None
    top_project_name: str | None = None
    top_project_hours: float = 0
    vs_last_week_pct: float | None = None
    longest_day: str | None = None
    longest_day_hours: float = 0
    best_streak: int = 0
    observation: str = ""
    project_breakdown: list[ProjectBreakdownEntry] = Field(default_factory=list)
    productivity_score: int = 0


class InsightCardResponse(BaseModel):
    """Response schema for a pattern insight card."""

    id: str
    type: str
    title: str
    body: str
    data: dict = Field(default_factory=dict)
    priority: int = 3


class PatternsResponse(BaseModel):
    """Response schema for pattern detection results."""

    insights: list[InsightCardResponse]
    generated_at: datetime


class SuggestionResponse(BaseModel):
    """Response schema for a daily plan suggestion."""

    project_id: str
    project_name: str
    suggested_minutes: int
    reasoning: str


class FocusScoreResponse(BaseModel):
    """Response schema for a focus quality score."""

    beat_id: str
    score: int
    components: dict[str, int]


class ProjectHealthResponse(BaseModel):
    """Response schema for project health metrics."""

    project_id: str
    project_name: str
    days_since_last: int | None = None
    weekly_goal_trend: list[float] = Field(default_factory=list)
    avg_session_length_trend: list[float] = Field(default_factory=list)
    alert: str | None = None


class InboxItemResponse(BaseModel):
    """A single card in the unified Inbox.

    Normalizes outputs from the intelligence module (patterns, suggestions,
    project health alerts) into one shape the dashboard can render.
    """

    id: str
    kind: str  # "pattern" | "suggestion" | "project_health"
    severity: str  # "high" | "medium" | "low"
    title: str
    body: str
    cta_label: str | None = None
    cta_href: str | None = None
    data: dict = Field(default_factory=dict)


class InboxResponse(BaseModel):
    """Response schema for the aggregated intelligence Inbox."""

    items: list[InboxItemResponse]
    generated_at: datetime


# The facade: `__all__` is what makes the two sections above part of this
# module's surface rather than unused imports.
__all__ = [
    "AbsenceRequest",
    "AbsenceResponse",
    "AdjustmentResponse",
    "ArchiveProjectResponse",
    "ArchiveResponse",
    "AssignmentResponse",
    "BillableOverrideRequest",
    "BillableOverrideResponse",
    "BillingBudgetRequest",
    "BillingBudgetResponse",
    "BillingBudgetRunningResponse",
    "BillingBudgetStatusResponse",
    "BillingEntryResponse",
    "BillingLineResponse",
    "BillingMonthResponse",
    "ClientBillingResponse",
    "ClientResponse",
    "ClientUpdateRequest",
    "ClientWriteRequest",
    "CloseOrganisationRequest",
    "ConnectProjectRequest",
    "CreateBeatRequest",
    "CreateProjectRequest",
    "CurrencyResponse",
    "CurrencyTotalResponse",
    "DecideRequest",
    "DurationResponse",
    "FocusScoreResponse",
    "GoalOverrideRequest",
    "GoalOverrideResponse",
    "HeatmapDayResponse",
    "HoursOnResponse",
    "ImportCounts",
    "ImportResponse",
    "ImportSkip",
    "InboxItemResponse",
    "InboxResponse",
    "InsightCardResponse",
    "InvitationResponse",
    "InvitePreviewResponse",
    "InviteRequest",
    "InviteResponse",
    "JoinRequestResponse",
    "JoinResponse",
    "MemberBalanceResponse",
    "MemberRecordResponse",
    "MemberResponse",
    "MembershipResponse",
    "MergeProjectRequest",
    "MonthlyTotalsResponse",
    "OrgProjectRequest",
    "OrgProjectResponse",
    "OrganisationCardResponse",
    "OrganisationResponse",
    "PatternsResponse",
    "ProductivityScoreResponse",
    "ProjectBillingRequest",
    "ProjectBillingResponse",
    "ProjectHealthResponse",
    "ProjectRecordResponse",
    "ProjectResponse",
    "ProjectsListItemResponse",
    "RecordAbsenceResponse",
    "RecordEntryResponse",
    "RecordResponse",
    "RecordTimeRequest",
    "ReportEntryResponse",
    "ReportLineResponse",
    "ReportLinkRequest",
    "ReportLinkResponse",
    "ReportResponse",
    "RhythmSlotResponse",
    "RoleRequest",
    "ScoreHistoryItem",
    "StopTimerRequest",
    "SuggestionResponse",
    "TimerStatusResponse",
    "UnattachedHoursResponse",
    "UpdateBeatRequest",
    "UpdateProjectRequest",
    "WeeklyDigestResponse",
]
