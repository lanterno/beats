"""What the public API answers with (docs/public-api.md).

Models of its own, not the app's and not the assistants': those change with a
release, and these are promised to scripts nobody here can see. A field may be
added. None is renamed, removed or given another type or meaning without the
year's notice, and `scripts/dump_public_api.py` refuses to write a schema in
which one was.

A `Literal` here is what a field can say today. The document opens each to words
added later, as the page tells scripts to expect.

Every description is on lifepete.com's page about the API, so it is written for
whoever writes a script.
"""

from datetime import date as date_type
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

GoalType = Literal["target", "cap"]
GoalSource = Literal["contract", "person"]

GOAL_TYPE = "A target is hours to reach in the week, a cap is hours not to go over."
GOAL_SOURCE = "Whether a work contract sets the goal, or you did."
BALANCE = "Above zero is time over, below zero is time owed."
MINOR_UNITS = "The digits after the decimal point. With 2, an amount of 8500 is 85.00."
CONTRACT_WITHHELD = (
    "True when the key reads only some projects and the contract counts hours on others too. Its "
    "goal, what is left of it and its balance are then not told, and null here."
)
MONEY = "In the currency's smallest unit, such as cents."


class PublicReading(BaseModel):
    """What every answer says first."""

    timezone: str = Field(description="The time zone every day, week and time here is in.")
    today: date_type = Field(description="Today's date there.")
    covers: Literal["every_project", "given_projects"] = Field(
        description="Whether the key reads every project or only some. Every total and every "
        "empty list is of those alone."
    )


class ProjectRef(BaseModel):
    project_id: str
    project_name: str


# ── Projects ─────────────────────────────────────────────────────────


class PublicProject(BaseModel):
    """One project."""

    id: str = Field(
        description="It stays when the project is renamed or archived. A project of an "
        "organisation gets another if the organisation merges it into one, or closes."
    )
    name: str
    kind: Literal["day_job", "freelance", "side_project"]
    archived: bool
    weekly_goal_hours: float | None = Field(
        description="The goal in force today, null without one. A contract's is its weekly "
        "hours, before holidays and days off, and null once it has ended. What is asked of "
        "this week is goal_hours of the week."
    )
    goal_type: GoalType | None = Field(description=GOAL_TYPE)
    goal_set_by: GoalSource | None = Field(description=GOAL_SOURCE)
    contract_counts_other_projects: bool = Field(
        description="Whether the contract counts the hours on all of the organisation's projects "
        "and not only those on this one. Only an employer can set that."
    )


class PublicProjects(PublicReading):
    projects: list[PublicProject]


# ── Sessions ─────────────────────────────────────────────────────────


class PublicSession(BaseModel):
    """One finished session."""

    id: str
    project_id: str
    project_name: str | None = Field(description="Null on a project you can no longer open.")
    start: datetime
    end: datetime
    duration_seconds: int
    note: str | None = Field(description="Your note, as you wrote it.")
    tags: list[str]
    entered_by_organisation: bool = Field(
        description="Whether somebody in your organisation entered it for you."
    )


class PublicSessions(PublicReading):
    start_date: date_type
    end_date: date_type
    sessions: list[PublicSession] = Field(description="At most 100, oldest first.")
    sessions_in_all: int = Field(description="In the whole range, not only those listed here.")
    hours_in_all: float = Field(description="In the whole range, not only those listed here.")
    next_cursor: str | None = Field(
        description="Send it as cursor, with the same other parameters, for the next ones. "
        "Null when these are the last."
    )


# ── The timer ────────────────────────────────────────────────────────


class PublicTimer(ProjectRef):
    """The session that is still open."""

    session_id: str
    started: datetime
    seconds_so_far: int


class PublicTimerStatus(PublicReading):
    now: datetime
    timer: PublicTimer | None = Field(
        description="Null when no timer runs on a project the key reads."
    )


# ── Weeks ────────────────────────────────────────────────────────────


