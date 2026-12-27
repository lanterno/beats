"""The day context's contract section: each day job's week as the coach reads it.

The figures are the project page's (`ContractService.current_weeks`); this
module reads off them what may leave Beats (`ContractStanding`) and words it,
so the day context's lines and the figures `get_week` gives an assistant
(coach/reads/projects.py) are one reading. PRIVACY.md is the list, and a
change to what is sent is made there first:

- the week's expected hours after holidays and days off, the hours worked
  and what is left, labelled by the term the goal line names — the
  page's Expected, Worked and Remaining, each the API's own figure at the
  tenth the page shows, so they need not add up as printed; on a week the
  contract starts or ends inside, a note that it counts only its own days
  (what is left does, the page's Worked does not); and how many of the hours
  worked were on the organisation's other projects, where the contract counts
  those (docs/organisations.md, decision 39), never on which;
- the dates of this week's holidays and days off that made it shorter —
  a public holiday by its name, which can name the region (Augsburg Peace
  Festival), a company holiday only as "company holiday" (its name is the
  user's own words), a day off only as "day off" or "half day off" (its
  type can be health data, its note is free text, and the arithmetic
  treats them all alike);
- today's expected hours, the running balance and its by-Sunday
  projection — in the contract's first seven days, as on the page, that
  it is the first week under the contract instead of the projection; or,
  once the contract has ended (earlier this week), only its final
  balance — and the end date when it falls in this week.

The balance is a sum, opening + worked − expected + adjusted, and only
the sum is sent; on a contract's first day it is the opening balance.
Never a country code (though a subdivision's code can be the place name
a holiday's name contains, Augsburg or Yap for example), the opening
balance or an adjustment as a figure of its own, another week's days, or
a contract that ended before this week. "This week" and "today" are the
request timezone's, which every caller passes, as is every other day and
week the coach reads.

Five rules here are the SPA's too, and a change to any is made in both:
`describe_balance` is `describeBalance` and the final balance's
`ended_on < today` in `contract_standing` is `balanceIsFinal`
(ui/client/entities/project/model/contract.ts), `_by_sunday` is
`projection()` and `_is_first_week` is `isFirstWeek` (…/model/standing.ts),
and `_hours` is `hours1` (…/model/weekDates.ts). The label's percentage is
a sixth, kept beside `fmt_contract_goal` in repos.py: `fmt_percent` is
`toPercent` (…/model/contract.ts).

The tools that read more of a contract when asked (a run of weeks, a year's
days off, the vacation left: coach/reads/weeks.py and days_off.py) word a day
off and a balance with the functions here, so a company holiday's name and a
day off's type and note stay out of those too.

Another week can still reach the prompt from outside this module: the
user context's rated briefs (feedback.py) each carry their opening
sentence, which can repeat what that day's brief said of its own week.
PRIVACY.md lists them.
"""

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from datetime import date as date_type
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, Field

from beats.coach.repos import fmt_contract_goal
from beats.domain.contracts import owes, round_hours, term_on, within_contract
from beats.domain.holidays import HolidaySource, contract_calendar
from beats.domain.models import Contract, ContractDay, ContractWeek, Project

HEADER = "### Day-job contracts (this week, as of today)"

# Fixed, not strftime("%a"): the process locale must not rename the days.
_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _one_decimal(hours: float) -> Decimal:
    """`hours.toFixed(1)`, as the SPA rounds a figure it shows.

    `toFixed` rounds the float's exact binary value, ties away from zero;
    `Decimal(hours)` is that exact value, so 0.25 h reads 0.3 on both sides
    where Python's `round` would say 0.2. A result of −0.0 is neither over
    nor owed.
    """
    return Decimal(hours).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def _hours(hours: float) -> str:
    """ "8.5 h": a figure as the page prints it (`hours1`), from the API's own
    figure for it. Never re-derived from two other figures: each is rounded
    on its own, so 8.545 h worked of 40 reads 8.5 worked and 31.4 to go on
    the page, and the coach says the same, not a 31.5 that would add up."""
    return f"{_one_decimal(hours)} h"


def describe_balance(hours: float) -> str:
    """A balance with its sign made unmistakable: "+4.5 h over", "−2.0 h owed"
    (U+2212) or "even" — the twin of `describeBalance` in the SPA's
    `entities/project/model/contract.ts`. Rounded to the decimal shown before
    the sign is judged, so −0.04 h is "even", never "−0.0 h owed"."""
    rounded = _one_decimal(hours)
    if rounded > 0:
        return f"+{rounded} h over"
    if rounded < 0:
        return f"−{-rounded} h owed"
    return "even"


