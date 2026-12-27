"""The retention purge: what expiry of an organisation's record actually does.

The decided shape (docs/organisations.md, stage 4 — retention): expiry
removes **the organisation's record, not the person's data**. For each
organisation, every stamped row dated before the cutoff —
`retention_cutoff(today, effective_retention_years(…))`, the setting or the
country's floor, whichever keeps longer — is handled by whose it is:

- a **living member's** entries and absences lose the stamp and stay
  theirs (rule 1: the data is the person's; what expires is the
  organisation's right to read it). The balance those rows made stays on the
  assignment (`CarriedBalance`), and the organisation counts on from it. An
  entry keeps a mark of whose it was (`Beat.expired_from`), by which the
  member's page goes on counting it where a contract on another project does;
- a **tombstoned ex-member's** rows (`erased:` user ids) are deleted —
  they existed only for the record;
- the organisation's **timesheets** for months wholly before the cutoff
  go, frozen figures with them, **decided absence requests** dated before
  it go (the absence is the record; the request was a note to a decider),
  and **audit events** older than the cutoff go too — the log lives as
  long as the records it explains;
- a **tombstone whose last row has expired** goes whole: the membership
  holding the name and address the organisation knew the person by, and
  the assignment holding the contract behind a balance it read. Those are
  the most personal data erasure leaves, and a period that never reached
  them would not be a period at all (#408).

An organisation in a country whose period is not in the table
(`RETENTION_FLOOR_YEARS`) is left alone and reported as such: the default is
a guess there, and a purge cannot be taken back.

The purge is run by the operator (`scripts/retention_purge.py`), dry by
default, and is itself an audit event per organisation — counts and the
cutoff, no data. Nothing schedules it: during the beta nothing
auto-deletes, and a stored setting nothing enforces is exactly what the
decision refused, which is why this module ships with the setting.
"""

from datetime import UTC, date, datetime
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.billing import utc_midnight
from beats.domain.contract_reach import of_day_jobs
from beats.domain.models import ActorKind, Organisation, OrgAssignment, ProjectKind
from beats.domain.organisation_record import carry_over, organisation_zone
from beats.domain.retention import (
    DEFAULT_RETENTION_YEARS,
    effective_retention_years,
    retention_cutoff,
    retention_floor_known,
)
from beats.domain.utils import local_date
from beats.infrastructure.organisation_audit import record_org_audit
from beats.infrastructure.organisation_documents import member_row_collections
from beats.infrastructure.organisation_records import MongoOrganisationRecords
from beats.infrastructure.organisations import MongoOrganisationStore
from beats.infrastructure.repositories import serialize_from_document

_TOMBSTONE = {"$regex": "^erased:"}


class OrganisationPurge(NamedTuple):
    organisation_id: str
    name: str
    years: int
    cutoff: date
    counts: dict[str, int]  # action -> rows
    left_alone: bool = False  # its country's period is not written down here


class PurgeReport(NamedTuple):
    today: date
    applied: bool
    organisations: list[OrganisationPurge]