class PublicProjectWeek(ProjectRef):
    """One project's week so far."""

    worked_hours: float = Field(
        description="On this project, a running timer included. For a total over projects, add up "
        "these alone."
    )
    counted_from_other_projects_hours: float | None = Field(
        description="Hours on the organisation's other projects that this one's contract counts "
        "towards goal_hours too, beside worked_hours. They are in that project's own row too, if "
        "it is still on the list. 0 for most, null where contract_withheld."
    )
    goal_hours: float | None = Field(
        description="Null without a goal. A contract's is after holidays and days off, so 0 in "
        "a week with nothing else, and once the contract has ended."
    )
    goal_type: GoalType | None = Field(description=GOAL_TYPE)
    goal_set_by: GoalSource | None = Field(description=GOAL_SOURCE)
    left_hours: float | None = Field(
        description="Hours to go to a target, 0 once it is met. Null without one. In a week a "
        "contract starts or ends in, its own days' alone, and with "
        "counted_from_other_projects_hours taken off too, so not always goal_hours less "
        "worked_hours."
    )
    goal_met: bool | None = Field(description="Null where left_hours is.")
    balance_hours: float | None = Field(
        description=f"A day job's overtime balance as of today, also once its contract has "
        f"ended. {BALANCE} Null without one."
    )
    contract_withheld: bool = Field(description=CONTRACT_WITHHELD)


class PublicWeek(PublicReading):
    week_of: date_type = Field(description="The week's Monday.")
    projects: list[PublicProjectWeek] = Field(
        description="Every project that isn't archived, also without hours or a goal."
    )
    unreadable: list[ProjectRef] = Field(
        description="Projects that could not be worked out just now and so aren't in projects. "
        "Empty when all is well."
    )


class PublicAdjustment(BaseModel):
    """A change made to an overtime balance by hand, such as a payout."""

    date: date_type
    kind: Literal["delta", "reset", "cap"] = Field(
        description="delta adds hours, reset sets the balance to hours, cap takes it down to "
        "hours if it is above."
    )
    hours: float
    moved_balance_by_hours: float
    entered_by_organisation: bool = Field(
        description="Whether somebody in your organisation entered it."
    )


class PublicPastWeek(BaseModel):
    """One week of a project, Monday to Sunday."""

    week_of: date_type = Field(description="The week's Monday.")
    in_progress: bool = Field(description="Whether it is this week, whose hours are so far.")
    worked_hours: float = Field(description="On this project.")
    counted_from_other_projects_hours: float | None = Field(
        description="Hours on the organisation's other projects that the contract counts towards "
        "goal_hours too, beside worked_hours. Null where contract_withheld."
    )
    goal_hours: float | None
    goal_type: GoalType | None = Field(description=GOAL_TYPE)
    goal_set_by: GoalSource | None = Field(description=GOAL_SOURCE)
    balance_at_close_hours: float | None = Field(
        description="The overtime balance at the end of Sunday. Null without a contract that "
        "sets hours, and in the week in progress."
    )
    balance_moved_hours: float | None = Field(
        description="What the week's work did to the balance, adjustments apart. Not always "
        "worked_hours and counted_from_other_projects_hours less goal_hours, where the contract "
        "counts only some of the week's days."
    )
    adjustments: list[PublicAdjustment] = Field(
        description="Empty where contract_withheld, since what one moved tells the balance."
    )


class PublicBalance(BaseModel):
    """An overtime balance and what it is made of: opening + worked - expected + adjusted."""

    hours: float = Field(description=BALANCE)
    counted_since: date_type
    opening_hours: float
    worked_hours: float = Field(description="Those the contract counts.")
    counted_from_other_projects_hours: float = Field(
        description="How many of worked_hours were on the organisation's other projects."
    )
    expected_hours: float = Field(description="Through yesterday: a day counts once it is over.")
    adjusted_hours: float


