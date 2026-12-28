"""Startup migrations: stamp `kind` on every project, turn a target goal into a
contract, and then clear the personal goal where the contract has replaced it.

Two passes, run in that order once per boot from `lifespan`, over every user's
projects at once — a task of the deployment, not of a request, so they work on
the raw collection rather than through a user-scoped repository. Each is
idempotent by construction: the first acts on documents without a `kind` field
and stamps one, the second on day jobs that still carry a `weekly_goal` and
unsets it, so a second boot finds nothing to do for either.

Two further passes have nothing to do with projects' kinds.
`mark_connected_assignments` writes `private_before` onto the assignments a
connect made before that field existed, so rule 4 holds for them too (#404).
`date_pairing_codes` gives the pairing codes stored with string dates BSON
dates, so their TTL index can remove them. `mark_entered_adjustments` gives
every balance adjustment written before `entered_by` existed one, read out of
the audit log. `date_mcp_tokens` gives every assistant token made before
lifetimes existed the default one. `unname_invented_addresses` takes the
provider's name out of the addresses invented for the accounts one made.
`respell_invited_addresses` writes the addresses invitations name in their normal
form. `forget_erased_invitees` takes accounts erased before erasure did so out of
the invitations nobody took and the audit log. `drop_retired_collections` drops what
features taken out of the app had stored. The reasoning for each is on its
function, at the end of the module.

The first pass, `migrate_project_kinds`:

That test only holds if nothing else writes `kind` first. Since the domain
model gained the field, the repository writes its default (`side_project`) on
every save, so a target project saved under a build that has the model but
not this pass would be skipped here with its goal intact and no contract.
The model and the migration therefore deploy together — never the model on
its own.

The rules are the design's (docs/work-contracts.md, "Migration"):

1. No `weekly_goal` → side_project.
2. `weekly_goal` with `goal_type == cap` → side_project, goal kept: a cap
   limits, it does not oblige.
3. `weekly_goal` with `goal_type == target` → day_job, with a contract whose
   base term is `custom` at those hours and whose later terms come from the
   `effective_from` overrides.

The pass is additive: it sets `kind` and, for a day job, `contract`, and
touches nothing else — `weekly_goal` and `goal_overrides` stay exactly as they
were. That kept the goal readable by the readers of the day, and made the pass
safe to roll back and safe under a rollout: a build without the model that
rewrites a migrated document drops `kind` and `contract`, and the next boot on
this build derives the same contract from the same fields. Clearing the goal
is the second pass, `clear_personal_goal_on_day_jobs`, added once every reader
took the contract (Phase 5); its own reasoning is on the function.

What docs/work-contracts.md leaves open, decided here:

- **The base term's date.** `Project` has no `created_at`. The base term starts
  on the UTC date of the project's earliest beat, running or not — the day the
  timer first ran on it — or, for a project never worked on, on the UTC date
  its document was created, read from the ObjectId. UTC because there is no
  request timezone at startup; being a day out on the day a contract began
  costs at most one weekday's expectation, and the term's date is the user's
  to edit.
- **Imported beats.** `/api/export/import` writes beats as they arrive in the
  JSON, so a restored beat carries an ISO string for `start` where a tracked
  one carries a BSON date. BSON orders strings before dates, so `$min` or a
  sorted `find_one` would pick the wrong beat on a mixed collection; the
  minimum is taken here after parsing each value. Beats are scoped by
  `(user_id, project_id)`, as every repository query is.
- **Overrides on or before the base date.** An `effective_from` override dated
  on or before the base term replaces the base term's hours rather than adding
  a term: `Contract` rejects two terms on one day and any out-of-order list,
  and under `effective_goal` that override already was what applied from the
  base date on. The latest such override wins, as it did there. The project's
  own `weekly_goal` then appears in no term — it applied only to weeks before
  the first beat, when nothing was worked and nothing is charged.
- **Two overrides on one date.** `effective_goal` resolves them to the first in
  list order; so does this.
- **An override with `weekly_goal` unset** becomes a `custom` term of zero
  hours: nothing is expected from that date, which is what "no goal from here"
  meant. An override's `note` is carried onto its term.
- **An override typed `cap`** becomes a term at its hours all the same — a
  contract has no notion of a cap — and the project's log line names its date,
  because a limit the user set has become an obligation and they should hear
  about it.
- **A zero or negative `weekly_goal`** counts as no goal (rule 1): the week card
  had nothing to reach, and a day job owing zero hours is not what anyone
  meant by it.
- **`week_of` overrides** are one-week deviations, not contract changes. They
  stay on `goal_overrides` and keep applying to the personal goal for now; the
  contract does not know them. Their weeks are in the project's log line so
  the user can be told.
- **Coalescing.** A term restating the hours of the term before it is dropped;
  the history the user sees is of changes.
- **Pathological documents.** The contract is built through the pydantic model
  so its validator runs. If it refuses — or anything in the document is not
  the shape this code expects — the document is logged with its id and left
  exactly as it was, `kind` included, so the next boot tries again and the log
  keeps saying so. Whatever goes wrong in one project, startup goes on.
- **The log.** Ids only — no project name. A name is the user's content, and
  a skipped document is logged at ERROR on every boot until it is fixed.

Updates are a `$set` on the raw document, filtered on `kind` still being
absent. Nothing else in the document is rewritten, so a field this code does
not know about survives, and a request that stamps `kind` in the meantime is
not overwritten.
"""

