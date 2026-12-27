"""The absence requests and timesheets of an organisation's members: the part
of `MongoOrganisationStore` that employment added (docs/organisations.md,
stage 3), scoped by organisation as the rest of it is.
"""

from collections.abc import Iterable, Sequence
from datetime import date, datetime
from typing import Any

from pymongo import ReturnDocument
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.models import (
    CountedDays,
    CountedProjects,
    FrozenMonth,
    OrgAbsenceRequest,
    OrgTimesheet,
    RequestStatus,
    TimesheetStatus,
)
from beats.infrastructure.organisation_documents import (
    dump_document,
    load_document,
    oid_or_none,
)
from beats.infrastructure.project_repositories import mark_timesheets_superseded


class MongoEmploymentRows:
    """What `MongoOrganisationStore` inherits, so that the service still has
    one store."""

    def __init__(self, db: AsyncDatabase):
        self.absence_requests: AsyncCollection = db.org_absence_requests
        self.timesheets: AsyncCollection = db.org_timesheets

    # --- absence requests (stage 3) ---------------------------------------------

    async def create_absence_request(self, request: OrgAbsenceRequest) -> OrgAbsenceRequest:
        data = dump_document(request)
        result = await self.absence_requests.insert_one(data)
        return load_document(OrgAbsenceRequest, {**data, "_id": result.inserted_id})

    async def get_absence_request(
        self, organisation_id: str, request_id: str
    ) -> OrgAbsenceRequest | None:
        oid = oid_or_none(request_id)
        if oid is None:
            return None
        doc = await self.absence_requests.find_one({"_id": oid, "organisation_id": organisation_id})
        return load_document(OrgAbsenceRequest, doc) if doc else None

    async def list_absence_requests(
        self,
        organisation_id: str,
        *,
        user_id: str | None = None,
        pending_only: bool = False,
    ) -> list[OrgAbsenceRequest]:
        query: dict[str, Any] = {"organisation_id": organisation_id}
        if user_id is not None:
            query["user_id"] = user_id
        if pending_only:
            query["status"] = RequestStatus.PENDING.value
        docs = await self.absence_requests.find(query).sort("requested_at", -1).to_list(length=None)
        return [load_document(OrgAbsenceRequest, doc) for doc in docs]

    async def decide_absence_request(
        self,
        organisation_id: str,
        request_id: str,
        status: RequestStatus,
        decided_by: str,
        at: datetime,
        comment: str | None,
    ) -> OrgAbsenceRequest | None:
        """Decide a pending request; one already decided resolves to None, so
        two deciders racing cannot both write the absence."""
        oid = oid_or_none(request_id)
        if oid is None:
            return None
        doc = await self.absence_requests.find_one_and_update(
            {
                "_id": oid,
                "organisation_id": organisation_id,
                "status": RequestStatus.PENDING.value,
            },
            {
                "$set": {
                    "status": status.value,
                    "decided_at": at.isoformat(),
                    "decided_by": decided_by,
                    "comment": comment,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        return load_document(OrgAbsenceRequest, doc) if doc else None

    async def withdraw_absence_request(
        self, organisation_id: str, request_id: str, user_id: str
    ) -> bool:
        """The asker takes a pending request back; a decided one stays."""
        oid = oid_or_none(request_id)
        if oid is None:
            return False
        result = await self.absence_requests.delete_one(
            {
                "_id": oid,
                "organisation_id": organisation_id,
                "user_id": user_id,
                "status": RequestStatus.PENDING.value,
            }
        )
        return result.deleted_count > 0

    # --- timesheets (stage 3) ------------------------------------------------------

    async def upsert_timesheet(self, sheet: OrgTimesheet) -> OrgTimesheet:
        """Submit, or resubmit: one document per (project, member, month),
        its history appended to. Never touches an approved sheet — the
        filter excludes it, so a resubmission racing an approval loses.

        A field the sheet clears is `$unset`, not left out. `_dump` excludes
        None, so resubmitting a sheet that was sent back used to keep the
        decider, the instant and the "changes requested" comment of the
        decision it was answering: the sheet read as submitted and still
        carried the complaint (#413)."""
        data = dump_document(sheet)
        data.pop("_id", None)
        history = data.pop("history", [])
        cleared = {
            field: ""
            for field in (
                "decided_at",
                "decided_by",
                "comment",
                "frozen",
                "counted_days",
                "counted_projects",
            )
            if getattr(sheet, field) is None
        }
        changes: dict[str, Any] = {"$set": data, "$push": {"history": {"$each": history}}}
        if cleared:
            changes["$unset"] = cleared
        doc = await self.timesheets.find_one_and_update(
            {
                "project_id": sheet.project_id,
                "user_id": sheet.user_id,
                "month": data["month"],
                "status": {"$ne": TimesheetStatus.APPROVED.value},
            },
            changes,
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        if doc is None:
            raise RuntimeError("upsert of OrgTimesheet returned no document")
        return load_document(OrgTimesheet, doc)

    async def get_timesheet(self, organisation_id: str, sheet_id: str) -> OrgTimesheet | None:
        oid = oid_or_none(sheet_id)
        if oid is None:
            return None
        doc = await self.timesheets.find_one({"_id": oid, "organisation_id": organisation_id})
        return load_document(OrgTimesheet, doc) if doc else None

    async def find_timesheet(
        self, project_id: str, user_id: str, month: date
    ) -> OrgTimesheet | None:
        doc = await self.timesheets.find_one(
            {"project_id": project_id, "user_id": user_id, "month": month.isoformat()}
        )
        return load_document(OrgTimesheet, doc) if doc else None

    async def list_timesheets(
        self,
        organisation_id: str,
        *,
        user_id: str | None = None,
        month: date | None = None,
        project_id: str | None = None,
    ) -> list[OrgTimesheet]:
        query: dict[str, Any] = {"organisation_id": organisation_id}
        if user_id is not None:
            query["user_id"] = user_id
        if month is not None:
            query["month"] = month.isoformat()
        if project_id is not None:
            query["project_id"] = project_id
        docs = await self.timesheets.find(query).sort("month", -1).to_list(length=None)
        return [load_document(OrgTimesheet, doc) for doc in docs]

    async def set_timesheet_state(
        self,
        organisation_id: str,
        sheet_id: str,
        *,
        status: TimesheetStatus,
        only_from: Iterable[TimesheetStatus],
        decided_by: str,
        at: datetime,
        comment: str | None,
        frozen: FrozenMonth | None,
        counted_days: Sequence[CountedDays],
        counted_projects: CountedProjects | None,
    ) -> OrgTimesheet | None:
        """Move a sheet between states, only from the states named — so an
        approval cannot land on a sheet approved by someone else a moment
        before, and a reopen only opens what is approved."""
        oid = oid_or_none(sheet_id)
        if oid is None:
            return None
        sets: dict[str, Any] = {
            "status": status.value,
            "decided_at": at.isoformat(),
            "decided_by": decided_by,
            "comment": comment,
        }
        if frozen is not None:
            sets["frozen"] = frozen.model_dump(mode="json")
        if counted_days:
            sets["counted_days"] = [run.model_dump(mode="json") for run in counted_days]
        if counted_projects is not None:
            sets["counted_projects"] = counted_projects.model_dump(mode="json")
        changes: dict[str, Any] = {
            "$set": sets,
            "$push": {
                "history": {
                    "at": at.isoformat(),
                    "by": decided_by,
                    "action": status.value,
                    "comment": comment,
                }
            },
        }
        # Any move between states settles the terms question: a reopen drops
        # the frozen figures and the mark with them, and a re-approval
        # freezes against the terms now in force (decision 23).
        unset: dict[str, Any] = {"superseded_at": "", "superseded_by": ""}
        if frozen is None and status is not TimesheetStatus.APPROVED:
            unset["frozen"] = ""
        if not counted_days:
            unset["counted_days"] = ""
        if counted_projects is None:
            unset["counted_projects"] = ""
        changes["$unset"] = unset
        doc = await self.timesheets.find_one_and_update(
            {
                "_id": oid,
                "organisation_id": organisation_id,
                "status": {"$in": [state.value for state in only_from]},
            },
            changes,
            return_document=ReturnDocument.AFTER,
        )
        return load_document(OrgTimesheet, doc) if doc else None

    async def repoint_counted(self, organisation_id: str, source_id: str, target_id: str) -> None:
        """After a merge, the days and hours an approved month counted on the
        source are the target's, where their sessions are now. The target is
        added before the source goes, so that a month never names neither."""
        await self.timesheets.update_many(
            {"organisation_id": organisation_id, "counted_days.project_id": source_id},
            {"$set": {"counted_days.$[run].project_id": target_id}},
            array_filters=[{"run.project_id": source_id}],
        )
        named = "counted_projects.project_ids"
        holding = {"organisation_id": organisation_id, named: source_id}
        await self.timesheets.update_many(holding, {"$addToSet": {named: target_id}})
        await self.timesheets.update_many(holding, {"$pull": {named: source_id}})

    async def mark_timesheets_superseded(
        self,
        organisation_id: str,
        project_id: str,
        user_id: str,
        *,
        from_day: date,
        by: str,
        at: datetime,
    ) -> int:
        """The employer's contract write marking the approved months it moves
        — the same write the member's makes (`mark_timesheets_superseded` in
        `project_repositories.py`), bound to the organisation."""
        return await mark_timesheets_superseded(
            self.timesheets,
            project_id=project_id,
            user_id=user_id,
            from_day=from_day,
            by=by,
            at=at,
            organisation_id=organisation_id,
        )
