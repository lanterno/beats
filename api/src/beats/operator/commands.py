"""The operator's commands — small objects, so the audit can't be forgotten.

An audit each handler must remember to write will be missing from the one
action anybody cares about, so a mutation is never a function call in a
route: it is one of these, executed only by the runner
(docs/backoffice.md § Commands). **No rule lives here.**
Each command resolves ids, declares its confirmation, describes its subject
before and after, and delegates to whatever already owns the rule — the
account service, the device repository, the organisation service's operator
twins. A guard written here would disagree with the one the member-facing
route enforces.

A command with a `window` is destructive and enqueues instead of executing
(the job runner); every command today needs the `operator` role — a
`viewer` runs none.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field, ValidationError, model_validator
from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.accounts import ERASURE_WINDOW_DAYS, AccountNotFound, AccountService
from beats.domain.exceptions import DomainException
from beats.domain.models import AccountLimits, SuspensionKind
from beats.domain.organisations import OrganisationService
from beats.infrastructure.account_addresses import find_accounts
from beats.infrastructure.operator_store import MongoPlatformControlsStore
from beats.infrastructure.repositories import (
    MCP_TOKEN_DATE_FIELDS,
    MongoDeviceRegistrationRepository,
    mcp_token_works,
)
from beats.operator.deploy_freeze import DeployFreeze, Freeze, FreezeUnavailable
from beats.operator.erasure_requests import CloseErasureRequest, LogErasureRequest
from beats.operator.ids import DocumentId
from beats.operator.organisation_commands import (
    BeginClosing,
    CancelClosing,
    DeleteOrganisation,
    GrantOwner,
    organisation_name,
)
from beats.operator.plan import PlanStore
from beats.operator.plan_answers import AnswerPlanStep, PlanAnswers
from beats.operator.settings import OperatorIdentity
from beats.operator.status_page import (
    MESSAGE_MAX,
    Part,
    State,
    StatusStore,
    StatusUnavailable,
    publish,
    state_of,
)
from beats.platform_controls import LIMITS, MAX_PAUSE, ControlName, control_from_doc


@dataclass
class CommandContext:
    operator: OperatorIdentity
    db: AsyncDatabase
    accounts: AccountService
    organisations: OrganisationService
    devices: MongoDeviceRegistrationRepository
    # The deploy freeze's flag (operator/deploy_freeze.py); None where no
    # bucket is configured — the job runner, a local run.
    freeze: DeployFreeze | None = None
    # The public status file (operator/status_page.py); None with no bucket.
    status: StatusStore | None = None
    # The marketing plan and the answers to it (operator/plan_answers.py).
    plan: PlanStore | None = None
    plan_answers: PlanAnswers | None = None


class OperatorCommand(Protocol):
    name: str
    subject_kind: str
    # None: execute inline. Else: enqueue, run after the window.
    window: timedelta | None
    args_model: type[BaseModel]

    def subject_id(self, args: Any) -> str: ...
    async def confirmation(self, ctx: CommandContext, args: Any) -> str | None: ...
    async def describe(self, ctx: CommandContext, args: Any) -> dict[str, Any]: ...
    async def execute(self, ctx: CommandContext, args: Any) -> dict[str, Any]: ...
    # What queueing itself does, for a windowed command: an erasure suspends
    # the account the moment it is queued, so the window is visible to the
    # person whose address may have been impersonated.
    async def on_queued(self, ctx: CommandContext, args: Any) -> None: ...


class InvalidCommandArgs(DomainException):
    """The arguments do not hold — a box left empty, a value of the wrong
    shape, an id that names nothing. 422, with each failing argument in the
    envelope's `fields` (`{path, message, type}`, as api/errors.py builds them
    for the public API), so the review can say which box is wrong rather than
    fail as a whole. Raised by the runner's parse and by a command's
    `describe()` when an argument names nothing."""

    status_code = 422
    code = "INVALID_COMMAND_ARGS"

    def __init__(self, fields: list[dict[str, str]]):
        self.fields = fields
        super().__init__(
            "; ".join(f"{f['path']}: {f['message']}" if f["path"] else f["message"] for f in fields)
        )

    @classmethod
    def of(cls, error: ValidationError) -> InvalidCommandArgs:
        # Pydantic prefixes a validator's own sentence with its kind.
        return cls(
            [
                {
                    "path": ".".join(str(p) for p in e["loc"]),
                    "message": e["msg"].removeprefix("Value error, "),
                    "type": e["type"],
                }
                for e in error.errors()
            ]
        )


# ── accounts ─────────────────────────────────────────────────────────


class AccountArgs(BaseModel):
    user_id: DocumentId


class SuspendArgs(AccountArgs):
    # Erasure suspensions belong to the erasure job, never to this command:
    # the erasure wording falsely promises a deletion date, and job.cancel
    # lifts only that kind. Literal, so "erasure" is refused at validation.
    kind: Literal[SuspensionKind.ABUSE, SuspensionKind.OTHER] = SuspensionKind.ABUSE
    reason: str = Field(min_length=1, max_length=2000)


async def _account_named(ctx: CommandContext, user_id: str) -> str:
    """The typed confirmation for an account command: its address, or its id
    where another account answers to that address too and typing it would say
    nothing of which is meant. Compared, never stored: operator_audit holds
    ids, and the audit outlives the account.
    A subject that doesn't resolve is a refusal here, at queue time — never
    a waived confirmation: the check's whole purpose is proving the operator
    is acting on the thing they think they are, and a mistyped id is the
    case it exists for."""
    user = await ctx.accounts.find(user_id)
    if user is None:
        raise AccountNotFound()
    matches = await find_accounts(ctx.db, user.email)
    return user.email if len(matches) < 2 else user_id


async def _suspension_state(ctx: CommandContext, user_id: str) -> dict[str, Any]:
    user = await ctx.accounts.find(user_id)
    if user is None:
        return {"exists": False}
    return {
        "suspended": user.suspended,
        "suspended_kind": user.suspended_kind.value if user.suspended_kind else None,
        "sessions_valid_after": user.sessions_valid_after.isoformat()
        if user.sessions_valid_after
        else None,
    }


class _AccountCommand:
    subject_kind = "account"
    window: timedelta | None = None
    args_model: type[BaseModel] = AccountArgs

    def subject_id(self, args: Any) -> str:
        return args.user_id

    async def confirmation(self, ctx: CommandContext, args: Any) -> str | None:
        return None

    async def describe(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        return await _suspension_state(ctx, args.user_id)

    async def execute(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        raise NotImplementedError

    async def on_queued(self, ctx: CommandContext, args: Any) -> None:
        return None


class SuspendAccount(_AccountCommand):
    name = "account.suspend"
    args_model = SuspendArgs

    async def confirmation(self, ctx: CommandContext, args: SuspendArgs) -> str | None:
        return await _account_named(ctx, args.user_id)

    async def execute(self, ctx: CommandContext, args: SuspendArgs) -> dict[str, Any]:
        await ctx.accounts.suspend(
            args.user_id, kind=args.kind, reason=args.reason, by=ctx.operator.sub
        )
        return await _suspension_state(ctx, args.user_id)


class ErasureQueued(DomainException):
    """An account with a queued erasure is unsuspended only by cancelling the
    erasure (`job.cancel`, which lifts the suspension itself): unsuspending
    around it would leave the account working normally, showing none of the
    window's warning, and still erased on schedule. A control-plane rule, so
    it lives with the control plane's own state rather than in
    AccountService, which knows nothing of jobs. One that has started can't be
    cancelled either: what it began to delete is gone."""

    status_code = 409
    code = "ERASURE_QUEUED"

    def __init__(self, state: str):
        super().__init__(
            "The erasure of this account has started, so it can't be given back"
            if state == "running"
            else "An erasure is queued for this account; cancel the job instead"
        )


class UnsuspendAccount(_AccountCommand):
    name = "account.unsuspend"

    async def execute(self, ctx: CommandContext, args: AccountArgs) -> dict[str, Any]:
        from beats.infrastructure.operator_jobs import MongoOperatorJobs

        erasure = await MongoOperatorJobs(ctx.db).find_queued("account.erase", args.user_id)
        if erasure is not None:
            raise ErasureQueued(erasure["state"])
        await ctx.accounts.unsuspend(args.user_id)
        return await _suspension_state(ctx, args.user_id)


async def _live_assistant_tokens(ctx: CommandContext, user_id: str) -> int:
    """The account's assistants that still get in, by a token made in Settings
    or by having signed in, and its API keys: one past its idle deadline, or ended by a sign-out
    everywhere, is stored until something meets it, and is no way in."""
    now = datetime.now(UTC)
    user = await ctx.accounts.find(user_id)
    cut = user.assistants_valid_after if user else None
    rows = ctx.db.mcp_tokens.find({"user_id": user_id}, projection=MCP_TOKEN_DATE_FIELDS)
    return sum([1 async for t in rows if mcp_token_works(t, now, cut)])


class SignOutEverywhere(_AccountCommand):
    """The answer to a taken-over account: every session ends and every
    assistant and API key is cut off, whether made in Settings or signed in,
    with no choice to keep them, since one connected by whoever took the
    account would be among them. A cut on the account, never a write to
    `mcp_tokens` or `oauth_tokens`, which the operator's database role does not
    have; the API refuses and deletes what it ended. Devices stay paired;
    `device.revoke` ends one. The preview says how many assistants go."""

    name = "account.sign_out_everywhere"

    async def describe(self, ctx: CommandContext, args: AccountArgs) -> dict[str, Any]:
        return {
            **await _suspension_state(ctx, args.user_id),
            "assistant_tokens": await _live_assistant_tokens(ctx, args.user_id),
        }

    async def execute(self, ctx: CommandContext, args: AccountArgs) -> dict[str, Any]:
        await ctx.accounts.sign_out_everywhere(args.user_id)
        return await self.describe(ctx, args)


class SetLimitsArgs(AccountArgs):
    """`coach_monthly_budget_usd` of 0 is no limit, as `enforce_budget` reads it."""

    coach_monthly_budget_usd: float | None = Field(default=None, ge=0)
    writes_per_minute_beats: int | None = Field(default=None, ge=1)
    writes_per_minute_signals: int | None = Field(default=None, ge=1)
    imports_per_hour: int | None = Field(default=None, ge=1)
    webhooks_disabled: bool = False


async def _limits_state(ctx: CommandContext, user_id: str) -> dict[str, Any]:
    doc = await ctx.db.account_limits.find_one({"user_id": user_id})
    if doc is None:
        return {"overridden": False}
    doc.pop("_id", None)
    doc.pop("user_id", None)
    return {"overridden": True, **doc}


class SetLimits(_AccountCommand):
    """The whole set at once. One that sets nothing clears what was there:
    kept, it would read as an account whose limits are overridden."""

    name = "account.set_limits"
    args_model = SetLimitsArgs

    async def describe(self, ctx: CommandContext, args: SetLimitsArgs) -> dict[str, Any]:
        return await _limits_state(ctx, args.user_id)

    async def execute(self, ctx: CommandContext, args: SetLimitsArgs) -> dict[str, Any]:
        if not args.model_dump(exclude={"user_id"}, exclude_defaults=True):
            await ctx.accounts.clear_limits(args.user_id)
            return await _limits_state(ctx, args.user_id)
        await ctx.accounts.set_limits(
            AccountLimits(
                user_id=args.user_id,
                coach_monthly_budget_usd=args.coach_monthly_budget_usd,
                writes_per_minute_beats=args.writes_per_minute_beats,
                writes_per_minute_signals=args.writes_per_minute_signals,
                imports_per_hour=args.imports_per_hour,
                webhooks_disabled=args.webhooks_disabled,
                set_by=ctx.operator.sub,
            )
        )
        return await _limits_state(ctx, args.user_id)


class ClearLimits(_AccountCommand):
    name = "account.clear_limits"

    async def describe(self, ctx: CommandContext, args: AccountArgs) -> dict[str, Any]:
        return await _limits_state(ctx, args.user_id)

    async def execute(self, ctx: CommandContext, args: AccountArgs) -> dict[str, Any]:
        await ctx.accounts.clear_limits(args.user_id)
        return await _limits_state(ctx, args.user_id)


class RevokeDeviceArgs(AccountArgs):
    device_id: str = Field(min_length=1, max_length=64)


class DeviceNotFound(DomainException):
    status_code = 404
    message = "This account has no device with that id"
    code = "DEVICE_NOT_FOUND"


class RevokeDevice(_AccountCommand):
    """The narrow answer to one broken daemon or one stolen laptop:
    revocation ends one device; sign-out ends sessions; suspension ends
    both. The public API's instances see it when their device-cache entry
    expires (30 seconds) — the operator deployment cannot drop it, and
    doesn't need to."""

    name = "device.revoke"
    args_model = RevokeDeviceArgs

    async def describe(self, ctx: CommandContext, args: RevokeDeviceArgs) -> dict[str, Any]:
        # `revoke` acts only on a device of this account, so another's is
        # nothing to revoke here (None), however it stands.
        reg = await ctx.devices.get_by_device_id(args.device_id)
        if reg is None or reg.user_id != args.user_id:
            return {"device_id": args.device_id, "revoked": None}
        return {"device_id": args.device_id, "revoked": reg.revoked}

    async def execute(self, ctx: CommandContext, args: RevokeDeviceArgs) -> dict[str, Any]:
        """Refused when there was nothing to revoke: a mistyped id answered
        with a success would leave a stolen laptop paired."""
        await ctx.devices.revoke(args.device_id, args.user_id)
        after = await self.describe(ctx, args)
        if after["revoked"] is None:
            raise DeviceNotFound()
        return after