class Balance(BaseModel):
    """An overtime balance: above zero is time over, below zero time owed."""

    hours: float
    direction: Literal["over", "owed", "even"] = Field(
        description="Judged at the tenth of an hour, as the project page shows it."
    )

    @classmethod
    def of(cls, hours: float) -> Balance:
        shown = _one_decimal(hours)
        return cls(
            hours=hours + 0.0, direction="over" if shown > 0 else "owed" if shown < 0 else "even"
        )


class BySunday(BaseModel):
    """Where the balance would stand once this week is over."""

    if_you_stop_now: Balance
    if_the_week_is_met: Balance


class DayOff(BaseModel):
    """A day on which the contract expects less, or nothing."""

    date: date_type
    weekday: str
    reason: str

    @classmethod
    def of(cls, day: date_type, reason: str) -> DayOff:
        return cls(date=day, weekday=_WEEKDAYS[day.weekday()], reason=reason)


class ContractStanding(BaseModel):
    """A day job's week against its contract and its running balance, as of
    today: what the contract section says of one project, in figures."""

    contract: str | None = Field(description="The kind of term this week is read under.")
    expected_this_week_hours: float | None = Field(
        description="After holidays and days off. Null when the contract sets no hours."
    )
    worked_this_week_hours: float | None
    counted_from_other_projects_hours: float | None = Field(
        description="How many of worked_this_week_hours were on the organisation's other "
        "projects, where the contract counts those too. They are in that project's own row too, "
        "if it is still on the list."
    )
    left_this_week_hours: float | None
    over_this_week_hours: float | None
    counts_only_the_contracts_days: bool = Field(
        description="The contract starts or ends inside this week, and what is left "
        "counts only its own days."
    )
    days_off: list[DayOff]
    expected_today_hours_not_yet_in_balance: float | None = Field(
        description="Not yet in the balance: a day is charged to it once it is over."
    )
    overtime_balance: Balance | None = Field(
        description="The running balance, or the final one once the contract has ended."
    )
    first_week_under_the_contract: bool
    balance_by_sunday: BySunday | None
    ended: bool
    ends_on: date_type | None = Field(
        description="When the contract ends or ended, if that is this week."
    )


def _left(remaining: float) -> str:
    """What is left of the week: "6.4 h to go", "week met", "week done, 0.4 h
    over" — judged and given at the tenth, as the page's Remaining and its
    `doneSentence` are."""
    rounded = _one_decimal(remaining)
    if rounded > 0:
        return f"{_hours(remaining)} to go"
    if rounded == 0:
        return "week met"
    return f"week done, {_hours(-remaining)} over"


def counts_its_days_only(contract: Contract, week_of: date) -> bool:
    """Whether this is a week the contract starts or ends inside: what is left
    counts only the contract's days, while worked, the page's Worked, is the
    whole week's, so worked and to go are not meant to make the expectation."""
    sunday = week_of + timedelta(days=6)
    starts_inside = contract.starts_on > week_of
    ends_inside = contract.ended_on is not None and contract.ended_on < sunday
    return starts_inside or ends_inside


def _by_sunday(week: ContractWeek, today: date) -> tuple[float, float] | None:
    """The balance on Monday morning if no more hours are worked this week,
    and if the week's expectation is met — the twin of `projection()` in the
    SPA's `entities/project/model/standing.ts`.

    The balance counts today's hours already but charges today's expectation
    only tomorrow, so it reads high all day; stopping now charges every day
    from today through Sunday against it, and meeting the week adds back
    what is still to go. None without a balance or an expectation, or when
    `today` is not in the week.
    """
    if week.balance is None or week.expected is None:
        return None
    if not week.week_of <= today <= week.week_of + timedelta(days=6):
        return None
    ahead = sum(day.expected for day in week.days if day.date >= today)
    stop_now = week.balance - ahead
    remaining = week.remaining if week.remaining is not None else week.expected - week.worked
    return round_hours(stop_now), round_hours(stop_now + max(remaining, 0.0))