async def purge_expired_records(
    db: AsyncDatabase,
    *,
    today: date | None = None,
    apply: bool = False,
    actor_kind: ActorKind = "system",
    organisation_id: str | None = None,
) -> PurgeReport:
    """One pass over every organisation — or, with `organisation_id`, one.
    Dry by default: counts what would go without touching a row; with
    `apply`, deletes tombstoned rows first and unstamps living members'
    after, so a crash midway never leaves an ex-member's rows outliving a
    current member's stamp. A whole-platform apply also trims the
    operator's own audit at the platform's default retention
    (docs/backoffice.md § Jobs): it is kept four years, like the record
    it narrates."""
    now = datetime.now(UTC)
    report: list[OrganisationPurge] = []

    query: dict = {}
    if organisation_id is not None:
        try:
            query = {"_id": ObjectId(organisation_id)}
        except InvalidId:
            return PurgeReport(today=today or now.date(), applied=apply, organisations=[])

    if organisation_id is None and apply:
        operator_cutoff = retention_cutoff(today or now.date(), DEFAULT_RETENTION_YEARS)
        await db.operator_audit.delete_many({"at": {"$lt": operator_cutoff.isoformat()}})

    async for org in db.organisations.find(query):
        org_id = str(org["_id"])
        years = effective_retention_years(org.get("retention_years"), org.get("holiday_country"))
        # The organisation's own today and midnight, as every read of the record
        # has them: a day must not expire here and still be read there.
        tz = organisation_zone(Organisation(**serialize_from_document(org)))
        cutoff = retention_cutoff(today or local_date(now, tz), years)
        if not retention_floor_known(org.get("holiday_country")):
            report.append(
                OrganisationPurge(org_id, org.get("name", "?"), years, cutoff, {}, left_alone=True)
            )
            continue
        # Beats store `start` as BSON datetimes (the beat repository's
        # dump_mode is "python"); absences, adjustments, timesheet months
        # and audit instants are ISO strings. Each gets the type it compares.
        day = cutoff.isoformat()
        instant = await _entries_expire_at(db, org_id, cutoff, tz)
        counts: dict[str, int] = {}
        project_ids = [
            str(doc["_id"])
            async for doc in db.projects.find({"organisation_id": org_id}, {"_id": 1})
        ]

        # Adjustments carry no stamp — they are read by project and member —
        # so the organisation's are found through its projects, as erasure
        # finds them.
        expired: dict[str, dict[str, Any]] = {
            "beats": {"organisation_id": org_id, "start": {"$lt": instant}},
            "absences": {"organisation_id": org_id, "date": {"$lt": day}},
            "adjustments": {"project_id": {"$in": project_ids}, "date": {"$lt": day}},
        }

        # Before any row goes, while the balance they make can still be read.
        counts["balances_carried"] = await _carry_balances(
            db, org_id, expired, cutoff=cutoff, tz=tz, apply=apply
        )

        # Tombstoned rows go first, living members' stamps after, so a crash
        # midway never leaves an ex-member's rows outliving a current
        # member's stamp.
        for name, collection in member_row_collections(db):
            query = {**expired[name], "user_id": _TOMBSTONE}
            counts[f"{name}_deleted"] = (
                (await collection.delete_many(query)).deleted_count
                if apply
                else await collection.count_documents(query)
            )
        for name, collection in member_row_collections(db):
            if name == "adjustments":
                continue  # stampless: nothing of a living member's to take back
            query = {**expired[name], "user_id": {"$not": _TOMBSTONE}}
            # The mark in the write that takes the stamp, so that no entry is
            # ever without both.
            changes: dict[str, Any] = {"$unset": {"organisation_id": ""}}
            if name == "beats":
                changes["$set"] = {"expired_from": org_id}
            counts[f"{name}_unstamped"] = (
                (await collection.update_many(query, changes)).modified_count
                if apply
                else await collection.count_documents(query)
            )

        # A sheet goes only when its whole month is out: the month holding
        # the cutoff still has retained days, so the comparison is against
        # the cutoff's own month start, not the cutoff day.
        sheets = {"organisation_id": org_id, "month": {"$lt": cutoff.replace(day=1).isoformat()}}
        audit = {"organisation_id": org_id, "at": {"$lt": f"{day}T00:00:00"}}
        if apply:
            counts["timesheets_deleted"] = (
                await db.org_timesheets.delete_many(sheets)
            ).deleted_count
            counts["audit_deleted"] = (await db.org_audit.delete_many(audit)).deleted_count
        else:
            counts["timesheets_deleted"] = await db.org_timesheets.count_documents(sheets)
            counts["audit_deleted"] = await db.org_audit.count_documents(audit)

        # A decided absence request is spent: the absence it asked for is
        # the record, and the request carries a note addressed to a decider.
        # Decision 30 does not name them, so they expire on the same cutoff
        # as everything else they explain.
        requests = {
            "organisation_id": org_id,
            "decided_at": {"$ne": None},
            "date": {"$lt": day},
        }
        if apply:
            counts["absence_requests_deleted"] = (
                await db.org_absence_requests.delete_many(requests)
            ).deleted_count
        else:
            counts["absence_requests_deleted"] = await db.org_absence_requests.count_documents(
                requests
            )

        # What erasure kept of a deleted account goes once nothing of theirs
        # is left to explain: the tombstoned membership, which holds the name
        # and address the organisation knew them by, and their assignments,
        # which hold the contract behind a balance it read (decision 3).
        # These are the most personal data in the organisation, and until
        # #408 the purge kept them for ever.
        retained: dict[str, dict[str, Any]] = {
            "beats": {"organisation_id": org_id, "start": {"$gte": instant}},
            "absences": {"organisation_id": org_id, "date": {"$gte": day}},
            "adjustments": {"project_id": {"$in": project_ids}, "date": {"$gte": day}},
            "timesheets": {
                "organisation_id": org_id,
                "month": {"$gte": cutoff.replace(day=1).isoformat()},
            },
        }
        counts["tombstones_deleted"] = await _purge_spent_tombstones(
            db, org_id, project_ids, retained=retained, apply=apply
        )

        if apply and any(counts.values()):
            await record_org_audit(
                db,
                org_id,
                "retention.purged",
                actor_kind=actor_kind,
                details={"cutoff": day, "years": years, **counts},
            )
        report.append(OrganisationPurge(org_id, org.get("name", "?"), years, cutoff, counts))

    return PurgeReport(today=today or now.date(), applied=apply, organisations=report)


