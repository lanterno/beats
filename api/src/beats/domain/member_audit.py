"""What a member reads of an organisation's audit log
(docs/organisations.md): the entries about them, each with only the details
listed here. `EmploymentService.my_audit_log` is the read.
"""

from beats.domain.models import OrgAuditEvent

# The details a member may read on an entry about them, by event: an
# allowlist, so an event added later shows its member nothing until someone
# decides what of it is theirs. Every key here is about the member's own
# record — dates, hours, a role, a count — or something they already read
# elsewhere: a reopen's reason is the sheet's comment on their timesheet, a
# connected project's name is their own. What is left out is an internal id
# (`member.joined`'s invite) or a repeat of what the entry already says (the
# organisation's own name on `project.connected`). Events with a subject and
# no row here (left, removed, requested, a join request decided, assigned,
# unassigned, a withdrawn absence, an erased account) carry nothing else.
MEMBER_AUDIT_DETAILS: dict[str, tuple[str, ...]] = {
    "contract.managed": ("terms", "reach", "ended_on", "superseded_timesheets"),
    "contract.released": ("terms", "ended_on", "superseded_timesheets"),
    "contract.holidays": ("year", "added", "renamed", "removed", "superseded_timesheets"),
    "adjustment.entered": ("date", "kind", "hours"),
    "time.entered": ("start", "end"),
    "timer.stopped_on_leave": ("start", "end"),
    "absence.requested": ("date",),
    "absence.approved": ("date",),
    "absence.declined": ("date",),
    "timesheet.submitted": ("month",),
    "timesheet.approved": ("month",),
    "timesheet.changes_requested": ("month",),
    "timesheet.reopened": ("month", "reason"),
    "member.role_changed": ("role", "was"),
    "member.joined": ("role",),
    "project.connected": ("shared_from", "name"),
}


def member_facing(event: OrgAuditEvent) -> OrgAuditEvent:
    """The entry as its subject reads it: the allowlisted details only."""
    keep = MEMBER_AUDIT_DETAILS.get(event.event, ())
    details = {k: v for k, v in event.details.items() if k in keep}
    return event.model_copy(update={"details": details})
