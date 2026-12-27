"""Employment — stage 3 of organisations, and stage 4's scale pieces
(docs/organisations.md).

Stage 2 built the wall; this turns the day-job contract into something two
parties agree on. `EmploymentService` extends `OrganisationService` — same
membership resolution, same audit, same record reads — and adds:

- **Managed contracts.** The employer writes the contract on an assignment
  (`contract_managed`); the member reads their week and balance as ever,
  and their own writes to the contract, the absences and the balance
  adjustments answer 409 `CONTRACT_MANAGED`.
- **Absence requests.** On a managed assignment the member asks; a decider
  approves — which writes the absence, stamped — or declines with a comment.
- **Timesheets.** A member submits a month once it has ended; a decider
  approves, or asks for changes with a comment. Approval **freezes** the
  figures as they stood (`FrozenMonth`) — the first stored derived figure in
  the system — and from then on every write dated inside the month is
  refused (409 `PERIOD_APPROVED`), so the live arithmetic cannot silently
  leave the frozen number behind. Reopening needs a reason and is recorded;
  it lifts the lock and drops the frozen figures until re-approval.
- **Admin-entered time**, stamped and marked with who entered it, on the
  member's own timeline.
- **The compliance record** (`compliance.py`): per person, per day, with
  the warnings a working-time authority would raise, derived on every read.
- **Teams and scope** (stage 4): a manager decides and reads for the
  members of the teams they are in; a viewer reads everything and changes
  nothing; both through the same reads the record already has.

Months are the organisation's own timezone's: the lock, the freeze and the
compliance day all bucket by it, so two deciders in two countries agree on
what "September" was.
"""

from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta
from typing import Any

from beats.domain.approval import Approval, SheetStanding, freeze_month, sheet_standings
from beats.domain.billing import utc_range
from beats.domain.ceilings import check_assigned_contract_fits
from beats.domain.company_holidays import (
    CompanyDaysChange,
    CompanyHolidays,
    CompanyHolidayScope,
    change_company_days,
    common_company_days,
    company_holiday_scope,
)
from beats.domain.compliance import compliance_csv, read_span
from beats.domain.contract_rules import (
    check_contract_rules_for,
    keep_unsent_contract_fields,
    reconcile_adjustments,
)
from beats.domain.contracts import contract_diverges_from
from beats.domain.exceptions import (
    AbsenceRequestNotFound,
    MemberAdjustment,
    MonthNotEnded,
    NotADayJob,
    NotAssigned,
    NotManaged,
    OrganisationNotFound,
    OrganisationRoleRequired,
    OutsideManagerScope,
    PeriodApproved,
    ProjectNotFound,
    RequestAlreadyDecided,
    TeamNotFound,
    TimesheetAlreadyApproved,
    TimesheetNotFound,
)
from beats.domain.member_audit import member_facing
from beats.domain.models import (
    Absence,
    Beat,
    CompanyHoliday,
    Contract,
    ContractReach,
    CountedBy,
    FrozenMonth,
    OrgAbsenceRequest,
    OrgAssignment,
    OrgAuditEvent,
    OrgRole,
    OrgTeam,
    OrgTimesheet,
    ProjectKind,
    RequestStatus,
    TimesheetAction,
    TimesheetEvent,
    TimesheetStatus,
)
from beats.domain.month_sheet import MonthSheet, record_sheets
from beats.domain.organisation_record import (
    Record,
    RecordEntry,
    assemble_record,
    organisation_zone,
    record_entry,
)
from beats.domain.organisations import Member, OrganisationService
from beats.domain.ports import ContractAdjustments
from beats.domain.reach_guards import (
    ReachBalances,
    balances_under,
    check_reach_write,
    mark_moved,
    moved_by,
    reach_taken_by,
    refuse_day_off,
    refuse_locked_elsewhere,
    write_reach,
)
from beats.domain.retention import effective_retention_years, retention_cutoff
from beats.domain.timesheet import month_end
from beats.domain.utils import local_date


def month_of(day: date) -> date:
    return day.replace(day=1)


def _reach_told(reach: ContractReach | None) -> str:
    """What a contract counts, as the audit log says it: its own project, all
    of them, or all from a day."""
    if reach is None:
        return "own"
    return reach.from_day.isoformat() if reach.from_day else "all"


