"""Export API router — CSV and JSON data export/import."""

import csv
import hashlib
import io
import json
import logging
from datetime import UTC, datetime
from typing import Annotated, Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import StreamingResponse
from pydantic import AfterValidator, BaseModel, Field, ValidationError

from beats import platform_controls
from beats.api.dependencies import (
    AbsenceRepoDep,
    AdjustmentRepoDep,
    AssistantNoteRepoDep,
    BeatRepoDep,
    BillableOverrideRepoDep,
    BillingBudgetRepoDep,
    BillingServiceDep,
    BiometricRepoDep,
    ClientRepoDep,
    ContractServiceDep,
    CurrentUserId,
    ProjectBillingRepoDep,
    ProjectRepoDep,
    ProjectServiceDep,
    TimezoneDep,
)
from beats.api.errors import error_code
from beats.api.instants import Instant
from beats.api.rate_limits import account_key, imports_limit, imports_off
from beats.api.routers.auth import limiter
from beats.api.schemas import ImportCounts, ImportResponse, ImportSkip
from beats.domain.csv_cells import typed_cell
from beats.domain.exceptions import (
    BeatNotFound,
    DomainException,
    PeriodApproved,
    ProjectNotFound,
    TimerAlreadyRunning,
)
from beats.domain.models import (
    NOTE_NEXT_STEP_LENGTH,
    NOTE_REFERENCE_LENGTH,
    NOTE_REFERENCES,
    NOTE_SUMMARY_LENGTH,
    PERSONAL_FIELDS,
    Absence,
    AssistantNote,
    BalanceAdjustment,
    Beat,
    BillableOverride,
    BillingBudget,
    BillingBudgetScope,
    Client,
    Project,
    ProjectBilling,
)
from beats.domain.services import refuse_locked
from beats.domain.utils import normalize_tz, plain_text
from beats.infrastructure.billing_repositories import ClientRepository
from beats.infrastructure.database import Database
from beats.infrastructure.project_repositories import (
    BeatRepository,
    ProjectRepository,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/export", tags=["export"])


@router.get("/csv/sessions")
async def export_sessions_csv(
    beat_repo: BeatRepoDep,
    project_repo: ProjectRepoDep,
    tz: TimezoneDep,
    project_id: str | None = Query(default=None),
):
    """Export sessions as CSV, each on the day it began in `tz` (default UTC) and
    with its times there."""
    if project_id:
        beats = await beat_repo.list_by_project(project_id)
    else:
        beats = await beat_repo.list_all_completed()

    # Archived too, as in `/full`: a finished day job's sessions are still
    # written, and must not come out under "Unknown".
    projects = await project_repo.list(archived=False) + await project_repo.list(archived=True)
    project_map = {p.id: p.name for p in projects}

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["date", "project", "start", "end", "duration_minutes", "note", "tags"])

    for beat in sorted(beats, key=lambda b: b.start):
        if beat.end is None:
            continue
        start = normalize_tz(beat.start).astimezone(tz)
        end = normalize_tz(beat.end).astimezone(tz)
        writer.writerow(
            [
                start.date().isoformat(),
                typed_cell(project_map.get(beat.project_id, "Unknown")),
                start.isoformat(),
                end.isoformat(),
                # To the hundredth, so that a sum of them agrees with the app's hours.
                f"{beat.duration.total_seconds() / 60:.2f}".rstrip("0").rstrip("."),
                typed_cell(beat.note),
                typed_cell(";".join(beat.tags)),
            ]
        )

    output.seek(0)
    filename = f"beats_sessions_{datetime.now(UTC).strftime('%Y%m%d')}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# The backup's format. 1.1 added `absences` and `balance_adjustments`, 1.2
# `clients`, `project_billing` and `billable_overrides`, 1.3 `billing_budgets`,
# 1.4 `assistant_notes`, 1.5 `biometric_days`; an older file, which lacks them, still imports, as a
# backup with none of them.
_BACKUP_VERSION = "1.5"