class PublicWeeks(PublicReading):
    project: ProjectRef
    weeks: list[PublicPastWeek] = Field(description="Newest first.")
    balance_today: PublicBalance | None = Field(
        description="As of today, also once the contract has ended, with any later payout in "
        "it. Null without a contract, before it starts, and while its term sets no hours."
    )
    contract_ended_on: date_type | None = Field(description="Null until that day is over.")
    balance_when_the_contract_ended_hours: float | None = Field(
        description="On its last day, before any later payout."
    )
    contract_withheld: bool = Field(description=CONTRACT_WITHHELD)


# ── The plan ─────────────────────────────────────────────────────────


class PublicPlannedProject(BaseModel):
    """One project's hours in the week, planned and worked."""

    project_id: str
    project_name: str | None = Field(description="Null on a project you can no longer open.")
    planned_hours: float | None = Field(description="Null when none were planned.")
    worked_hours: float = Field(description="So far, a running timer included.")
    left_hours: float | None = Field(description="Of what was planned, 0 once it is reached.")


class PublicPlan(PublicReading):
    week_of: date_type = Field(description="The week's Monday.")
    planned: bool = Field(description="Whether any project was planned that week.")
    planned_hours_in_all: float
    worked_hours_in_all: float = Field(description="On every project, planned or not.")
    projects: list[PublicPlannedProject]


# ── A day job's year ─────────────────────────────────────────────────


class PublicVacation(PublicReading):
    """In days of a five-day week."""

    project: ProjectRef
    year: int
    days_per_year: float
    given_this_year_days: float | None = Field(
        description="days_per_year, less where the contract ends during the year. Null in the "
        "year counting started, which has opening_days instead."
    )
    counted_from: date_type | None = Field(
        description="The day counting started, if that is in this year."
    )
    opening_days: float | None = Field(
        description="What was left for the rest of the year on that day."
    )
    carried_in_days: float = Field(
        description="From the year before, below zero when that was overdrawn."
    )
    carry_over_rule: Literal["all", "capped", "none"]
    carry_over_at_most_days: float | None = Field(description="Where the rule is capped.")
    available_days: float
    booked_days: float = Field(description="taken_days and planned_days together.")
    taken_days: float = Field(description="Through today.")
    planned_days: float = Field(description="Booked after today.")
    left_days: float = Field(description="Below zero when overdrawn.")


class PublicDayOff(BaseModel):
    """A day on which the contract expects less, or nothing."""

    date: date_type
    kind: Literal["public_holiday", "company_holiday", "day_off", "half_day_off"] = Field(
        description="A day you booked is a day off whatever it was for: the API doesn't say "
        "whether you were on vacation or ill."
    )
    name: str | None = Field(description="Of a holiday.")


class PublicHoliday(BaseModel):
    """A public holiday."""

    date: date_type
    name: str


class PublicDaysOff(PublicReading):
    project: ProjectRef
    year: int
    days_off: list[PublicDayOff] = Field(
        description="By date, one for a day, those on a weekend included."
    )
    public_holidays_not_given: list[PublicHoliday] = Field(
        description="Public holidays of the region that this employer doesn't give, so they "
        "are no days off."
    )


# ── Billing ──────────────────────────────────────────────────────────


class PublicBilledLine(ProjectRef):
    """A run of days of one project at one rate."""

    rate_minor: int | None = Field(description=f"For an hour. {MONEY} Null without a rate.")
    rate_set_on: Literal["project", "client"] | None = Field(
        description="Whether it is the project's own rate or the client's."
    )
    first: date_type = Field(
        description="The first day of the month that this rate held, worked or not."
    )
    last: date_type = Field(description="The last one, or today while the month runs.")
    hours: float
    amount_minor: int | None = Field(description=f"{MONEY} Null without a rate.")


class PublicBilledClient(BaseModel):
    """What one client owes for the month, in its one currency."""

    client_id: str
    client_name: str
    archived: bool
    currency: str
    minor_units: int = Field(description=MINOR_UNITS)
    running: bool = Field(
        description="Whether a billable timer runs. It is in no figure until it stops."
    )
    billable_hours: float
    non_billable_hours: float
    unpriced_hours: float = Field(
        description="The part of billable_hours with no rate, so in no amount."
    )
    amount_minor: int = Field(description=MONEY)
    lines: list[PublicBilledLine]


