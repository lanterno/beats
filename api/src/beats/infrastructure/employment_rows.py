"""The absence requests and timesheets of an organisation's members: the part
of `MongoOrganisationStore` that employment added (docs/organisations.md,
stage 3), scoped by organisation as the rest of it is.
"""

from collections.abc import Collection, Iterable, Sequence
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


def _figure_fields(
    frozen: FrozenMonth | None,
    counted_days: Sequence[CountedDays],
    counted_projects: CountedProjects | None,
) -> tuple[dict[str, Any], dict[str, str]]:
    """What an approval stores, as a `$set` and an `$unset`. `frozen` keeps its
    None fields, which it cannot be read back without."""
    fields: dict[str, Any] = {
        "frozen": frozen.model_dump(mode="json") if frozen is not None else None,
        "counted_days": [run.model_dump(mode="json") for run in counted_days] or None,
        "counted_projects": counted_projects.model_dump(mode="json") if counted_projects else None,
    }
    there = {field: value for field, value in fields.items() if value is not None}
    return there, {field: "" for field in fields if field not in there}


def _figures(sheet: OrgTimesheet) -> tuple[dict[str, Any], dict[str, str]]:
    return _figure_fields(sheet.frozen, sheet.counted_days or [], sheet.counted_projects)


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
        steps: int | None = None,
    ) -> OrgTimesheet | None:
        """Move a sheet between states, only from the states named — so an
        approval cannot land on a sheet approved by someone else a moment
        before, and a reopen only opens what is approved. With `steps`, only
        while its history has no more of them: every move adds one, so the
        sheet is still the one that was read. An approval given while the
        member's rows move says so in the same write (`approved_moving`)."""
        oid = oid_or_none(sheet_id)
        if oid is None:
            return None
        sets: dict[str, Any] = {
            "status": status.value,
            "decided_at": at.isoformat(),
            "decided_by": decided_by,
            "comment": comment,
        }
        figures, without = _figure_fields(frozen, counted_days, counted_projects)
        step = {
            "at": at.isoformat(),
            "by": decided_by,
            "action": status.value,
            "comment": comment,
        }
        # Literal, since a pipeline would read a comment that starts with a "$" as a field.
        written: dict[str, Any] = {f: {"$literal": v} for f, v in (sets | figures).items()}
        written["history"] = {
            "$concatArrays": [{"$ifNull": ["$history", []]}, [{"$literal": step}]]
        }
        while_moving = {"$and": [{"$eq": ["$moving", True]}, status is TimesheetStatus.APPROVED]}
        written["approved_moving"] = {"$cond": [while_moving, True, "$$REMOVE"]}
        # Any move between states settles the terms question: a reopen drops
        # the frozen figures and the mark with them, and a re-approval
        # freezes against the terms now in force (decision 23).
        gone = ["superseded_at", "superseded_by", *without]
        query: dict[str, Any] = {
            "_id": oid,
            "organisation_id": organisation_id,
            "status": {"$in": [state.value for state in only_from]},
        }
        if steps is not None:
            query[f"history.{steps}"] = {"$exists": False}
        doc = await self.timesheets.find_one_and_update(
            query,
            [{"$set": written}, {"$unset": gone}],
            return_document=ReturnDocument.AFTER,
        )
        return load_document(OrgTimesheet, doc) if doc else None

    async def correct_approval(
        self, approved: OrgTimesheet, corrected: OrgTimesheet
    ) -> OrgTimesheet | None:
        """Give an approval the figures of `corrected`, and nothing else of it.
        None where it is no longer the one read: decided again, marked by a
        contract write, or moved, or being moved, by a merge or an erasure."""
        was, was_not = _figures(approved)
        sets, unset = _figures(corrected)
        doc = await self.timesheets.find_one_and_update(
            {
                "_id": oid_or_none(approved.id or ""),
                "organisation_id": approved.organisation_id,
                "project_id": approved.project_id,
                "user_id": approved.user_id,
                "status": TimesheetStatus.APPROVED.value,
                "history": {"$size": len(approved.history)},
                "superseded_at": None,
                "moving": approved.moving,
                **dict.fromkeys(was_not),
                **was,
            },
            {"$set": sets, **({"$unset": unset} if unset else {})},
            return_document=ReturnDocument.AFTER,
        )
        return load_document(OrgTimesheet, doc) if doc else None

    async def withdraw_approval(self, before: OrgTimesheet, *, approved_at: datetime) -> None:
        """Take back the approval given at that instant, and all that was
        written on the sheet since: it is again as `before` has it. Who decided
        it then is read off that step of its history as stored, where somebody
        erased meanwhile is a tombstone."""
        was: dict[str, Any] = {
            "status": before.status.value,
            "history": {"$slice": ["$history", len(before.history)]},
        }
        gone = ["frozen", "counted_days", "counted_projects", "superseded_at", "superseded_by"]
        gone.append("approved_moving")
        steps: list[dict[str, Any]] = [{"$set": was}]
        if before.decided_at is None:
            gone += ["decided_at", "decided_by", "comment"]
        else:
            at = before.decided_at.isoformat()
            step = {"$filter": {"input": "$history", "cond": {"$eq": ["$$this.at", at]}}}
            decider = {"$let": {"vars": {"step": {"$last": step}}, "in": "$$step.by"}}
            decided = {
                "decided_at": at,
                "decided_by": {"$ifNull": [decider, before.decided_by]},
                "comment": {"$literal": before.comment},
            }
            steps.append({"$set": decided})
        steps.append({"$unset": gone})
        await self.timesheets.update_one(
            {
                "_id": oid_or_none(before.id or ""),
                "organisation_id": before.organisation_id,
                "status": TimesheetStatus.APPROVED.value,
                "decided_at": approved_at.isoformat(),
            },
            steps,
        )

    async def mark_moving(self, organisation_id: str, who: Collection[str]) -> None:
        """Before their rows move from one project to another. An approval
        being given meanwhile keeps its first figures (`correct_approval`)
        rather than ones read off rows half moved."""
        await self.timesheets.update_many(
            {"organisation_id": organisation_id, "user_id": {"$in": list(who)}},
            {"$set": {"moving": True}},
        )

    async def mark_moved(self, organisation_id: str, who: Collection[str], source: str) -> None:
        """After it. A sheet left on `source` keeps its mark: no hours are
        there any more to read its month off."""
        await self.timesheets.update_many(
            {
                "organisation_id": organisation_id,
                "user_id": {"$in": list(who)},
                "project_id": {"$ne": source},
            },
            {"$set": {"moving": False}},
        )

    async def mark_late(self, organisation_id: str, target: str, by: str, at: datetime) -> None:
        """Mark the approvals given while a merge into `target` moved the rows
        (`approved_moving`), as a contract write marks those it moves. Only
        where the merge can have moved their hours: the target's own, and those
        whose contract counts other projects."""
        await self.timesheets.update_many(
            {
                "organisation_id": organisation_id,
                "status": TimesheetStatus.APPROVED.value,
                "approved_moving": True,
                "$or": [{"project_id": target}, {"counted_projects": {"$ne": None}}],
            },
            {
                "$set": {"superseded_at": at.isoformat(), "superseded_by": by},
                "$push": {"history": {"at": at.isoformat(), "by": by, "action": "terms_changed"}},
                "$unset": {"approved_moving": ""},
            },
        )

    async def repoint_counted(self, organisation_id: str, source: str, target: str) -> None:
        """After a merge, the days and hours an approved month counted on the
        source are the target's, where their sessions are now. The target is
        added before the source goes, so that a month never names neither."""
        await self.timesheets.update_many(
            {"organisation_id": organisation_id, "counted_days.project_id": source},
            {"$set": {"counted_days.$[run].project_id": target}},
            array_filters=[{"run.project_id": source}],
        )
        named = "counted_projects.project_ids"
        holding = {"organisation_id": organisation_id, named: source}
        await self.timesheets.update_many(holding, {"$addToSet": {named: target}})
        await self.timesheets.update_many(holding, {"$pull": {named: source}})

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
