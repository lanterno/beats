"""What an assistant asks the person to approve: a past session, days off, a
week's plan (docs/mcp.md).

These change figures the person is paid or judged by, so an assistant writes
none of them. It asks, and the person's approval in the app is what writes,
through the services the app's own routes call. Text an assistant read can make
it ask; nothing but a signed-in person can approve.

A request is checked by the rules the write will meet both when it is asked
and when it is approved. The first is so that the assistant hears a refusal at
once and the person is not shown what cannot work; the second is the one that
counts.
"""

import hashlib
import logging
from collections.abc import Awaitable, Callable, Collection
from datetime import UTC, datetime, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo

from beats.domain.assistant_changes import write_down
from beats.domain.contract_service import ContractService
from beats.domain.contracts import within_contract
from beats.domain.exceptions import (
    AssistantRequestDecided,
    AssistantRequestExpired,
    AssistantRequestNotFound,
    AssistantRequestPartlyWritten,
    DayOffAlreadyMarked,
    DayOffOutsideContract,
    TooManyAssistantRequests,
)
from beats.domain.models import (
    ASSISTANT_REQUEST_HOURS,
    Absence,
    AssistantChange,
    AssistantRequest,
    Beat,
    ChangeAsked,
    DaysOffToMark,
    McpToken,
    PlanTarget,
    PlanToSet,
    SessionToLog,
    WeeklyPlan,
)
from beats.domain.ports import (
    AssistantRequestStore,
    ChangeRecorder,
    ProjectReader,
    WeeklyPlanStore,
)
from beats.domain.services import BeatService

logger = logging.getLogger(__name__)

REQUESTS_WAITING = 20
"""What an account has waiting at once, its assistants together: more than a
person would read through, and a loop's doing."""


class AskedChanges:
    """Checks and writes what was asked for, as the person, over the projects
    the services it is given can find (`coach/reach.py`)."""

    def __init__(
        self,
        projects: ProjectReader,
        beats: BeatService,
        contracts: ContractService,
        plans: WeeklyPlanStore,
    ) -> None:
        self._projects = projects
        self._beats = beats
        self._contracts = contracts
        self._plans = plans

    async def check(self, change: ChangeAsked) -> None:
        """Raise what writing it would, and write nothing."""
        match change:
            case SessionToLog():
                await self._beats.check_new(_session(change))
            case DaysOffToMark():
                await self._check_days_off(change)
            case PlanToSet():
                for target in change.targets:
                    await self._projects.get_by_id(target.project_id)

    async def write(self, change: ChangeAsked, written: list[str]) -> None:
        """Write it, if `check` lets it, adding the id of each thing written to
        `written` as it is, so that a failure part of the way says how far it
        got."""
        await self.check(change)
        match change:
            case SessionToLog():
                beat = await self._beats.create_beat(_session(change))
                written.append(beat.id or "")
            case DaysOffToMark():
                for day in change.days:
                    absence = await self._contracts.record_absence(
                        Absence(
                            project_id=change.project_id,
                            date=day,
                            type=change.type,
                            half_day=change.half_day,
                        )
                    )
                    written.append(absence.id or "")
            case PlanToSet():
                plan = await self._plans.get_by_week(change.week_of)
                saved = await self._plans.upsert(
                    with_targets(plan or WeeklyPlan(week_of=change.week_of), change.targets)
                )
                written.append(saved.id or "")

    async def _check_days_off(self, change: DaysOffToMark) -> None:
        project = await self._contracts.check_absences(change.project_id, change.days)
        contract = project.contract
        if contract is not None:
            for day in change.days:
                if not within_contract(contract, day):
                    raise DayOffOutsideContract(day)
        there = await self._contracts.list_absences(
            change.project_id, change.start, change.end, ZoneInfo("UTC")
        )
        if taken := {absence.date for absence in there} & {*change.days}:
            raise DayOffAlreadyMarked(min(taken))


def _session(change: SessionToLog) -> Beat:
    return Beat(project_id=change.project_id, start=change.start, end=change.end)


def with_targets(plan: WeeklyPlan, targets: Collection[PlanTarget]) -> WeeklyPlan:
    """The plan with these targets set, and every other as it was."""
    hours = {target.project_id: target.hours for target in targets}
    budgets = [
        {**b, "planned_hours": hours[b["project_id"]]} if b.get("project_id") in hours else b
        for b in plan.budgets
    ]
    planned = {b.get("project_id") for b in plan.budgets}
    added = [
        {"project_id": project_id, "planned_hours": planned_hours}
        for project_id, planned_hours in hours.items()
        if project_id not in planned
    ]
    return plan.model_copy(update={"budgets": [*budgets, *added]})


class Asked(NamedTuple):
    request: AssistantRequest
    made: bool
    """False when it was there already, whatever became of it."""