class PublicBilledCurrency(BaseModel):
    """Every client in one currency, added up."""

    currency: str
    minor_units: int = Field(description=MINOR_UNITS)
    billable_hours: float
    unpriced_hours: float
    amount_minor: int = Field(description=MONEY)


class PublicUnbilledProject(ProjectRef):
    """A freelance project with hours in the month and no client."""

    hours: float


class PublicBilledMonth(PublicReading):
    month: str = Field(description="YYYY-MM.")
    first: date_type
    last: date_type = Field(description="The last day counted: today while the month runs.")
    totals: list[PublicBilledCurrency] = Field(description="Never add two currencies.")
    clients: list[PublicBilledClient] = Field(
        description="Every client that isn't archived, and an archived one with hours."
    )
    unbilled: list[PublicUnbilledProject] = Field(
        description="Freelance hours billed to nobody, in no other figure here."
    )


class PublicBilledSession(ProjectRef):
    """One finished session on a project that is billed to a client."""

    id: str = Field(description="The session's, as in sessions.")
    client_id: str
    client_name: str
    start: datetime
    end: datetime
    duration_seconds: int
    note: str | None = Field(description="Your note, as you wrote it.")
    billable: bool = Field(
        description="As you marked the session, or else as the project's billing says for its day."
    )
    currency: str
    minor_units: int = Field(description=MINOR_UNITS)
    rate_minor: int | None = Field(
        description=f"For an hour, on the day it started. {MONEY} Null without a rate, and when "
        "it isn't billable."
    )


class PublicBilledSessions(PublicReading):
    start_date: date_type
    end_date: date_type
    sessions: list[PublicBilledSession] = Field(
        description="At most 100, oldest first, those that aren't billable too."
    )
    next_cursor: str | None = Field(
        description="Send it as cursor, with the same other parameters, for the next ones. "
        "Null when these are the last."
    )


class PublicBillingBudget(BaseModel):
    """One billing budget as of today, for all of a client's projects or for one project."""

    scope: Literal["client", "project"]
    client_id: str
    client_name: str
    project_id: str | None = Field(description="Null on a client's budget.")
    project_name: str | None = Field(description="Null on a client's budget.")
    active: bool = Field(description="False when the client or the project is archived.")
    currency: str
    minor_units: int = Field(description=MINOR_UNITS)
    unit: Literal["hours", "money"] = Field(description="What the limit is in.")
    period: Literal["monthly", "total"]
    limit_hours: float | None
    limit_minor: int | None
    warn_at_percent: int
    first: date_type = Field(
        description="The first day counted, still to come on a total that hasn't begun."
    )
    last: date_type | None = Field(description="Null on a total, which has no end.")
    billable_hours: float = Field(description="Spent so far, whatever the unit.")
    unpriced_hours: float = Field(
        description="The part of billable_hours with no rate, so in no amount."
    )
    amount_minor: int = Field(description=f"Spent so far, whatever the unit. {MONEY}")
    remaining_hours: float | None = Field(
        description="Of a limit in hours, below zero when it is passed."
    )
    remaining_minor: int | None = Field(
        description="Of a limit in money, below zero when it is passed."
    )
    percent_used: int = Field(
        description="Rounded down, so 100 only once the limit is reached. Above 100 when it "
        "is passed."
    )
    state: Literal["under", "near", "used_up"] = Field(
        description="near from the warning on, used_up from the limit on."
    )
    runs_out_on: date_type | None = Field(
        description="About when, at the pace of the last four weeks. Null when that can't be "
        "said, or when it lasts."
    )


class PublicBillingBudgets(PublicReading):
    budgets: list[PublicBillingBudget] = Field(
        description="A running timer is in no figure until it stops."
    )
