"""What a deleted organisation hands back to its members (docs/organisations.md,
decision 29): who holds rows on a project, the personal copy of it, the rows
moved to that copy, and before any of it the balance a contract had over
several projects (decision 39). The part of `MongoOrganisationStore` that goes
by person and project rather than by organisation.
"""

from collections.abc import Collection
from datetime import date, datetime
from typing import Any

from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.models import PERSONAL_FIELDS, BalanceAdjustment, OrgAssignment, OrgProject
from beats.domain.ports import MemberRows
from beats.infrastructure.contract_repositories import (
    MongoAbsenceRepository,
    MongoAdjustmentRepository,
)
from beats.infrastructure.organisation_documents import member_row_collections
from beats.infrastructure.project_references import (
    repoint_assistant_records,
    repoint_plans_and_windows,
)
from beats.infrastructure.project_repositories import MongoBeatRepository
from beats.infrastructure.repositories import serialize_to_document


class MongoClosingRows:
    """What `MongoOrganisationStore` inherits, so that the service still has
    one store."""

    def __init__(self, db: AsyncDatabase):
        self._db = db  # a hand-back repoints member rows across users, as erasure does
        self.projects: AsyncCollection = db.projects
        self.assignments: AsyncCollection = db.org_assignments

    async def rows_of_member(
        self,
        user_id: str,
        project_id: str,
        others: Collection[str],
        *,
        since: datetime,
        first: date,
        last: date,
    ) -> MemberRows:
        """One member's rows on a project and their sessions on `others`,
        through their own repositories and so whatever the stamp says: what
        their page of the project is read from, which the copy they are handed
        has to agree with. Read once, as the organisation is deleted."""
        beats = MongoBeatRepository(self._db.timeLogs, user_id)
        absences = MongoAbsenceRepository(self._db.absences, user_id)
        adjustments = MongoAdjustmentRepository(self._db.balance_adjustments, user_id)
        return MemberRows(
            beats=await beats.list_by_project(project_id, since),
            elsewhere=await beats.started_since(others, since),
            absences=await absences.list_by_project(project_id, first, last),
            adjustments=await adjustments.list_by_project(project_id, first, last),
        )

    async def write_closing_reset(self, user_id: str, reset: BalanceAdjustment) -> None:
        """The one adjustment written for a member that nobody entered: in
        place of whatever is on its day, which it has counted."""
        await MongoAdjustmentRepository(self._db.balance_adjustments, user_id).upsert(reset)

    async def clear_reach(self, assignment: OrgAssignment, ended_on: date | None) -> None:
        """The contract counts its own project alone from here, as the copy
        that is about to be handed back will, and is over on `ended_on` if one
        is given. One write, so that a run that stopped leaves both or
        neither."""
        changes: dict[str, Any] = {"$unset": {"reach": ""}}
        if ended_on is not None:
            changes["$set"] = {"contract.ended_on": ended_on.isoformat()}
        await self.assignments.update_one(
            {
                "organisation_id": assignment.organisation_id,
                "project_id": assignment.project_id,
                "user_id": assignment.user_id,
            },
            changes,
        )

    async def row_owner_ids(self, project_id: str) -> set[str]:
        """Who holds rows on this project, or only a note an assistant left
        them — tombstones left out, since a deleted account has nobody to hand
        anything back to."""
        owners: set[str] = set()
        rows = [collection for _, collection in member_row_collections(self._db)]
        for collection in (*rows, self._db.assistant_notes):
            owners.update(await collection.distinct("user_id", {"project_id": project_id}))
        return {o for o in owners if not o.startswith("erased:")}

    async def hand_back_project(
        self, project: OrgProject, user_id: str, assignment: OrgAssignment | None, archived: bool
    ) -> str:
        """The connect, run backwards for one member: a personal project
        carrying the organisation's fields as they stood and the member's
        own half off their assignment — the contract among them, whoever
        held the pen; with the organisation gone, it is the member's again."""
        doc: dict[str, Any] = {
            "user_id": user_id,
            "name": project.name,
            "kind": project.kind.value,
            "archived": archived,
        }
        for field in ("description", "color", "github_repo", "category"):
            value = getattr(project, field)
            if value is not None:
                doc[field] = value
        if assignment is not None:
            personal = serialize_to_document(
                assignment.model_dump(mode="json", include=set(PERSONAL_FIELDS), exclude_none=True)
            )
            doc.update(personal)
        result = await self.projects.insert_one(doc)
        return str(result.inserted_id)

    async def repoint_member_rows(
        self, project_id: str, user_id: str, new_project_id: str
    ) -> dict[str, int]:
        """One member's rows move to their handed-back project and stop
        being anyone's record: the stamp goes with the organisation, and so
        does the mark of one that had expired. Their
        weekly-plan budgets and flow windows on it move too, for the reason
        they do in a merge — the document they name is about to go.

        An assistant token limited to the project does not follow: the copy
        is a project nobody gave it, and one handed to a member who had left
        would give the token back what their leaving ended (docs/mcp.md)."""
        moved: dict[str, int] = {}
        for name, collection in member_row_collections(self._db):
            result = await collection.update_many(
                {"project_id": project_id, "user_id": user_id},
                {
                    "$set": {"project_id": new_project_id},
                    "$unset": {"organisation_id": "", "expired_from": ""},
                },
            )
            moved[name] = result.modified_count
        moved.update(
            await repoint_plans_and_windows(self._db, project_id, new_project_id, user_id=user_id)
        )
        await repoint_assistant_records(self._db, project_id, new_project_id, user_id=user_id)
        return moved
