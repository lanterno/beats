"""What the operator's pages read, as shapes and a Protocol.

Queries have no service layer (docs/backoffice.md § Architecture): "accounts
created per day" and "organisations with no owner" are aggregation pipelines
with no rule to enforce, so a domain service
in front of them would be a pass-through. The router calls
`MongoOperatorReads` (infrastructure/operator_reads.py) through this
Protocol so a test can fake it.

Every field here is the left-hand column of the line — ids, counts, dates,
states, domains — never what someone tracked. The wall test
(`test_operator.py`) plants a sentinel in every right-column thing and greps
every response for it, so a field added here that leaks is a failing test,
not a review comment.
"""

from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Literal, Protocol

from beats.domain.models import DeviceApp
from beats.domain.seats import MonthSeats
from beats.domain.ways_in import WayKind
from beats.platform_controls import Control

# The landing page's thresholds. They decide only what the operator is shown,
# never what a user is allowed, so constants are enough; changing one is a
# deploy, and no user notices it.
COACH_CAP_ATTENTION_FRACTION = 0.8
SUPERSEDED_ATTENTION_DAYS = 30
ABSENCE_REQUEST_ATTENTION_DAYS = 14
# An erasure request logged this long ago with no erasure queued needs
# somebody: PRIVACY.md promises deletion seven days after queueing, inside
# the legal month, so the risk is a mail forgotten before anything is queued.
# The month is a calendar month (GDPR Art. 12(3); the back office's
# `deadlineOf`), 28 days at its shortest: 14 here and the 7 of the window
# are 21, inside it.
ERASURE_REQUEST_ATTENTION_DAYS = 14
# The database is a row once what its storage limit counts reaches this share
# of the limit set (`OPERATOR_DATABASE_STORAGE_LIMIT_MB`). Atlas does not say
# what a free cluster does past its limit, so the row comes early: a fifth of
# the limit is room to move to a larger tier by hand, which is a change of
# cluster rather than a deploy. On 512 MB it is about 410 MB — under even a
# decimal reading of Atlas's "0.5 GB".
DATABASE_LIMIT_ATTENTION_FRACTION = 0.8

# How much of one account's coach spend its page draws. Long enough to show
# the shape of a month that is running away, short enough that the answer
# stays one small list.
ACCOUNT_COACH_SPEND_DAYS = 30

# How many days of the platform's coach cost Capacity reads, today included:
# a 30-day chart, and the whole of this month on its 31st, which the month's
# spend is summed over. Bounded, so the answer stays one small list however
# long the platform has run.
COACH_COST_DAYS = 31

# The database's sizes, one a UTC day, kept by the job runner
# (infrastructure/database_sizes.py): this many days, by a TTL index, and the
# series Capacity draws is every one of them. A year and a bit, so a month
# can be set beside the same month a year before.
SIZE_KEEP_DAYS = 400
# The pace is read over this many days back from the newest size kept: long
# enough that one day's purge or restore does not swing it, short enough to
# be the current pace rather than the platform's whole history.
GROWTH_PACE_DAYS = 30


@dataclass(frozen=True)
class AttentionCounts:
    """The landing page: each count links to the thing."""

    organisations_without_owner: int
    controls_paused: int
    organisations_all_owners_suspended: int
    jobs_queued: int
    jobs_failed: int
    approvals_superseded_over_30d: int
    absence_requests_pending_over_14d: int
    accounts_near_coach_cap: int
    erasure_requests_overdue: int
    # 1 when the database has reached `DATABASE_LIMIT_ATTENTION_FRACTION` of
    # its storage limit, else 0; always 0 when no limit is set.
    database_near_storage_limit: int
    # 1 when everybody's coach spend this month has reached
    # `COACH_CAP_ATTENTION_FRACTION` of the ceiling over all accounts, else 0.
    coach_near_ceiling: int


QueueKind = Literal[
    "organisation_without_owner",
    "organisation_all_owners_suspended",
    "job_failed",
    "job_queued",
    "approvals_superseded",
    "absence_requests_pending",
    "account_near_coach_cap",
    "coach_near_ceiling",
    "control_paused",
    "control_slowed",
    "control_slowed_network",
    "erasure_request_open",
    "database_near_storage_limit",
]