def _is_first_week(contract: Contract, today: date) -> bool:
    """The contract's first seven days, counted from its first term, as the
    page's `isFirstWeek` counts them: the balance is charged a day at a time
    and has not had a full week to settle, so the page shows "First week
    under the contract." in place of the by-Sunday projection. False from
    the contract's last day on, as on the page: a full week will never come
    in, and that day's projection is where the contract closes."""
    if contract.ended_on is not None and contract.ended_on <= today:
        return False
    return contract.starts_on <= today < contract.starts_on + timedelta(days=7)


def holiday_words(name: str, *, company: bool) -> str:
    """A holiday in the words that may leave Beats: the employer's own only
    by what it is, its name being the user's words."""
    return "company holiday" if company else f"public holiday ({name})"


def absence_words(*, half_day: bool) -> str:
    """A day off in the words that may leave Beats, whatever its type."""
    return "half day off" if half_day else "day off"


def company_holidays(contract: Contract, first: date, last: date) -> set[date]:
    """The days off from `first` through `last` that came from the employer's
    own list."""
    return {
        holiday.date
        for holiday in contract_calendar(contract, first, last)
        if holiday.source is HolidaySource.COMPANY
    }


def _day_off(day: ContractDay, company_days: set[date]) -> str | None:
    """Why a day owed less; the holiday wins over an absence on the same day,
    as `expected_on` decides."""
    if day.holiday is not None:
        return holiday_words(day.holiday, company=day.date in company_days)
    if day.absence is not None:
        return absence_words(half_day=day.absence.half_day)
    return None


def could_shorten(contract: Contract, day: date) -> bool:
    """Whether a holiday or an absence on `day` could have cost the week
    anything: a weekday inside the contract's dates, under a term that owes
    hours. A Saturday holiday, or a vacation before the contract began, owed
    nothing to start with and says nothing the coach needs."""
    return day.weekday() < 5 and within_contract(contract, day) and owes(term_on(contract, day))


def contract_standing(
    contract: Contract, week: ContractWeek, today: date
) -> ContractStanding | None:
    """What of a day job's week may leave Beats, or None when there is
    nothing to say of it. Every figure is the API's own, as it is on the wire."""
    sunday = week.week_of + timedelta(days=6)
    if contract.ended_on is not None and contract.ended_on < week.week_of:
        return None  # a finished job; its frozen balance is not live news
    ended = contract.ended_on is not None and contract.ended_on < today
    has_balance = week.balance is not None and week.balance_as_of == today
    # `expected` and `remaining` are None together (ContractWeek).
    has_week = week.expected is not None and week.remaining is not None
    if not (has_balance or (has_week and not ended)):
        return None
    standing = ContractStanding(
        contract=None,
        expected_this_week_hours=None,
        worked_this_week_hours=None,
        counted_from_other_projects_hours=None,
        left_this_week_hours=None,
        over_this_week_hours=None,
        counts_only_the_contracts_days=False,
        days_off=[],
        expected_today_hours_not_yet_in_balance=None,
        overtime_balance=Balance.of(week.balance)
        if has_balance and week.balance is not None
        else None,
        first_week_under_the_contract=False,
        balance_by_sunday=None,
        ended=ended,
        ends_on=(
            contract.ended_on
            if contract.ended_on is not None and contract.ended_on <= sunday
            else None
        ),
    )
    # Ended earlier this week: nothing worked from here on counts, so the
    # balance is final and the week's figures, today's expectation and the
    # projection are left out, as the project page leaves them out. On the
    # last day itself today's hours still count and today's expectation is
    # still charged tomorrow, so that day stays live, here as on the page,
    # and its projection is where the contract closes.
    if ended:
        return standing

    if week.expected is not None and week.remaining is not None:
        # The page's three figures, each the API's own; worked is the page's
        # Worked, never read back off the other two (`_hours`). Labelled by
        # the term in force on the week's Monday, as the goal line is, since
        # a term changing mid-week governs from the next Monday; today's term
        # would send a second percentage the goal line does not show. On a
        # week the contract starts inside, Monday has no term, so the label
        # is the first day's: the goal line does not carry the contract that
        # week (`goal_term` reads Monday only), but the term's percentage is
        # still worth saying.
        term = term_on(contract, max(week.week_of, contract.starts_on))
        standing.contract = fmt_contract_goal(term) if term is not None else "contract"
        standing.expected_this_week_hours = week.expected
        standing.worked_this_week_hours = week.worked
        standing.counted_from_other_projects_hours = week.worked_elsewhere
        standing.left_this_week_hours = max(0.0, week.remaining)
        standing.over_this_week_hours = max(0.0, -week.remaining)
        standing.counts_only_the_contracts_days = counts_its_days_only(contract, week.week_of)
        company_days = company_holidays(contract, week.week_of, sunday)
        for day in week.days:
            reason = _day_off(day, company_days) if could_shorten(contract, day.date) else None
            if reason is not None:
                standing.days_off.append(DayOff.of(day.date, reason))

    if has_balance:
        today_day = next((day for day in week.days if day.date == today), None)
        standing.expected_today_hours_not_yet_in_balance = (
            today_day.expected if today_day is not None else None
        )
        standing.first_week_under_the_contract = _is_first_week(contract, today)
        projected = _by_sunday(week, today)
        if projected is not None and not standing.first_week_under_the_contract:
            stop_now, met = projected
            standing.balance_by_sunday = BySunday(
                if_you_stop_now=Balance.of(stop_now), if_the_week_is_met=Balance.of(met)
            )
    return standing


