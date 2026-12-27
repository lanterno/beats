"""Bringing the hours of another time tracker along (docs/time-import.md).

The file is sent to be shown what is in it, again with each answer to what it leaves open,
and once more with what the person chose, and is kept nowhere in between.
"""

import asyncio
import logging
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import UTC, date, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ValidationError

from beats.api.dependencies import (
    BeatRepoDep,
    BillingServiceDep,
    CurrentUserId,
    ProjectRepoDep,
    ProjectServiceDep,
    RequiredTimezoneDep,
)
from beats.api.rate_limits import account_key
from beats.api.routers.auth import limiter
from beats.api.routers.export import limit_imports, refuse_paused_imports
from beats.domain.billing_service import BillingService, ClientRecord
from beats.domain.currencies import check_currency
from beats.domain.models import (
    Beat,
    BillableOverride,
    BillingTerm,
    Client,
    Project,
    ProjectKind,
)
from beats.domain.time_import import (
    MAX_BYTES,
    Entry,
    Export,
    NotATimeExport,
    ProjectKey,
    client_id,
    project_id,
    read_export,
    session_id,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/time-import", tags=["export"], dependencies=[Depends(refuse_paused_imports)]
)

_AT_ONCE = 1000
# How often an imported project can be handed to an organisation and imported anew.
_CONNECTED_AT_MOST = 10


class TimeImportReading(BaseModel):
    """What the person said of the file, where it had to be asked."""

    # Whose rows, by the name the file has.
    person: str | None = None
    # Whether 03/04 is in April.
    day_first: bool | None = None


Destination = Literal["existing", "freelance", "side_project", "day_job", "leave_out"]


_BROUGHT = {"existing", "freelance", "side_project", "day_job"}


class TimeImportChoices(TimeImportReading):
    # Where each project of the file goes, by the preview's `key`. One that isn't
    # named is left out.
    projects: dict[str, Destination]
    # With a currency, each new freelance project is billed to its client from this
    # month on, who is made if there is none of that name.
    currency: str | None = None


class TimeImportPerson(BaseModel):
    name: str
    entries: int


class TimeImportTarget(BaseModel):
    id: str
    name: str
    # Made by an earlier import: its sessions go on there, or nowhere.
    imported: bool
    # And for a client, who isn't billed for it: sent as `freelance`, a currency bills it.
    unbilled: bool


class TimeImportProject(BaseModel):
    key: str
    client: str | None
    name: str
    sessions: int
    hours: float
    # How many of them the account has from an earlier import.
    already: int
    # The project of the account it was imported to before, or of the same name.
    existing: TimeImportTarget | None


class TimeImportPreview(BaseModel):
    # Everybody in the file; with more than one and no `person`, whose rows is asked
    # before anything else is read.
    people: list[TimeImportPerson]
    person: str | None
    # A date that could be read two ways, which `day_first` settles.
    unclear_date: str | None
    # How many sessions the file gives hours and no time of day, so the times are made up.
    without_times: int
    sessions: int
    hours: float
    first_day: date | None
    last_day: date | None
    # How many of them the account has from an earlier import.
    already: int
    # Rows without a length or a name, still running, in the future, a break, or not readable.
    left_out: int
    projects: list[TimeImportProject]


class TimeImportResult(BaseModel):
    sessions: int
    already: int
    projects: int
    clients: int


async def _read(file: UploadFile, said: TimeImportReading, tz: ZoneInfo) -> Export:
    raw = await file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise NotATimeExport("This file is over 20 MB. Export it a year at a time.")
    return await asyncio.to_thread(
        read_export,
        raw,
        now=datetime.now(UTC),
        tz=tz,
        person=said.person,
        day_first=said.day_first,
    )


def _said[T: BaseModel](model: type[T], sent: str) -> T:
    try:
        return model.model_validate_json(sent)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_url=False)) from None


async def _own_projects(repo: ProjectRepoDep) -> list[Project]:
    """Those an import may write to, the ones in use first. Never an organisation's:
    its record is not a file's to fill."""
    every = await repo.list(archived=False) + await repo.list(archived=True)
    return [p for p in every if p.organisation is None]


class _Own:
    """The projects of the account an import may write to, for the ones in a file."""

    def __init__(
        self,
        user_id: str,
        projects: list[Project],
        billed_to: dict[str, str],
        keys: Iterable[ProjectKey],
    ) -> None:
        self.user_id = user_id
        self.billed_to = billed_to
        self._called = Counter(key.project.casefold() for key in keys)
        self.by_id = {p.id: p for p in projects if p.id is not None}
        self.by_name: dict[str, Project] = {}
        for project in projects:
            self.by_name.setdefault(project.name.strip().casefold(), project)
        # What an earlier import made for each, whatever it is called by now.
        self.imported = {
            key: self.by_id[found]
            for key in keys
            if (found := next((i for i in self.ids(key) if i in self.by_id), None))
        }
        self._made = {project.id for project in self.imported.values()}

    def ids(self, key: ProjectKey) -> list[str]:
        return [project_id(self.user_id, key, nth) for nth in range(_CONNECTED_AT_MOST)]

    def named(self, key: ProjectKey) -> Project | None:
        """The one of that name, unless it is another client's, who can have a "Website" too,
        or could be either of two clients' in the file."""
        if self._called[key.project.casefold()] > 1:
            return None
        there = self.by_name.get(key.project.casefold())
        if there is None or there.id is None or there.id in self._made:
            return None
        client = self.billed_to.get(there.id)
        theirs = client and key.client and client.casefold() != key.client.casefold()
        return None if theirs else there

    def unbilled(self, key: ProjectKey) -> bool:
        """Whether an earlier import made it for a client who isn't billed for it."""
        there = self.imported.get(key)
        return (
            there is not None
            and there.kind is ProjectKind.FREELANCE
            and bool(key.client)
            and there.id not in self.billed_to
        )