@dataclass(frozen=True)
class QueueRow:
    """One row behind an Attention count: what it is, which id, since when,
    and when it is due. Nothing stores that a row was
    handled; it leaves when its condition clears.

    Superseded approvals and absence requests are one row per organisation
    (`count` of them, `since` the oldest), with no member named.

    A control in force is a row by what it does and to whom:
    `control_paused` stops one kind of work for everyone, `control_slowed`
    holds every sign-up to a ceiling, and `control_slowed_network` is the
    networks slowed one by one — a single row, `count` of them and `since`
    the soonest end, with no network named."""

    kind: QueueKind
    subject_id: str
    since: datetime | None
    due: datetime
    count: int = 1
    # What the organisation is called, of a row or a job about one, and the
    # command of a job: words for a reader, where the id is for a link.
    organisation: str | None = None
    command: str | None = None


def queue_due(kind: QueueKind, since: datetime | None, now: datetime) -> datetime:
    """When a queue row is due, from the same constants Attention counts by.

    A superseded approval is due `SUPERSEDED_ATTENTION_DAYS` after it was
    superseded and an absence request `ABSENCE_REQUEST_ATTENTION_DAYS` after
    it was made — the moment Attention starts counting it. A queued job is
    due when its window ends, the last moment it can still be cancelled
    (`since` is its `run_after`). Everything else needs somebody now: a
    failed job, an organisation nobody can manage, a coach cap in reach, a
    database near its storage limit, the month's coach ceiling close.
    A control is due when it ends (`since` is its `until`): until then it
    stands on purpose, and the row says so. A condition with no stored date
    is due `now`."""
    if since is None:
        return now
    if kind == "approvals_superseded":
        return since + timedelta(days=SUPERSEDED_ATTENTION_DAYS)
    if kind == "absence_requests_pending":
        return since + timedelta(days=ABSENCE_REQUEST_ATTENTION_DAYS)
    if kind == "erasure_request_open":
        return since + timedelta(days=ERASURE_REQUEST_ATTENTION_DAYS)
    return since


def near_coach_ceiling(spent_by_user: dict[str, float], controls: list[Control]) -> bool:
    """Whether what the coach cost everybody this month is close to the
    ceiling over all accounts. None set is no row."""
    ceiling = next((c.value for c in controls if c.name == "coach_usd_per_month"), None)
    if ceiling is None:
        return False
    return sum(spent_by_user.values()) >= COACH_CAP_ATTENTION_FRACTION * ceiling


def near_storage_limit(counted_bytes: int | None, limit_bytes: int | None) -> bool:
    """Whether the database is a row on the queue: a limit is set, the
    database answered with its size, and that size has reached
    `DATABASE_LIMIT_ATTENTION_FRACTION` of the limit. No limit, or no
    answer, is no row — never an invented figure."""
    if counted_bytes is None or not limit_bytes:
        return False
    return counted_bytes >= DATABASE_LIMIT_ATTENTION_FRACTION * limit_bytes


@dataclass(frozen=True)
class ControlState:
    """One control as the Access page shows it. The operator's own text
    (`reason`) is theirs to read back; a user never sees it.

    `network` is the opaque key of the one network a `signups` slow-down
    covers, and None for a control that covers everyone; there may be any
    number of the first beside the second. The page says "one network",
    never the key, and hands the key back in a command's body to change or
    lift that control alone — never in a URL, which Cloud Run logs, and
    never into `operator_audit`, whose rows say `one_network` instead."""

    name: str
    in_force: bool
    until: datetime | None
    value: int | None
    reason: str | None
    set_by: str | None
    set_at: datetime | None
    network: str | None = None


ErasureRequestStatus = Literal["open", "erasure_queued", "erasure_ran", "closed"]