import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import OperationFailure

from beats.domain.addresses import INVENTED_DOMAIN, invented_address, normal_form
from beats.domain.models import (
    MCP_TOKEN_DEFAULT_LIFETIME_DAYS,
    Contract,
    ContractTerm,
    GoalType,
    Project,
    ProjectKind,
    ScheduleType,
)
from beats.domain.utils import normalize_tz
from beats.infrastructure.erased_names import forget_invited, unname_in_audit

logger = logging.getLogger(__name__)

# The BSON key for beats' owning project: the project's ObjectId as a string.
_BeatKey = tuple[Any, str]


@dataclass
class MigrationReport:
    """What one pass did: a count per outcome and a line per project it looked at."""

    side_project: int = 0
    day_job: int = 0
    skipped: int = 0
    lines: list[str] = field(default_factory=list)

    @property
    def migrated(self) -> int:
        return self.side_project + self.day_job


@dataclass(frozen=True)
class _Plan:
    kind: ProjectKind
    update: dict[str, Any]
    summary: str


@dataclass(frozen=True)
class _Derived:
    """A day job's terms, and what in `goal_overrides` the user should hear about."""

    terms: list[ContractTerm]
    week_of: list[date]  # one-week deviations, left on the personal goal
    caps: list[date]  # dated overrides typed cap, whose limit is now hours owed


async def migrate_project_kinds(db: AsyncDatabase) -> MigrationReport:
    """Give every project without a `kind` one, following the rules above."""
    report = MigrationReport()
    docs = await db.projects.find({"kind": {"$exists": False}}).to_list(length=None)
    if not docs:
        logger.debug("project kinds: nothing to migrate")
        return report

    first_beat_day = await _first_beat_days(db, docs)

    for doc in docs:
        project_id = doc["_id"]
        label = f"project {project_id} (user {doc.get('user_id')})"
        try:
            plan = _plan(doc, first_beat_day.get((doc.get("user_id"), str(project_id))))
        except Exception as exc:  # noqa: BLE001 — one document must not stop the boot
            # A ValidationError, an unreadable date or number, a field of the
            # wrong shape: left alone, no kind, so the next boot retries.
            report.skipped += 1
            report.lines.append(f"{label}: skipped — {exc}")
            logger.error("%s: not migrated, left without a kind: %s", label, exc)
            continue

        result = await db.projects.update_one(
            {"_id": project_id, "kind": {"$exists": False}}, plan.update
        )
        if result.modified_count == 0:
            # Something stamped a kind between the read and the write; it wins.
            report.lines.append(f"{label}: already had a kind by the time it was written")
            continue

        if plan.kind is ProjectKind.DAY_JOB:
            report.day_job += 1
        else:
            report.side_project += 1
        report.lines.append(f"{label}: {plan.summary}")
        logger.info("%s: %s", label, plan.summary)

    logger.info(
        "project kinds: %d migrated (%d side_project, %d day_job), %d skipped",
        report.migrated,
        report.side_project,
        report.day_job,
        report.skipped,
    )
    return report


