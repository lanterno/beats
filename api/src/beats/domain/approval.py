"""What approving a timesheet freezes (docs/organisations.md, decision 23): one
member's month on one project, read as the organisation reads it. Who may
approve, the states a sheet moves through and the locks an approval puts on
the month are `EmploymentService`'s.
"""

from datetime import date, timedelta

from beats.domain.billing import utc_range
from beats.domain.contracts import (
    absences_by_day,
    expected_on,
    owes,
    term_on,
    worked_by_local_day,
)
from beats.domain.exceptions import PeriodApproved
from beats.domain.holidays import contract_holidays
from beats.domain.models import FrozenMonth, Organisation, OrgTimesheet
from beats.domain.organisation_record import contract_on_record, member_close, organisation_zone
from beats.domain.ports import OrganisationRecords, OrganisationStore
from beats.domain.retention import effective_retention_years, retention_cutoff
from beats.domain.timesheet import month_end


async def freeze_month(
    store: OrganisationStore,
    records: OrganisationRecords,
    organisation: Organisation,
    sheet: OrgTimesheet,
    today: date,
) -> FrozenMonth:
    """The month's figures as approval sees them, from the organisation's
    own record reads: the stamped finished entries, the stamped
    absences, and — when the assignment carries a contract — the
    expectation over the month and the balance at its close. The balance
    follows decision 16: withheld (None) while any entry or absence on
    the project is not the organisation's. A month that ends under a term
    that owes no hours has none either."""
    tz = organisation_zone(organisation)
    organisation_id = organisation.id or ""
    first, last = sheet.month, month_end(sheet.month)
    start, end = utc_range(first, last, tz)
    if await records.running_in(organisation_id, sheet.project_id, sheet.user_id, start, end):
        raise PeriodApproved(sheet.month)
    beats = [
        beat
        for _, beat in await records.beats_between(
            organisation_id, [sheet.project_id], start, end, user_id=sheet.user_id
        )
    ]
    absences = [
        a
        for _, a in await records.absences_between(
            organisation_id, [sheet.project_id], first, last, user_id=sheet.user_id
        )
    ]
    worked_map = worked_by_local_day(beats, tz)
    worked = round(sum(worked_map.values()), 2)
    assignment = await store.assignment(organisation_id, sheet.project_id, sheet.user_id)
    expected: float | None = None
    balance_end: float | None = None
    contract = contract_on_record(assignment, tz) if assignment else None
    if contract is not None:
        holidays = contract_holidays(contract, first, last)
        by_day = absences_by_day(absences)
        total = 0.0
        day = first
        while day <= last:
            total += expected_on(contract, day, set(holidays), by_day)
            day += timedelta(days=1)
        # None, and not 0, for a month in which no term owes hours.
        if any(
            owes(term_on(contract, first + timedelta(days=n)))
            for n in range((last - first).days + 1)
        ):
            expected = round(total, 2)
        if assignment is not None:
            expired_before = retention_cutoff(
                today,
                effective_retention_years(
                    organisation.retention_years,
                    organisation.holiday_country,
                ),
            )
            balance_end = await member_close(
                records, organisation_id, assignment, last, tz, expired_before
            )
    return FrozenMonth(
        worked=worked,
        expected=expected,
        balance_end=balance_end,
        entries=len(beats),
        absence_days=sum(0.5 if a.half_day else 1.0 for a in absences),
    )
