"""Erasing an account (PRIVACY.md, *Export and deletion*; docs/organisations.md,
decision 3).

Deletion used to be total and simple: every document keyed to the user, in
every collection, gone. Organisations make one exception, and this module is
where it is drawn. An entry tracked on an organisation's project is that
organisation's working-time record, which an employer may be legally bound to
keep; it is stamped as such on the document itself (`organisation_id`), so the
question is answered per row without joining through anything that is itself
being deleted.

What survives, and in what shape:

- **Beats** stamped with an organisation: start, end, project and note. The
  tags go — they are derived from how the person worked, not what on
  (decision 1) — and `user_id` becomes a tombstone no account ever has. One
  still running is closed at the erasure first, as a leave closes it.
- **Absences** stamped the same way: date, type, half day. The note goes.
- **Balance adjustments** on the organisation's projects: date, kind, hours.
  The note goes. They are kept because the balance the employer read is made
  of them, and so only where it read one. On a project connected with
  history kept back (rule 4) the balance is withheld, and nothing the
  organisation read was made of them: they go with the rest, and the
  assignment is marked `balance_withheld`, because the kept-back rows that
  withheld the balance go too, and without the mark a balance would appear
  in the record that was never shown, its expected hours counted from the
  contract's start and its worked hours from the share day.
- **The assignment**: the contract stays — the terms the hours were worked
  under are part of the record — and the personal goal and local repo paths
  go.
- **The membership**: the name and address the organisation knew the person
  by stay, as the employer's record; the membership ends with reason
  `erased`.
- **An invitation** they took goes, and one nobody took to an address of theirs,
  whichever organisation made it. The audit log's line on each stays and no longer
  says the address. Where another account has that address too, the invitation
  nobody took stays, and so does the address in the log.
- **The audit log**, and every other column in the organisation that names
  the person — who created it, who made an invite, who assigned, who decided
  a request, who entered a session or a balance adjustment for a member
  (`entered_by`, decision 24) and who took each step of a timesheet's
  history: the organisation's, so they stay; the id becomes the tombstone.
  The last two were missed until #410, and kept the raw id.

A session this person entered for a member who has since moved it to a
personal project is the exception the tombstone cannot cover: it carries no
stamp, so no organisation's stone fits it. Its `entered_by` becomes the
literal `erased`, which is all there is left to say about who typed it. So
does their id in the audit log of an organisation they asked to join and never
did, which has no membership to name a stone after.

Everything else keyed to the user — personal projects and their beats, flow
windows, biometrics, the coach and its memory, clients and billing, devices,
credentials, the account — is deleted. The tombstone is `erased:<membership
id>`, one per organisation, so the organisation's record still groups one
former member's rows together and nothing else in the system can ever be
scoped to it.

Last, the request that asked for this, when the operator logged one
(`erasure_requests`, docs/backoffice.md § The pages), is closed as erased:
here rather than in the job, so the break-glass script answers it too, and
last, so an erasure that dies midway leaves it open until a re-run finishes.
"""

import logging
from datetime import UTC, datetime
from typing import Any, NamedTuple

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.models import ActorKind, MembershipEnd
from beats.domain.models_organisations import Organisation, OrgAssignment
from beats.domain.organisation_record import balance_withheld, organisation_zone
from beats.domain.retention import effective_retention_years, retention_cutoff
from beats.domain.utils import normalize_tz
from beats.infrastructure.account_addresses import theirs_alone
from beats.infrastructure.erased_names import forget_invited, unname_in_audit
from beats.infrastructure.operator_store import MongoErasureRequests
from beats.infrastructure.organisation_audit import record_org_audit
from beats.infrastructure.organisation_records import MongoOrganisationRecords
from beats.infrastructure.repositories import serialize_from_document

logger = logging.getLogger(__name__)

# Personal fields on a retained row, by collection.
_BEAT_PERSONAL = ("tags",)
_ABSENCE_PERSONAL = ("note",)
_ADJUSTMENT_PERSONAL = ("note",)
_ASSIGNMENT_PERSONAL = ("weekly_goal", "goal_type", "goal_overrides", "autostart_repos")