@dataclass
class ClearReport:
    """What the clearing pass did: how many goals it unset, how many documents
    it could not read, and a line per project it touched or skipped."""

    cleared: int = 0
    skipped: int = 0
    lines: list[str] = field(default_factory=list)


async def clear_personal_goal_on_day_jobs(
    db: AsyncDatabase, today: date | None = None
) -> ClearReport:
    """Unset `weekly_goal` on every day job whose contract sets the goal today.

    A day job the first pass migrated carries both its old personal goal and a
    contract whose terms encode the same history; a day job set up since may
    carry both as well. Every reader now resolves the goal through
    `Project.effective_goal`, which takes the contract on a day job whose term
    in force on the week's Monday is time-based and never reads `weekly_goal`
    there, so on those projects the field is dead data that a rollback would
    show — hence this pass. The predicate is `Project.goal_term` for today's
    UTC date (there is no request timezone at startup; the day's skew at a
    term boundary costs nothing, since the next boot looks again): a day job
    under an objective term, before its contract starts, or without a contract
    keeps its personal goal, because that is what its readers show.

    `goal_overrides` are left in place. An `effective_from` override is dead
    for the same reason the goal is; a `week_of` override is the user's note
    on a week ("holiday", "conference"), and the overrides panel still lists
    them, so they stay theirs to keep or delete.

    This is the first pass that is not additive. Under a rollback to a revision
    between Phase 1 and this one, or an old revision still serving during a
    rollout, the projects cleared here are read by the personal goal's path with
    nothing but their overrides left: the readers that gated on `weekly_goal` —
    the score, the stale-project card, the coach's goals — go quiet, while the
    week card, pacing, planning and health show whatever an `effective_from`
    override in force says (the case for every migrated day job that had one)
    and "—" where there is none. Readers disagreeing, then, rather than no goal
    anywhere, until roll-forward, when the readers take the contract again and
    nothing is lost, because the number the goal had is in the contract's terms
    (Decision 10). What is lost for good is narrower: a document a revision
    *without the model* (before Phase 1) rewrites drops `kind` and `contract`,
    and with no `weekly_goal` left the first pass then migrates it as a side
    project with no contract. That is a rollback across four deployed phases,
    and the terms the user edited since Phase 4 could not be re-derived from the
    goal anyway; it is accepted, and this note is what says so.

    Writes are a `$unset` filtered on the document still being a day job with
    the personal goal this pass read, so a request that rewrites the project
    in the meantime — clearing the goal or setting another — is not
    clobbered. A contract this code cannot read is logged with the
    project's id and left alone, and startup goes on.
    """
    report = ClearReport()
    today = today if today is not None else datetime.now(UTC).date()
    docs = await db.projects.find(
        {
            "kind": ProjectKind.DAY_JOB.value,
            "contract": {"$ne": None},
            "weekly_goal": {"$ne": None},
        }
    ).to_list(length=None)
    if not docs:
        logger.debug("personal goals on day jobs: nothing to clear")
        return report

    for doc in docs:
        project_id = doc["_id"]
        label = f"project {project_id} (user {doc.get('user_id')})"
        try:
            project = Project(
                name="", kind=ProjectKind.DAY_JOB, contract=Contract.model_validate(doc["contract"])
            )
            term = project.goal_term(today)
        except Exception as exc:  # noqa: BLE001 — one document must not stop the boot
            report.skipped += 1
            report.lines.append(f"{label}: skipped — {exc}")
            logger.error("%s: contract unreadable, personal goal left in place: %s", label, exc)
            continue
        if term is None:
            continue  # objective today, or not started: the personal goal still applies

        result = await db.projects.update_one(
            {
                "_id": project_id,
                "kind": ProjectKind.DAY_JOB.value,
                "weekly_goal": doc["weekly_goal"],
            },
            {"$unset": {"weekly_goal": ""}},
        )
        if result.modified_count == 0:
            report.lines.append(f"{label}: changed under the pass, left alone")
            continue
        report.cleared += 1
        summary = (
            f"personal goal {doc['weekly_goal']!r} cleared; the contract owes "
            f"{term.hours_per_week:g} h/week from {term.effective_from}"
        )
        report.lines.append(f"{label}: {summary}")
        logger.info("%s: %s", label, summary)

    logger.info(
        "personal goals on day jobs: %d cleared, %d skipped", report.cleared, report.skipped
    )
    return report


