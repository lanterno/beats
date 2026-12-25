"""The operator's routes — mounted only by `operator_server`, never here.

`server.py` must not import this module (a test pins that), and this module
must not import `beats.api.dependencies` or anything else that loads the
API's settings: the operator deployment never holds `JWT_SECRET`. Providers
come from `beats.operator.dependencies`; the error envelope is the shared one
(`beats.api.errors` loads no settings).

The reads have no service layer; every mutation goes through one runner
(docs/backoffice.md § Commands), so the audit cannot be forgotten. A `GET`
changes nothing, and the account lookup takes its address
in the **body** — an address in a URL is in Cloud Run's request log for 30
days, the reason `/api/reports` takes its token in a header.
"""

import logging
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from beats.domain.addresses import normal_form
from beats.operator.dependencies import CommandContextDep, CurrentOperator, OperatorReadsDep
from beats.operator.deploy_freeze import FreezeUnreachable
from beats.operator.deploy_state import DeployStateReport
from beats.operator.health import HealthReport
from beats.operator.plan import Plan, PlanUnreachable, PlanUnreadable, today_utc
from beats.operator.plan_answers import Asked, PlanAnswersUnreachable, asked
from beats.operator.reads import (
    HOURS_DEFAULT_PERIODS,
    AbuseReport,
    AccountDetail,
    AccountMatch,
    AccountsReport,
    AttentionCounts,
    CapacityReport,
    ControlState,
    DayFigure,
    ErasureRequestState,
    GrowthReport,
    HeardOf,
    HoursReport,
    HoursUnit,
    OrganisationDetail,
    OrganisationSummary,
    OrgAuditRow,
    QueueRow,
    SheetPresses,
)
from beats.operator.releases import ReleasesReport
from beats.operator.runner import CommandPreview, preview_command, run_command
from beats.operator.status_page import StatusUnreachable, StatusUnreadable, state_of

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/operator", tags=["operator"])


class OperatorMe(BaseModel):
    sub: str
    email: str
    role: str


class AccountLookupRequest(BaseModel):
    """Exact email (case-insensitive) or an account id. The common entry is a
    support or erasure mail carrying a full address; exact match serves that
    and is useless for fishing."""

    email: str = Field(default="", max_length=320)
    id: str = Field(default="", max_length=64)


@router.get("/me", response_model=OperatorMe)
async def me(operator: CurrentOperator) -> OperatorMe:
    """The signed-in operator, as the allowlist knows them."""
    return OperatorMe(sub=operator.sub, email=operator.email, role=operator.role)


@router.get("/attention", response_model=AttentionCounts)
async def attention(operator: CurrentOperator, reads: OperatorReadsDep) -> AttentionCounts:
    """The landing page's counts: the reason to open the control plane."""
    return await reads.attention()


@router.get("/queue", response_model=list[QueueRow])
async def queue(operator: CurrentOperator, reads: OperatorReadsDep) -> list[QueueRow]:
    """The rows behind the Attention counts, soonest due first: ids and
    dates, never a member's name. Nothing stores that a row was handled; it
    leaves when its condition clears."""
    return await reads.queue()


@router.post("/accounts/lookup", response_model=list[AccountMatch])
async def lookup_accounts(
    body: AccountLookupRequest, operator: CurrentOperator, reads: OperatorReadsDep
) -> list[AccountMatch]:
    """Every account an address matches, case-insensitively — `Ana@` and
    `ana@` can be two accounts, and a mail from either spelling must find
    both — with the one that has proved it first. A read, despite the POST: the
    body keeps the address out of the request log."""
    if bool(body.email) == bool(body.id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Send exactly one of email and id",
        )
    if body.id:
        detail = await reads.account(body.id)
        if detail is None:
            return []
        main = next((a for a in detail.addresses if a.address == normal_form(detail.email)), None)
        proved_at = main.proved_at if main else None
        return [
            AccountMatch(
                id=detail.id,
                email=detail.email,
                proved=proved_at is not None,
                proved_at=proved_at,
                removed_at=None,
                created_at=detail.created_at,
                last_seen_on=detail.last_seen_on,
                suspended=detail.suspended_at is not None,
                finished=detail.finished,
            )
        ]
    return await reads.find_accounts(body.email)


@router.get("/accounts", response_model=AccountsReport)
async def accounts(
    operator: CurrentOperator,
    reads: OperatorReadsDep,
    limit: int = Query(default=500, ge=1, le=2000),
) -> AccountsReport:
    """Every account, newest first: address, created, the day last seen,
    state, and how many projects and sessions it holds — the People page,
    for the people who run and market the product (decided 2026-11-16,
    docs/backoffice.md § The pages). Counts and dates, never a name of
    anything inside an account."""
    return await reads.accounts(limit)


