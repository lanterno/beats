"""The organisations as the back office reads them (docs/backoffice.md § The
pages, Organisations): settings, counts, states and dates, never an entry and
never who the members are.

Carved out of `operator_reads.py` at the size ceiling; `MongoOperatorReads`
delegates here, and the wall test in `test_operator.py` reads every page with a
sentinel planted on the wrong side of the line.
"""

from datetime import UTC, date, datetime

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.models import Stay
from beats.domain.seats import seats_by_month
from beats.infrastructure.operator_usage import as_date, as_datetime
from beats.operator.reads import OrganisationDetail, OrganisationSummary, OrgAuditRow


async def owners_by_org(db: AsyncDatabase) -> dict[str, list[str]]:
    """Active owner user ids per organisation."""
    cursor = db.org_members.find(
        {"role": "owner", "left_at": None}, projection=["organisation_id", "user_id"]
    )
    owners: dict[str, list[str]] = {}
    async for doc in cursor:
        owners.setdefault(doc["organisation_id"], []).append(doc["user_id"])
    return owners


async def suspended_of(db: AsyncDatabase, user_ids: list[str]) -> set[str]:
    oids = []
    for uid in user_ids:
        try:
            oids.append(ObjectId(uid))
        except InvalidId:
            continue
    cursor = db.users.find({"_id": {"$in": oids}, "suspended_at": {"$ne": None}}, projection=[])
    return {str(doc["_id"]) async for doc in cursor}


async def names(db: AsyncDatabase) -> dict[str, str]:
    """What each organisation is called, by its id."""
    cursor = db.organisations.find({}, projection=["name"])
    return {str(doc["_id"]): doc.get("name", "") async for doc in cursor}


async def summaries(db: AsyncDatabase, match: dict | None = None) -> list[OrganisationSummary]:
    orgs = [
        doc
        async for doc in db.organisations.find(
            match or {}, projection=["name", "created_at", "retention_years", "closes_on"]
        )
    ]
    members: dict[str, dict[str, int]] = {}
    member_cursor = await db.org_members.aggregate(
        [
            {"$match": {"left_at": None}},
            {
                "$group": {
                    "_id": {"org": "$organisation_id", "role": "$role"},
                    "n": {"$sum": 1},
                }
            },
        ]
    )
    async for doc in member_cursor:
        members.setdefault(doc["_id"]["org"], {})[doc["_id"]["role"]] = doc["n"]
    assignments: dict[str, int] = {}
    assignment_cursor = await db.org_assignments.aggregate(
        [
            {"$match": {"ended_at": None}},
            {"$group": {"_id": "$organisation_id", "n": {"$sum": 1}}},
        ]
    )
    async for doc in assignment_cursor:
        assignments[doc["_id"]] = doc["n"]

    approved: dict[str, int] = {}
    approved_cursor = await db.org_timesheets.aggregate(
        [
            {"$match": {"status": "approved"}},
            {"$group": {"_id": "$organisation_id", "n": {"$sum": 1}}},
        ]
    )
    async for doc in approved_cursor:
        approved[doc["_id"]] = doc["n"]
    # The day alone, since the hour would be a reading of when they work, and
    # not the operator's own acts, which say nothing of whether they do. A purge
    # is always one, and those from before 2026-12-25 may be written as the system's.
    last_act: dict[str, date | None] = {}
    act_cursor = await db.org_audit.aggregate(
        [
            {
                "$match": {
                    "actor_kind": {"$ne": "operator"},
                    "event": {"$ne": "retention.purged"},
                }
            },
            {"$group": {"_id": "$organisation_id", "at": {"$max": "$at"}}},
        ]
    )
    async for doc in act_cursor:
        last_act[doc["_id"]] = as_date(doc["at"])

    owners = await owners_by_org(db)
    every_owner = sorted({uid for ids in owners.values() for uid in ids})
    suspended = await suspended_of(db, every_owner)

    out = []
    for org in orgs:
        org_id = str(org["_id"])
        org_owners = owners.get(org_id, [])
        out.append(
            OrganisationSummary(
                id=org_id,
                name=org.get("name", ""),
                created_at=as_datetime(org.get("created_at")),
                members_by_role=members.get(org_id, {}),
                active_assignments=assignments.get(org_id, 0),
                retention_years=org.get("retention_years"),
                closes_on=as_date(org.get("closes_on")),
                months_approved=approved.get(org_id, 0),
                last_act_on=last_act.get(org_id),
                owners=len(org_owners),
                all_owners_suspended=bool(org_owners) and all(u in suspended for u in org_owners),
            )
        )
    return out


async def organisation(db: AsyncDatabase, organisation_id: str) -> OrganisationDetail | None:
    try:
        match = {"_id": ObjectId(organisation_id)}
    except InvalidId:
        return None
    found = await summaries(db, match)
    if not found:
        return None
    projects = await db.projects.count_documents({"organisation_id": organisation_id})
    connected = len(
        await db.org_assignments.distinct(
            "project_id",
            {"organisation_id": organisation_id, "private_before": {"$ne": None}},
        )
    )
    by_status: dict[str, int] = {}
    status_cursor = await db.org_timesheets.aggregate(
        [
            {"$match": {"organisation_id": organisation_id}},
            {"$group": {"_id": "$status", "n": {"$sum": 1}}},
        ]
    )
    async for doc in status_cursor:
        by_status[doc["_id"]] = doc["n"]
    return OrganisationDetail(
        summary=found[0],
        projects=projects,
        connected_projects=connected,
        timesheets_by_status=by_status,
        seats_by_month=seats_by_month(await _stays(db, organisation_id), datetime.now(UTC)),
    )


async def _stays(db: AsyncDatabase, organisation_id: str) -> list[Stay]:
    """When each of its members was in, and nothing of who they are."""
    cursor = db.org_members.find(
        {"organisation_id": organisation_id},
        projection={"_id": 0, "joined_at": 1, "left_at": 1, "earlier": 1},
    )
    stays: list[Stay] = []
    async for doc in cursor:
        stays += [Stay(**stay) for stay in [*doc.pop("earlier", []), doc]]
    return stays


async def organisation_audit(
    db: AsyncDatabase, organisation_id: str, limit: int = 200
) -> list[OrgAuditRow]:
    """The log without each event's `details`, which carry what the
    organisation wrote — a reopen's reason, a project's or a team's
    name. The projection is the wall here, and the wall test plants a
    sentinel in a details field to hold it."""
    cursor = (
        db.org_audit.find(
            {"organisation_id": organisation_id},
            projection=[
                "at",
                "event",
                "actor_user_id",
                "actor_kind",
                "subject_user_id",
                "project_id",
            ],
        )
        .sort("at", -1)
        .limit(limit)
    )
    return [
        OrgAuditRow(
            at=as_datetime(doc.get("at")) or datetime.now(UTC),
            event=doc.get("event", ""),
            actor_user_id=doc.get("actor_user_id"),
            actor_kind=doc.get("actor_kind")
            or ("member" if doc.get("actor_user_id") else "system"),
            subject_user_id=doc.get("subject_user_id"),
            project_id=doc.get("project_id"),
        )
        async for doc in cursor
    ]