def _plan(doc: dict[str, Any], first_beat_day: date | None) -> _Plan:
    goal = _project_goal(doc.get("weekly_goal"))
    if goal is None:
        return _Plan(
            ProjectKind.SIDE_PROJECT,
            {"$set": {"kind": ProjectKind.SIDE_PROJECT.value}},
            "side_project — no weekly goal",
        )
    if doc.get("goal_type") == GoalType.CAP:
        return _Plan(
            ProjectKind.SIDE_PROJECT,
            {"$set": {"kind": ProjectKind.SIDE_PROJECT.value}},
            f"side_project — {goal:g} h cap kept as the personal goal",
        )

    starts_on = first_beat_day if first_beat_day is not None else _created_on(doc["_id"])
    derived = _terms(doc.get("goal_overrides") or [], starts_on, goal)
    contract = Contract(terms=derived.terms)
    history = ", ".join(f"{t.effective_from} {t.weekly_hours:g} h" for t in derived.terms)
    summary = f"day_job — {len(derived.terms)} term(s): {history}"
    if derived.week_of:
        weeks = ", ".join(str(week) for week in derived.week_of)
        summary += f"; {len(derived.week_of)} week_of override(s) left in place: {weeks}"
    if derived.caps:
        days = ", ".join(str(day) for day in derived.caps)
        summary += f"; {len(derived.caps)} cap override(s) now hours owed: {days}"
    return _Plan(
        ProjectKind.DAY_JOB,
        {
            "$set": {
                "kind": ProjectKind.DAY_JOB.value,
                "contract": contract.model_dump(mode="json", exclude_none=True),
            }
        },
        summary,
    )


def _terms(overrides: Any, starts_on: date, base_hours: float) -> _Derived:
    """The base term plus one per dated override, in order, coalesced."""
    week_of: list[date] = []
    caps: list[date] = []
    dated: list[tuple[date, float, str | None]] = []
    for override in overrides:
        if not isinstance(override, dict):
            msg = f"goal_overrides entry is not an object: {override!r}"
            raise TypeError(msg)
        if override.get("effective_from") is not None:
            day = _as_date(override["effective_from"])
            hours = override.get("weekly_goal")
            note = override.get("note")
            dated.append(
                (
                    day,
                    0.0 if hours is None else float(hours),
                    note if isinstance(note, str) else None,
                )
            )
            if override.get("goal_type") == GoalType.CAP:
                caps.append(day)
        elif override.get("week_of") is not None:
            week_of.append(_as_date(override["week_of"]))

    # A stable sort keeps two overrides on one day in list order, and the
    # first of them is the one `effective_goal` resolved to.
    dated.sort(key=lambda step: step[0])
    steps: list[tuple[date, float, str | None]] = [(starts_on, base_hours, None)]
    seen: set[date] = set()
    for day, hours, note in dated:
        if day in seen:
            continue
        seen.add(day)
        if day <= starts_on:
            steps[0] = (starts_on, hours, note)  # already in force on the base date
        else:
            steps.append((day, hours, note))

    coalesced = [steps[0]]
    for step in steps[1:]:
        if step[1] != coalesced[-1][1]:
            coalesced.append(step)

    terms = [
        ContractTerm(
            effective_from=day, schedule_type=ScheduleType.CUSTOM, weekly_hours=hours, note=note
        )
        for day, hours, note in coalesced
    ]
    return _Derived(terms, sorted(week_of), sorted(caps))


async def _first_beat_days(db: AsyncDatabase, docs: list[dict[str, Any]]) -> dict[_BeatKey, date]:
    """UTC date of the earliest beat, running or not, per (user, project), for these projects."""
    cursor = db.timeLogs.find(
        {"project_id": {"$in": [str(doc["_id"]) for doc in docs]}},
        projection={"user_id": 1, "project_id": 1, "start": 1},
    )
    earliest: dict[_BeatKey, date] = {}
    async for beat in cursor:
        try:
            day = _as_date(beat["start"])
        except (ValueError, TypeError, KeyError) as exc:
            logger.warning("beat %s has an unreadable start, ignored: %s", beat.get("_id"), exc)
            continue
        key: _BeatKey = (beat.get("user_id"), beat["project_id"])
        if key not in earliest or day < earliest[key]:
            earliest[key] = day
    return earliest


