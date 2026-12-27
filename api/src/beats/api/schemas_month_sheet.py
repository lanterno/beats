"""A month to print, on the wire (`domain/month_sheet.py`): one shape for a
day job's own sheet and for each of an organisation's. Written field by
field, as the record is, so what crosses cannot grow by inheritance."""

from datetime import date as date_type
from datetime import datetime

from pydantic import BaseModel

from beats.domain.models import AbsenceType, AdjustmentKind
from beats.domain.month_sheet import MonthSheet


class SheetBreakResponse(BaseModel):
    start: datetime
    end: datetime


class SheetDayResponse(BaseModel):
    """One day: when it was worked, what it owed and where the balance stood
    at its end. A figure the day has no expectation for is null."""

    date: date_type
    first_start: datetime | None
    last_end: datetime | None  # null too while an entry still runs
    running: bool
    breaks: list[SheetBreakResponse]
    holiday: str | None
    absence: AbsenceType | None
    half_day: bool
    expected: float | None
    worked: float
    worked_elsewhere: float  # the part of `worked` on other projects
    adjustment: AdjustmentKind | None
    adjusted: float | None
    balance: float | None


class SheetCountedByResponse(BaseModel):
    """A contract on another of the organisation's projects that counts hours of
    this sheet. `hours` are those that are on that contract's sheet too, and
    must not be paid twice."""

    project_id: str
    name: str
    hours: float


class MonthSheetResponse(BaseModel):
    project_id: str
    project: str
    organisation: str | None
    user_id: str | None  # null on the caller's own sheet, as is `person`
    person: str | None
    timezone: str  # the one the days and the clock are read in
    month: str
    first: date_type
    last: date_type
    brought_forward: float | None
    expected: float | None
    worked: float
    worked_elsewhere: float  # the part of `worked` on other projects
    adjusted: float
    holidays: int
    absence_days: float
    carried_forward: float | None
    # Empty where no hour here is another contract's; two where one ended and the
    # next began within the month.
    counted_by: list[SheetCountedByResponse]
    days: list[SheetDayResponse]


def month_sheet_response(month: MonthSheet) -> MonthSheetResponse:
    sheet = month.sheet
    days: list[SheetDayResponse] = []
    for row in sheet.days:
        clock = month.clocks.get(row.date)
        days.append(
            SheetDayResponse(
                date=row.date,
                first_start=clock.first_start if clock else None,
                last_end=clock.last_end if clock else None,
                running=clock is not None and clock.last_end is None,
                breaks=[SheetBreakResponse(start=b.start, end=b.end) for b in clock.breaks]
                if clock
                else [],
                holiday=row.holiday,
                absence=row.absence,
                half_day=row.half_day,
                expected=row.expected,
                worked=row.worked,
                worked_elsewhere=row.worked_elsewhere,
                adjustment=row.adjustment,
                adjusted=row.adjusted,
                balance=row.balance_end,
            )
        )
    return MonthSheetResponse(
        project_id=month.project_id,
        project=month.project,
        organisation=month.organisation,
        user_id=month.user_id,
        person=month.person,
        timezone=month.timezone,
        month=sheet.month.strftime("%Y-%m"),
        first=sheet.first,
        last=sheet.last,
        brought_forward=sheet.brought_forward,
        expected=sheet.expected,
        worked=sheet.worked,
        worked_elsewhere=sheet.worked_elsewhere,
        adjusted=sheet.adjusted,
        holidays=sheet.holidays,
        absence_days=sheet.absence_days,
        carried_forward=sheet.carried_forward,
        counted_by=[SheetCountedByResponse(**by._asdict()) for by in month.counted_by],
        days=days,
    )