@dataclass(frozen=True)
class ErasureRequestState:
    """One logged erasure request: the day it arrived, the operator's
    reference, the account by id or none, and where it stands — read off
    the job queue, never stored."""

    id: str
    reference: str
    received_on: date
    subject_id: str | None
    status: ErasureRequestStatus
    closed_at: datetime | None
    closed_reason: str | None


@dataclass(frozen=True)
class AccountMatch:
    """One row of the exact-email lookup. One mail can match several accounts:
    an address is spelled with other capitals, or two of them typed it."""

    id: str
    # The account's main address, which need not be the one asked for.
    email: str
    # Whether it has proved the address asked for. One account at most has.
    proved: bool
    # When it did, also where the address was taken off since.
    proved_at: datetime | None
    # When the address was taken off the account, kept for 30 days. None while it's there.
    removed_at: datetime | None
    created_at: datetime | None
    last_seen_on: date | None
    suspended: bool
    # As on `AccountRow`.
    finished: bool


@dataclass(frozen=True)
class AccountAddress:
    """An address on the account, or one taken off it in the last 30 days. Dated, since
    one proved in the last seven days is not enough by itself for a request by mail
    (docs/account-controls.md § Addresses)."""

    address: str
    proved_at: datetime | None
    removed_at: datetime | None


@dataclass(frozen=True)
class DeviceSummary:
    device_id: str
    created_at: datetime | None
    last_seen: datetime | None
    revoked: bool


@dataclass(frozen=True)
class AssistantTokenSummary:
    """One way an outside assistant has into the account, as metadata: when it
    was made, last used and stops working. A token made in Settings or an
    assistant that signed in, and not which: never its name or the site it is
    from, which say what the person uses, and never a hash."""

    created_at: datetime | None
    last_used_on: date | None
    expires_at: datetime | None


@dataclass(frozen=True)
class MembershipSummary:
    organisation_id: str
    organisation_name: str
    role: str
    active: bool


@dataclass(frozen=True)
class AccountDetail:
    id: str
    email: str
    # The main one among them, the one proved longest ago first, those taken off last.
    addresses: list[AccountAddress]
    created_at: datetime | None
    last_seen_on: date | None
    # As on `AccountRow`.
    finished: bool
    suspended_at: datetime | None
    suspended_kind: str | None
    suspended_by: str | None
    sessions_valid_after: datetime | None
    passkeys: int
    # How many of its addresses sign in by a code sent to them.
    email_sign_ins: int = 0
    sso_providers: list[str] = field(default_factory=list)
    devices: list[DeviceSummary] = field(default_factory=list)
    assistant_tokens: list[AssistantTokenSummary] = field(default_factory=list)
    organisations: list[MembershipSummary] = field(default_factory=list)
    # Counts and an estimate, never the rows: how big, not what.
    projects: int = 0
    sessions: int = 0
    biometric_rows: int = 0
    storage_bytes: int = 0
    coach_spend_usd: float = 0.0
    coach_budget_usd: float | None = None
    integrations: list[str] = field(default_factory=list)
    limits_overridden: bool = False


@dataclass(frozen=True)
class OrganisationSummary:
    id: str
    name: str
    created_at: datetime | None
    members_by_role: dict[str, int]
    active_assignments: int
    # Months whose sheets stand approved, and the day of the last event in the
    # organisation's own audit log that is not the operator's: whether anybody
    # there relies on it.
    months_approved: int
    last_act_on: date | None
    retention_years: int | None
    closes_on: date | None
    owners: int
    all_owners_suspended: bool


@dataclass(frozen=True)
class OrganisationDetail:
    summary: OrganisationSummary
    projects: int
    connected_projects: int
    timesheets_by_status: dict[str, int]
    seats_by_month: list[MonthSeats]


@dataclass(frozen=True)
class OrgAuditRow:
    """An audit event **without its `details`**, which carry what the
    organisation wrote: a reopened month's reason, a created project's or
    team's name."""

    at: datetime
    event: str
    actor_user_id: str | None
    actor_kind: str | None
    subject_user_id: str | None
    project_id: str | None


@dataclass(frozen=True)
class AccountFigure:
    """One account on an abuse axis: an id and a number, nothing else."""

    user_id: str
    value: float