def _created_on(project_id: Any) -> date:
    if not isinstance(project_id, ObjectId):
        msg = f"_id is not an ObjectId, so the project has no creation date: {project_id!r}"
        raise TypeError(msg)
    return project_id.generation_time.date()  # aware, UTC


def _project_goal(value: Any) -> float | None:
    """The project-level weekly goal as hours, or None when there is none to speak of."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        msg = f"weekly_goal is not a number: {value!r}"
        raise TypeError(msg)
    return float(value) if value > 0 else None


def _as_date(value: Any) -> date:
    """A stored date as a UTC calendar date: BSON dates come back naive, imports as strings."""
    if isinstance(value, datetime):
        return normalize_tz(value).astimezone(UTC).date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return _as_date(datetime.fromisoformat(value))
    msg = f"not a date: {value!r}"
    raise TypeError(msg)


@dataclass
class ConnectedAssignmentReport:
    """What the connected-assignment pass did: assignments given back the
    history their connect kept, and events it could not read."""

    marked: int = 0
    skipped: int = 0


async def mark_connected_assignments(db: AsyncDatabase) -> ConnectedAssignmentReport:
    """Write `private_before` onto every assignment made by a connect.

    Rule 4 withholds a connected project's history from before the day the
    member chose, and until #404 the only thing standing for that choice was
    `shared_from` — which a later reassignment moves forward, and which an
    ordinary assignment sets to its own instant, so it cannot tell a day
    somebody kept back from a day the organisation has owned all along.
    `private_before` says it outright, and every connect writes it now; this
    gives it to the connects made before it existed.

    The source is the audit log, which has recorded every connect since
    stage 2 (decision 12) with the project, the member and the instant —
    this is the pass that log was kept for. The day beside the instant is
    read in the organisation's timezone, the one the lock and the freeze
    already bucket by; the member's own was never stored, so a connect from
    a timezone further east may land a day out, which errs toward keeping
    a day back rather than sharing one.

    Idempotent: it acts on assignments with no `private_before` and gives
    them one. An event whose project, member or instant cannot be read is
    counted and left, so the next boot tries again. A connect made since the
    log has the day alone has written the field itself, so its event finds
    nothing to do.
    """
    report = ConnectedAssignmentReport()
    events = await db.org_audit.find({"event": "project.connected"}).to_list(length=None)
    if not events:
        return report

    zones: dict[str, str] = {}
    async for org in db.organisations.find({}, {"timezone": 1}):
        zones[str(org["_id"])] = org.get("timezone") or "UTC"

    for event in events:
        project_id = event.get("project_id")
        user_id = event.get("subject_user_id")
        shared = (event.get("details") or {}).get("shared_from")
        if not project_id or not user_id or not isinstance(shared, str):
            report.skipped += 1
            continue
        try:
            instant = normalize_tz(datetime.fromisoformat(shared))
            zone = ZoneInfo(zones.get(str(event.get("organisation_id")), "UTC"))
        except ValueError, ZoneInfoNotFoundError:
            report.skipped += 1
            continue
        result = await db.org_assignments.update_one(
            {"project_id": project_id, "user_id": user_id, "private_before": {"$exists": False}},
            {
                "$set": {
                    "private_before": instant.isoformat(),
                    "private_before_day": instant.astimezone(zone).date().isoformat(),
                }
            },
        )
        report.marked += result.modified_count

    if report.marked or report.skipped:
        logger.info(
            "connected assignments: %d given the history their connect kept back, %d unreadable",
            report.marked,
            report.skipped,
        )
    return report


@dataclass
class PairingCodeReport:
    """What the pairing-code pass did: codes given BSON dates, and codes deleted."""

    converted: int = 0
    deleted: int = 0


async def date_pairing_codes(db: AsyncDatabase, now: datetime | None = None) -> PairingCodeReport:
    """Give every pairing code stored with string dates BSON dates, or delete it.

    Pairing codes were written through `model_dump(mode="json")`, which turns
    `expires_at` and `created_at` into ISO strings. The TTL index on
    `expires_at` acts only on dates, so no code was ever removed: every one
    issued stayed in the collection with its hash and its owner. The
    repository now writes dates; this pass mends what it wrote before.

    A code already expired is deleted, which is all the TTL index would have
    done with it; it could never be redeemed again. One still live — issued by
    the revision being replaced in the five minutes before this boot — is
    converted instead, so a daemon being paired across a deploy can finish,
    and the TTL index removes it when it lapses. A code whose dates cannot be
    read is deleted: no redemption could match it.

    Idempotent: it acts on documents whose `expires_at` is a string and leaves
    none behind. During a rollout the revision being replaced can still write a
    string-dated code after this pass has run. The new revision refuses it
    (`$gt` on a date skips strings), and the next boot deletes it or converts
    it.
    """
    report = PairingCodeReport()
    now = now if now is not None else datetime.now(UTC)
    docs = await db.pairing_codes.find(
        {"expires_at": {"$type": "string"}},
        projection={"expires_at": 1, "created_at": 1},
    ).to_list(length=None)

    for doc in docs:
        stored = doc["expires_at"]
        created = doc.get("created_at")
        update: dict[str, Any] = {}
        try:
            update["expires_at"] = normalize_tz(datetime.fromisoformat(stored))
            if isinstance(created, str):
                update["created_at"] = normalize_tz(datetime.fromisoformat(created))
        except ValueError:
            update = {}
        if not update or update["expires_at"] <= now:
            result = await db.pairing_codes.delete_one({"_id": doc["_id"]})
            report.deleted += result.deleted_count
            continue
        # Filtered on the string it read: a code redeemed in the meantime is
        # gone, and stays gone.
        result = await db.pairing_codes.update_one(
            {"_id": doc["_id"], "expires_at": stored}, {"$set": update}
        )
        report.converted += result.modified_count

    if report.converted or report.deleted:
        logger.info(
            "pairing codes: %d given BSON dates, %d deleted (expired or unreadable)",
            report.converted,
            report.deleted,
        )
    return report


async def drop_erased_invitees_invites(db: AsyncDatabase) -> int:
    """Delete the accepted invitations of accounts erased before erasure did.

    Erasure used to unset an accepted invitation's `accepted_by` and keep the
    rest, so the address it was sent to outlived the account, and the retention
    purge, which never reads invitations, never removed it. Erasure now deletes
    the invitation; this pass deletes the ones it left behind.

    Only an invitation to one address is ever marked accepted, and always with
    `accepted_by`, so one accepted without it is exactly such a leftover.
    Idempotent: it deletes what it matches and leaves nothing to match.
    """
    result = await db.org_invites.delete_many(
        {"email": {"$ne": None}, "accepted_at": {"$ne": None}, "accepted_by": {"$exists": False}}
    )
    if result.deleted_count:
        logger.info("invitations: %d accepted by an erased account deleted", result.deleted_count)
    return result.deleted_count


async def respell_invited_addresses(db: AsyncDatabase) -> int:
    """Write the addresses invitations name in the normal form, where they are compared.

    Until 2026-12-16 an invitation kept the address in lower case and no more, so one
    with a domain in other letters than ASCII is neither offered to whose it is nor
    found when they are erased. Idempotent: what is in its normal form is left alone.
    """
    changed = 0
    for collection, key in ((db.org_invites, "email"), (db.org_audit, "details.email")):
        for address in await collection.distinct(key, {key: re.compile(r"[^\x00-\x7F]")}):
            plain = normal_form(address)
            if plain != address:
                result = await collection.update_many({key: address}, {"$set": {key: plain}})
                changed += result.modified_count
    if changed:
        logger.info("invitations: %d addresses written in their normal form", changed)
    return changed


async def _carried_addresses(db: AsyncDatabase) -> set[str]:
    """Every address an account has, or had taken off it lately."""
    carried = set(await db.former_addresses.distinct("address"))
    async for account in db.users.find({}, {"email": 1, "emails.address": 1}):
        carried.add(normal_form(account.get("email") or ""))
        carried.update(proved["address"] for proved in account.get("emails") or [])
    return carried


async def forget_erased_invitees(db: AsyncDatabase) -> int:
    """Take accounts erased before erasure did so out of the invitations and the log.

    An invitation they never took and the log's line on any named the address, and
    outlived the account. Which address it was is on the membership the erasure left,
    under its tombstone. Only what is from before the erasure: who is invited at that
    address after it may be them with a new account. And only where no account has the
    address now, as erasure asks. Idempotent, as the pass above.

    The line that one asked to join kept the account's id where they never did.
    """
    changed = 0
    erasures = await db.org_audit.find({"event": "account.erased"}).to_list(length=None)
    carried = await _carried_addresses(db) if erasures else set()
    for erased in erasures:
        membership = (erased.get("subject_user_id") or "").removeprefix("erased:")
        if not ObjectId.is_valid(membership):
            continue
        left = await db.org_members.find_one({"_id": ObjectId(membership)}, {"email": 1})
        if left is None or not left.get("email"):
            continue
        address = normal_form(left["email"])
        if address not in carried:
            changed += sum(
                await forget_invited(
                    db,
                    [address],
                    organisation_id=erased["organisation_id"],
                    before=erased["at"],
                )
            )
    for asked in await db.org_audit.distinct("subject_user_id", {"event": "member.requested"}):
        if (
            ObjectId.is_valid(asked)
            and await db.users.find_one({"_id": ObjectId(asked)}, {"_id": 1}) is None
        ):
            changed += await unname_in_audit(db, asked)
    if changed:
        logger.info(
            "erased accounts: an address or id taken out of %d invitations and log lines", changed
        )
    return changed


@dataclass
class EnteredAdjustmentReport:
    """What the entered-adjustment pass did: adjustments marked as the
    employer's, and the rest written down as the member's own."""

    marked: int = 0
    own: int = 0


# Events after which the member could have written an adjustment on the day
# again: the contract handed back, or the project assigned to them anew.
_MEMBER_WRITES_AGAIN = ("contract.released", "project.assigned")


async def mark_entered_adjustments(db: AsyncDatabase) -> EnteredAdjustmentReport:
    """Give every balance adjustment written before `entered_by` existed one.

    The employer's write used to leave no mark on the adjustment, so the
    member's own and the employer's looked alike — and the employer's write
    must never replace the member's own. The audit log has recorded every
    employer-entered adjustment since stage 3 (`adjustment.entered`, with
    the member, the project, the date, the kind and the hours), and that is
    the source here: the latest such event for a day marks the adjustment
    on it with the event's actor, provided it still has the kind and hours
    the event wrote, and no later event let the member write on that
    project again (`contract.released`, `project.assigned`) — after one of
    those the document may be the member's own rewrite, and it is left as
    theirs. Where in doubt it errs toward the member: an adjustment wrongly
    called theirs can be changed by them, one wrongly called the employer's
    cannot.

    Every other adjustment without the field is the member's own and gets
    `entered_by: null`. The repository writes the field on every write, so
    a document without it predates it — the shape this pass acts on — and a
    second boot finds none. One written without it by the revision being
    replaced during a rollout reads as the member's own until the next boot
    marks it.
    """
    report = EnteredAdjustmentReport()
    legacy: dict[str, Any] = {"entered_by": {"$exists": False}}
    if await db.balance_adjustments.count_documents(legacy, limit=1) == 0:
        return report

    events = await db.org_audit.find(
        {"event": {"$in": ["adjustment.entered", *_MEMBER_WRITES_AGAIN]}}
    ).to_list(length=None)
    entered: dict[tuple[str, str, str], tuple[datetime, dict[str, Any]]] = {}
    writes_again: dict[tuple[str, str], list[datetime]] = {}
    for event in events:
        subject, project = event.get("subject_user_id"), event.get("project_id")
        at = _audit_instant(event.get("at"))
        if not subject or not project or at is None:
            continue
        if event.get("event") in _MEMBER_WRITES_AGAIN:
            writes_again.setdefault((subject, project), []).append(at)
            continue
        day = (event.get("details") or {}).get("date")
        if not isinstance(day, str) or not event.get("actor_user_id"):
            continue
        key = (subject, project, day)
        if key not in entered or entered[key][0] < at:
            entered[key] = (at, event)

    for (subject, project, day), (at, event) in entered.items():
        if any(later > at for later in writes_again.get((subject, project), [])):
            continue
        details = event.get("details") or {}
        result = await db.balance_adjustments.update_one(
            {
                "user_id": subject,
                "project_id": project,
                "date": day,
                "kind": details.get("kind"),
                "hours": details.get("hours"),
                **legacy,
            },
            {"$set": {"entered_by": event["actor_user_id"]}},
        )
        report.marked += result.modified_count

    rest = await db.balance_adjustments.update_many(legacy, {"$set": {"entered_by": None}})
    report.own = rest.modified_count
    logger.info(
        "balance adjustments: %d marked as entered by the employer, %d as the member's own",
        report.marked,
        report.own,
    )
    return report


def _audit_instant(value: Any) -> datetime | None:
    """An audit row's `at`, written as an ISO string or a BSON date."""
    if isinstance(value, datetime):
        return normalize_tz(value)
    if isinstance(value, str):
        try:
            return normalize_tz(datetime.fromisoformat(value))
        except ValueError:
            return None
    return None