def _standing_lines(name: str, standing: ContractStanding) -> list[str]:
    """A project's lines in the section."""
    balance = standing.overtime_balance
    if standing.ended:
        return (
            [
                f"  {name} final balance: {describe_balance(balance.hours)}"
                f" (contract ended {standing.ends_on})"
            ]
            if balance is not None
            else []
        )
    lines: list[str] = []
    expected, worked = standing.expected_this_week_hours, standing.worked_this_week_hours
    left, over = standing.left_this_week_hours, standing.over_this_week_hours
    # The four are None together; each is named so the type checker knows it.
    if expected is not None and worked is not None and left is not None and over is not None:
        its_days_only = (
            " (the contract counts only its own days this week)"
            if standing.counts_only_the_contracts_days
            else ""
        )
        others = standing.counted_from_other_projects_hours
        elsewhere = (
            f" ({_hours(others)} of it on the organisation's other projects)" if others else ""
        )
        lines.append(
            f"  {name} ({standing.contract}): this week expects {_hours(expected)} after"
            f" holidays and days off — {_hours(worked)} worked{elsewhere},"
            f" {_left(left - over)}{its_days_only}"
        )
        lines += [f"    {day.weekday} {day.date}: {day.reason}" for day in standing.days_off]

    if balance is not None:
        today_owes = standing.expected_today_hours_not_yet_in_balance
        if today_owes is not None:
            lines.append(
                f"  {name} today: {_hours(today_owes)} expected (charged to the balance tomorrow)"
                if today_owes > 0
                else f"  {name} today: nothing expected"
            )
        lines.append(f"  {name} running balance: {describe_balance(balance.hours)}")
        by_sunday = standing.balance_by_sunday
        if standing.first_week_under_the_contract:
            lines.append(
                f"  {name}: first week under the contract — each day is charged as it"
                " closes, and the balance settles once a full week is in"
            )
        elif by_sunday is not None:
            lines.append(
                f"  {name} by Sunday: {describe_balance(by_sunday.if_you_stop_now.hours)} if you"
                f" stop now, {describe_balance(by_sunday.if_the_week_is_met.hours)} if the rest"
                " of the week is met"
            )

    if lines and standing.ends_on is not None:
        lines.append(f"  {name}: contract ends {standing.ends_on}")
    return lines


def contract_standings(
    projects: Iterable[Project], weeks: Mapping[str, ContractWeek], today: date
) -> list[tuple[Project, ContractStanding]]:
    """Each day job with something to say of its week, and what.

    `weeks` is `ContractService.current_weeks` for `today`: one entry per
    day job with a contract, the project page's figures. A project with
    neither an expectation this week nor a balance today is left out.
    """
    standings = []
    for project in projects:
        week = weeks.get(project.id) if project.id else None
        if week is None or project.contract is None:
            continue
        standing = contract_standing(project.contract, week, today)
        if standing is not None:
            standings.append((project, standing))
    return standings


def section_lines(standings: Iterable[tuple[Project, ContractStanding]]) -> list[str]:
    """The section's lines, header first; empty when there is nothing to say."""
    lines = [line for project, of in standings for line in _standing_lines(project.name, of)]
    return [HEADER, *lines] if lines else []


def contract_section(
    projects: Iterable[Project], weeks: Mapping[str, ContractWeek], today: date
) -> list[str]:
    """The day context's section; empty when no day job has a week worth a
    line, and then the context leaves the header out too."""
    return section_lines(contract_standings(projects, weeks, today))