@dataclass(frozen=True)
class DomainFigure:
    """Webhook destinations by domain: outbound HTTP from our servers to
    arbitrary URLs is ours to answer for. The domain, never the full URL."""

    domain: str
    value: int


@dataclass(frozen=True)
class DayFigure:
    day: str
    value: float


# The signal shows a group only at or above this size: below it, nothing.
SIGNUP_NETWORK_MIN_GROUP = 5
# How many of the same hour of the week make the "usual" figure.
SIGNUP_BASELINE_WEEKS = 8
# An hour is called above usual only from this many sign-ups, and only at
# twice the usual or more: against a usual of none, one sign-up is more,
# and is still nothing to look at.
SIGNUP_WAVE_MIN = 5


def signups_above_usual(completed: int, usual: float) -> bool:
    """Whether this hour's sign-ups are worth the page's attention: at least
    `SIGNUP_WAVE_MIN` of them, and at least twice the usual for the hour."""
    return completed >= SIGNUP_WAVE_MIN and completed >= 2 * usual


@dataclass(frozen=True)
class SignupWave:
    """This hour's sign-ups against the usual for this hour of the week, and
    the largest network's share — the key is opaque and day-scoped, the page
    says "Network A", and no account is joined to it anywhere.

    Nothing about a network below `SIGNUP_NETWORK_MIN_GROUP` is said, not
    even how many there are: a count of networks this hour, beside the
    hour's accounts, would tell small groups apart."""

    hour: str
    completed: int
    usual: float
    # `signups_above_usual(completed, usual)`: the page judges nothing itself.
    above_usual: bool
    accounts_with_writes: int
    largest_group: int | None
    largest_key: str | None


@dataclass(frozen=True)
class AbuseReport:
    coach_spend_per_account: list[AccountFigure]
    flow_windows_per_account_today: list[AccountFigure]
    sessions_created_7d_per_account: list[AccountFigure]
    report_links_per_account: list[AccountFigure]
    webhook_domains: list[DomainFigure]
    devices_per_account: list[AccountFigure]
    signups_per_day: list[DayFigure]
    signup_wave: SignupWave | None = None


@dataclass(frozen=True)
class CollectionSize:
    name: str
    documents: int
    storage_bytes: int
    # What the collection's indexes take up besides.
    index_bytes: int = 0
    # Its pace between the two days the database's is read between
    # (`DatabaseGrowth`): bytes a month, and that as a share of what it took
    # up on the first of them. None when there is no pace yet, or the
    # collection was not kept on both days; the share is None too when it
    # took up nothing on the first.
    growth_bytes_a_month: float | None = None
    growth_share_a_month: float | None = None


@dataclass(frozen=True)
class SizeDay:
    """The database's size on disk as the job runner kept it that UTC day:
    every collection's `storage_bytes` added up, as the page's own total is.
    `counted_bytes` is the same day's documents uncompressed plus their
    indexes — every collection's `data_bytes` and `index_bytes` — which is
    what Atlas's free tier counts against its storage limit."""

    day: date
    storage_bytes: int
    counted_bytes: int


@dataclass(frozen=True)
class DatabaseGrowth:
    """The pace: what the database moved between two days kept, carried to a
    month of 30 days. `until` is the newest size kept and `since` the oldest
    within `GROWTH_PACE_DAYS` before it — or, when the runner kept none in
    that span, the one kept just before `until`."""

    since: date
    until: date
    change_bytes: int
    bytes_a_month: float
    # The same pace, of what the storage limit counts (`SizeDay.counted_bytes`)
    # rather than the size on disk: the one to project the limit with.
    counted_change_bytes: int
    counted_bytes_a_month: float


@dataclass(frozen=True)
class DatabaseConnections:
    """`serverStatus`'s connections as the cluster answers them: those open
    now, and how many it allows — open and still available together, which on
    Atlas's free tier is its 500."""

    current: int
    allowed: int