async def _own(
    user_id: str, repo: ProjectRepoDep, billing: BillingService, keys: Iterable[ProjectKey]
) -> _Own:
    names = {r.client.id: r.client.name for r in await _every_client(billing)}
    billed_to = {
        b.billing.project_id: names.get(b.billing.client_id, "")
        for b in await billing.list_project_billings()
    }
    return _Own(user_id, await _own_projects(repo), billed_to, keys)


async def _every_client(billing: BillingService) -> list[ClientRecord]:
    """The archived ones first, so that by name one in use wins."""
    return await billing.list_clients(archived=True) + await billing.list_clients()


async def _held(beats: BeatRepoDep, ids: list[str]) -> set[str]:
    held: set[str] = set()
    for i in range(0, len(ids), _AT_ONCE):
        held |= await beats.held(ids[i : i + _AT_ONCE])
    return held


@router.post("/preview", response_model=TimeImportPreview)
@limiter.limit("30/minute", key_func=account_key)
async def preview_time_import(
    request: Request,
    file: UploadFile,
    user_id: CurrentUserId,
    project_repo: ProjectRepoDep,
    billing_service: BillingServiceDep,
    beat_repo: BeatRepoDep,
    tz: RequiredTimezoneDep,
    reading: Annotated[str, Form(description="`TimeImportReading`, as JSON")] = "{}",
) -> TimeImportPreview:
    """What a CSV file of time entries from Clockify, Harvest, Toggl Track or another
    tracker holds, its times read in `tz`. Writes nothing. 422 `NOT_A_TIME_EXPORT` says
    why a file can't be read."""
    export = await _read(file, _said(TimeImportReading, reading), tz)
    ids = {id(e): session_id(user_id, e) for e in export.entries}
    held = await _held(beat_repo, list(ids.values()))
    of: dict[ProjectKey, list[Entry]] = defaultdict(list)
    for entry in export.entries:
        of[entry.project].append(entry)
    own = await _own(user_id, project_repo, billing_service, of)
    days = [entry.begins.date() for entry in export.entries]
    projects = []
    for key, entries in sorted(of.items(), key=lambda kv: -len(kv[1])):
        there = own.imported.get(key) or own.named(key)
        projects.append(
            TimeImportProject(
                key=key.id,
                client=key.client or None,
                name=key.project,
                sessions=len(entries),
                hours=_hours(entries),
                already=sum(ids[id(e)] in held for e in entries),
                existing=TimeImportTarget(
                    id=there.id,
                    name=there.name,
                    imported=key in own.imported,
                    unbilled=own.unbilled(key),
                )
                if there is not None and there.id is not None
                else None,
            )
        )
    return TimeImportPreview(
        people=[TimeImportPerson(name=name, entries=n) for name, n in export.people],
        person=export.person,
        unclear_date=export.unclear_date,
        without_times=export.without_times,
        sessions=len(export.entries),
        hours=_hours(export.entries),
        first_day=min(days, default=None),
        last_day=max(days, default=None),
        already=len(held),
        left_out=export.left_out,
        projects=projects,
    )


def _hours(entries: list[Entry]) -> float:
    return round(sum(e.length.total_seconds() for e in entries) / 3600, 2)