async def date_mcp_tokens(db: AsyncDatabase) -> int:
    """Give every assistant token made before lifetimes existed an `expires_at`.

    Such a token never expired (docs/mcp.md). It now gets the default
    lifetime from the day it was made, as a BSON date, so the TTL index on
    `expires_at` removes it when that ends; one already past it is removed by
    the index's next run, and the middleware refuses it before then.

    Idempotent: it acts on tokens without the field and leaves none. A token
    the revision being replaced makes during the rollout reads the same date
    from the repository until the next boot stores it.
    """
    stamped = 0
    async for doc in db.mcp_tokens.find(
        {"expires_at": {"$exists": False}}, projection={"created_at": 1}
    ):
        created = _audit_instant(doc.get("created_at")) or datetime.now(UTC)
        result = await db.mcp_tokens.update_one(
            {"_id": doc["_id"], "expires_at": {"$exists": False}},
            {"$set": {"expires_at": created + timedelta(days=MCP_TOKEN_DEFAULT_LIFETIME_DAYS)}},
        )
        stamped += result.modified_count
    if stamped:
        logger.info("assistant tokens: %d given the default lifetime", stamped)
    return stamped


async def unname_invented_addresses(db: AsyncDatabase) -> int:
    """Give every account a provider made an address that doesn't say which.

    The address was `<provider>-<hash of the identity>@sso.invalid`, and until
    2026-10-15 the identity itself under the one provider's own name. An
    organisation the account joins is shown it. It is now random
    (`domain/addresses.py`). A membership already made keeps the copy it has.

    Idempotent: the new ones match neither, so nothing that matches is left.
    """
    named = {
        "sso_provisioned": True,
        "email": {
            "$regex": rf"(-[0-9a-f]{{24}}@{re.escape(INVENTED_DOMAIN)}|@sso\.home\.space\.invalid)$"
        },
    }
    changed = 0
    async for doc in db.users.find(named, projection={"email": 1}):
        result = await db.users.update_one(
            {"_id": doc["_id"], "email": doc["email"]}, {"$set": {"email": invented_address()}}
        )
        changed += result.modified_count
    if changed:
        logger.info("invented addresses: %d no longer name a provider", changed)
    return changed