class ErasureReport(NamedTuple):
    deleted: dict[str, int]  # collection -> documents deleted
    retained: dict[str, int]  # collection -> documents kept under a tombstone
    organisations: list[str]  # the organisations whose record kept rows
    requests_closed: int  # logged erasure requests this answered


def tombstone(membership_id: str) -> str:
    return f"erased:{membership_id}"


async def _withheld_balances(
    db: AsyncDatabase, org_id: str, user_id: str, assignments: list[dict[str, Any]]
) -> set[str]:
    """The projects whose balance the organisation cannot read today: the
    record's own test (`member_balance`), asked before the rows it reads
    are deleted."""
    doc = await db.organisations.find_one({"_id": ObjectId(org_id)})
    if doc is None:
        return set()
    organisation = Organisation(**serialize_from_document(doc))
    tz = organisation_zone(organisation)
    expired_before = retention_cutoff(
        datetime.now(tz).date(),
        effective_retention_years(organisation.retention_years, organisation.holiday_country),
    )
    records = MongoOrganisationRecords(db)
    withheld: set[str] = set()
    for doc in assignments:
        assignment = OrgAssignment(**serialize_from_document(doc))
        if await balance_withheld(records, org_id, assignment, tz, expired_before):
            withheld.add(assignment.project_id)
    return withheld


async def _stop_running(
    db: AsyncDatabase, org_id: str, user_id: str, stone: str, actor_kind: ActorKind
) -> None:
    """Close the person's running entry in this organisation's record at the
    erasure, audited as a leave's stop is (`timer.stopped_on_leave`). No
    flow tags and no webhook: the tags go with the tombstone and the
    webhooks with the account."""
    at = datetime.now(UTC)
    running = await db.timeLogs.find(
        {"user_id": user_id, "organisation_id": org_id, "end": None}
    ).to_list(length=None)
    for doc in running:
        start = normalize_tz(doc["start"]) if isinstance(doc["start"], datetime) else None
        end = max(at, start) if start is not None else at
        result = await db.timeLogs.update_one(
            {"_id": doc["_id"], "end": None}, {"$set": {"end": end}}
        )
        if not result.modified_count:
            continue
        await record_org_audit(
            db,
            org_id,
            "timer.stopped_on_leave",
            actor_kind=actor_kind,
            subject_user_id=stone,
            project_id=doc.get("project_id"),
            details={
                "start": start.isoformat() if start is not None else str(doc["start"]),
                "end": end.isoformat(),
            },
        )


async def _forget_invitations(
    db: AsyncDatabase, user_id: str, memberships: list[dict[str, Any]]
) -> int:
    """Delete the invitations to this person and take their addresses out of the audit
    log's line on each. The line itself stays.

    An accepted invitation holds the address it was sent to, and so does one they never
    took, from an organisation they may never have joined. No purge reaches either.
    Clearing the address instead would make it an invite link anyone could use.

    An address another account has too is left in the log, and in an invitation nobody
    took, for it may be that one's. In
    an organisation they were in, the address it knew them by counts as well, though it
    has since left the account.
    """
    deleted = 0
    for membership in memberships:
        organisation_id = membership["organisation_id"]
        taken = await db.org_invites.distinct(
            "email", {"organisation_id": organisation_id, "accepted_by": user_id}
        )
        _, known_by = await theirs_alone(
            db, user_id, also=[membership.get("email") or "", *filter(None, taken)]
        )
        invitations, _ = await forget_invited(db, known_by, organisation_id=organisation_id)
        deleted += invitations
    addresses, _ = await theirs_alone(db, user_id)
    invitations, _ = await forget_invited(db, addresses)
    accepted = await db.org_invites.delete_many({"accepted_by": user_id})
    return deleted + invitations + accepted.deleted_count


