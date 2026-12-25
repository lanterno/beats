"""One list of company holidays for everybody on an organisation's project
(docs/organisations.md, decision 21).

The days live on each person's contract, as docs/work-contracts.md decision 12
has them; here is only what they have in common and what a change to them does
to one contract. Who may ask, and the write with its checks, is
`EmploymentService`.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import date
from typing import NamedTuple

from beats.domain.exceptions import DomainException
from beats.domain.models import CompanyHoliday, Contract, OrgAssignment
from beats.domain.models_contracts import MAX_COMPANY_HOLIDAYS


class CompanyHolidayLimit(DomainException):
    status_code = 409
    message = f"A contract has room for {MAX_COMPANY_HOLIDAYS} company holidays, all years together"
    code = "COMPANY_HOLIDAY_LIMIT"


class CompanyHolidayScope(NamedTuple):
    managed: list[tuple[OrgAssignment, Contract]]
    left_out: list[OrgAssignment]


class CompanyHolidays(NamedTuple):
    days: list[CompanyHoliday]
    people: int
    left_out: list[tuple[str | None, bool]]  # the name, and whether there is a contract


class CompanyDaysChange(NamedTuple):
    contract: Contract
    added: int
    renamed: int
    removed: int


def company_holiday_scope(assignments: Iterable[OrgAssignment]) -> CompanyHolidayScope:
    """The assignments whose contract is the organisation's to write, and the rest."""
    scope = CompanyHolidayScope([], [])
    for assignment in assignments:
        if assignment.contract_managed and assignment.contract is not None:
            scope.managed.append((assignment, assignment.contract))
        else:
            scope.left_out.append(assignment)
    return scope


def common_company_days(contracts: Iterable[Contract], year: int) -> list[CompanyHoliday]:
    """The dates of `year` every contract has a company day on, in order.
    Where they name one differently, the name most of them use."""
    names: dict[date, Counter[str]] = {}
    people = 0
    for contract in contracts:
        people += 1
        for day in contract.company_holidays:
            if day.date.year == year:
                names.setdefault(day.date, Counter())[day.name] += 1
    return [
        CompanyHoliday(date=day, name=counts.most_common(1)[0][0])
        for day, counts in sorted(names.items())
        if counts.total() == people  # a contract has one company day a date
    ]


def change_company_days(
    contract: Contract, days: Iterable[CompanyHoliday], remove: Iterable[date]
) -> CompanyDaysChange | None:
    """`contract` with `days` added, or renamed on a date it has, and those on
    `remove` gone; None when that leaves it as it was.

    `holidays_not_given` is not touched: a company day wins over it
    (`contract_calendar`), and once the company day goes, the date is a
    working day again as the contract says.
    """
    gone = set(remove)
    given = {day.date: day for day in days}
    kept = [day for day in contract.company_holidays if day.date not in gone]
    renamed = sum(day.date in given and given[day.date] != day for day in kept)
    after = [given.pop(day.date, day) for day in kept]
    after += sorted(given.values(), key=lambda day: day.date)
    if after == contract.company_holidays:
        return None
    # `model_copy` does not validate, and a stored list past the bound could not be read.
    if len(after) > MAX_COMPANY_HOLIDAYS:
        raise CompanyHolidayLimit()
    return CompanyDaysChange(
        contract=contract.model_copy(update={"company_holidays": after}),
        added=len(given),
        renamed=renamed,
        removed=len(contract.company_holidays) - len(kept),
    )