# ── the platform's switches and limits ───────────────────────────────


class ControlArgs(BaseModel):
    """Which control. `network` names one of the sign-up slow-downs that
    each cover one network, by the opaque key the signal showed; without it,
    the control is the one for everyone. Both stand side by side, so each is
    set and cleared on its own. The key travels in this body only: the
    audit's subject is the control's name, and its before and after say
    `one_network`, never which."""

    name: ControlName
    network: str | None = Field(default=None, min_length=8, max_length=64)

    @model_validator(mode="after")
    def _one_network_is_signups(self) -> ControlArgs:
        if self.network is not None and self.name != "signups":
            raise ValueError("only sign-ups are slowed for one network")
        return self


class SetControlArgs(ControlArgs):
    """A pause needs `until` (inside MAX_PAUSE) and a `reason` for the
    operator's own page; a limit needs a `value` and takes neither. `signups`
    may carry a `value` too — a ceiling an hour — and is then slowed rather
    than paused, until `until`. With a `network`, it slows that network
    alone, capped at the next UTC midnight, when the key stops matching. The
    sentence a user sees is fixed text; the reason never reaches them."""

    until: datetime | None = None
    value: int | None = Field(default=None, ge=1)
    reason: str | None = Field(default=None, min_length=1, max_length=2000)

    @model_validator(mode="after")
    def _shape(self) -> SetControlArgs:
        if self.name in LIMITS:
            if self.value is None:
                raise ValueError("a limit needs a value")
            if self.until is not None or self.reason is not None:
                raise ValueError("a limit is a setting: it takes no until and no reason")
            return self
        if self.until is None:
            raise ValueError("a pause needs an until: every pause expires")
        if self.reason is None:
            raise ValueError("a pause needs a reason, for your own record")
        now = datetime.now(UTC)
        until = self.until if self.until.tzinfo else self.until.replace(tzinfo=UTC)
        if until <= now:
            raise ValueError("until is already past")
        if until > now + MAX_PAUSE:
            raise ValueError(f"a pause lasts at most {MAX_PAUSE.days} days; set it again after")
        if self.value is not None and self.name != "signups":
            raise ValueError("only signups can be slowed to a value; the rest pause")
        if self.network is not None:
            if self.name != "signups" or self.value is None:
                raise ValueError("a network is slowed, never blocked: signups with a value")
            midnight = datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=UTC)
            if until > midnight:
                raise ValueError("a network's key changes at UTC midnight; until can be no later")
        self.until = until
        return self


