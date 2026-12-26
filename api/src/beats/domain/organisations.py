"""Organisations — the rules (docs/organisations.md).

An organisation exists, has members with roles, owns projects that appear on
each member's own timeline, and reads the hours on those projects and
nothing else. `OrganisationService` is where every one of those rules is
checked; the routes under `/api/organisations` are thin over it.

The two readers the organisation gets — `record` for its admins and
`visible` for one member looking at their own slice — are the same
assembly over the same queries, with `user_id` the only difference. That is
what makes the "what Acme can see" page honest: it is not a description of
the read, it is the read.
"""

import secrets
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from beats.domain.addresses import invited_at, known_by, normal_form
from beats.domain.billing import utc_midnight
from beats.domain.ceilings import (
    check_assigned_contract_fits,
    check_organisation_fits,
    check_organisation_project_fits,
)
from beats.domain.exceptions import (
    AlreadyAMember,
    CloseNoticeTooShort,
    InviteExpired,
    InviteNotFound,
    JoinRequestNotFound,
    JoinRequestPending,
    LastOwner,
    MemberNotFound,
    MergeIntoItself,
    NotAssigned,
    OrganisationHasOwner,
    OrganisationNotClosing,
    OrganisationNotFound,
    OrganisationProject,
    OrganisationRoleRequired,
    OrganisationStillClosing,
    OwnerRoleReserved,
    PeriodApproved,
    ProjectHasBilling,
    ProjectNotFound,
    RequesterNotHighest,
    RetentionBelowFloor,
    ShareFromInFuture,
    UnknownTimezone,
)
from beats.domain.holidays import check_region
from beats.domain.models import (
    PERSONAL_FIELDS,
    ActorKind,
    JoinDecision,
    MembershipEnd,
    Organisation,
    OrganisationFields,
    OrgAssignment,
    OrgAuditEvent,
    OrgInvite,
    OrgJoinRequest,
    OrgMembership,
    OrgProject,
    OrgRole,
    TimesheetStatus,
)
from beats.domain.organisation_record import (
    Archive,
    Record,
    assemble_archive,
    assemble_record,
    merged_carry,
    organisation_zone,
)
from beats.domain.ports import (
    BillingPresence,
    LeavingTimers,
    OrganisationAbsenceReader,
    OrganisationBeatReader,
    OrganisationRecords,
    OrganisationStamper,
    OrganisationStore,
    UserDirectory,
)
from beats.domain.retention import (
    retention_floor,
)
from beats.domain.utils import local_date

INVITE_DAYS_MAX = 90


class Member(NamedTuple):
    membership: OrgMembership
    organisation: Organisation


class ProjectMembers(NamedTuple):
    project: OrgProject
    assignments: list[tuple[OrgAssignment, OrgMembership | None]]


class OrgLabels(NamedTuple):
    """The names a row is read by: projects by id, members by user id. The
    members include those who have left, because a decided request, an
    approved sheet and an audit line all outlive the membership they name."""

    projects: dict[str, str]
    members: dict[str, str]


def _latest[T: (datetime, date)](left: T | None, right: T | None) -> T | None:
    """The later of two optional marks, where unset means no mark at all —
    used where folding two assignments must keep whichever reaches further."""
    if left is None:
        return right
    if right is None:
        return left
    return max(left, right)


MIN_CLOSE_NOTICE_DAYS = 30  # members export on their own clock, not the owner's
DEFAULT_CLOSE_NOTICE_DAYS = 60  # one round number with the pricing decision's grace