@router.get("/full")
async def export_full_json(
    beat_repo: BeatRepoDep,
    project_repo: ProjectRepoDep,
    absence_repo: AbsenceRepoDep,
    adjustment_repo: AdjustmentRepoDep,
    client_repo: ClientRepoDep,
    billing_repo: ProjectBillingRepoDep,
    override_repo: BillableOverrideRepoDep,
    billing_budget_repo: BillingBudgetRepoDep,
    note_repo: AssistantNoteRepoDep,
    biometric_repo: BiometricRepoDep,
):
    """Export everything a balance and a bill are made of, as JSON for
    backup: the projects (contract included), the sessions, the absences and
    the balance adjustments; the clients, each project's billing, the
    entries marked billable or not, and the billing budgets. With them the
    notes assistants left on the projects and the sessions, and the daily health
    figures, which are the person's to take along and which an import leaves out:
    they are read again from where they came. Not what assistants
    ask the person to approve, which waits a day: what was approved is in the
    rows above."""
    beats = await beat_repo.list()
    # Archived too: archiving is how a finished day job leaves the readers,
    # and its final balance, settlement included, is still the user's.
    projects = await project_repo.list(archived=False) + await project_repo.list(archived=True)
    absences = await absence_repo.list_all()
    adjustments = await adjustment_repo.list_all()
    # Archived clients too, for the same reason: their months are still billed.
    clients = await client_repo.list_all()
    billings = await billing_repo.list_all()
    # A mark is written before the session it is on (`routers/time_import.py`), so an
    # import that broke off can leave one without; the file couldn't be imported with it.
    there = {b.id for b in beats}
    overrides = [o for o in await override_repo.list_all() if o.beat_id in there]
    # A budget whose scope has gone, which only a crash between two writes
    # could leave, is left out, as its read skips it: a client, or a project
    # still billed. The file it would be in could not be imported.
    scopes = {
        BillingBudgetScope.CLIENT: {c.id for c in clients},
        BillingBudgetScope.PROJECT: {b.project_id for b in billings} & {p.id for p in projects},
    }
    billing_budgets = [
        budget
        for budget in await billing_budget_repo.list_all()
        if budget.scope_id in scopes[budget.scope]
    ]
    data = {
        "exported_at": datetime.now(UTC).isoformat(),
        "version": _BACKUP_VERSION,
        "projects": [p.model_dump(mode="json") for p in projects],
        "beats": [b.model_dump(mode="json") for b in beats],
        "absences": [a.model_dump(mode="json") for a in absences],
        "balance_adjustments": [a.model_dump(mode="json") for a in adjustments],
        "clients": [c.model_dump(mode="json") for c in clients],
        "project_billing": [b.model_dump(mode="json") for b in billings],
        "billable_overrides": [o.model_dump(mode="json") for o in overrides],
        "billing_budgets": [b.model_dump(mode="json") for b in billing_budgets],
        "assistant_notes": [n.model_dump(mode="json") for n in await note_repo.list_all()],
        "biometric_days": [d.model_dump(mode="json") for d in await biometric_repo.list_all()],
    }

    output = json.dumps(data, indent=2, default=str)
    filename = f"beats_backup_{datetime.now(UTC).strftime('%Y%m%d')}.json"
    return StreamingResponse(
        iter([output]),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _object_id(value: str | None) -> str | None:
    if value is not None and not ObjectId.is_valid(value):
        raise ValueError("an id in a backup is one this API issued: 24 hexadecimal digits")
    return value


# A project's, a beat's, a client's and a note's id are kept on restore, so each
# has to be one Mongo can store as an `_id`. An absence's and an adjustment's are not
# read: their project and date are their identity, as a billing's project and
# an override's beat are theirs.
_KeptId = Annotated[str | None, AfterValidator(_object_id)]


class _BackupProject(Project):
    id: _KeptId = None


class _BackupBeat(Beat):
    id: _KeptId = None
    start: Instant = Field(default_factory=lambda: datetime.now(UTC))
    end: Instant | None = None


class _BackupClient(Client):
    id: _KeptId = None


def _given_id(value: str | None) -> str | None:
    if value is None:
        raise ValueError("a note in a backup needs its id")
    return _object_id(value)


_PlainText = Annotated[str, AfterValidator(plain_text)]


class _BackupNote(AssistantNote):
    """Its id is all that tells it from another, so the file has to give one:
    without it, importing twice would leave it twice. Held to the characters
    and the lengths a note is left with, as no other text in a backup is, since
    assistants are given every one of these to read."""

    id: Annotated[str | None, AfterValidator(_given_id)]
    summary: Annotated[_PlainText, Field(min_length=1, max_length=NOTE_SUMMARY_LENGTH)]
    next_step: Annotated[_PlainText, Field(max_length=NOTE_NEXT_STEP_LENGTH)] | None = None
    references: list[Annotated[_PlainText, Field(max_length=NOTE_REFERENCE_LENGTH)]] = Field(
        default_factory=list, max_length=NOTE_REFERENCES
    )


class _Backup(BaseModel):
    """A backup file as the import reads it. Every list may be missing, so a
    1.0 file, made before absences and adjustments were exported, a 1.1 one,
    made before billing, a 1.2 one, made before billing budgets, or a 1.3 one,
    made before assistants' notes, reads as a backup with none of them. A beat's
    derived fields (`is_active`, `duration`, `day`) are in the file but not
    read back."""

    projects: list[_BackupProject] = Field(default_factory=list)
    beats: list[_BackupBeat] = Field(default_factory=list)
    absences: list[Absence] = Field(default_factory=list)
    balance_adjustments: list[BalanceAdjustment] = Field(default_factory=list)
    clients: list[_BackupClient] = Field(default_factory=list)
    project_billing: list[ProjectBilling] = Field(default_factory=list)
    billable_overrides: list[BillableOverride] = Field(default_factory=list)
    billing_budgets: list[BillingBudget] = Field(default_factory=list)
    assistant_notes: list[_BackupNote] = Field(default_factory=list)


async def _split_organisation_projects(
    backup: _Backup, project_repo: ProjectRepository, skipped: list[ImportSkip]
) -> tuple[list[_BackupProject], _Backup]:
    """Take the organisation-owned projects out of the file, one connected to an
    organisation since the file was made among them. Those the account still
    sees (assigned, in that organisation) are returned to be written as their
    personal half; the rest, and every session, absence, adjustment and
    assistant's note on them, go to `skipped`, each with
    ORGANISATION_PROJECT. Left in, one connected since would come in as a new
    project and take its sessions out of the organisation's record. Billing on
    any of them stays out, those still seen included: a project is an
    organisation's or billed, never both."""
    billed = [b.project_id for b in backup.project_billing]
    billed += [b.scope_id for b in backup.billing_budgets]
    connected = await project_repo.ids_of_organisations(
        {
            *(p.id for p in backup.projects if p.id is not None),
            # Not held to an id's form where the file is read.
            *(project_id for project_id in billed if ObjectId.is_valid(project_id)),
        }
    )
    held: list[_BackupProject] = []
    dropped: set[str] = set()
    personal: list[_BackupProject] = []
    for project in backup.projects:
        if project.organisation is None and project.id not in connected:
            personal.append(project)
            continue
        current = None
        if project.id is not None:
            try:
                current = await project_repo.get_by_id(project.id)
            except ProjectNotFound:
                current = None
        if (
            current is not None
            and current.organisation is not None
            and (project.organisation is None or current.organisation.id == project.organisation.id)
        ):
            held.append(project)
            continue
        dropped.add(project.id or "")
        skipped.append(
            ImportSkip(
                collection="projects",
                project_id=project.id or "",
                date=None,
                code="ORGANISATION_PROJECT",
                detail=(
                    f"{project.organisation.name if project.organisation else 'An organisation'}"
                    " owns this project; a backup does not "
                    "restore it, nor the sessions, absences and adjustments on it"
                ),
            )
        )
    not_billed = {*connected, *dropped, *(project.id for project in held)}
    on_not_billed = {b.id for b in backup.beats if b.project_id in not_billed}
    backup = backup.model_copy(
        update={
            "projects": personal,
            "project_billing": [
                b for b in backup.project_billing if b.project_id not in not_billed
            ],
            "billing_budgets": [b for b in backup.billing_budgets if b.scope_id not in not_billed],
            "billable_overrides": [
                o for o in backup.billable_overrides if o.beat_id not in on_not_billed
            ],
        }
    )
    if not dropped:
        return held, backup

    def keep[T: Beat | Absence | BalanceAdjustment | AssistantNote](
        records: list[T],
        collection: Literal["beats", "absences", "balance_adjustments", "assistant_notes"],
    ) -> list[T]:
        kept: list[T] = []
        for record in records:
            if record.project_id in dropped:
                skipped.append(
                    ImportSkip(
                        collection=collection,
                        project_id=record.project_id,
                        date=(
                            record.at.date()
                            if isinstance(record, AssistantNote)
                            else getattr(record, "date", None) or getattr(record, "day", None)
                        ),
                        code="ORGANISATION_PROJECT",
                        detail="on an organisation's project the backup does not restore",
                    )
                )
            else:
                kept.append(record)
        return kept

    return held, backup.model_copy(
        update={
            "beats": keep(backup.beats, "beats"),
            "absences": keep(backup.absences, "absences"),
            "balance_adjustments": keep(backup.balance_adjustments, "balance_adjustments"),
            "assistant_notes": keep(backup.assistant_notes, "assistant_notes"),
        }
    )


def _under_new_ids(backup: _Backup, user_id: str, foreign: set[str]) -> _Backup:
    """The file with every id that is another account's changed, wherever it stands, and
    nothing of that account's touched. Whoever lost the way into one has it back in the
    next. The new id is worked out from the account and the old one, so that the same file
    twice leaves everything once here too."""
    new = {
        old: hashlib.sha256(f"restored\x1f{user_id}\x1f{old}".encode()).hexdigest()[:24]
        for old in foreign
    }

    def moved[T: BaseModel](records: list[T], *fields: str) -> list[T]:
        return [
            record.model_copy(
                update={f: new[at] for f in fields if (at := getattr(record, f)) in new}
            )
            for record in records
        ]

    return backup.model_copy(
        update={
            "projects": moved(backup.projects, "id"),
            "beats": moved(backup.beats, "id", "project_id"),
            "absences": moved(backup.absences, "project_id"),
            "balance_adjustments": moved(backup.balance_adjustments, "project_id"),
            "clients": moved(backup.clients, "id"),
            "project_billing": moved(backup.project_billing, "project_id", "client_id"),
            "billable_overrides": moved(backup.billable_overrides, "beat_id"),
            "billing_budgets": moved(backup.billing_budgets, "scope_id"),
            "assistant_notes": moved(backup.assistant_notes, "id", "project_id", "beat_id"),
        }
    )


async def _check_references(
    backup: _Backup,
    project_repo: ProjectRepository,
    client_repo: ClientRepository,
    beat_repo: BeatRepository,
) -> None:
    """Each billing's project and client, each override's beat and each
    billing budget's client or project must be one the file or the account
    holds: a 422 naming every one that is not, as a malformed record is,
    since the record cannot be restored as it is. The account is read only
    when the file has billing to check."""
    if not backup.project_billing and not backup.billable_overrides and not backup.billing_budgets:
        return
    stored = await project_repo.list(archived=False) + await project_repo.list(archived=True)
    projects = {p.id for p in [*stored, *backup.projects]}
    clients = {c.id for c in [*await client_repo.list_all(), *backup.clients]}
    beats = {b.id for b in backup.beats}
    errors: list[dict] = []

    def missing(loc: tuple[str | int, ...], what: str, value: str) -> None:
        errors.append(
            {
                "type": "not_found",
                "loc": loc,
                "msg": f"no {what} with this id in the backup or the account",
                "input": value,
            }
        )

    for i, billing in enumerate(backup.project_billing):
        if billing.project_id not in projects:
            missing(("project_billing", i, "project_id"), "project", billing.project_id)
        if billing.client_id not in clients:
            missing(("project_billing", i, "client_id"), "client", billing.client_id)
    for i, override in enumerate(backup.billable_overrides):
        if override.beat_id not in beats and not await beat_repo.exists(override.beat_id):
            missing(("billable_overrides", i, "beat_id"), "session", override.beat_id)
    for i, budget in enumerate(backup.billing_budgets):
        if budget.scope is BillingBudgetScope.CLIENT and budget.scope_id not in clients:
            missing(("billing_budgets", i, "scope_id"), "client", budget.scope_id)
        if budget.scope is BillingBudgetScope.PROJECT and budget.scope_id not in projects:
            missing(("billing_budgets", i, "scope_id"), "project", budget.scope_id)
    if errors:
        raise RequestValidationError(errors)


def _skip(
    collection: Literal["absences", "balance_adjustments"],
    record: Absence | BalanceAdjustment,
    exc: DomainException,
) -> ImportSkip:
    return ImportSkip(
        collection=collection,
        project_id=record.project_id,
        date=record.date,
        code=error_code(exc.status_code, exc.code),
        detail=exc.message,
    )


def limit_imports():
    """One count over every kind of file an account imports, a backup or another tracker's
    (`routers/time_import.py`), under the ceiling the operator sets for both."""
    return limiter.shared_limit(
        imports_limit, scope="imports", key_func=account_key, exempt_when=imports_off
    )


async def refuse_paused_imports() -> None:
    """The operator's platform-wide pause (docs/backoffice.md § Controls).
    A dependency of the route rather than the handler's first line: FastAPI
    resolves it before calling the endpoint, and slowapi's decorator counts
    the hit inside that call, so a refused import spends none of the
    account's imports for the hour."""
    await platform_controls.refuse_if_imports_paused(Database.get_db())


@router.post(
    "/import", response_model=ImportResponse, dependencies=[Depends(refuse_paused_imports)]
)
@limit_imports()
async def import_full_json(
    request: Request,
    file: UploadFile,
    user_id: CurrentUserId,
    beat_repo: BeatRepoDep,
    project_repo: ProjectRepoDep,
    project_service: ProjectServiceDep,
    contract_service: ContractServiceDep,
    client_repo: ClientRepoDep,
    billing_service: BillingServiceDep,
    note_repo: AssistantNoteRepoDep,
    tz: TimezoneDep,
):
    """Import a full JSON backup, version 1.0 to 1.5, into the caller's
    account. Safe to re-import: projects, beats, clients and assistants' notes
    are written by id, a project's billing replaces the one on its project, a billing
    budget the one on its scope and an override the one on its beat, and an
    absence or an adjustment replaces the one on its project and date, as
    its own route does. Nothing is deleted: the account's own budgets
    survive a file without them. A project, a session, a client or a note
    whose id is another account's comes in under a new id, the same one each
    time, and that account's own is left as it is.

    The whole file is checked first, and a file that fails writes nothing:

    - a malformed record, a project's, a session's, a client's or a note's
      id included, is a 422 that names it;
    - a billing whose project or client, an override whose session, or a
      billing budget whose client or project is in neither the file nor the
      account is a 422 that names it;
    - more projects or contracts than an account can hold, or a contract
      longer than one may be, is the project write's error (409
      `PROJECT_LIMIT`, `CONTRACT_LIMIT`, `CONTRACT_OUT_OF_RANGE`);
    - a client, a billing or a billing budget that its route would refuse,
      against the file over the account (a currency the API does not know,
      or one changed once priced or under a money budget; billing on a
      project that is not freelance, or a billed project moved away from
      freelance; billing moved to a client in another currency; a budget on
      a project billed nowhere), is that route's error, its detail naming
      the record. The retroactive gate is not applied: a restore puts back
      what was.

    Clients are written first, then projects as a project write is: the
    contract's checks, and the reconcile against the contract it replaces.
    An organisation's project whose contract may not be put back (a file
    from before another contract, which the organisation manages, counted its
    hours: CONTRACT_MANAGED) stays as it is and is listed under `skipped`. Any
    other refusal there is that write's error and stops the import, with no
    transaction: the clients and the projects before it in the file stay
    written, and nothing after them is. Then each project's billing, the
    billing budgets, the beats and the overrides. A session whose id is an
    entry in an organisation's record on a project the account is no longer
    on is left out (ORGANISATION_PROJECT): once a member has left, nobody
    changes those. Absences and adjustments go last, through their
    own routes' rules, against the projects as restored, and one those rules
    refuse (an absence on a project that is no longer a day job; an
    adjustment outside the contract's first day through today in `tz`) is
    left out and listed under `skipped` with the code its route would
    answer. An assistant's note is put back on the session or the project it
    names when the account has it by then, and is listed under `skipped` when
    it does not. Billing, budgets included, is never skipped: its rules ran
    before the first write. On an organisation's project it is left out before
    that, and not listed."""
    raw = await file.read()
    # The one record kept of how big a restore was: the Abuse page reads the
    # spread of these through the `import_bytes` metric in
    # terraform/monitoring.tf (docs/backoffice.md § *Abuse*). The size is a
    # fact about the request, not about the account, so it is logged and not
    # stored — and the file's contents never are, logged or otherwise.
    logger.info("IMPORT_RECEIVED bytes=%d account=%s", len(raw), account_key(request) or "-")
    try:
        backup = _Backup.model_validate_json(raw)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_url=False)) from None

    # An organisation's project in the file is restored only as the personal
    # half of one the account still sees — the organisation owns the rest —
    # and is otherwise left out with everything on it (docs/organisations.md,
    # *Backups*). Settled first, because such a project reads as another
    # account's to the ownership check below.
    skipped: list[ImportSkip] = []
    organisation_projects, backup = await _split_organisation_projects(
        backup, project_repo, skipped
    )

    # Every write is scoped to the caller, so a record of someone else's
    # would not move across but collide with theirs, partway through: it comes
    # in under an id of its own.
    foreign_projects = await project_repo.ids_held_elsewhere(
        p.id for p in backup.projects if p.id is not None
    )
    foreign_beats = await beat_repo.ids_held_elsewhere(
        b.id for b in backup.beats if b.id is not None
    )
    foreign_clients = await client_repo.ids_held_elsewhere(
        c.id for c in backup.clients if c.id is not None
    )
    foreign_notes = await note_repo.ids_held_elsewhere(
        n.id for n in backup.assistant_notes if n.id is not None
    )
    foreign = {*foreign_projects, *foreign_beats, *foreign_clients, *foreign_notes}
    if foreign:
        backup = _under_new_ids(backup, user_id, foreign)
    await _check_references(backup, project_repo, client_repo, beat_repo)
    await project_service.check_room([*backup.projects, *organisation_projects])
    await billing_service.check_restore(
        backup.projects,
        backup.clients,
        backup.project_billing,
        backup.billing_budgets,
        backup.beats,
        backup.billable_overrides,
        tz,
    )

    counts = ImportCounts(
        projects=0,
        beats=0,
        absences=0,
        balance_adjustments=0,
        clients=0,
        project_billing=0,
        billable_overrides=0,
        billing_budgets=0,
        assistant_notes=0,
    )

    # Clients before the billing that names them; projects before their
    # billing too, so the kind guard reads the billing the account had.
    for client in backup.clients:
        await billing_service.restore_client(client)
        counts.clients += 1

    for project in backup.projects:
        await project_service.restore_project(project)
        counts.projects += 1

    # The personal half of an organisation project the account still holds:
    # the organisation's fields are read from what the organisation has, so
    # a rename since the backup is not undone, and the write is a project
    # write like any other.
    for project in organisation_projects:
        assert project.id is not None
        current = await project_repo.get_by_id(project.id)
        restored = current.model_copy(
            update={field: getattr(project, field) for field in PERSONAL_FIELDS}
        )
        try:
            await project_service.update_project(
                restored, previous_contract=current.contract, room_asked=True
            )
        except DomainException as exc:
            # What the organisation decided since the backup is no reason to
            # restore nothing else of it.
            skipped.append(
                ImportSkip(
                    collection="projects",
                    project_id=project.id,
                    date=None,
                    code=error_code(exc.status_code, exc.code),
                    detail=exc.message,
                )
            )
        else:
            counts.projects += 1

    for billing in backup.project_billing:
        await billing_service.restore_project_billing(billing)
        counts.project_billing += 1

    # After the billing a project's budget needs, before the sessions.
    for budget in backup.billing_budgets:
        await billing_service.restore_billing_budget(budget)
        counts.billing_budgets += 1

    # A beat's stamp is never the file's. One the account already holds keeps
    # the stamp it has — so a backup from before a connect does not strip the
    # record, and one edited by hand cannot plant it — unless the file moves it
    # to a project that organisation does not own, where the stamp goes, as it
    # does on such an edit in the app. One new to the account takes the stamp
    # the project as it stands gives: an organisation's, and started on or after
    # the member's `shared_from` (decision 18).
    #
    # That is a stricter line than a live write keeps (`organisation_stamp`,
    # which withholds the stamp only before a *connected* project's
    # `private_before`), and deliberately so: a back-dated entry typed into
    # the app is the member's own late work on the organisation's project,
    # while a back-dated entry in a file is whatever the file says. The two
    # rules guard different things, so they are written twice on purpose.
    #
    # An approved month is closed to a file as it is to a route (decision
    # 23): a session dated inside one is left out and said so, and so is one
    # that would be moved out of an approved month by overwriting it. The
    # restore writes beats straight through `beat_repo.restore`, so the
    # check the member-side services make has to be made here too. The stamp
    # is worked out first, because an approved month of a contract that counts
    # the session from another project closes it only if it is the
    # organisation's (decision 39).
    owners: dict[str, Project | None] = {}

    async def _owner_of(project_id: str) -> Project | None:
        if project_id not in owners:
            try:
                owners[project_id] = await project_repo.get_by_id(project_id)
            except ProjectNotFound:
                owners[project_id] = None
        return owners[project_id]

    for beat in backup.beats:
        stored = None
        if beat.id is not None:
            try:
                stored = await beat_repo.get_by_id(beat.id)
            except BeatNotFound:
                stored = None
        project = await _owner_of(beat.project_id)
        held = None
        if stored is not None and stored.organisation_id is not None:
            # A stored entry in an organisation's record is overwritten only
            # while its project is still the caller's in that organisation.
            # Once they have left, it is frozen, as it is to `PUT /api/beats`;
            # without this, a file naming its id under another project (or
            # leaving the project out) rewrote it past every check.
            held = await _owner_of(stored.project_id)
            if (
                held is None
                or held.organisation is None
                or held.organisation.id != stored.organisation_id
            ):
                skipped.append(
                    ImportSkip(
                        collection="beats",
                        project_id=beat.project_id,
                        date=normalize_tz(beat.start).date(),
                        code="ORGANISATION_PROJECT",
                        detail=(
                            "an entry in an organisation's record, on a project you are "
                            "no longer on; nobody can change it"
                        ),
                    )
                )
                continue
        owner = project.organisation if project is not None else None
        # Whose record it once was is no file's to say, and a file written over
        # the session does not unsay it.
        was = stored.expired_from if stored is not None else None
        beat.expired_from = was if owner is not None and owner.id == was else None
        if stored is not None:
            beat.organisation_id = (
                stored.organisation_id
                if owner is not None and owner.id == stored.organisation_id
                else None
            )
        else:
            beat.organisation_id = (
                owner.id
                if owner is not None and normalize_tz(beat.start) >= normalize_tz(owner.shared_from)
                else None
            )
        try:
            if project is not None:
                await refuse_locked(
                    contract_service.locks,
                    project,
                    beat.start,
                    stamped=beat.organisation_id is not None,
                )
            if held is not None and stored is not None:
                await refuse_locked(contract_service.locks, held, stored.start, stamped=True)
        except PeriodApproved as exc:
            skipped.append(
                ImportSkip(
                    collection="beats",
                    project_id=beat.project_id,
                    date=normalize_tz(beat.start).date(),
                    code=error_code(exc.status_code, exc.code),
                    detail=exc.message,
                )
            )
            continue
        try:
            await beat_repo.restore(beat)
        except TimerAlreadyRunning as exc:
            # A session that was running when the backup was made, with another
            # running now: one is open at a time, and the one open now stays.
            skipped.append(
                ImportSkip(
                    collection="beats",
                    project_id=beat.project_id,
                    date=normalize_tz(beat.start).date(),
                    code=error_code(exc.status_code, exc.code),
                    detail=exc.message,
                )
            )
            continue
        if stored is not None and stored.id is not None:
            # The notes already on it are on the project it is on now.
            await note_repo.follow_beat(stored.id, beat.project_id)
        counts.beats += 1

    for override in backup.billable_overrides:
        await billing_service.restore_override(override)
        counts.billable_overrides += 1

    # The id is not the record's identity, its project and date are: the
    # write keeps the stored one's id, or makes a new one.
    for absence in backup.absences:
        try:
            await contract_service.record_absence(absence.model_copy(update={"id": None}))
        except DomainException as exc:
            skipped.append(_skip("absences", absence, exc))
        else:
            counts.absences += 1

    for adjustment in backup.balance_adjustments:
        try:
            await contract_service.record_adjustment(adjustment.model_copy(update={"id": None}), tz)
        except DomainException as exc:
            skipped.append(_skip("balance_adjustments", adjustment, exc))
        else:
            counts.balance_adjustments += 1

    # Last, when every session and project they could be on is there. One on a
    # session takes the session's project, whatever the file says.
    sessions = {
        beat.id: beat
        for beat in await beat_repo.list_by_ids(
            {
                n.beat_id
                for n in backup.assistant_notes
                if n.beat_id and ObjectId.is_valid(n.beat_id)
            }
        )
    }
    for note in backup.assistant_notes:
        missing: DomainException | None = None
        if note.beat_id is not None:
            session = sessions.get(note.beat_id)
            if session is None:
                missing = BeatNotFound(note.beat_id)
            else:
                note.project_id = session.project_id
        elif await _owner_of(note.project_id) is None:
            missing = ProjectNotFound(note.project_id)
        if missing is not None:
            skipped.append(
                ImportSkip(
                    collection="assistant_notes",
                    project_id=note.project_id,
                    date=note.at.date(),
                    code=error_code(missing.status_code, missing.code),
                    detail=missing.message,
                )
            )
            continue
        await note_repo.restore(note)
        counts.assistant_notes += 1

    return ImportResponse(status="ok", imported=counts, skipped=skipped)