@router.post("", response_model=TimeImportResult)
@limit_imports()
async def import_time(
    request: Request,
    file: UploadFile,
    choices: Annotated[str, Form(description="`TimeImportChoices`, as JSON")],
    user_id: CurrentUserId,
    project_repo: ProjectRepoDep,
    project_service: ProjectServiceDep,
    billing_service: BillingServiceDep,
    beat_repo: BeatRepoDep,
    tz: RequiredTimezoneDep,
) -> TimeImportResult:
    """Write that file's sessions, each to the project chosen for its own. Safe to repeat:
    a session or a project an earlier import made is found by its id and left as it is,
    so a try that broke off is finished by the next. What the account can't hold is
    refused before the first write."""
    chosen = _said(TimeImportChoices, choices)
    if chosen.currency is not None:
        check_currency(chosen.currency)
    export = await _read(file, chosen, tz)
    # How big, and never what is in it, as for a backup (`routers/export.py`).
    logger.info("IMPORT_RECEIVED bytes=%d account=%s", file.size or 0, account_key(request) or "-")
    entries = [e for e in export.entries if chosen.projects.get(e.project.id) in _BROUGHT]
    ids = {id(e): session_id(user_id, e) for e in entries}
    held = await _held(beat_repo, list(ids.values()))
    own = await _own(user_id, project_repo, billing_service, {e.project for e in export.entries})
    names = Counter(key.project.casefold() for key in {e.project for e in export.entries})

    goes_to: dict[ProjectKey, str] = {}
    new: dict[ProjectKey, ProjectKind] = {}
    to_bill: list[ProjectKey] = []
    # One whose sessions are all here needs no project, wherever they are by now.
    for key in dict.fromkeys(e.project for e in entries if ids[id(e)] not in held):
        to = chosen.projects[key.id]
        imported = own.imported.get(key)
        there = imported or (own.named(key) if to == "existing" else None)
        if there is not None and there.id is not None:
            goes_to[key] = there.id
        else:
            # The project it was to go to may be gone since the preview.
            new[key] = ProjectKind.SIDE_PROJECT if to == "existing" else ProjectKind(to)
        # One that a try which broke off has made is still to be billed.
        if to == "freelance" and (imported is None or own.unbilled(key)):
            to_bill.append(key)
    # And one whose sessions all came before anybody chose a currency.
    for key in {e.project for e in entries} - goes_to.keys() - new.keys():
        if chosen.projects[key.id] == "freelance" and own.unbilled(key):
            goes_to[key] = own.imported[key].id or ""
            to_bill.append(key)

    # An organisation's by now, or a member's who is gone from it, is not to be written over.
    taken = await project_repo.ids_held_elsewhere(i for key in new for i in own.ids(key))
    projects = []
    for key, kind in new.items():
        goes_to[key] = next(i for i in own.ids(key) if i not in taken)
        # Two clients can each have a "Website".
        name = key.project.casefold()
        both = key.client and (names[name] > 1 or name in own.by_name)
        name = f"{key.client}: {key.project}" if both else key.project
        projects.append(Project(id=goes_to[key], name=name, kind=kind))
    await project_service.check_room(projects)
    for project in projects:
        await project_service.restore_project(project)
    # A file with no billable row says that nobody ever set the flag, and not that nothing is.
    flagged = any(e.billable for e in export.entries)
    clients = 0
    billed_now: set[str] = set()
    if chosen.currency is not None:
        bills = {goes_to[key]: key.client for key in to_bill if key.client}
        # One that every row says is not billable is not billed for what comes either.
        billable = {goes_to.get(e.project) for e in export.entries if e.billable or not flagged}
        clients = await _bill(billing_service, user_id, bills, billable, chosen.currency, tz)
        billed_now = set(bills)

    freelance = {p.id for p in own.by_id.values() if p.kind is ProjectKind.FREELANCE}
    freelance |= {p.id for p in projects if p.kind is ProjectKind.FREELANCE}
    beats = []
    for entry in entries:
        beat_id, target = ids[id(entry)], goes_to.get(entry.project)
        if target is None or (beat_id in held and target not in billed_now):
            continue
        # Whether or not its day is billed: it may be yet. Before its session, so that a try
        # which breaks off between the two leaves nothing billed that isn't to be.
        if flagged and not entry.billable and target in freelance:
            await billing_service.restore_override(
                BillableOverride(beat_id=beat_id, billable=False)
            )
        if beat_id in held:
            continue
        start, end = entry.instants(tz)
        beats.append(
            Beat(
                id=beat_id,
                project_id=target,
                start=start,
                end=end,
                note=entry.note,
                tags=list(entry.tags),
            )
        )
    sessions = 0
    for i in range(0, len(beats), _AT_ONCE):
        sessions += await beat_repo.add_missing(beats[i : i + _AT_ONCE])
    return TimeImportResult(
        sessions=sessions,
        already=len(entries) - sessions,
        projects=len(projects),
        clients=clients,
    )


async def _bill(
    service: BillingService,
    user_id: str,
    projects: dict[str, str],
    billable: set[str | None],
    currency: str,
    tz: ZoneInfo,
) -> int:
    """Bill each of these projects to the client named, from this month on: what is over was
    invoiced from where it was tracked. No rate, which the file gives by the entry and the
    person sets once. Answers how many clients were made."""
    month = datetime.now(tz).date().replace(day=1)
    every = [record.client for record in await _every_client(service)]
    by_name = {client.name.casefold(): client for client in every}
    by_id = {client.id: client for client in every}
    made = 0
    for its_id, name in projects.items():
        # By the id it was given here too: it may have been renamed since.
        client = by_name.get(name.casefold()) or by_id.get(client_id(user_id, name))
        if client is None:
            client = Client(id=client_id(user_id, name), name=name, currency=currency)
            await service.restore_client(client)
            made += 1
        assert client.id is not None
        if client.archived:
            client = (await service.set_archived(client.id, False)).client
        by_name[name.casefold()] = client
        assert client.id is not None
        await service.set_project_billing(
            its_id,
            client.id,
            [BillingTerm(effective_from=month, billable=its_id in billable)],
            rewrite_past=False,
            tz=tz,
        )
    return made