class OrganisationService:
    def __init__(
        self,
        store: OrganisationStore,
        records: OrganisationRecords,
        users: UserDirectory,
        billing: BillingPresence,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        timers: LeavingTimers | None = None,
        addresses_proved: bool = False,
    ):
        self.store = store
        self.records = records
        self.users = users
        self.billing = billing
        self._now = now
        # Stops a timer left running when an assignment ends. None where no
        # assignment ends for a person (the operator's twins, the scripts).
        self.timers = timers
        # Whether a person can prove an address here, which takes mail.
        self.addresses_proved = addresses_proved

    # --- helpers ---------------------------------------------------------------

    async def _member(
        self, organisation_id: str, user_id: str, role: OrgRole = OrgRole.MEMBER
    ) -> Member:
        """The caller's active membership, at `role` or above. A non-member
        and an unknown organisation read the same (404); a member without
        the role is a 403."""
        membership = await self.store.membership(organisation_id, user_id)
        if membership is None or not membership.active:
            raise OrganisationNotFound()
        organisation = await self.store.get_organisation(organisation_id)
        if organisation is None:
            raise OrganisationNotFound()
        if not membership.role.at_least(role):
            raise OrganisationRoleRequired(role.value)
        return Member(membership, organisation)

    async def _identity(self, user_id: str, invited: str | None = None) -> dict[str, Any]:
        user = await self.users.get_by_id(user_id)
        if user is None:
            raise OrganisationNotFound()
        return known_by(user, invited)

    async def _audit(
        self,
        organisation_id: str,
        actor: str | None,
        event: str,
        *,
        actor_kind: ActorKind | None = None,
        **details: Any,
    ) -> None:
        """One entry in the organisation's own log. The kind defaults off the
        actor — a member when one acted, the system when none did — and the
        operator twins pass "operator" explicitly: an admin can tell an act
        of ours from an act of theirs, and the operator's id is never in the
        organisation's log (the kind is enough)."""
        subject = details.pop("subject_user_id", None)
        project_id = details.pop("project_id", None)
        await self.store.record(
            OrgAuditEvent(
                organisation_id=organisation_id,
                at=self._now(),
                actor_user_id=actor,
                actor_kind=actor_kind,
                event=event,
                subject_user_id=subject,
                project_id=project_id,
                details=details,
            )
        )

    @staticmethod
    def _check_fields(fields: OrganisationFields) -> None:
        if fields.holiday_country is not None:
            check_region(fields.holiday_country, fields.holiday_subdivision)
        try:
            ZoneInfo(fields.timezone)
        except ZoneInfoNotFoundError, ValueError, OSError:
            raise UnknownTimezone(fields.timezone) from None
        if fields.retention_years is not None:
            floor = retention_floor(fields.holiday_country)
            if fields.retention_years < floor:
                raise RetentionBelowFloor(fields.holiday_country, floor)

    # --- organisations -------------------------------------------------------------

    async def create(self, user_id: str, fields: OrganisationFields) -> Member:
        self._check_fields(fields)
        check_organisation_fits(await self.store.memberships_of(user_id))
        identity = await self._identity(user_id)
        organisation = await self.store.create_organisation(
            Organisation(**fields.model_dump(), created_by=user_id, created_at=self._now())
        )
        if organisation.id is None:
            raise RuntimeError("the store returned an organisation without an id")
        membership = await self.store.open_membership(
            OrgMembership(
                organisation_id=organisation.id,
                user_id=user_id,
                role=OrgRole.OWNER,
                **identity,
                joined_at=self._now(),
            )
        )
        await self._audit(organisation.id, user_id, "organisation.created")
        return Member(membership, organisation)

    async def mine(self, user_id: str) -> list[Member]:
        """Every organisation the person is or was in, with their membership
        — the ones left included, so the archive of each can be reached."""
        memberships = await self.store.memberships_of(user_id)
        organisations = await self.store.get_organisations(m.organisation_id for m in memberships)
        return [
            Member(m, organisations[m.organisation_id])
            for m in memberships
            if m.organisation_id in organisations
        ]

    async def get(self, organisation_id: str, user_id: str) -> Member:
        return await self._member(organisation_id, user_id)

    async def update(
        self, organisation_id: str, user_id: str, fields: OrganisationFields
    ) -> Organisation:
        member = await self._member(organisation_id, user_id, OrgRole.ADMIN)
        self._check_fields(fields)
        organisation = member.organisation.model_copy(update=fields.model_dump())
        await self.store.update_organisation(organisation)
        await self._audit(
            organisation_id, user_id, "organisation.updated", fields=fields.model_dump()
        )
        return organisation

    # --- closing and deletion (#347) ---------------------------------------------------

    async def begin_closing(
        self, organisation_id: str, actor: str, closes_on: date | None
    ) -> Organisation:
        """An owner starts the clock: the organisation closes on a day at
        least MIN_CLOSE_NOTICE_DAYS out (default DEFAULT_CLOSE_NOTICE_DAYS),
        shown to every member in-app — the one notice there is, since no
        mail goes out about an organisation, and enough of it that people export on their own
        clock, not the owner's. Tracking carries on until the day: closing
        is notice, not a lock."""
        me = await self._member(organisation_id, actor, OrgRole.OWNER)
        today = self._today(me.organisation)
        if closes_on is None:
            closes_on = today + timedelta(days=DEFAULT_CLOSE_NOTICE_DAYS)
        self._check_notice(me.organisation, today, closes_on)
        organisation = me.organisation.model_copy(update={"closes_on": closes_on})
        await self.store.update_organisation(organisation)
        await self._audit(
            organisation_id, actor, "organisation.closing", closes_on=closes_on.isoformat()
        )
        return organisation

    @staticmethod
    def _check_notice(organisation: Organisation, today: date, closes_on: date) -> None:
        """A day at least MIN_CLOSE_NOTICE_DAYS out, **or any day later than
        the one already set** (amending decision 29): the minimum protects
        members from short notice, and a later day only gives them more — a
        notice with five days left could otherwise never be extended by a
        week. Moving a notice earlier still needs the full 30 days. The same
        rule for the owner and the operator alike."""
        later_than_set = organisation.closes_on is not None and closes_on > organisation.closes_on
        if closes_on < today + timedelta(days=MIN_CLOSE_NOTICE_DAYS) and not later_than_set:
            raise CloseNoticeTooShort(MIN_CLOSE_NOTICE_DAYS)

    async def cancel_closing(self, organisation_id: str, actor: str) -> Organisation:
        me = await self._member(organisation_id, actor, OrgRole.OWNER)
        if me.organisation.closes_on is None:
            raise OrganisationNotClosing()
        organisation = me.organisation.model_copy(update={"closes_on": None})
        await self.store.update_organisation(organisation)
        await self._audit(organisation_id, actor, "organisation.closing_cancelled")
        return organisation

    # --- the operator's acts (docs/backoffice.md § Commands) -----------------------
    #
    # Each is a twin of the member's method beside it, taking no actor and
    # sharing everything after the membership check, because the member's
    # methods cannot be called as they stand: `_member` refuses any caller
    # who isn't one, and in the case these exist for there is no owner at
    # all. The rule is one rule: **the operator acts only for an organisation
    # with no owner, and only when asked** (by a mail to the PRIVACY.md
    # address that counts for the requester's account). A
    # suspended owner counts as an owner — otherwise suspending an owner
    # would hand the operator their organisation.

    async def _ownerless(self, organisation_id: str) -> Organisation:
        organisation = await self.store.get_organisation(organisation_id)
        if organisation is None:
            raise OrganisationNotFound()
        if await self.store.count_owners(organisation_id) >= 1:
            raise OrganisationHasOwner()
        return organisation

    async def operator_grant_owner(
        self, organisation_id: str, requester_user_id: str
    ) -> OrgMembership:
        """The owner role goes to the requester, nobody else — and only to a
        requester holding the highest role any active member holds: picking
        among members is taking a side (amending decision 31)."""
        organisation = await self._ownerless(organisation_id)
        target = await self.store.membership(organisation_id, requester_user_id)
        if target is None or not target.active:
            raise MemberNotFound()
        for member in await self.store.list_members(organisation_id):
            if not target.role.at_least(member.role):
                raise RequesterNotHighest()
        updated = await self.store.set_role(organisation_id, requester_user_id, OrgRole.OWNER)
        if updated is None:
            raise MemberNotFound()
        await self._audit(
            organisation.id or organisation_id,
            None,
            "member.role_changed",
            actor_kind="operator",
            subject_user_id=requester_user_id,
            role=OrgRole.OWNER.value,
            was=target.role.value,
        )
        return updated

    async def operator_begin_closing(
        self, organisation_id: str, closes_on: date | None
    ) -> Organisation:
        """Start or move a closing notice on the owner's own terms: at least
        30 days out, 60 by default, in the organisation's timezone — or any
        day later than the one already set (_check_notice)."""
        organisation = await self._ownerless(organisation_id)
        today = self._today(organisation)
        if closes_on is None:
            closes_on = today + timedelta(days=DEFAULT_CLOSE_NOTICE_DAYS)
        self._check_notice(organisation, today, closes_on)
        updated = organisation.model_copy(update={"closes_on": closes_on})
        await self.store.update_organisation(updated)
        await self._audit(
            organisation_id,
            None,
            "organisation.closing",
            actor_kind="operator",
            closes_on=closes_on.isoformat(),
        )
        return updated

    async def operator_cancel_closing(self, organisation_id: str) -> Organisation:
        organisation = await self._ownerless(organisation_id)
        if organisation.closes_on is None:
            raise OrganisationNotClosing()
        updated = organisation.model_copy(update={"closes_on": None})
        await self.store.update_organisation(updated)
        await self._audit(
            organisation_id, None, "organisation.closing_cancelled", actor_kind="operator"
        )
        return updated

    async def delete_organisation(self, organisation_id: str, actor: str) -> dict[str, int]:
        """The end of the organisation, once its notice has run out: every
        member is handed back what connecting once took — a personal copy
        of each project they hold rows or a contract on, carrying the
        organisation's fields and their own assignment's half, their rows
        repointed to it and unstamped (archived where their assignment had
        already ended). Then everything that was the organisation's goes:
        its tombstoned rows — the record's keeper is destroying the record,
        and its final export was the notice period's job — its project
        documents, memberships, timesheets, audit log and the document
        itself. The hand-backs run first, so a crash midway strands nothing
        of a member's. Owners only, and only from `closes_on` on (409
        ORGANISATION_STILL_CLOSING before, ORGANISATION_NOT_CLOSING with no
        notice at all).

        A hand-back takes the assignment with it, which is what makes a
        re-run after a crash safe. The rows moved in the first run belong
        to the new personal copies, so `row_owner_ids` no longer finds
        them; without the assignment going too, every contract holder was
        then found a second time and given a second copy, holding the
        contract and no rows (#414)."""
        me = await self._member(organisation_id, actor, OrgRole.OWNER)
        return await self._delete_organisation(me.organisation)

    async def operator_delete_organisation(self, organisation_id: str) -> dict[str, int]:
        """The operator twin of delete_organisation: only an ownerless
        organisation (409 ORGANISATION_HAS_OWNER), only once its notice has
        run out — the notice was the request, and no second one is needed.
        Run as a queued job, whose re-run after a death midway is
        safe for the reason the member path's is: a hand-back takes the
        assignment with it (#414). Its rules are checked when it runs, not
        when it was queued: an organisation given an owner while the job
        waited is refused here."""
        organisation = await self._ownerless(organisation_id)
        return await self._delete_organisation(organisation)

    async def _delete_organisation(self, organisation: Organisation) -> dict[str, int]:
        organisation_id = organisation.id or ""
        closes_on = organisation.closes_on
        if closes_on is None:
            raise OrganisationNotClosing()
        if self._today(organisation) < closes_on:
            raise OrganisationStillClosing(closes_on)
        projects = await self.store.list_projects(organisation_id)
        assignments = await self.store.list_assignments(organisation_id, active_only=False)
        by_pair = {(a.project_id, a.user_id): a for a in assignments}
        counts: dict[str, int] = {"projects_handed_back": 0}
        for project in projects:
            assert project.id is not None
            holders = await self.store.row_owner_ids(project.id)
            holders |= {
                a.user_id
                for a in assignments
                if a.project_id == project.id
                and a.contract is not None
                and not a.user_id.startswith("erased:")
            }
            for user_id in sorted(holders):
                assignment = by_pair.get((project.id, user_id))
                archived = assignment is None or assignment.ended_at is not None
                new_id = await self.store.hand_back_project(project, user_id, assignment, archived)
                moved = await self.store.repoint_member_rows(project.id, user_id, new_id)
                # One step, so the re-run after a crash finds neither the
                # rows (now the copy's) nor the assignment.
                await self.store.delete_assignment(organisation_id, project.id, user_id)
                counts["projects_handed_back"] += 1
                for key, value in moved.items():
                    counts[key] = counts.get(key, 0) + value
        deleted = await self.store.delete_organisation_rows(
            organisation_id, [p.id for p in projects if p.id is not None]
        )
        for key, value in deleted.items():
            counts[f"deleted_{key}"] = value
        return counts

    @staticmethod
    def _zone(organisation: Organisation) -> ZoneInfo:
        """The organisation's timezone — `organisation_zone`, which the
        record's own assembly reads it by (#415)."""
        return organisation_zone(organisation)

    def _today(self, organisation: Organisation) -> date:
        """Today where the organisation is: its own timezone decides when a
        notice has run out, as it decides when a month has ended."""
        return self._now().astimezone(self._zone(organisation)).date()

    # --- members ---------------------------------------------------------------------

    async def members(self, organisation_id: str, user_id: str) -> list[OrgMembership]:
        await self._member(organisation_id, user_id)
        return await self.store.list_members(organisation_id)

    async def set_role(
        self, organisation_id: str, actor: str, user_id: str, role: OrgRole
    ) -> OrgMembership:
        """Change a member's role. The owner role is given and taken by owners
        only, and the last owner keeps it."""
        me = await self._member(organisation_id, actor, OrgRole.ADMIN)
        target = await self.store.membership(organisation_id, user_id)
        if target is None or not target.active:
            raise MemberNotFound()
        touches_owner = OrgRole.OWNER in (role, target.role)
        if touches_owner and me.membership.role is not OrgRole.OWNER:
            raise OwnerRoleReserved()
        if (
            target.role is OrgRole.OWNER
            and role is not OrgRole.OWNER
            and await self.store.count_owners(organisation_id) <= 1
        ):
            raise LastOwner()
        updated = await self.store.set_role(organisation_id, user_id, role)
        if updated is None:
            raise MemberNotFound()
        if target.role is OrgRole.OWNER and not await self._an_owner_remains(organisation_id):
            await self.store.set_role(organisation_id, user_id, OrgRole.OWNER)
            raise LastOwner()
        await self._audit(
            organisation_id,
            actor,
            "member.role_changed",
            subject_user_id=user_id,
            role=role.value,
            was=target.role.value,
        )
        return updated

    async def _end_membership(
        self, organisation_id: str, user_id: str, reason: MembershipEnd, actor: str
    ) -> OrgMembership:
        """What leaving and removal share: the membership ends, every active
        assignment ends with it, so tracking to the organisation's projects
        stops and they leave the member's list, and they come out of every
        team. A timer left running on one of those projects is stopped at
        that instant (`_stop_timer_on_leave`). The stamped records stay where
        they are — the organisation keeps its working-time record, the person
        keeps their archive of it — and nobody changes them from then on.

        The teams matter because a team is a manager's scope (decision 25):
        left in one, a person who rejoins is silently back in their old
        team, and a former manager re-invited as a manager gets their old
        scope back without anyone assigning it (#411). Afterwards a
        manager's narrowed record no longer lists that former member;
        owners, admins and viewers still do."""
        at = self._now()
        ended = await self.store.end_membership(organisation_id, user_id, reason, at)
        if ended is None:
            raise MemberNotFound()
        if ended.role is OrgRole.OWNER and not await self._an_owner_remains(organisation_id):
            # Two owners leaving at once each saw the other: the write is
            # undone and refused, as the check before it would have.
            await self.store.open_membership(ended.model_copy(update={"left_at": None}))
            raise LastOwner()
        held = await self.store.list_assignments(organisation_id, user_id=user_id)
        await self.store.end_assignments(organisation_id, user_id, at)
        await self.store.remove_from_teams(organisation_id, user_id)
        await self._stop_timer_on_leave(
            organisation_id, actor, user_id, [a.project_id for a in held], at
        )
        return ended

    async def _stop_timer_on_leave(
        self,
        organisation_id: str,
        actor: str,
        user_id: str,
        project_ids: list[str],
        at: datetime,
    ) -> None:
        """Stop the timer a person left running on a project whose assignment
        has just ended, at the instant it ended: the entry closes when they
        leave the project and is frozen from then on. Left running it could
        only be stopped by them, at any time they liked, and it would block
        every timer they start afterwards (starting one reads the running
        one's project, which they no longer hold) and the organisation's
        approval of that month. Called after the assignments end, so no timer
        can be started on those projects in between."""
        if self.timers is None or not project_ids:
            return
        beat = await self.timers.stop_on(user_id, project_ids, at)
        if beat is None or beat.end is None:
            return
        await self._audit(
            organisation_id,
            actor,
            "timer.stopped_on_leave",
            project_id=beat.project_id,
            subject_user_id=user_id,
            start=beat.start.isoformat(),
            end=beat.end.isoformat(),
        )

    async def _an_owner_remains(self, organisation_id: str) -> bool:
        """Re-read after a write that may have taken the last owner away. The
        check before the write is not atomic with it, so the write is made
        and undone if it left no owner (`count_owners` is a plain count)."""
        return await self.store.count_owners(organisation_id) >= 1

    async def leave(self, organisation_id: str, user_id: str) -> Member:
        me = await self._member(organisation_id, user_id)
        if (
            me.membership.role is OrgRole.OWNER
            and await self.store.count_owners(organisation_id) <= 1
        ):
            raise LastOwner()
        ended = await self._end_membership(organisation_id, user_id, MembershipEnd.LEFT, user_id)
        await self._audit(organisation_id, user_id, "member.left", subject_user_id=user_id)
        return Member(ended, me.organisation)

    async def remove_member(self, organisation_id: str, actor: str, user_id: str) -> OrgMembership:
        me = await self._member(organisation_id, actor, OrgRole.ADMIN)
        target = await self.store.membership(organisation_id, user_id)
        if target is None or not target.active:
            raise MemberNotFound()
        if target.role is OrgRole.OWNER:
            if me.membership.role is not OrgRole.OWNER:
                raise OwnerRoleReserved()
            if await self.store.count_owners(organisation_id) <= 1:
                raise LastOwner()
        ended = await self._end_membership(organisation_id, user_id, MembershipEnd.REMOVED, actor)
        await self._audit(organisation_id, actor, "member.removed", subject_user_id=user_id)
        return ended

    # --- invites ---------------------------------------------------------------------

    async def invite(
        self,
        organisation_id: str,
        actor: str,
        *,
        email: str | None,
        role: OrgRole,
        requires_approval: bool,
        expires_in_days: int,
    ) -> OrgInvite:
        """An invitation to one address, or with none an invite link. No
        invite carries the owner role; an admin is made one afterwards."""
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        if role is OrgRole.OWNER:
            raise OwnerRoleReserved()
        now = self._now()
        # A blank one is none: it names nobody, and the link keeps its approval.
        address = normal_form(email or "") or None
        invite = await self.store.create_invite(
            OrgInvite(
                organisation_id=organisation_id,
                token=secrets.token_urlsafe(32),
                email=address,
                role=role,
                requires_approval=requires_approval and address is None,
                created_by=actor,
                created_at=now,
                expires_at=now + timedelta(days=min(max(expires_in_days, 1), INVITE_DAYS_MAX)),
            )
        )
        await self._audit(
            organisation_id,
            actor,
            "member.invited",
            email=invite.email,
            role=role.value,
            link=invite.email is None,
        )
        return invite

    async def invites(self, organisation_id: str, actor: str) -> list[OrgInvite]:
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        now = self._now()
        return [i for i in await self.store.list_invites(organisation_id) if i.open_at(now)]

    async def revoke_invite(self, organisation_id: str, actor: str, invite_id: str) -> None:
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        if not await self.store.revoke_invite(organisation_id, invite_id, self._now()):
            raise InviteNotFound()
        await self._audit(organisation_id, actor, "invite.revoked", invite_id=invite_id)

    async def my_invitations(self, user_id: str) -> list[tuple[OrgInvite, Organisation]]:
        """The open invitations addressed to the account (`invited_at`) — to
        say who has invited them and as what, where one can be proved only to
        who has proved it. The route strips the token: without mail an address
        is whoever typed it first, who must not be handed the way in. Joining
        takes the token the inviter passed on *and* the address (`_open_invite`)."""
        addresses = await invited_at(user_id, self.users, proved_only=self.addresses_proved)
        now = self._now()
        invites = [i for i in await self.store.invites_for(addresses) if i.open_at(now)]
        organisations = await self.store.get_organisations(i.organisation_id for i in invites)
        return [
            (i, organisations[i.organisation_id])
            for i in invites
            if i.organisation_id in organisations
        ]

    async def _open_invite(self, token: str, user_id: str) -> tuple[OrgInvite, Organisation]:
        """Resolve a token for this account: unknown, or addressed to another
        address, is 404; real but closed is 410. An address only typed is enough
        beside the token, and the organisation is told that it was."""
        invite = await self.store.invite_by_token(token)
        if invite is None:
            raise InviteNotFound()
        addressed = invite.email is not None
        if addressed and normal_form(invite.email) not in await invited_at(user_id, self.users):
            raise InviteNotFound()
        if not invite.open_at(self._now()):
            raise InviteExpired()
        organisation = await self.store.get_organisation(invite.organisation_id)
        if organisation is None:
            raise InviteNotFound()
        return invite, organisation

    async def preview_invite(
        self, token: str, user_id: str
    ) -> tuple[OrgInvite, Organisation, OrgMembership | None]:
        invite, organisation = await self._open_invite(token, user_id)
        membership = await self.store.membership(invite.organisation_id, user_id)
        return invite, organisation, membership if membership and membership.active else None

    async def join(self, token: str, user_id: str) -> tuple[Member | None, OrgJoinRequest | None]:
        """Take an invite: a membership, or on a link with an approval step a
        join request. Joining never creates a second account or moves any
        data (rule 1): it is one document in `org_members`."""
        invite, organisation = await self._open_invite(token, user_id)
        organisation_id = invite.organisation_id
        existing = await self.store.membership(organisation_id, user_id)
        if existing is not None and existing.active:
            raise AlreadyAMember()
        identity = await self._identity(user_id, invite.email)
        now = self._now()
        if invite.requires_approval:
            if await self.store.pending_request(organisation_id, user_id) is not None:
                raise JoinRequestPending()
            request = await self.store.create_request(
                OrgJoinRequest(
                    organisation_id=organisation_id,
                    user_id=user_id,
                    invite_id=invite.id or "",
                    **identity,
                    requested_at=now,
                )
            )
            await self._audit(organisation_id, user_id, "member.requested", subject_user_id=user_id)
            return None, request
        membership = await self.store.open_membership(
            OrgMembership(
                organisation_id=organisation_id,
                user_id=user_id,
                role=invite.role,
                **identity,
                joined_at=now,
            )
        )
        if invite.email is not None and invite.id is not None:
            await self.store.mark_invite_accepted(invite.id, user_id, now)
        await self._audit(
            organisation_id,
            user_id,
            "member.joined",
            subject_user_id=user_id,
            role=invite.role.value,
            invite_id=invite.id,
        )
        return Member(membership, organisation), None

    # --- join requests ---------------------------------------------------------------

    async def requests(
        self, organisation_id: str, actor: str
    ) -> list[tuple[OrgJoinRequest, OrgRole]]:
        """Each waiting request with the role approving it would grant — the
        invite's, the same rule `decide_request` applies — so the decision is
        made knowing it, not discovered after."""
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        requests = await self.store.list_requests(organisation_id)
        return [(r, await self._requested_role(organisation_id, r)) for r in requests]

    async def _requested_role(self, organisation_id: str, request: OrgJoinRequest) -> OrgRole:
        invite = await self.store.get_invite(organisation_id, request.invite_id)
        return invite.role if invite is not None else OrgRole.MEMBER

    async def decide_request(
        self, organisation_id: str, actor: str, request_id: str, decision: JoinDecision
    ) -> tuple[OrgJoinRequest, OrgRole]:
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        decided = await self.store.decide_request(
            organisation_id, request_id, decision, actor, self._now()
        )
        if decided is None:
            raise JoinRequestNotFound()
        role = await self._requested_role(organisation_id, decided)
        held = await self.store.membership(organisation_id, decided.user_id)
        # One who was invited since is a member already, under that address and role.
        if decision is JoinDecision.APPROVED and not (held and held.active):
            await self.store.open_membership(
                OrgMembership(
                    organisation_id=organisation_id,
                    user_id=decided.user_id,
                    role=role,
                    name=decided.name,
                    email=decided.email,
                    email_proved=decided.email_proved,
                    joined_at=self._now(),
                )
            )
        await self._audit(
            organisation_id, actor, f"request.{decision.value}", subject_user_id=decided.user_id
        )
        return decided, role

    # --- projects ----------------------------------------------------------------------

    async def _with_members(
        self, organisation_id: str, projects: list[OrgProject]
    ) -> list[ProjectMembers]:
        assignments = await self.store.list_assignments(organisation_id)
        members = {
            m.user_id: m for m in await self.store.list_members(organisation_id, active_only=False)
        }
        by_project: dict[str, list[tuple[OrgAssignment, OrgMembership | None]]] = {
            p.id: [] for p in projects
        }
        for a in assignments:
            by_project.setdefault(a.project_id, []).append((a, members.get(a.user_id)))
        return [ProjectMembers(p, by_project.get(p.id, [])) for p in projects]

    async def projects(
        self, organisation_id: str, actor: str, archived: bool | None = None
    ) -> list[ProjectMembers]:
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        return await self._with_members(
            organisation_id, await self.store.list_projects(organisation_id, archived)
        )

    async def create_project(
        self, organisation_id: str, actor: str, fields: dict[str, Any]
    ) -> ProjectMembers:
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        check_organisation_project_fits(await self.store.list_projects(organisation_id))
        project = await self.store.create_project(organisation_id, fields)
        await self._audit(
            organisation_id, actor, "project.created", project_id=project.id, name=project.name
        )
        return ProjectMembers(project, [])

    async def update_project(
        self, organisation_id: str, actor: str, project_id: str, fields: dict[str, Any]
    ) -> ProjectMembers:
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        project = await self.store.update_project(organisation_id, project_id, fields)
        if project is None:
            raise ProjectNotFound(project_id)
        await self._audit(
            organisation_id,
            actor,
            "project.updated",
            project_id=project_id,
            fields=dict(fields.items()),
        )
        [with_members] = await self._with_members(organisation_id, [project])
        return with_members

    async def assign(
        self, organisation_id: str, actor: str, project_id: str, user_id: str
    ) -> OrgAssignment:
        """Put an active member on one of the organisation's projects. Their
        hours on it are the organisation's from now; nothing before is."""
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        if await self.store.get_project(organisation_id, project_id) is None:
            raise ProjectNotFound(project_id)
        target = await self.store.membership(organisation_id, user_id)
        if target is None or not target.active:
            raise MemberNotFound()
        existing = await self.store.assignment(organisation_id, project_id, user_id)
        if existing is not None and existing.active:
            return existing
        if existing is not None and existing.contract is not None:
            await check_assigned_contract_fits(self.store, user_id)
        now = self._now()
        # Reopening an ended assignment keeps its personal half — the goal,
        # the repo paths and the contract behind a balance the organisation
        # read; only a connect replaces them.
        assignment = await self.store.open_assignment(
            OrgAssignment(
                organisation_id=organisation_id,
                project_id=project_id,
                user_id=user_id,
                shared_from=now,
                # `private_before` is left unsent, so a reassignment keeps
                # whatever a connect wrote: what the member held back when
                # they handed the project over stays held back.
                assigned_at=now,
                assigned_by=actor,
            ),
            keep_personal=True,
        )
        await self._audit(
            organisation_id,
            actor,
            "project.assigned",
            project_id=project_id,
            subject_user_id=user_id,
        )
        return assignment

    async def member_name(self, organisation_id: str, user_id: str) -> str | None:
        """The name a member joined under, for a response that lists them."""
        membership = await self.store.membership(organisation_id, user_id)
        return membership.name if membership else None

    async def labels(self, organisation_id: str) -> OrgLabels:
        """The names of the organisation's projects and members, for a
        response that names a row the reader is already being shown. Like
        `member_name` it checks nothing itself — the route resolved the
        caller before it had a row to name — and it is how a decider reads a
        project's name without the admin-only project list."""
        projects = await self.store.list_projects(organisation_id)
        members = await self.store.list_members(organisation_id, active_only=False)
        return OrgLabels(
            projects={p.id: p.name for p in projects if p.id is not None},
            members={m.user_id: m.name for m in members},
        )

    async def unassign(
        self, organisation_id: str, actor: str, project_id: str, user_id: str
    ) -> None:
        await self._member(organisation_id, actor, OrgRole.ADMIN)
        at = self._now()
        ended = await self.store.end_assignments(organisation_id, user_id, at, project_id)
        if not ended:
            raise NotAssigned()
        await self._audit(
            organisation_id,
            actor,
            "project.unassigned",
            project_id=project_id,
            subject_user_id=user_id,
        )
        await self._stop_timer_on_leave(organisation_id, actor, user_id, [project_id], at)

    async def connect_project(
        self,
        organisation_id: str,
        user_id: str,
        project_id: str,
        share_from: date | None,
        tz: ZoneInfo,
        beats: OrganisationStamper,
        absences: OrganisationStamper,
    ) -> OrgAssignment:
        """Connect one of the member's own projects to the organisation
        (rule 4): the document changes hands, the personal fields move to
        the member's assignment, and the member's hours and absences from
        the day they chose — or from now, to start fresh — become the
        organisation's record. Nothing moves and nothing before that day is
        touched. A project billed to a client stays personal (409)."""
        member = await self._member(organisation_id, user_id)
        project = await self.store.personal_project(project_id, user_id)
        if project is None:
            # Not theirs to connect: an organisation's already, or nobody's.
            if await self.store.get_project(organisation_id, project_id) is not None:
                raise OrganisationProject()
            raise ProjectNotFound(project_id)
        if await self.billing.exists(project_id):
            raise ProjectHasBilling()
        check_organisation_project_fits(await self.store.list_projects(organisation_id))
        now = self._now()
        today = local_date(now, tz)
        if share_from is not None and share_from > today:
            raise ShareFromInFuture()
        shared_from = utc_midnight(share_from, tz) if share_from is not None else now
        personal = {field: getattr(project, field) for field in PERSONAL_FIELDS}
        assignment = await self.store.open_assignment(
            OrgAssignment(
                organisation_id=organisation_id,
                project_id=project_id,
                user_id=user_id,
                shared_from=shared_from,
                # What this connect keeps back, recorded so no later write
                # can hand it over (#404) and no later assignment can move
                # it. The day travels with the instant, because an absence
                # is dated and `shared_from` is a local midnight.
                private_before=shared_from,
                private_before_day=share_from if share_from is not None else today,
                assigned_at=now,
                assigned_by=user_id,
                **personal,
            ),
            keep_personal=False,
        )
        if not await self.store.hand_project_to_organisation(project_id, user_id, organisation_id):
            # The project left the member's hands between the read above and
            # now — another tab connected it, or a backup import replaced it.
            # The assignment just opened would point at a document this
            # organisation does not own and resolve to nothing; end it rather
            # than leave it to be found later.
            await self.store.end_assignments(organisation_id, user_id, now, project_id)
            raise ProjectNotFound(project_id)
        if share_from is not None:
            await beats.stamp_organisation(project_id, organisation_id, shared_from)
            await absences.stamp_organisation(project_id, organisation_id, share_from)
        else:
            # Nothing before now is shared, but a day off already booked for
            # a day to come is part of the record from here on.
            await absences.stamp_organisation(project_id, organisation_id, today)
        await self._audit(
            organisation_id,
            user_id,
            "project.connected",
            project_id=project_id,
            subject_user_id=user_id,
            shared_from=shared_from.isoformat(),
            name=project.name,
            organisation=member.organisation.name,
        )
        return assignment

    async def merge_project(
        self, organisation_id: str, actor: str, source_id: str, target_id: str
    ) -> ProjectMembers:
        """Fold one of the organisation's projects into another (decision
        28) — the way out of the duplicate a connect leaves when the
        organisation already had a project for the same work. Admins.

        Every row keyed by the source moves to the target with its stamp
        untouched, so rule 4 holds without being re-decided: what the
        member chose to share stays shared from that instant, and what was
        private stays private, now under the surviving project on their
        own timeline. Each active assignment folds into the target's,
        which survives as it stands (decision 17's spirit) — the earlier
        `shared_from`, and the source's contract only where the target's
        assignment has none. Refused while an approved timesheet exists on
        either side (409 PERIOD_APPROVED): a frozen figure must not gain
        or lose rows silently; reopen first. A sheet submitted over the
        source alone is dropped — its month no longer stands apart — and
        is resubmitted over the merged project. The source document is
        then deleted, and the audit log holds the whole act."""
        organisation = (await self._member(organisation_id, actor, OrgRole.ADMIN)).organisation
        if source_id == target_id:
            raise MergeIntoItself()
        source = await self.store.get_project(organisation_id, source_id)
        if source is None:
            raise ProjectNotFound(source_id)
        target = await self.store.get_project(organisation_id, target_id)
        if target is None:
            raise ProjectNotFound(target_id)
        approved = [
            sheet.month
            for project_id in (source_id, target_id)
            for sheet in await self.store.list_timesheets(organisation_id, project_id=project_id)
            if sheet.status is TimesheetStatus.APPROVED
        ]
        if approved:
            raise PeriodApproved(min(approved))
        # Ended assignments fold too. The source's rows move to the target
        # whoever wrote them, and the record is built from assignments — so
        # folding only the active ones and deleting the rest takes a former
        # member, and an erased one, out of a record the employer may be
        # bound to keep (#406).
        on_source = await self.store.list_assignments(
            organisation_id, project_id=source_id, active_only=False
        )
        for a in on_source:
            existing = await self.store.assignment(organisation_id, target_id, a.user_id)
            if existing is None:
                folded = a.model_copy(update={"project_id": target_id})
            else:
                update: dict[str, Any] = {
                    "shared_from": min(existing.shared_from, a.shared_from),
                    # Both projects' rows now live under the target, so the
                    # merged assignment keeps back both windows of history:
                    # the later instant covers the earlier one.
                    "private_before": _latest(existing.private_before, a.private_before),
                    "private_before_day": _latest(
                        existing.private_before_day, a.private_before_day
                    ),
                    # What an erasure found kept back it deleted, so nothing
                    # but this mark withholds the balance any more.
                    "balance_withheld": existing.balance_withheld or a.balance_withheld,
                    # Active on either side is active: the member is still on
                    # the surviving project. Ended on both ends at the later
                    # of the two, so the record still knows when they left.
                    "ended_at": (
                        None if existing.active or a.active else max(existing.ended_at, a.ended_at)  # ty: ignore[invalid-argument-type]
                    ),
                }
                theirs = existing.contract is None and a.contract is not None
                kept, other = (a, existing) if theirs else (existing, a)
                update["carried"] = await merged_carry(
                    self.records, organisation, kept, other, self._today(organisation)
                )
                if theirs:
                    # The contract travels whole, `contract_managed` with it:
                    # who holds the pen is a term of the contract, not of the
                    # assignment it is parked on.
                    update["contract"] = a.contract
                    update["contract_managed"] = a.contract_managed
                folded = existing.model_copy(update=update)
            await self.store.open_assignment(folded, keep_personal=False, reopen=False)
        await self.store.delete_assignments(organisation_id, source_id)
        moved = await self.store.repoint_project_rows(
            source_id, target_id, members={a.user_id for a in on_source if a.active}
        )
        dropped = await self.store.delete_unapproved_timesheets(organisation_id, source_id)
        await self.store.delete_project(organisation_id, source_id)
        await self._audit(
            organisation_id,
            actor,
            "project.merged",
            project_id=target_id,
            source=source.name,
            target=target.name,
            moved=moved,
            dropped_timesheets=dropped,
        )
        [with_members] = await self._with_members(organisation_id, [target])
        return with_members

    # --- the record --------------------------------------------------------------------
    #
    # The assembly is `organisation_record.py`'s; what stays here is who may
    # ask for it.

    async def record(self, organisation_id: str, actor: str, month: date) -> Record:
        """What the organisation sees: an admin's read of every project."""
        member = await self._member(organisation_id, actor, OrgRole.ADMIN)
        projects = await self.store.list_projects(organisation_id)
        return await assemble_record(
            self.store,
            self.records,
            self._now(),
            member.organisation,
            projects,
            month,
            user_id=None,
        )

    async def visible(self, organisation_id: str, user_id: str, month: date) -> Record:
        """What the organisation sees of one member — `record` with the
        member's own id, over the projects they are or were assigned to.
        Members and former members alike may ask."""
        membership = await self.store.membership(organisation_id, user_id)
        organisation = await self.store.get_organisation(organisation_id)
        if membership is None or organisation is None:
            raise OrganisationNotFound()
        assignments = await self.store.list_assignments(
            organisation_id, user_id=user_id, active_only=False
        )
        named = await self.store.project_names(organisation_id, (a.project_id for a in assignments))
        projects = sorted(named.values(), key=lambda p: p.name)
        return await assemble_record(
            self.store, self.records, self._now(), organisation, projects, month, user_id=user_id
        )

    async def archive(
        self,
        organisation_id: str,
        user_id: str,
        beats: OrganisationBeatReader,
        absences: OrganisationAbsenceReader,
        tz: ZoneInfo,
    ) -> Archive:
        """The person's own hours and days off stamped as this organisation's
        record, grouped by project — read-only, kept after leaving,
        exportable. Read through the person's own user-scoped repositories:
        it is their view."""
        membership = await self.store.membership(organisation_id, user_id)
        organisation = await self.store.get_organisation(organisation_id)
        if membership is None or organisation is None:
            raise OrganisationNotFound()
        return await assemble_archive(
            self.store, organisation, membership, organisation_id, user_id, beats, absences, tz
        )
