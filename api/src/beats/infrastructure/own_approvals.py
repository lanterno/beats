"""One person's own months and absence requests, for the coach's tools.

The organisation's routes answer a decider with everyone's
(docs/organisations.md); this reads for the person alone, whatever role they
hold. The user is bound where it is built and is in every read of a row here,
so no answer of it can hold another member's.
"""

from collections.abc import Iterable, Sequence

from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.models import OrgAbsenceRequest, OrgTimesheet, Project
from beats.domain.ports import OwnAbsenceRequest, OwnApprovals, OwnTimesheet
from beats.infrastructure.organisations import MongoOrganisationStore


class MongoOwnApprovals:
    """Satisfies `OwnApprovalsReader`. With `given`, for those projects
    alone, and only the organisations they belong to are named."""

    def __init__(self, db: AsyncDatabase, user_id: str, given: Sequence[Project] | None = None):
        self._store = MongoOrganisationStore(db)
        self._user_id = user_id
        self._given = given

    async def recent(self, limit: int) -> OwnApprovals:
        """In the organisations the person is in now: the routes refuse a
        former member too."""
        memberships = await self._store.memberships_of(self._user_id)
        organisations = await self._store.get_organisations(
            m.organisation_id for m in memberships if m.active
        )
        if self._given is not None:
            theirs = {p.organisation.id for p in self._given if p.organisation is not None}
            organisations = {i: o for i, o in organisations.items() if i in theirs}
        sheets: list[OrgTimesheet] = []
        requests: list[OrgAbsenceRequest] = []
        for organisation_id in organisations:
            sheets += await self._store.list_timesheets(organisation_id, user_id=self._user_id)
            requests += await self._store.list_absence_requests(
                organisation_id, user_id=self._user_id
            )
        if self._given is not None:
            ids = {p.id for p in self._given}
            sheets = [s for s in sheets if s.project_id in ids]
            requests = [r for r in requests if r.project_id in ids]
        sheets.sort(key=lambda s: s.month, reverse=True)
        requests.sort(key=lambda r: r.requested_at, reverse=True)
        projects = await self._project_names([*sheets[:limit], *requests[:limit]])
        return OwnApprovals(
            organisations=[o.name for o in organisations.values()],
            timesheets=[
                OwnTimesheet(
                    organisation=organisations[s.organisation_id].name,
                    project=projects.get(s.project_id),
                    sheet=s,
                )
                for s in sheets[:limit]
            ],
            more_timesheets=len(sheets) > limit,
            requests=[
                OwnAbsenceRequest(
                    organisation=organisations[r.organisation_id].name,
                    project=projects.get(r.project_id),
                    request=r,
                )
                for r in requests[:limit]
            ],
            more_requests=len(requests) > limit,
        )

    async def _project_names(
        self, rows: Iterable[OrgTimesheet | OrgAbsenceRequest]
    ) -> dict[str, str]:
        wanted: dict[str, set[str]] = {}
        for row in rows:
            wanted.setdefault(row.organisation_id, set()).add(row.project_id)
        names: dict[str, str] = {}
        for organisation_id, project_ids in wanted.items():
            found = await self._store.project_names(organisation_id, project_ids)
            names |= {project_id: project.name for project_id, project in found.items()}
        return names