async def _entries_expire_at(
    db: AsyncDatabase, org_id: str, cutoff: date, tz: ZoneInfo
) -> datetime:
    """The instant entries expire before: the cutoff's midnight, or an earlier
    one that a run for that day already cut at, before the organisation changed
    its timezone. The few entries between are in no carried balance, and wait
    for the next day's cutoff."""
    instants = [utc_midnight(cutoff, tz)]
    async for doc in db.org_assignments.find(
        {"organisation_id": org_id, "carried.before": {"$gte": cutoff.isoformat()}}, {"carried": 1}
    ):
        instants.append(datetime.fromisoformat(doc["carried"]["at"]))
    return min(instants)


async def _carry_balances(
    db: AsyncDatabase,
    org_id: str,
    expired: dict[str, dict[str, Any]],
    *,
    cutoff: date,
    tz: ZoneInfo,
    apply: bool,
) -> int:
    """Leave each assignment that is about to lose rows what the organisation
    counts on from (`CarriedBalance`), and each of the same person whose
    contract counts the hours on others (docs/organisations.md, decision 39):
    what it counted there goes with the rows. How many keep a balance so, applied or
    not. One that reaches the cutoff already was written by a run that a crash
    stopped before the rows went, or covers rows entered since for days long
    expired, and stands."""
    losing: set[tuple[str, str]] = set()
    for name, collection in member_row_collections(db):
        query = expired[name]
        if name == "adjustments":  # a living member's stay
            query = {**query, "user_id": _TOMBSTONE}
        groups = await collection.aggregate(
            [
                {"$match": query},
                {"$group": {"_id": {"project": "$project_id", "user": "$user_id"}}},
            ]
        )
        async for group in groups:
            losing.add((group["_id"]["project"], group["_id"]["user"]))
    store, records = MongoOrganisationStore(db), MongoOrganisationRecords(db)
    theirs: dict[str, list[OrgAssignment]] = {user_id: [] for _, user_id in losing}
    for assignment in await store.list_assignments(org_id, active_only=False):
        if assignment.user_id in theirs:
            theirs[assignment.user_id].append(assignment)
    day_jobs = {p.id for p in await store.list_projects(org_id) if p.kind is ProjectKind.DAY_JOB}
    about_to_lose = [
        a
        for assignments in theirs.values()
        for a in assignments
        if (a.project_id, a.user_id) in losing or _counts_from_before(a, cutoff)
    ]
    # Whose hours are counted where is asked without the contracts that count
    # nothing; the balance is kept of every one there is.
    counting = {user_id: of_day_jobs(held, day_jobs) for user_id, held in theirs.items()}
    kept = 0
    for assignment in about_to_lose:
        if assignment.carried is not None and assignment.carried.before >= cutoff:
            continue
        carried = await carry_over(
            records, org_id, assignment, counting[assignment.user_id], cutoff, tz
        )
        kept += carried.balance is not None
        if apply:
            await db.org_assignments.update_one(
                {
                    "organisation_id": org_id,
                    "project_id": assignment.project_id,
                    "user_id": assignment.user_id,
                },
                {"$set": {"carried": carried.model_dump(mode="json")}},
            )
    return kept


def _counts_from_before(assignment: OrgAssignment, cutoff: date) -> bool:
    """Whether the assignment's contract may count hours on other projects on
    days that are about to expire."""
    contract = assignment.contract
    return assignment.reach is not None and contract is not None and contract.starts_on < cutoff


async def _purge_spent_tombstones(
    db: AsyncDatabase,
    org_id: str,
    project_ids: list[str],
    *,
    retained: dict[str, dict[str, Any]],
    apply: bool,
) -> int:
    """Delete the memberships erasure left behind that explain nothing any
    more, with their assignments. How many went, applied or not.

    A tombstone (`erased:<membership id>`) exists only to group one former
    member's rows in the organisation's record. Once the last of those rows
    has expired — beats, absences, adjustments and timesheets alike — the
    membership is a name and an email address kept for a record that no
    longer exists, so it goes, and the assignment holding the contract
    behind a balance nobody can read goes with it. Until #408 the purge
    kept both for ever, which is the opposite of what the setting promises.

    A tombstone with one row still inside the period keeps everything: the
    record has to stay readable while any of it is owed. The test is for a
    *retained* row rather than for no row at all, so a dry run counts what
    an applied one would take, having deleted nothing yet.
    """
    gone = 0
    async for membership in db.org_members.find(
        {"organisation_id": org_id, "user_id": _TOMBSTONE}, {"user_id": 1}
    ):
        stone = membership["user_id"]
        owed = False
        for name, collection in (*member_row_collections(db), ("timesheets", db.org_timesheets)):
            if await collection.find_one({**retained[name], "user_id": stone}, {"_id": 1}):
                owed = True
                break
        if owed:
            continue
        gone += 1
        if apply:
            await db.org_assignments.delete_many({"organisation_id": org_id, "user_id": stone})
            await db.org_members.delete_one({"_id": membership["_id"]})
    return gone