# What the daily intentions, the daily notes, the weekly reviews and Pete's evening
# review stored. All were taken out on 2026-07-30, and nothing has written or read
# these since. Then the hourly summaries of the daemon's readings, which no daemon
# ever sent: their routes went on 2026-12-28, once no companion asked for them.
RETIRED_COLLECTIONS = (
    "daily_notes",
    "intentions",
    "recurring_intentions",
    "review_answers",
    "signal_summaries",
    "weekly_reviews",
)


async def drop_retired_collections(db: AsyncDatabase) -> list[str]:
    """Drop the collections of features that are gone, for everybody, for good.

    What was stored there is shown nowhere, so nobody could read it or take it away
    but by erasing the account. Decided by the owner on 2026-12-24, and for the hourly
    summaries on 2026-12-28: with their routes gone, *Delete all signals* no longer
    reaches a row somebody still has. A name is never to be used again while it is
    listed here: every start would empty it.

    A database whose login may not drop a collection is left as it is, with a warning:
    a start should not fail over tidying up. Idempotent: what is gone is not found.
    """
    dropped = []
    stored = set(await db.list_collection_names())
    for name in RETIRED_COLLECTIONS:
        if name not in stored:
            continue
        rows = await db[name].estimated_document_count()
        try:
            await db.drop_collection(name)
        except OperationFailure as refused:
            logger.warning("retired collections: %s not dropped (code %s)", name, refused.code)
            continue
        dropped.append(name)
        logger.info("retired collections: %s dropped, with %d documents", name, rows)
    return dropped