@dataclass(frozen=True)
class CoachCostDay:
    day: str
    model: str
    cost_usd: float
    # What the cache neither gave nor took: all the input there was is the
    # three together.
    input_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    calls: int
    # What the cache saved that day on that model, at its rates
    # (`coach/pricing.py`): reads not billed as input, less what writes
    # paid over it. Negative when the writes cost more.
    cache_saved_usd: float


@dataclass(frozen=True)
class CapacityReport:
    collections: list[CollectionSize]
    # The last COACH_COST_DAYS days (UTC), newest first, one row per day and
    # model; a day nothing was spent has no row.
    coach_cost: list[CoachCostDay]
    # Every size the job runner has kept, oldest first; a day it did not run
    # has no row. Empty until its first run.
    sizes: list[SizeDay] = field(default_factory=list)
    # None below two days kept: one size is where the database stands, not
    # a pace.
    growth: DatabaseGrowth | None = None
    # None when the cluster would not say: a database user without the
    # serverStatus action, or a server that refuses the command.
    connections: DatabaseConnections | None = None
    # What the storage limit counts, now: `dbStats`' `dataSize` plus
    # `indexSize` — the documents uncompressed and their indexes, in this
    # database. None when the database would not say.
    counted_bytes: int | None = None
    # The limit set on the operator deployment
    # (`OPERATOR_DATABASE_STORAGE_LIMIT_MB`), in bytes; None when none is set,
    # which is a cluster with no ceiling to measure against.
    storage_limit_bytes: int | None = None
    # `counted_bytes` over the limit; None without both.
    storage_limit_share: float | None = None


# Hours logged are read in buckets of one of these units, UTC, and this many
# buckets at most: a year and a bit of days, two years of weeks, ten of months
# — bounded, so the answer is one small list however long the platform runs.
HoursUnit = Literal["day", "week", "month"]
HOURS_MAX_PERIODS: dict[str, int] = {"day": 400, "week": 110, "month": 120}
# How many buckets the page opens on, per unit.
HOURS_DEFAULT_PERIODS: dict[str, int] = {"day": 30, "week": 26, "month": 12}


@dataclass(frozen=True)
class AccountRow:
    """One account on the People page: who, since when, when last seen,
    its state, and how big — never what it holds. `last_seen_on` is the
    day, stamped at most once a day (auth/account_access.py), so it is the
    day of the last sign-in or later, not the last request's time.
    `finished` is False for a sign-up nobody finished, which is a typed
    address and nobody's account."""

    id: str
    email: str
    created_at: datetime | None
    last_seen_on: date | None
    suspended: bool
    projects: int
    sessions: int
    finished: bool


@dataclass(frozen=True)
class OnlyDoor:
    """How many accounts open through this and nothing else: whom switching it off would
    shut out. Two passkeys are one door, and two providers are two."""

    kind: WayKind
    # Which one, where it is a provider.
    provider: str | None
    accounts: int


@dataclass(frozen=True)
class AccountsReport:
    """Every account, newest first, under the counts the page opens on.
    `total` is every account there is, and `unfinished` the sign-ups nobody
    finished, which are in `rows` and in no other count. `rows` is at most
    the limit asked for, so the page can say when it shows fewer. Which
    account has which only door is in no row."""

    total: int
    unfinished: int
    created_last_30d: int
    seen_last_7d: int
    seen_last_30d: int
    suspended: int
    only_door: list[OnlyDoor]
    rows: list[AccountRow]


@dataclass(frozen=True)
class HoursBucket:
    """Hours logged across the platform in one UTC day, ISO week (Monday)
    or month, by the day each finished session started on — the API's own
    rule for which day a session belongs to — with how many sessions made
    them and how many accounts logged any. `period` is the bucket's first
    day."""

    period: str
    hours: float
    sessions: int
    accounts: int


@dataclass(frozen=True)
class HoursReport:
    """Hours logged, all told and over time. A running timer is in no
    figure; a session with no end is not yet hours."""

    unit: HoursUnit
    periods: int
    # The first bucket's first day: the page draws every bucket from here,
    # the quiet ones at nothing.
    since: str
    total_hours: float
    total_sessions: int
    # Accounts that ever logged a finished session.
    accounts_ever: int
    # Accounts that logged one in the last 30 UTC days, today's among them,
    # and the hours they did.
    accounts_last_30d: int
    hours_last_30d: float
    this_month_hours: float
    # Oldest first; a bucket nothing was logged in has no row.
    buckets: list[HoursBucket]