@router.get("/hours", response_model=HoursReport)
async def hours(
    operator: CurrentOperator,
    reads: OperatorReadsDep,
    unit: HoursUnit = Query(default="day"),
    periods: int | None = Query(default=None, ge=1),
) -> HoursReport:
    """Hours logged across the platform: all told, this month, and in
    buckets of a day, a week or a month ending on today's, UTC, as many as
    asked for within the unit's bound. A running timer is in no figure."""
    return await reads.hours(unit, periods or HOURS_DEFAULT_PERIODS[unit])


@router.get("/growth", response_model=GrowthReport)
async def growth(
    request: Request,
    operator: CurrentOperator,
    reads: OperatorReadsDep,
    since: date | None = Query(default=None),
) -> GrowthReport:
    """Who came and who stayed (docs/backoffice.md § The pages, Results), in
    totals and in groups of five people at least. `since` counts the regulars
    over the accounts made from that day on, too."""
    return await reads.growth(request.app.state.operator_settings.own_accounts, since)


@router.get("/heard-of", response_model=list[HeardOf])
async def heard_of(operator: CurrentOperator, reads: OperatorReadsDep) -> list[HeardOf]:
    """Where people said they heard of the product, a number per week and
    place, newest week first. The answers are kept as these numbers, so
    there is no account to show."""
    return await reads.heard_of()


@router.get("/sheet-presses", response_model=list[SheetPresses])
async def sheet_presses(operator: CurrentOperator, reads: OperatorReadsDep) -> list[SheetPresses]:
    """How often each link of the public month sheet was pressed, a number per
    week, link and language, newest week first."""
    return await reads.sheet_presses()