async def erase_account(
    db: AsyncDatabase, user_id: str, *, actor_kind: ActorKind = "system"
) -> ErasureReport:
    """Erase one account, keeping each organisation's working-time record.

    Not reversible. The organisation rows are rewritten before the account's are
    deleted, so a crash midway leaves the record kept and the rest still to
    delete, never the reverse.
    """
    now = datetime.now(UTC).isoformat()
    retained: dict[str, int] = {}
    organisations: list[str] = []

    def keep(collection: str, count: int) -> None:
        if count:
            retained[collection] = retained.get(collection, 0) + count

    memberships = await db.org_members.find({"user_id": user_id}).to_list(length=None)
    # Before anything is rewritten: what says which addresses were theirs is the account,
    # what it took off lately, and these memberships, and a run after a crash finds only
    # what is still under its id.
    invitations = await _forget_invitations(db, user_id, memberships)
    for membership in memberships:
        org_id: str = membership["organisation_id"]
        stone = tombstone(str(membership["_id"]))
        organisations.append(org_id)

        assignment_docs = await db.org_assignments.find(
            {"organisation_id": org_id, "user_id": user_id}
        ).to_list(length=None)
        project_ids = [a["project_id"] for a in assignment_docs]
        # Asked first, while the kept-back rows that answer it still exist.
        withheld = await _withheld_balances(db, org_id, user_id, assignment_docs)

        # An approval of theirs being given meanwhile keeps its first figures:
        # until the assignments are the tombstone's too, a reading finds the
        # rows of neither (`correct_approval`).
        await db.org_timesheets.update_many(
            {"organisation_id": org_id, "user_id": user_id}, {"$set": {"moving": True}}
        )

        # A timer left running on the organisation's project closes here, as
        # it does when a member leaves: the entry ends when the assignment
        # does, and the record keeps it finished. Left open under the
        # tombstone it would never end.
        await _stop_running(db, org_id, user_id, stone, actor_kind)

        beats = await db.timeLogs.update_many(
            {"user_id": user_id, "organisation_id": org_id},
            {"$set": {"user_id": stone}, "$unset": dict.fromkeys(_BEAT_PERSONAL, "")},
        )
        keep("timeLogs", beats.modified_count)

        absences = await db.absences.update_many(
            {"user_id": user_id, "organisation_id": org_id},
            {"$set": {"user_id": stone}, "$unset": dict.fromkeys(_ABSENCE_PERSONAL, "")},
        )
        keep("absences", absences.modified_count)

        # Only behind a balance the organisation read; the rest go in the
        # sweep below, still under the account's id.
        read_balance = [pid for pid in project_ids if pid not in withheld]
        if read_balance:
            adjustments = await db.balance_adjustments.update_many(
                {"user_id": user_id, "project_id": {"$in": read_balance}},
                {"$set": {"user_id": stone}, "$unset": dict.fromkeys(_ADJUSTMENT_PERSONAL, "")},
            )
            keep("balance_adjustments", adjustments.modified_count)

        # The timesheets are the employer's record of the approvals; the
        # absence requests are not — the absence itself is kept, the request
        # (whose note was addressed to a decider) goes with the account.
        sheets = await db.org_timesheets.update_many(
            {"organisation_id": org_id, "user_id": user_id}, {"$set": {"user_id": stone}}
        )
        keep("org_timesheets", sheets.modified_count)
        # The steps before the decider: an approval taken back meanwhile reads
        # its earlier decider off them (`withdraw_approval`).
        await db.org_timesheets.update_many(
            {"organisation_id": org_id, "history.by": user_id},
            {"$set": {"history.$[e].by": stone}},
            array_filters=[{"e.by": user_id}],
        )
        await db.org_timesheets.update_many(
            {"organisation_id": org_id, "decided_by": user_id}, {"$set": {"decided_by": stone}}
        )
        await db.org_absence_requests.update_many(
            {"organisation_id": org_id, "decided_by": user_id}, {"$set": {"decided_by": stone}}
        )
        await db.org_teams.update_many(
            {"organisation_id": org_id}, {"$pull": {"member_ids": user_id}}
        )

        if withheld:
            await db.org_assignments.update_many(
                {
                    "organisation_id": org_id,
                    "user_id": user_id,
                    "project_id": {"$in": list(withheld)},
                },
                {"$set": {"balance_withheld": True}},
            )
        assignments = await db.org_assignments.update_many(
            {"organisation_id": org_id, "user_id": user_id},
            [
                {
                    "$set": {
                        "user_id": stone,
                        "ended_at": {"$ifNull": ["$ended_at", now]},
                    }
                },
                {"$unset": list(_ASSIGNMENT_PERSONAL)},
            ],
        )
        keep("org_assignments", assignments.modified_count)
        await db.org_timesheets.update_many(
            {"organisation_id": org_id, "user_id": stone}, {"$set": {"moving": False}}
        )

        await db.org_members.update_one(
            {"_id": membership["_id"]},
            [
                {
                    "$set": {
                        "user_id": stone,
                        "left_at": {"$ifNull": ["$left_at", now]},
                        "left_reason": {"$ifNull": ["$left_reason", MembershipEnd.ERASED.value]},
                    }
                }
            ],
        )
        keep("org_members", 1)

        # Every other column that names the person inside this organisation.
        await db.organisations.update_one(
            {"_id": ObjectId(org_id), "created_by": user_id}, {"$set": {"created_by": stone}}
        )
        await db.org_invites.update_many(
            {"organisation_id": org_id, "created_by": user_id}, {"$set": {"created_by": stone}}
        )
        await db.org_assignments.update_many(
            {"organisation_id": org_id, "assigned_by": user_id}, {"$set": {"assigned_by": stone}}
        )
        await db.org_join_requests.update_many(
            {"organisation_id": org_id, "decided_by": user_id}, {"$set": {"decided_by": stone}}
        )
        # A decider who logged time for others (decision 24) is named on
        # those members' beats: a column in the organisation naming this
        # person, which kept their raw id until #410, as the steps of a
        # sheet's history did.
        await db.timeLogs.update_many(
            {"organisation_id": org_id, "entered_by": user_id},
            {"$set": {"entered_by": stone}},
        )
        # The balance adjustments they entered carry no stamp; the
        # organisation's assignments say which projects are its.
        org_projects = await db.org_assignments.distinct("project_id", {"organisation_id": org_id})
        if org_projects:
            await db.balance_adjustments.update_many(
                {"project_id": {"$in": org_projects}, "entered_by": user_id},
                {"$set": {"entered_by": stone}},
            )
        await db.org_audit.update_many(
            {"organisation_id": org_id, "actor_user_id": user_id},
            {"$set": {"actor_user_id": stone}},
        )
        await db.org_audit.update_many(
            {"organisation_id": org_id, "subject_user_id": user_id},
            {"$set": {"subject_user_id": stone}},
        )
        await record_org_audit(
            db,
            org_id,
            "account.erased",
            actor_kind=actor_kind,
            subject_user_id=stone,
            at=now,
        )

    # Now everything else keyed to the user, in every collection there is.
    deleted: dict[str, int] = {}
    if invitations:
        deleted["org_invites"] = invitations
    for name in await db.list_collection_names():
        result = await db[name].delete_many({"user_id": user_id})
        if result.deleted_count:
            deleted[name] = result.deleted_count
    requests = await db.org_join_requests.delete_many({"user_id": user_id})
    if requests.deleted_count:
        deleted["org_join_requests"] = deleted.get("org_join_requests", 0) + requests.deleted_count
    # A beat this person entered for a member who has since moved it to a
    # personal project carries no stamp, so no organisation's tombstone
    # fits it. It is nobody's record now, and the only thing left to say
    # about who typed it is that they are gone.
    await db.timeLogs.update_many({"entered_by": user_id}, {"$set": {"entered_by": "erased"}})
    await db.balance_adjustments.update_many(
        {"entered_by": user_id}, {"$set": {"entered_by": "erased"}}
    )
    # Nor does one fit the log of an organisation they asked to join and never did.
    await unname_in_audit(db, user_id)
    user: dict[str, Any] | None = None
    if ObjectId.is_valid(user_id):
        user = await db.users.find_one_and_delete({"_id": ObjectId(user_id)})
    if user is not None:
        deleted["users"] = 1
    requests_closed = await MongoErasureRequests(db).close_erased(user_id)
    logger.info(
        "erased account %s: deleted %s, retained %s for %s",
        user_id,
        deleted,
        retained,
        organisations,
    )
    return ErasureReport(
        deleted=deleted,
        retained=retained,
        organisations=organisations,
        requests_closed=requests_closed,
    )