@dataclass(frozen=True)
class HeardOf:
    """How many people named one place, in the week that begins on `week`, a
    Monday. Who they were is kept nowhere (infrastructure/weekly_counts.py)."""

    week: str
    place: str
    people: int


@dataclass(frozen=True)
class SheetPresses:
    """How often one of the month sheet's links was pressed in the week that
    begins on `week`, in one language. By whom is kept nowhere either."""

    week: str
    link: str
    language: str
    presses: int


# Fewer people than this are shown as no group: weeks of sign-ups are joined
# until they hold as many, and a count under it is left out (PRIVACY.md).
GROUP_FLOOR = 5


@dataclass(frozen=True)
class Window:
    """How many of a group logged time in some days after they signed up.
    `people` is null until the days are over for the last who may have joined,
    which they are on `closes`: a window still open is not a zero."""

    people: int | None
    closes: str


@dataclass(frozen=True)
class SignupGroup:
    """Everybody who made an account from `since`, a Monday, through `until`,
    a Sunday, and how many of them logged time: ever, on two days of their
    first seven, on the days 7 to 13, and on the days 28 to 34."""

    since: str
    until: str
    people: int
    logged: int
    second_day: Window
    second_week: Window
    fifth_week: Window


@dataclass(frozen=True)
class Regulars:
    """People who logged time in three different weeks, the last within 14
    days, of how many. `regulars` is null where too few have come to say."""

    people: int
    regulars: int | None


@dataclass(frozen=True)
class AppPaired:
    app: DeviceApp
    accounts: int


@dataclass(frozen=True)
class GrowthReport:
    """Who came and who stayed, in totals: no id, no address and no day
    anybody worked on. The owner's accounts and whoever is or was in an
    organisation are in no figure but the two that say how many they are."""

    own_left_out: int
    members_left_out: int
    everybody: Regulars
    # The same over the accounts made since the day asked for, if one was.
    since: str | None
    since_then: Regulars | None
    # Newest first.
    groups: list[SignupGroup]
    # Who signed up after the last group and is too few to be one yet, and the
    # Monday they are counted from.
    waiting: int
    waiting_since: str | None
    # Of the people who logged time in the last 28 days; null under the floor.
    day_jobs: int | None
    freelancers: int | None
    apps: list[AppPaired]


class OperatorReads(Protocol):
    """The aggregates the operator's pages read, and nothing else."""

    async def attention(self) -> AttentionCounts: ...
    async def queue(self) -> list[QueueRow]: ...
    async def controls(self) -> list[ControlState]: ...
    async def erasure_requests(self) -> list[ErasureRequestState]: ...
    async def audit_log(self, limit: int = 200, subject_id: str | None = None) -> list[dict]: ...
    async def account_coach_spend(self, user_id: str, days: int = 30) -> list[DayFigure]: ...
    async def jobs(self, limit: int = 200) -> list[dict]: ...
    async def find_accounts(self, email: str) -> list[AccountMatch]: ...
    async def account(self, user_id: str) -> AccountDetail | None: ...
    async def organisations(self) -> list[OrganisationSummary]: ...
    async def organisation(self, organisation_id: str) -> OrganisationDetail | None: ...
    async def organisation_audit(
        self, organisation_id: str, limit: int = 200
    ) -> list[OrgAuditRow]: ...
    async def abuse(self) -> AbuseReport: ...
    async def capacity(self) -> CapacityReport: ...
    async def accounts(self, limit: int = 500) -> AccountsReport: ...
    async def hours(self, unit: HoursUnit, periods: int) -> HoursReport: ...
    async def growth(self, own: Collection[str], since: date | None) -> GrowthReport: ...
    async def heard_of(self) -> list[HeardOf]: ...
    async def sheet_presses(self) -> list[SheetPresses]: ...