class EmploymentService(OrganisationService):
    """Stage 3 and 4 on top of the stage 2 service: same store, same record
    reads, same audit trail."""

    # --- who may act on whom -------------------------------------------------

    async def _decider_scope(
        self, organisation_id: str, actor: str
    ) -> tuple[Member, set[str] | None]:
        """The actor's membership and who they decide for: None for everyone
        (owner, admin), a set for a manager, 403 for a viewer or member."""
        member = await self._member(organisation_id, actor)
        role = member.membership.role
        if not role.decides:
            raise OrganisationRoleRequired(OrgRole.MANAGER.value)
        if role is OrgRole.MANAGER:
            return member, await self.store.manager_scope(organisation_id, actor)
        return member, None

    async def _decider(self, organisation_id: str, actor: str, target: str) -> Member:
        """The actor's membership, provided they decide for `target`: an
        owner or admin for anyone, a manager for the members of their teams.
        A viewer or member is 403 whoever the target is."""
        member, scope = await self._decider_scope(organisation_id, actor)
        if scope is not None and target not in scope:
            raise OutsideManagerScope()
        return member

    async def _reader_scope(self, organisation_id: str, actor: str) -> set[str] | None:
        """Who the actor may read in the record: None for everyone (owner,
        admin, viewer), a set for a manager, 403 for a member."""
        member = await self._member(organisation_id, actor)
        role = member.membership.role
        if not role.reads_record:
            raise OrganisationRoleRequired(OrgRole.VIEWER.value)
        if role is OrgRole.MANAGER:
            return await self.store.manager_scope(organisation_id, actor)
        return None

    async def _active_assignment(
        self, organisation_id: str, project_id: str, user_id: str
    ) -> OrgAssignment:
        if await self.store.get_project(organisation_id, project_id) is None:
            raise ProjectNotFound(project_id)
        assignment = await self.store.assignment(organisation_id, project_id, user_id)
        if assignment is None or not assignment.active:
            raise NotAssigned()
        return assignment

    # --- teams (stage 4) ------------------------------------------------------

    async def teams(self, organisation_id: str, actor: str) -> list[OrgTeam]:
        """The teams. Anyone who reads the record may see them — a manager
        has to be able to see their own scope."""
        member = await self._member(organisation_id, actor)
        if not member.membership.role.reads_record:
            raise OrganisationRoleRequired(OrgRole.VIEWER.value)
        return await self.store.list_teams(organisation_id)

    async def _team_members(self, organisation_id: str, member_ids: list[str]) -> list[str]:
        """The given ids, narrowed to active members, deduplicated in order."""
        active = {m.user_id for m in await self.store.list_members(organisation_id) if m.user_id}
        seen: set[str] = set()
        kept: list[str] = []
        for member_id in member_ids:
            if member_id in active and member_id not in seen:
                seen.add(member_id)
                kept.append(member_id)
        return kept

    async def create_team(
        self, organisation_id: str, actor: str, name: str, member_ids: list[str]
    ) -> OrgTeam:
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        team = await self.store.create_team(
            OrgTeam(
                organisation_id=organisation_id,
                name=name,
                member_ids=await self._team_members(organisation_id, member_ids),
                created_at=self._now(),
            )
        )
        await self._audit(organisation_id, actor, "team.created", name=name, team_id=team.id)
        return team

    async def update_team(
        self, organisation_id: str, actor: str, team_id: str, name: str, member_ids: list[str]
    ) -> OrgTeam:
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        existing = await self.store.get_team(organisation_id, team_id)
        if existing is None:
            raise TeamNotFound()
        updated = await self.store.update_team(
            organisation_id,
            existing.model_copy(
                update={
                    "name": name,
                    "member_ids": await self._team_members(organisation_id, member_ids),
                }
            ),
        )
        if updated is None:
            raise TeamNotFound()
        await self._audit(organisation_id, actor, "team.updated", name=name, team_id=team_id)
        return updated

    async def delete_team(self, organisation_id: str, actor: str, team_id: str) -> None:
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        if not await self.store.delete_team(organisation_id, team_id):
            raise TeamNotFound()
        await self._audit(organisation_id, actor, "team.deleted", team_id=team_id)

    # --- managed contracts (stage 3) -----------------------------------------------

    async def read_contract(
        self, organisation_id: str, actor: str, project_id: str, user_id: str
    ) -> tuple[OrgAssignment, CountedBy | None]:
        """The assignment with its contract, for the decider editing it, and
        the contract on another project that counts all of the member's hours
        over the same days, which would refuse this one a reach."""
        member = await self._decider(organisation_id, actor, user_id)
        assignment = await self._active_assignment(organisation_id, project_id, user_id)
        return assignment, await self._reach_taken_by(member, assignment)

    async def reach_balances(
        self,
        organisation_id: str,
        actor: str,
        project_id: str,
        user_id: str,
        reach: ContractReach | None,
    ) -> ReachBalances:
        """Today's balance as the contract counts and as it would with that
        reach, stored nowhere, for the decider choosing it."""
        organisation = (await self._decider(organisation_id, actor, user_id)).organisation
        assignment = await self._active_assignment(organisation_id, project_id, user_id)
        await self._refuse_no_day_job(organisation_id, project_id)
        today = self._today(organisation)
        return await balances_under(
            self.store, self.records, organisation, assignment, reach, today
        )

    async def _refuse_no_day_job(self, organisation_id: str, project_id: str) -> None:
        """`check_contract_rules_for` validates through a shell day job, so
        without this the employer could put a contract on a freelance or side
        project, which the member's own route refuses."""
        project = await self.store.get_project(organisation_id, project_id)
        if project is None:
            raise ProjectNotFound(project_id)
        if project.kind is not ProjectKind.DAY_JOB:
            raise NotADayJob()

    async def _reach_taken_by(self, member: Member, assignment: OrgAssignment) -> CountedBy | None:
        organisation = member.organisation
        return await reach_taken_by(self.store, organisation, assignment, self._today(organisation))

    async def set_contract(
        self,
        organisation_id: str,
        actor: str,
        project_id: str,
        user_id: str,
        contract: Contract | None,
        managed: bool,
        adjustments: ContractAdjustments,
        reach: ContractReach | None = None,
        keep_reach: bool = True,
    ) -> tuple[OrgAssignment, CountedBy | None]:
        """Write the employer's contract on an assignment, or hand it back.

        With `managed`, the terms are the employer's from here: the member's
        own contract, absence and adjustment writes on the project answer
        409 CONTRACT_MANAGED, and absences go through requests. The contract
        replaces what the assignment had — taking one under management starts
        from the terms the member recorded, so nothing is rewritten silently
        (the roadmap's "contract disagreement": the employer's terms arrive
        as an audited act, never as a surprise recomputation). A holiday
        list or vacation entitlement the body leaves out is kept, as on the
        member's own route. With `managed` false the contract stays as sent
        (or as it was, when None) and the member resumes writing it.

        Decision 21: one set of rules validates a contract whoever writes
        it. Both of the ones this used to skip are here (#412) — only a day
        job carries a contract, and a first day moved later past a balance
        adjustment is refused rather than dropping it from the balance.

        `reach` is whether the contract counts the member's hours on the
        organisation's other projects too, and from which day (decision 39);
        with `keep_reach` it stays as it was. Handing the contract back leaves
        it as it is, and cannot change it (409 NOT_MANAGED), and without a
        contract there is none. `check_reach_write` has what refuses one, asked
        before the member's adjustments are touched, and `write_reach` asks
        again of what was written beside it.
        """
        member = await self._decider(organisation_id, actor, user_id)
        await self._active_assignment(organisation_id, project_id, user_id)
        await self._refuse_no_day_job(organisation_id, project_id)
        while True:  # again from the start where the assignment changed under it
            assignment = await self._active_assignment(organisation_id, project_id, user_id)
            wanted = assignment.reach if keep_reach else reach
            if not managed and wanted != assignment.reach:
                raise NotManaged()
            assignments = await self.store.counting_assignments(organisation_id, user_id=user_id)
            sent = contract or assignment.contract
            after = assignment.model_copy(
                update={
                    "contract": sent,
                    "contract_managed": managed,
                    "reach": wanted if sent is not None else None,
                }
            )
            await check_reach_write(self.store, member.organisation, assignment, after, assignments)
            written = await self._checked_contract(assignment, contract, adjustments)
            details: dict[str, Any] = {"terms": len(written.terms) if written is not None else 0}
            if managed:
                details["reach"] = _reach_told(after.reach)
            ended, ends = (c.ended_on if c else None for c in (assignment.contract, written))
            if ends != ended:
                details["ended_on"] = ends.isoformat() if ends else "none"
            after = after.model_copy(update={"contract": written})
            saved = await write_reach(self.store, member.organisation, assignment, after)
            if saved is not None:
                await self._contract_written(
                    actor,
                    assignment,
                    written,
                    "contract.managed" if managed else "contract.released",
                    moved=moved_by(assignments, after, self._zone(member.organisation)),
                    details=details,
                )
                return saved, await self._reach_taken_by(member, saved)

    async def _checked_contract(
        self,
        assignment: OrgAssignment,
        contract: Contract | None,
        adjustments: ContractAdjustments,
    ) -> Contract | None:
        """The contract to store on an assignment, or the refusal: every rule
        an employer's contract write obeys, and no contract stored yet. None
        keeps the one there is, so a contract never goes this way and its
        adjustments are never purged after it."""
        if contract is None:
            return assignment.contract
        contract = keep_unsent_contract_fields(contract, assignment.contract)
        check_contract_rules_for(contract, assignment.contract)
        if assignment.contract is None:
            await check_assigned_contract_fits(self.store, assignment.user_id)
        await reconcile_adjustments(
            adjustments, assignment.project_id, assignment.contract, contract
        )
        return contract

    async def _contract_written(
        self,
        actor: str,
        assignment: OrgAssignment,
        contract: Contract | None,
        event: str,
        *,
        details: Mapping[str, Any],
        moved: Mapping[str, date] | None = None,
    ) -> None:
        """Mark the approvals that a contract now stored on `assignment` moves, and
        audit it.

        Never refused for an approved month; the approvals whose figures
        the new contract moves are marked instead (decision 23), from the day
        the two contracts diverge, and so are those of the contracts that gain
        or lose hours on another project by it (`moved`, decision 39)."""
        from_days = dict(moved or {})
        diverges = contract_diverges_from(
            assignment.contract,
            contract,
            assignment.carried.before if assignment.carried is not None else None,
        )
        if diverges is not None:
            own = assignment.project_id
            from_days[own] = min(diverges, from_days.get(own, diverges))
        superseded = await mark_moved(
            self.store,
            assignment.organisation_id,
            assignment.user_id,
            from_days,
            actor,
            self._now(),
        )
        await self._audit(
            assignment.organisation_id,
            actor,
            event,
            project_id=assignment.project_id,
            subject_user_id=assignment.user_id,
            **details,
            superseded_timesheets=superseded,
        )

    # --- the same company holidays for everybody on a project ----------------------

    async def _company_holiday_scope(
        self, organisation_id: str, actor: str, project_id: str
    ) -> CompanyHolidayScope:
        """The active assignments on a day job the actor decides for, by
        whether the organisation manages their contract."""
        _, scope = await self._decider_scope(organisation_id, actor)
        project = await self.store.get_project(organisation_id, project_id)
        if project is None:
            raise ProjectNotFound(project_id)
        if project.kind is not ProjectKind.DAY_JOB:
            raise NotADayJob()
        assignments = await self.store.list_assignments(organisation_id, project_id=project_id)
        return company_holiday_scope(a for a in assignments if scope is None or a.user_id in scope)

    async def company_holidays(
        self, organisation_id: str, actor: str, project_id: str, year: int
    ) -> CompanyHolidays:
        """The company holidays every managed contract in the actor's scope
        has in `year`, how many contracts that is, and who is left out."""
        scope = await self._company_holiday_scope(organisation_id, actor, project_id)
        names = (await self.labels(organisation_id)).members
        return CompanyHolidays(
            days=common_company_days((contract for _, contract in scope.managed), year),
            people=len(scope.managed),
            left_out=[(names.get(a.user_id), a.contract is not None) for a in scope.left_out],
        )

    async def set_company_holidays(
        self,
        organisation_id: str,
        actor: str,
        project_id: str,
        year: int,
        days: list[CompanyHoliday],
        remove: list[date],
        adjustments_for: Callable[[str], ContractAdjustments],
    ) -> int:
        """Add, rename and take away company holidays of `year` on every
        managed contract in the actor's scope; how many it changed. Each is a
        contract write under `set_contract`'s rules, and all are checked
        before the first is stored, so a refusal leaves every one as it was.
        A contract that changed since is worked out again, and passed over once
        it is no longer the organisation's to write."""

        async def write_for(
            assignment: OrgAssignment, contract: Contract
        ) -> tuple[OrgAssignment, Contract | None, CompanyDaysChange] | None:
            change = change_company_days(contract, days, remove)
            if change is None:
                return None
            adjustments = adjustments_for(assignment.user_id)
            return (
                assignment,
                await self._checked_contract(assignment, change.contract, adjustments),
                change,
            )

        scope = await self._company_holiday_scope(organisation_id, actor, project_id)
        writes = [await write_for(*managed) for managed in scope.managed]
        changed = 0
        for write in writes:
            while write is not None:
                assignment, contract, change = write
                if await self.store.write_assigned_contract(
                    assignment, contract, managed=True, reach=assignment.reach
                ):
                    details = {
                        "year": year,
                        "added": change.added,
                        "renamed": change.renamed,
                        "removed": change.removed,
                    }
                    await self._contract_written(
                        actor, assignment, contract, "contract.holidays", details=details
                    )
                    changed += 1
                    break
                now = await self.store.assignment(organisation_id, project_id, assignment.user_id)
                still = company_holiday_scope([now] if now and now.active else []).managed
                write = await write_for(*still[0]) if still else None
        return changed

    async def enter_adjustment(
        self,
        organisation_id: str,
        actor: str,
        project_id: str,
        user_id: str,
        adjustments,  # AdjustmentStore bound to the target, built by the router
        adjustment,
    ):
        """A balance adjustment on a managed assignment — a payout, a reset —
        is the employer's act (the member's own route answers 409 there for
        anything but their own). The same date rule as the member's route:
        the contract's first day through today, here today in the
        organisation's zone. It is marked `entered_by` the actor, and
        replaces another the employer entered on that day but never the
        member's own (409 MEMBER_ADJUSTMENT): what the member wrote is
        theirs to change."""
        member = await self._decider(organisation_id, actor, user_id)
        assignment = await self._active_assignment(organisation_id, project_id, user_id)
        if not assignment.contract_managed or assignment.contract is None:
            raise NotManaged()
        today = local_date(self._now(), self._zone(member.organisation))  # the organisation's today
        if not assignment.contract.starts_on <= adjustment.date <= today:
            from beats.domain.exceptions import AdjustmentOutsideBalance

            raise AdjustmentOutsideBalance()
        await self._refuse_locked_day(project_id, user_id, adjustment.date, member)
        saved = await adjustments.upsert_entered(
            adjustment.model_copy(update={"entered_by": actor})
        )
        if saved is None:
            raise MemberAdjustment()
        await self._audit(
            organisation_id,
            actor,
            "adjustment.entered",
            project_id=project_id,
            subject_user_id=user_id,
            date=adjustment.date.isoformat(),
            kind=adjustment.kind.value,
            hours=adjustment.hours,
        )
        return saved

    # --- admin-entered time (stage 3) -----------------------------------------------

    async def enter_time(
        self,
        organisation_id: str,
        actor: str,
        project_id: str,
        user_id: str,
        beats,  # a BeatStore bound to the target, built by the router
        start: datetime,
        end: datetime,
        note: str | None,
    ) -> Beat:
        """Enter a finished session for a member — a forgotten day, a
        correction the member asked for aloud. The beat is the member's own
        document on their own timeline, stamped as the organisation's record
        and marked with who entered it, and the act is audited. Refused
        inside an approved month, of this project or of another whose contract
        counts these hours."""
        member = await self._decider(organisation_id, actor, user_id)
        await self._active_assignment(organisation_id, project_id, user_id)
        if end <= start:
            from beats.domain.exceptions import InvalidEndTime

            raise InvalidEndTime()
        day = local_date(start, self._zone(member.organisation))
        await self._refuse_locked_day(project_id, user_id, day, member)
        await refuse_locked_elsewhere(self.store, member.organisation, project_id, user_id, day)
        beat = await beats.create(
            Beat(
                project_id=project_id,
                start=start,
                end=end,
                note=note,
                entered_by=actor,
                organisation_id=organisation_id,
            )
        )
        await self._audit(
            organisation_id,
            actor,
            "time.entered",
            project_id=project_id,
            subject_user_id=user_id,
            start=start.isoformat(),
            end=end.isoformat(),
        )
        return beat

    # --- absence requests (stage 3) ---------------------------------------------------

    async def request_absence(
        self,
        organisation_id: str,
        user_id: str,
        project_id: str,
        day: date,
        type_,
        half_day: bool,
        note: str | None,
    ) -> OrgAbsenceRequest:
        """Ask for a day off on a managed assignment. On an unmanaged one the
        member books it directly, as before (409 NOT_MANAGED here). Refused on
        a day whose hours another project's contract counts, here and when it is
        approved: days off belong there (409 DAY_OFF_ON_CONTRACT)."""
        member = await self._member(organisation_id, user_id)
        assignment = await self._active_assignment(organisation_id, project_id, user_id)
        if not assignment.contract_managed:
            raise NotManaged()
        await refuse_day_off(self.store, member.organisation, project_id, user_id, day)
        await self._refuse_locked_day(project_id, user_id, day, member)
        request = await self.store.create_absence_request(
            OrgAbsenceRequest(
                organisation_id=organisation_id,
                project_id=project_id,
                user_id=user_id,
                date=day,
                type=type_,
                half_day=half_day,
                note=note,
                requested_at=self._now(),
            )
        )
        await self._audit(
            organisation_id,
            user_id,
            "absence.requested",
            project_id=project_id,
            subject_user_id=user_id,
            date=day.isoformat(),
        )
        return request

    async def absence_requests(
        self, organisation_id: str, actor: str, *, pending_only: bool
    ) -> list[OrgAbsenceRequest]:
        """A member's own requests; for a decider, everyone in their scope."""
        member = await self._member(organisation_id, actor)
        role = member.membership.role
        if not role.decides:
            return await self.store.list_absence_requests(
                organisation_id, user_id=actor, pending_only=pending_only
            )
        requests = await self.store.list_absence_requests(
            organisation_id, pending_only=pending_only
        )
        if role is OrgRole.MANAGER:
            scope = await self.store.manager_scope(organisation_id, actor)
            requests = [r for r in requests if r.user_id in scope]
        return requests

    async def decide_absence(
        self,
        organisation_id: str,
        actor: str,
        request_id: str,
        absences_for,  # user id -> AbsenceStore, built by the router
        *,
        approve: bool,
        comment: str | None,
    ) -> OrgAbsenceRequest:
        """Approve — which books the absence, stamped, through the asker's
        own repository — or decline. Two deciders racing: the store decides
        a pending request once. A request whose asker has since left the
        project can only be declined (404 NOT_ASSIGNED on approval): their
        entries there are frozen, and approving would book a day off over
        them."""
        request = await self.store.get_absence_request(organisation_id, request_id)
        if request is None:
            raise AbsenceRequestNotFound()
        member = await self._decider(organisation_id, actor, request.user_id)
        if request.status is not RequestStatus.PENDING:
            raise RequestAlreadyDecided()
        if approve:
            asked = request.project_id, request.user_id, request.date
            await self._active_assignment(organisation_id, request.project_id, request.user_id)
            await refuse_day_off(self.store, member.organisation, *asked)
            await self._refuse_locked_day(*asked, member)
        decided = await self.store.decide_absence_request(
            organisation_id,
            request_id,
            RequestStatus.APPROVED if approve else RequestStatus.DECLINED,
            actor,
            self._now(),
            comment,
        )
        if decided is None:
            raise RequestAlreadyDecided()
        if approve:
            await absences_for(request.user_id).upsert(
                Absence(
                    project_id=request.project_id,
                    date=request.date,
                    type=request.type,
                    half_day=request.half_day,
                    note=request.note,
                    organisation_id=organisation_id,
                )
            )
        await self._audit(
            organisation_id,
            actor,
            "absence.approved" if approve else "absence.declined",
            project_id=request.project_id,
            subject_user_id=request.user_id,
            date=request.date.isoformat(),
        )
        return decided

    async def withdraw_absence(self, organisation_id: str, user_id: str, request_id: str) -> None:
        """Take back a request nobody has decided. Audited like every other
        step of a request: a decider who saw it waiting and then does not
        should be able to find out where it went."""
        await self._member(organisation_id, user_id)
        if not await self.store.withdraw_absence_request(organisation_id, request_id, user_id):
            raise AbsenceRequestNotFound()
        await self._audit(organisation_id, user_id, "absence.withdrawn", subject_user_id=user_id)

    # --- timesheets (stage 3) ---------------------------------------------------------

    async def submit_timesheet(
        self, organisation_id: str, user_id: str, project_id: str, month: date
    ) -> OrgTimesheet:
        """Submit a month, once it has ended in the organisation's zone. A
        sheet sent back or reopened is resubmitted the same way; an approved
        one is refused until reopened."""
        member = await self._member(organisation_id, user_id)
        await self._active_assignment(organisation_id, project_id, user_id)
        month = month_of(month)
        today = local_date(self._now(), self._zone(member.organisation))
        if month_end(month) >= today:
            raise MonthNotEnded()
        existing = await self.store.find_timesheet(project_id, user_id, month)
        if existing is not None and existing.status is TimesheetStatus.APPROVED:
            raise TimesheetAlreadyApproved()
        now = self._now()
        sheet = await self.store.upsert_timesheet(
            OrgTimesheet(
                organisation_id=organisation_id,
                project_id=project_id,
                user_id=user_id,
                month=month,
                status=TimesheetStatus.SUBMITTED,
                submitted_at=now,
                decided_at=None,
                decided_by=None,
                comment=None,
                frozen=None,
                history=[TimesheetEvent(at=now, by=user_id, action=TimesheetAction.SUBMITTED)],
            )
        )
        await self._audit(
            organisation_id,
            user_id,
            "timesheet.submitted",
            project_id=project_id,
            subject_user_id=user_id,
            month=month.isoformat(),
        )
        return sheet

    async def timesheets(
        self, organisation_id: str, actor: str, *, month: date | None
    ) -> list[OrgTimesheet]:
        member = await self._member(organisation_id, actor)
        role = member.membership.role
        if not (role.decides or role is OrgRole.VIEWER):
            return await self.store.list_timesheets(organisation_id, user_id=actor, month=month)
        sheets = await self.store.list_timesheets(organisation_id, month=month)
        if role is OrgRole.MANAGER:
            scope = await self.store.manager_scope(organisation_id, actor)
            sheets = [s for s in sheets if s.user_id in scope]
        return sheets

    async def standings(
        self, organisation_id: str, sheets: list[OrgTimesheet]
    ) -> dict[tuple[str, str, date], SheetStanding]:
        """`sheet_standings` of sheets their reader was already given."""
        organisation = await self.store.get_organisation(organisation_id)
        if organisation is None or not sheets:
            return {}
        return await sheet_standings(self.store, self.records, organisation, sheets)

    async def timesheet_figures(
        self, organisation_id: str, actor: str, sheet_id: str
    ) -> FrozenMonth:
        """What approving this month now would freeze, stored nowhere, for the
        person about to decide it. Refused where the approval would be: a month
        already approved, or a timer still running in it."""
        sheet = await self.store.get_timesheet(organisation_id, sheet_id)
        if sheet is None:
            raise TimesheetNotFound()
        member = await self._decider(organisation_id, actor, sheet.user_id)
        if sheet.status is TimesheetStatus.APPROVED:
            raise TimesheetAlreadyApproved()
        return (await self._freeze(member, sheet)).frozen

    async def decide_timesheet(
        self,
        organisation_id: str,
        actor: str,
        sheet_id: str,
        *,
        approve: bool,
        comment: str | None,
    ) -> OrgTimesheet:
        """Approve, freezing the month's figures as they stand, or send it
        back with a comment. Approval is refused while a stamped timer still
        runs inside the month — its hours are in no figure yet, and freezing
        around it would guarantee a drift."""
        sheet = await self.store.get_timesheet(organisation_id, sheet_id)
        if sheet is None:
            raise TimesheetNotFound()
        member = await self._decider(organisation_id, actor, sheet.user_id)
        if sheet.status is TimesheetStatus.APPROVED:
            raise TimesheetAlreadyApproved()
        approval = await self._freeze(member, sheet) if approve else None
        decided = await self.store.set_timesheet_state(
            organisation_id,
            sheet_id,
            status=TimesheetStatus.APPROVED if approve else TimesheetStatus.CHANGES_REQUESTED,
            only_from=(
                TimesheetStatus.SUBMITTED,
                TimesheetStatus.CHANGES_REQUESTED,
                TimesheetStatus.REOPENED,
            ),
            decided_by=actor,
            at=self._now(),
            comment=comment,
            frozen=approval.frozen if approval else None,
            counted_days=approval.counted_days if approval else [],
            counted_projects=approval.counted_projects if approval else None,
        )
        if decided is None:
            raise TimesheetAlreadyApproved()
        await self._audit(
            organisation_id,
            actor,
            "timesheet.approved" if approve else "timesheet.changes_requested",
            project_id=sheet.project_id,
            subject_user_id=sheet.user_id,
            month=sheet.month.isoformat(),
        )
        return decided

    async def reopen_timesheet(
        self, organisation_id: str, actor: str, sheet_id: str, reason: str
    ) -> OrgTimesheet:
        """Lift an approved month's lock, with a reason, recorded. The frozen
        figures go with it, and so do the days it closed on other projects;
        re-approval freezes afresh."""
        sheet = await self.store.get_timesheet(organisation_id, sheet_id)
        if sheet is None:
            raise TimesheetNotFound()
        await self._decider(organisation_id, actor, sheet.user_id)
        reopened = await self.store.set_timesheet_state(
            organisation_id,
            sheet_id,
            status=TimesheetStatus.REOPENED,
            only_from=(TimesheetStatus.APPROVED,),
            decided_by=actor,
            at=self._now(),
            comment=reason,
            frozen=None,
            counted_days=[],
            counted_projects=None,
        )
        if reopened is None:
            raise TimesheetNotFound()
        await self._audit(
            organisation_id,
            actor,
            "timesheet.reopened",
            project_id=sheet.project_id,
            subject_user_id=sheet.user_id,
            month=sheet.month.isoformat(),
            reason=reason,
        )
        return reopened

    async def _freeze(self, member: Member, sheet: OrgTimesheet) -> Approval:
        return await freeze_month(
            self.store,
            self.records,
            member.organisation,
            sheet,
            self._today(member.organisation),
        )

    # --- locks -------------------------------------------------------------------

    async def _refuse_locked_day(
        self, project_id: str, user_id: str, day: date, member: Member
    ) -> None:
        month = month_of(day)
        sheet = await self.store.find_timesheet(project_id, user_id, month)
        if sheet is not None and sheet.status is TimesheetStatus.APPROVED:
            raise PeriodApproved(month)

    # --- the audit log, read (stage 4) ----------------------------------------------

    async def audit_log(
        self, organisation_id: str, actor: str, *, before: datetime | None, limit: int
    ) -> list[OrgAuditEvent]:
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        return await self.store.list_audit(organisation_id, before=before, limit=limit)

    async def my_audit_log(
        self, organisation_id: str, user_id: str, *, before: datetime | None, limit: int
    ) -> list[OrgAuditEvent]:
        """The entries about the caller — `subject_user_id` theirs, filtered
        in the query — each with only the details `MEMBER_AUDIT_DETAILS`
        lets a member read. Members and former members alike, as `visible`:
        the log is part of what the organisation holds about them, and it
        keeps holding it after they leave."""
        membership = await self.store.membership(organisation_id, user_id)
        organisation = await self.store.get_organisation(organisation_id)
        if membership is None or organisation is None:
            raise OrganisationNotFound()
        events = await self.store.list_audit(
            organisation_id, before=before, limit=limit, subject_user_id=user_id
        )
        return [member_facing(e) for e in events]

    # --- the record, scoped (stage 4) -------------------------------------------------

    async def scoped_record(self, organisation_id: str, actor: str, month: date):
        """The record for whoever reads it: whole for an owner, admin or
        viewer, a manager's narrowed to the members of their teams. The
        narrowing drops rows after the one read the record already makes —
        the reader is the organisation's own staff, and what is dropped is
        other members' slices of the same record, not anything outside it.

        The month is the organisation's own timezone's, not the caller's:
        two deciders must not download two different legal records."""
        scope = await self._reader_scope(organisation_id, actor)
        organisation = await self.store.get_organisation(organisation_id)
        if organisation is None:
            from beats.domain.exceptions import OrganisationNotFound

            raise OrganisationNotFound()
        projects = await self.store.list_projects(organisation_id)
        record = await assemble_record(
            self.store, self.records, self._now(), organisation, projects, month, user_id=None
        )
        if scope is None:
            return record
        return record._replace(
            projects=[
                p._replace(members=[m for m in p.members if m.user_id in scope])
                for p in record.projects
            ]
        )

    async def compliance(self, organisation_id: str, actor: str, month: date) -> str:
        """`scoped_record` as the compliance CSV. The days around the month are
        read by the same stamp, for the people in the record and no one else."""
        record = await self.scoped_record(organisation_id, actor, month)
        people = {m.user_id for p in record.projects for m in p.members}
        projects = [p.project.id for p in record.projects]
        tz = organisation_zone(record.organisation)
        since, until = read_span(record.first, record.last)
        sides: list[tuple[date, date]] = []
        if since < record.first:
            sides.append((since, record.first - timedelta(days=1)))
        if until > record.last:
            sides.append((record.last + timedelta(days=1), until))
        around: dict[str, list[RecordEntry]] = {}
        for first, last in sides:
            start, end = utc_range(first, last, tz)
            for uid, beat in await self.records.beats_between(
                organisation_id, projects, start, end
            ):
                if uid in people:
                    around.setdefault(uid, []).append(record_entry(beat, tz))
        return compliance_csv(record, around)

    async def sheets(self, record: Record) -> list[MonthSheet]:
        """The month to print, a sheet per project and person of a record
        its reader was already given (`month_sheet.py`)."""
        organisation = record.organisation
        today = self._today(organisation)
        expired_before = retention_cutoff(
            today,
            effective_retention_years(organisation.retention_years, organisation.holiday_country),
        )
        return await record_sheets(self.store, self.records, record, today, expired_before)