@router.get("/accounts/{user_id}", response_model=AccountDetail)
async def account(
    user_id: str, operator: CurrentOperator, reads: OperatorReadsDep
) -> AccountDetail:
    """One account: state, counts and a storage estimate — how big, never
    what. Which identities it holds per provider is a fact the account
    stores; which door a sign-in used is deliberately not kept, and must not
    grow out of this page."""
    detail = await reads.account(user_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return detail


@router.get("/accounts/{user_id}/coach", response_model=list[DayFigure])
async def account_coach_spend(
    user_id: str, operator: CurrentOperator, reads: OperatorReadsDep
) -> list[DayFigure]:
    """One account's coach cost a day, for the shape of a month running
    away. The cost of the calls, never a word of what was in them."""
    return await reads.account_coach_spend(user_id)


@router.get("/accounts/{user_id}/audit")
async def account_audit(
    user_id: str,
    operator: CurrentOperator,
    reads: OperatorReadsDep,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict]:
    """What the back office has done to this account. The operator's own
    audit filtered to one subject, so the account page does not read the
    whole log to find three rows."""
    return await reads.audit_log(limit, subject_id=user_id)


@router.get("/organisations", response_model=list[OrganisationSummary])
async def organisations(
    operator: CurrentOperator, reads: OperatorReadsDep
) -> list[OrganisationSummary]:
    return await reads.organisations()


@router.get("/organisations/{organisation_id}", response_model=OrganisationDetail)
async def organisation(
    organisation_id: str, operator: CurrentOperator, reads: OperatorReadsDep
) -> OrganisationDetail:
    detail = await reads.organisation(organisation_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found")
    return detail


@router.get("/organisations/{organisation_id}/audit", response_model=list[OrgAuditRow])
async def organisation_audit(
    organisation_id: str,
    operator: CurrentOperator,
    reads: OperatorReadsDep,
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[OrgAuditRow]:
    """The organisation's log without each event's `details`, which carry
    what the organisation wrote."""
    return await reads.organisation_audit(organisation_id, limit)


@router.get("/controls", response_model=list[ControlState])
async def controls(operator: CurrentOperator, reads: OperatorReadsDep) -> list[ControlState]:
    """The platform's switches and global limits as they stand
    (docs/backoffice.md § Controls). Written only through `control.set` and
    `control.clear`."""
    return await reads.controls()


class AccessEntry(BaseModel):
    email: str
    role: str


@router.get("/access", response_model=list[AccessEntry])
async def access(request: Request, operator: CurrentOperator) -> list[AccessEntry]:
    """Who can reach this back office, read off the allowlist the deployment
    was started with. Read-only: the list is an environment value, and
    changing it is a deploy (terraform/README.md § Operator Deployment)."""
    allowlist = request.app.state.operator_settings.allowlist
    return [AccessEntry(email=i.email, role=i.role) for i in allowlist]


class Deployment(BaseModel):
    # The Google Cloud project, for the pages' console links; None off
    # Google Cloud, where the pages link nowhere rather than to a guess.
    project: str | None
    # The API's Cloud Run service, which its log lines are filtered on.
    api_service: str


@router.get("/deployment", response_model=Deployment)
async def deployment(request: Request, operator: CurrentOperator) -> Deployment:
    """Where this back office runs, so a link into Google's console names
    the deployment's own project rather than one written into the bundle.
    The project comes from the metadata server, the service from Terraform."""
    state = request.app.state
    return Deployment(
        project=await state.project_id.get(),
        api_service=state.operator_settings.api_service_name,
    )


@router.get("/health", response_model=HealthReport)
async def health(request: Request, operator: CurrentOperator) -> HealthReport:
    """Whether the product is healthy, from Cloud Monitoring: availability,
    the share of 5xx, p95 latency, instances against their ceiling and
    refused writes per route. Cached a minute; a Google failure answers the
    last figures and their age, and off Google Cloud it answers
    "unavailable" — never an invented number."""
    state = request.app.state
    return await state.health_cache.report(
        state.health_source, state.operator_settings.api_max_instances
    )


@router.get("/deploy-state", response_model=DeployStateReport)
async def deploy_state(request: Request, operator: CurrentOperator) -> DeployStateReport:
    """Which revision of the API serves, the commit it runs, and whether the
    newest revision became ready, in Cloud Run's words when it did not.
    Cached a minute; a Google failure answers the last state and its age,
    and with no region configured it answers "unavailable"."""
    state = request.app.state
    return await state.deploy_state_cache.report(state.deploy_state_source)


@router.get("/releases", response_model=ReleasesReport)
async def releases(request: Request, operator: CurrentOperator) -> ReleasesReport:
    """What shipped: the API's builds newest first with their commits, the
    commit the API's serving revision runs, and the web app's live commit.
    Each source answers on its own, and one that fails is named rather than
    breaking the rest. Nothing here moves traffic."""
    state = request.app.state
    deployed = await state.deploy_state_cache.report(state.deploy_state_source)
    return await state.releases_cache.report(
        state.release_source,
        api_commit=deployed.deploy.serving_commit if deployed.deploy else None,
        repository=state.operator_settings.github_repository,
    )


class FreezeState(BaseModel):
    available: bool
    # Null when the flag could not be read (`problem`): unknown, which is
    # not the same as "not frozen".
    frozen: bool | None
    until: datetime | None = None
    reason: str | None = None
    set_by: str | None = None
    # "unreachable": Cloud Storage, or the metadata server, did not answer.
    problem: Literal["unreachable"] | None = None


@router.get("/deploy-freeze", response_model=FreezeState)
async def deploy_freeze(request: Request, operator: CurrentOperator) -> FreezeState:
    """Whether the API's deploys are frozen, until when and why. Not
    available where no freeze bucket is configured; a flag that cannot be
    read is said, never shown as "not frozen"."""
    store = getattr(request.app.state, "deploy_freeze", None)
    if store is None:
        return FreezeState(available=False, frozen=False)
    try:
        flag = await store.get()
    except FreezeUnreachable:
        return FreezeState(available=True, frozen=None, problem="unreachable")
    if flag is None or not flag.in_force(datetime.now(UTC)):
        return FreezeState(available=True, frozen=False)
    return FreezeState(
        available=True, frozen=True, until=flag.until, reason=flag.reason, set_by=flag.set_by
    )


class PublicStatus(BaseModel):
    available: bool
    # Null when the file could not be read back, which `problem` says why:
    # unknown, never "operational".
    state: str | None
    message: str
    affected: list[str]
    updated_at: str | None = None
    published: bool = False
    # "unreadable": the file is there but is not one the commands wrote, and
    # they refuse to write over it. "unreachable": Cloud Storage, or the
    # metadata server, did not answer.
    problem: Literal["unreadable", "unreachable"] | None = None


@router.get("/status", response_model=PublicStatus)
async def public_status(request: Request, operator: CurrentOperator) -> PublicStatus:
    """What customers see on the status page right now, read back from the
    same public file. Not available where no status bucket is configured;
    a file that cannot be read is said, never shown as all good."""
    store = getattr(request.app.state, "status_store", None)
    if store is None:
        return PublicStatus(available=False, state="operational", message="", affected=[])
    try:
        doc, _ = await store.read()
    except StatusUnreadable:
        return PublicStatus(
            available=True, state=None, message="", affected=[], problem="unreadable"
        )
    except StatusUnreachable:
        return PublicStatus(
            available=True, state=None, message="", affected=[], problem="unreachable"
        )
    return PublicStatus(available=True, **state_of(doc))


class PlanState(BaseModel):
    available: bool
    # Null with no `problem` is a plan nobody has written yet.
    plan: Plan | None = None
    # As for the public status: "unreadable" is a file that is there and is no
    # plan, "unreachable" a Cloud Storage that did not answer.
    problem: Literal["unreadable", "unreachable"] | None = None
    # Whether a press on an answer is kept here: "unknown" is the place for
    # them not answering, when nobody can say which steps were answered.
    answers: Literal["kept", "not_kept", "unknown"] = "not_kept"
    # Each step that waits for the owner, with what a press on it has to send.
    asked: list[Asked] = []


@router.get("/plan", response_model=PlanState)
async def plan(request: Request, operator: CurrentOperator) -> PlanState:
    """The marketing and sales plan, from its private bucket. This deployment
    cannot write it. One that cannot be read is said, never shown as an
    empty plan."""
    store = getattr(request.app.state, "plan_store", None)
    if store is None:
        return PlanState(available=False)
    try:
        found = await store.read()
    except PlanUnreadable as e:
        logger.warning("plan unreadable: %s", e)
        return PlanState(available=True, problem="unreadable")
    except PlanUnreachable:
        return PlanState(available=True, problem="unreachable")
    answers = getattr(request.app.state, "plan_answers", None)
    if found is None or answers is None:
        return PlanState(available=True, plan=found)
    try:
        given, _ = await answers.read()
    except PlanAnswersUnreachable:
        return PlanState(available=True, plan=found, answers="unknown")
    return PlanState(
        available=True, plan=found, answers="kept", asked=asked(found, given, today_utc())
    )


@router.get("/erasure-requests", response_model=list[ErasureRequestState])
async def erasure_requests(
    operator: CurrentOperator, reads: OperatorReadsDep
) -> list[ErasureRequestState]:
    """The erasure request log: when each mail arrived and where it stands.
    A reference and an id, never an address."""
    return await reads.erasure_requests()


@router.get("/abuse", response_model=AbuseReport)
async def abuse(operator: CurrentOperator, reads: OperatorReadsDep) -> AbuseReport:
    """Outliers rather than guessed thresholds: who is far from the median on
    the axes a hostile account shows on."""
    return await reads.abuse()


@router.get("/capacity", response_model=CapacityReport)
async def capacity(operator: CurrentOperator, reads: OperatorReadsDep) -> CapacityReport:
    """What the platform will cost: documents and storage per collection, the
    database's size a day as the job runner kept it and its pace, its
    connections, and the coach's cost by day and model with the cache-hit
    ratio's inputs. Latency and error rates are Cloud Monitoring's — link,
    don't rebuild."""
    return await reads.capacity()


@router.get("/audit")
async def audit_log(
    operator: CurrentOperator,
    reads: OperatorReadsDep,
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[dict]:
    """The operator's own audit: every command the runner executed."""
    return await reads.audit_log(limit)


class CommandRequest(BaseModel):
    args: dict = Field(default_factory=dict)
    # What the operator typed back — the account's email (or its id,
    # where another answers to that email), the organisation's
    # name — compared by the runner against the subject, never stored.
    confirmation: str | None = None


class PreviewRequest(BaseModel):
    args: dict = Field(default_factory=dict)


@router.post("/commands/{name}/preview", response_model=CommandPreview)
async def preview(name: str, body: PreviewRequest, ctx: CommandContextDep) -> CommandPreview:
    """What the command would do, before it does any of it.

    A POST because it carries the same arguments the act does, an account's
    id among them, and because the operator's credential is IAP's cookie:
    every state-changing shape is a POST with an Origin the app checks, and
    this one is shaped like the act it previews. It writes nothing, queues
    nothing, and takes the same role — a `viewer` gets the same 403 here as
    on the act, because a preview it could read would be a way to probe
    whether an id exists."""
    return await preview_command(ctx, name, body.args)


@router.post("/commands/{name}")
async def run(name: str, body: CommandRequest, ctx: CommandContextDep) -> dict:
    """The one path a mutation takes (docs/backoffice.md § Commands are
    objects): role, confirmation, describe, execute, audit — so nothing is
    unaudited and no rule lives in a handler. Answers the audit entry, and
    the job when one was queued."""
    return await run_command(ctx, name, body.args, body.confirmation)


@router.get("/jobs")
async def jobs(
    operator: CurrentOperator,
    reads: OperatorReadsDep,
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[dict]:
    """The job queue: the irreversible work waiting out its window."""
    return await reads.jobs(limit)