class AssistantRequests:
    """One person's requests: asked by their assistants, decided by them.

    `tokens` are the account's tokens that still work, and a request whose
    token is not among them is neither listed nor approved: revoking an
    assistant is also a no to what it asked for. `changes_within` gives the
    `AskedChanges` of a token's projects, the same when it asks and when the
    person approves, so a project that left its reach since is refused."""

    def __init__(
        self,
        requests: AssistantRequestStore,
        tokens: Callable[[], Awaitable[list[McpToken]]],
        changes_within: Callable[[list[str] | None], Awaitable[AskedChanges]],
        record: ChangeRecorder,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._requests = requests
        self._tokens = tokens
        self._changes_within = changes_within
        self._record = record
        self._now = now

    async def ask(
        self,
        change: ChangeAsked,
        *,
        token_id: str,
        assistant: str,
        again: bool = False,
        named: str | None = None,
    ) -> Asked:
        """Ask for `change`, or find the same one this token asked for: still
        waiting, or decided, for as long as it is kept. A decided one is never
        asked anew for being sent again, or what was approved would be written
        twice: that takes `again`, the person's word that they want it asked
        once more. `named` is the id a client was given to come back with, and
        finds its request whatever `again` says; one that is not this token's,
        or not for this change, is no help and no harm."""
        now = self._now()
        if named and (before := await self._requests.get(named)):
            same = before.token_id == token_id and before.change.terms() == change.terms()
            if same and not before.has_expired(now):
                return Asked(before, made=False)
        before = await self._asked_before(token_id, change)
        if standing := _standing(before, again, now):
            return Asked(standing, made=False)
        tokens = {token.id: token for token in await self._tokens()}
        # One revoked since it called reaches nothing: an empty list, not None.
        token = tokens.get(token_id)
        within = token.project_ids if token else []
        await (await self._changes_within(within)).check(change)
        waiting = [r for r in await self._requests.pending(now) if r.token_id in tokens]
        if len(waiting) >= REQUESTS_WAITING:
            raise TooManyAssistantRequests(len(waiting))
        request = AssistantRequest(
            id=_id_for(token_id, change, before[0] if before else None),
            token_id=token_id,
            assistant=assistant,
            client_domain=token.client_domain if token else None,
            change=change,
            at=now,
            expires_at=now + timedelta(hours=ASSISTANT_REQUEST_HOURS),
        )
        if made := await self._requests.create(request):
            return Asked(made, made=True)
        # Sent twice at once: the other call wrote it since the look above.
        before = await self._asked_before(token_id, change)
        return Asked(_standing(before, again, now) or request, made=False)

    async def pending(self) -> list[AssistantRequest]:
        """What waits for the person, newest first."""
        tokens = {token.id for token in await self._tokens()}
        return [r for r in await self._requests.pending(self._now()) if r.token_id in tokens]

    async def get(self, request_id: str) -> AssistantRequest:
        """One, in whatever state, while it is kept."""
        request = await self._requests.get(request_id)
        if request is None:
            raise AssistantRequestNotFound()
        if request.state == "pending":
            await self._token_of(request)
        return request

    async def decline(self, request_id: str) -> AssistantRequest:
        """No. Nothing is written, not even to the record."""
        await self._waiting(request_id)
        return await self._decided(request_id, approved=False)

    async def approve(self, request_id: str) -> AssistantRequest:
        """Yes: write it. The request is taken before anything is written, so
        of two approvals at once one writes and the other is told it was
        decided. Refused by the service, it waits again as it did: a month that
        was approved meanwhile can be reopened."""
        token = await self._token_of(await self._waiting(request_id))
        request = await self._decided(request_id, approved=True)
        written: list[str] = []
        failed = False
        try:
            changes = await self._changes_within(token.project_ids)
            await changes.write(request.change, written)
        except Exception:
            if not written:
                await self._requests.reopen(request_id)
                raise
            logger.exception("an approved request was written in part: %s", request_id)
            failed = True
        await self._requests.wrote(request_id, written)
        for change in _recorded(request, written):
            await write_down(self._record, change)
        if failed and isinstance(request.change, DaysOffToMark):
            days = request.change.days
            raise AssistantRequestPartlyWritten(days[: len(written)], len(days))
        return request.model_copy(update={"written": written})

    async def _waiting(self, request_id: str) -> AssistantRequest:
        request = await self.get(request_id)
        if request.state != "pending":
            raise AssistantRequestDecided()
        if request.has_expired(self._now()):
            raise AssistantRequestExpired()
        return request

    async def _decided(self, request_id: str, *, approved: bool) -> AssistantRequest:
        state = "approved" if approved else "declined"
        decided = await self._requests.decide(request_id, state, self._now())
        if decided is None:
            # Another tab, or the day ran out, since the look before.
            await self._waiting(request_id)
            raise AssistantRequestDecided()
        return decided

    async def _token_of(self, request: AssistantRequest) -> McpToken:
        for token in await self._tokens():
            if token.id == request.token_id:
                return token
        raise AssistantRequestNotFound()

    async def _asked_before(self, token_id: str, change: ChangeAsked) -> list[AssistantRequest]:
        """Every time this token asked for `change`, newest first."""
        terms = change.terms()
        return [r for r in await self._requests.of_token(token_id) if r.change.terms() == terms]


def _standing(
    before: list[AssistantRequest], again: bool, now: datetime
) -> AssistantRequest | None:
    """The one that answers for the same request sent now. With `again`, only
    one that still waits."""
    return next(
        (r for r in before if not r.has_expired(now) and not (again and r.state != "pending")),
        None,
    )


def _recorded(request: AssistantRequest, written: list[str]) -> list[AssistantChange]:
    """The approved request as the person's record has it: one change, and for a
    plan one for each project it named."""
    change = request.change
    beat_id = written[0] if isinstance(change, SessionToLog) else None
    on = (
        [target.project_id for target in change.targets]
        if isinstance(change, PlanToSet)
        else [change.project_id]
    )
    return [
        AssistantChange(
            token_id=request.token_id,
            assistant=request.assistant,
            client_domain=request.client_domain,
            action=change.kind,
            project_id=project_id,
            beat_id=beat_id,
        )
        for project_id in on
    ]


def _id_for(token_id: str, change: ChangeAsked, last: AssistantRequest | None) -> str:
    """One id for the next request after `last`, the latest for the same
    change, so that two calls at the same moment, neither of which can see the
    other's, meet at the collection's own unique index. `token_id` keeps two
    accounts' apart."""
    said = repr((token_id, change.terms(), last and last.id))
    return hashlib.sha256(said.encode()).hexdigest()[:24]