async def _control_state(ctx: CommandContext, args: ControlArgs) -> dict[str, Any]:
    doc = await MongoPlatformControlsStore(ctx.db).get(args.name, args.network)
    if doc is None:
        # Which one is not set: a network's control, cleared, says so, so
        # the audit tells lifting one network from lifting everyone's.
        return {"set": False, **({"one_network": True} if args.network is not None else {})}
    control = control_from_doc(doc)
    return {
        "set": True,
        "in_force": control.in_force(datetime.now(UTC)),
        "until": control.until.isoformat() if control.until else None,
        "value": control.value,
        "set_by": control.set_by,
        # That one network is slowed, never which: this is the audit's before
        # and after, kept four years, and the key is a hash a holder of the
        # secret could recompute for any /24 (docs/backoffice.md § Trust and
        # safety). The key stays on the control, which goes by midnight.
        "one_network": control.network is not None,
    }


class _ControlCommand:
    """Inline, no window, no typed confirmation: a switch is thrown in an
    incident and is reversible by the twin command."""

    subject_kind = "control"
    window: timedelta | None = None
    args_model: type[BaseModel] = ControlArgs

    def subject_id(self, args: Any) -> str:
        return args.name

    async def confirmation(self, ctx: CommandContext, args: Any) -> str | None:
        return None

    async def describe(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        return await _control_state(ctx, args)

    async def execute(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        raise NotImplementedError

    async def on_queued(self, ctx: CommandContext, args: Any) -> None:
        return None


class SetControl(_ControlCommand):
    name = "control.set"
    args_model = SetControlArgs

    async def execute(self, ctx: CommandContext, args: SetControlArgs) -> dict[str, Any]:
        await MongoPlatformControlsStore(ctx.db).set(
            args.name,
            until=args.until,
            value=args.value,
            reason=args.reason,
            set_by=ctx.operator.sub,
            network=args.network,
        )
        return await _control_state(ctx, args)


class ClearControl(_ControlCommand):
    """Lifts one control: the one for everyone, or with `network` that
    network's slow-down alone. Whichever it is not stands."""

    name = "control.clear"

    async def execute(self, ctx: CommandContext, args: ControlArgs) -> dict[str, Any]:
        await MongoPlatformControlsStore(ctx.db).clear(args.name, args.network)
        return await _control_state(ctx, args)


# ── the deploy freeze ────────────────────────────────────────────────


class FreezeArgs(BaseModel):
    """Every freeze ends: `until` is required and capped like a pause."""

    until: datetime
    reason: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def _ends(self) -> FreezeArgs:
        now = datetime.now(UTC)
        until = self.until if self.until.tzinfo else self.until.replace(tzinfo=UTC)
        if until <= now:
            raise ValueError("until is already past")
        if until > now + MAX_PAUSE:
            raise ValueError(f"a freeze lasts at most {MAX_PAUSE.days} days; set it again after")
        self.until = until
        return self


def _freeze_store(ctx: CommandContext) -> DeployFreeze:
    if ctx.freeze is None:
        raise FreezeUnavailable()
    return ctx.freeze


async def _freeze_state(ctx: CommandContext) -> dict[str, Any]:
    flag = await _freeze_store(ctx).get()
    if flag is None or not flag.in_force(datetime.now(UTC)):
        return {"frozen": False}
    return {"frozen": True, "until": flag.until.isoformat(), "set_by": flag.set_by}


class NoArgs(BaseModel):
    """A command whose subject is fixed and that takes nothing else."""


class _DeployCommand:
    subject_kind = "deploy"
    window: timedelta | None = None
    args_model: type[BaseModel] = NoArgs

    def subject_id(self, args: Any) -> str:
        return "api"

    async def confirmation(self, ctx: CommandContext, args: Any) -> str | None:
        return None

    async def describe(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        return await _freeze_state(ctx)

    async def execute(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        raise NotImplementedError

    async def on_queued(self, ctx: CommandContext, args: Any) -> None:
        return None


class FreezeDeploys(_DeployCommand):
    """Holds back the API's builds until `until`: a frozen build skips its
    apply and goes red. The web app ships from its own workflow and is not
    held."""

    name = "deploy.freeze"
    args_model = FreezeArgs

    async def execute(self, ctx: CommandContext, args: FreezeArgs) -> dict[str, Any]:
        await _freeze_store(ctx).set(
            Freeze(
                until=args.until,
                reason=args.reason,
                set_by=ctx.operator.sub,
                set_at=datetime.now(UTC),
            )
        )
        return await _freeze_state(ctx)


class UnfreezeDeploys(_DeployCommand):
    """Lifts the freeze. A build held back does not deploy by itself: re-run
    the newest one."""

    name = "deploy.unfreeze"

    async def execute(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        await _freeze_store(ctx).clear()
        return await _freeze_state(ctx)


# ── telling customers what is happening ─────────────────────────────


def _status_store(ctx: CommandContext) -> StatusStore:
    if ctx.status is None:
        raise StatusUnavailable()
    return ctx.status


class _ReviewedStatusArgs(BaseModel):
    # The file's generation as the review showed it: `describe()` answers it
    # in `before`, and the act sends it back, so the post goes on top of the
    # version the operator read and no other (status_page.publish). Optional
    # here only because the preview is asked before it is known; the act
    # refuses without it.
    generation: int | None = Field(default=None, ge=0)


class PublishStatusArgs(_ReviewedStatusArgs):
    """What goes public, whole. Nothing about a person: no account, no
    organisation, no id, no count of those affected — the operator's words
    are checked by the review, not by code, so the review shows them whole."""

    state: State
    message: str = Field(min_length=1, max_length=MESSAGE_MAX)
    affected: list[Part] = Field(default_factory=list, max_length=6)


class ClearStatusArgs(_ReviewedStatusArgs):
    message: str = Field(
        default="Everything is working again.", min_length=1, max_length=MESSAGE_MAX
    )


class _StatusCommand:
    subject_kind = "status"
    window: timedelta | None = None
    args_model: type[BaseModel] = NoArgs

    def subject_id(self, args: Any) -> str:
        return "public"

    async def confirmation(self, ctx: CommandContext, args: Any) -> str | None:
        return None

    async def describe(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        # The generation goes with what the review shows, for the act to
        # send back (_ReviewedStatusArgs).
        doc, generation = await _status_store(ctx).read()
        return {**state_of(doc), "generation": generation}

    async def execute(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        raise NotImplementedError

    async def on_queued(self, ctx: CommandContext, args: Any) -> None:
        return None


class PublishStatus(_StatusCommand):
    name = "status.publish"
    args_model = PublishStatusArgs

    async def execute(self, ctx: CommandContext, args: PublishStatusArgs) -> dict[str, Any]:
        doc = await publish(
            _status_store(ctx),
            state=args.state,
            message=args.message,
            affected=list(args.affected),
            now=datetime.now(UTC),
            reviewed=args.generation,
        )
        return state_of(doc)


class ClearStatus(_StatusCommand):
    """Back to operational, as a post of its own, so the page says when."""

    name = "status.clear"
    args_model = ClearStatusArgs

    async def execute(self, ctx: CommandContext, args: ClearStatusArgs) -> dict[str, Any]:
        doc = await publish(
            _status_store(ctx),
            state="operational",
            message=args.message,
            affected=[],
            now=datetime.now(UTC),
            reviewed=args.generation,
        )
        return state_of(doc)


# ── the irreversible work: jobs with a window ────────────────────────


class EraseAccount(_AccountCommand):
    """Queued with a 7-day window — the operator's second thoughts and the
    person's. Queueing suspends the account with the erasure's own wording,
    which names the day the window ends, so an account holder whose address
    was impersonated in a deletion mail finds out the moment they next open
    the app. Its rules run when it runs: erase_account tombstones before it
    deletes, so a re-run after a death midway is safe."""

    name = "account.erase"
    window: timedelta | None = timedelta(days=ERASURE_WINDOW_DAYS)

    async def confirmation(self, ctx: CommandContext, args: Any) -> str | None:
        return await _account_named(ctx, args.user_id)

    async def on_queued(self, ctx: CommandContext, args: Any) -> None:
        # Only an account not already suspended: an abuse suspension must
        # keep its kind, or cancelling the erasure (which lifts only the
        # erasure's kind) would open the abuse door. The already-suspended
        # person is refused either way; they just keep the stricter wording.
        user = await ctx.accounts.find(args.user_id)
        if user is not None and user.suspended:
            return
        await ctx.accounts.suspend(
            args.user_id,
            kind=SuspensionKind.ERASURE,
            reason="erasure queued",
            by=ctx.operator.sub,
        )

    async def execute(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        from beats.infrastructure.erasure import erase_account

        report = await erase_account(ctx.db, args.user_id, actor_kind="operator")
        return {
            "deleted": sum(report.deleted.values()),
            "retained": sum(report.retained.values()),
            "requests_closed": report.requests_closed,
        }


class RetentionPurgeArgs(BaseModel):
    # None purges every organisation; the confirmation is then the word
    # "all", typed.
    organisation_id: DocumentId | None = None


class RetentionPurge:
    """Still an act the operator starts, never scheduled (decision 30 —
    PRIVACY.md and the DPA both promise it); now from a page rather than a
    shell, with a day to think."""

    name = "retention.purge"
    subject_kind = "organisation"
    window: timedelta | None = timedelta(days=1)
    args_model: type[BaseModel] = RetentionPurgeArgs

    def subject_id(self, args: Any) -> str:
        return args.organisation_id or "all"

    async def confirmation(self, ctx: CommandContext, args: Any) -> str | None:
        if args.organisation_id is None:
            return "all"
        return await organisation_name(ctx, args.organisation_id)

    async def describe(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        """The dry run, summed: rows past their period that would go, and
        living members' rows that would lose the stamp and stay theirs. An
        organisation with nothing past its period is read, not touched, and
        one in a country whose period is not written down is left alone."""
        from beats.infrastructure.retention import purge_expired_records

        report = await purge_expired_records(
            ctx.db, apply=False, organisation_id=args.organisation_id
        )
        counts = [o.counts for o in report.organisations]
        one = report.organisations[0] if args.organisation_id and report.organisations else None
        return {
            "would_touch_organisations": sum(1 for c in counts if any(c.values())),
            "rows_deleted": sum(n for c in counts for k, n in c.items() if k.endswith("_deleted")),
            "rows_unstamped": sum(
                n for c in counts for k, n in c.items() if k.endswith("_unstamped")
            ),
            "cutoff": one.cutoff.isoformat() if one and not one.left_alone else None,
            "left_alone": sum(1 for o in report.organisations if o.left_alone),
        }

    async def execute(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        from beats.infrastructure.retention import purge_expired_records

        report = await purge_expired_records(
            ctx.db, apply=True, actor_kind="operator", organisation_id=args.organisation_id
        )
        return {
            "purged_organisations": sum(1 for o in report.organisations if any(o.counts.values()))
        }

    async def on_queued(self, ctx: CommandContext, args: Any) -> None:
        return None


class JobNotFound(DomainException):
    status_code = 404
    message = "No queued job with that id"
    code = "JOB_NOT_FOUND"


class JobNotWaiting(DomainException):
    """The window is over, one way or another."""

    status_code = 409
    code = "JOB_NOT_WAITING"

    def __init__(self, state: str):
        super().__init__(
            {
                "running": "This job has started, so it is too late to cancel it",
                "failed": "This job failed and will not run again, so nothing is left to cancel",
                "cancelled": "This job is cancelled already",
            }.get(state, "This job has run, so it is too late to cancel it")
        )


class CancelJobArgs(BaseModel):
    job_id: DocumentId


class CancelJob:
    """Second thoughts inside the window. Cancelling an erasure lifts the
    suspension the queueing placed — and only that kind: a suspension for
    abuse is not lifted by cancelling an erasure."""

    name = "job.cancel"
    subject_kind = "job"
    window: timedelta | None = None
    args_model: type[BaseModel] = CancelJobArgs

    def subject_id(self, args: Any) -> str:
        return args.job_id

    async def confirmation(self, ctx: CommandContext, args: Any) -> str | None:
        return None

    async def describe(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        from beats.infrastructure.operator_jobs import MongoOperatorJobs

        job = await MongoOperatorJobs(ctx.db).get(args.job_id)
        if job is None:
            raise JobNotFound()
        return {
            "command": job["command"],
            "state": job["state"],
            "subject_id": job.get("subject_id"),
            "run_after": job.get("run_after"),
        }

    async def execute(self, ctx: CommandContext, args: Any) -> dict[str, Any]:
        from beats.infrastructure.operator_jobs import MongoOperatorJobs

        jobs = MongoOperatorJobs(ctx.db)
        cancelled = await jobs.cancel(args.job_id)
        if cancelled is None:
            job = await jobs.get(args.job_id)
            if job is None:
                raise JobNotFound()
            raise JobNotWaiting(job["state"])
        if cancelled["command"] == "account.erase":
            user = await ctx.accounts.find(cancelled["subject_id"])
            if user is not None and user.suspended_kind is SuspensionKind.ERASURE:
                await ctx.accounts.unsuspend(cancelled["subject_id"])
        return {"command": cancelled["command"], "state": "cancelled", "cancelled": True}

    async def on_queued(self, ctx: CommandContext, args: Any) -> None:
        return None


# The runner resolves names here and nowhere else: the registry is the one
# list of what an operator can do, so a command absent from it does not
# exist.
COMMANDS: dict[str, OperatorCommand] = {
    command.name: command
    for command in (
        SuspendAccount(),
        UnsuspendAccount(),
        SignOutEverywhere(),
        SetLimits(),
        ClearLimits(),
        RevokeDevice(),
        SetControl(),
        ClearControl(),
        LogErasureRequest(),
        CloseErasureRequest(),
        FreezeDeploys(),
        UnfreezeDeploys(),
        PublishStatus(),
        ClearStatus(),
        AnswerPlanStep(),
        GrantOwner(),
        BeginClosing(),
        CancelClosing(),
        EraseAccount(),
        DeleteOrganisation(),
        RetentionPurge(),
        CancelJob(),
    )
}
