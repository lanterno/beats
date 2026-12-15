"""What freelance work bills: one month per client, and the billing budgets.

For an outside assistant only. Pete is never sent a client, a rate, a budget
or an amount (PRIVACY.md), so these are on no door of his and read through
`ToolContext.billing`, which he is not given.

The figures are `BillingService`'s, as the Clients page is sent them
(docs/billing.md), under the same names: an amount is an integer in the
currency's minor units, and the text alone prints it as a person reads it. A
client's contact is never given, and the report's entries are left out:
`get_beats` has the sessions.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from beats.coach.reads.base import (
    ASSISTANTS,
    READ,
    Answer,
    Reading,
    Tool,
    ToolContext,
    ToolInputError,
    one_line,
)
from beats.coach.reads.insights import NO_ARGUMENTS
from beats.coach.repos import fmt_hours
from beats.domain.billing import BillingLine, ClientBilling
from beats.domain.billing_budgets import BillingBudgetRunning, BillingBudgetStatus
from beats.domain.currencies import minor_units
from beats.domain.exceptions import MonthNotStarted
from beats.domain.timesheet import first_of_month

MINOR_UNITS = "The digits after the decimal point: 2 makes an amount of 8500 read 85.00."
MONEY = (
    "In the figures, every amount and rate is a whole number of the currency's minor units, such "
    "as cents, and minor_units says how many digits those are. Never add two currencies."
)


def _money(amount_minor: int, currency: str) -> str:
    """ "EUR 1,234.50", "JPY 12,000", "KWD 1.234": by the API's own table, and
    never through a float."""
    units = minor_units(currency)
    return f"{currency} {Decimal(amount_minor).scaleb(-units):,.{units}f}"


def _h(hours: float) -> str:
    """Hours to the hundredth, as a report line prints them, so that they
    times the rate are the amount beside them."""
    return f"{fmt_hours(hours)}h"


# ── get_billing ──────────────────────────────────────────────────────


class BilledLine(BaseModel):
    """A run of days of one project at one rate."""

    project_id: str
    project_name: str
    rate_minor: int | None = Field(description="For an hour. Null when the hours have no rate.")
    source: Literal["project", "client"] | None = Field(
        description="Whose rate it is: the project's own, or the client's."
    )
    first: date
    last: date
    hours: float
    amount_minor: int | None = Field(description="Null without a rate.")


class BilledClient(BaseModel):
    """What one client owes for the month, in its one currency."""

    client_id: str
    name: str
    archived: bool
    currency: str
    minor_units: int = Field(description=MINOR_UNITS)
    running: bool = Field(
        description="A billable timer is running: it is in no figure until it stops."
    )
    billable_hours: float
    non_billable_hours: float
    unpriced_hours: float = Field(
        description="The part of billable_hours with no rate, so in no amount."
    )
    amount_minor: int
    lines: list[BilledLine]


class BilledCurrency(BaseModel):
    """Every client in one currency, added up."""

    currency: str
    minor_units: int = Field(description=MINOR_UNITS)
    billable_hours: float
    unpriced_hours: float
    amount_minor: int


class UnbilledProject(BaseModel):
    """A freelance project with hours in the month and no client."""

    project_id: str
    name: str
    hours: float


class BilledMonth(Reading):
    """One month of freelance work, as it bills."""

    month: str = Field(description="YYYY-MM.")
    first: date
    last: date = Field(description="The last day counted: today while the month runs.")
    totals: list[BilledCurrency]
    clients: list[BilledClient] = Field(
        description="Every active client, with hours or without, and an archived one with hours."
    )
    unattached: list[UnbilledProject] = Field(
        description="Freelance hours billed to no one: in no other figure here."
    )


def _month_argument(ctx: ToolContext, tool_input: dict) -> date:
    """The 1st of the month asked about, this month's when none is."""
    value = tool_input.get("month")
    if not value:
        return ctx.today.replace(day=1)
    try:
        return first_of_month(value)
    except ValueError:
        raise ToolInputError(f"month must be a month as YYYY-MM, not {value!r}") from None


def _billed_line(line: BillingLine) -> BilledLine:
    return BilledLine(
        project_id=line.project_id,
        project_name=one_line(line.project_name),
        rate_minor=line.rate_minor,
        source=line.source.value if line.source is not None else None,
        first=line.first,
        last=line.last,
        hours=float(line.hours),
        amount_minor=line.amount_minor,
    )


def _billed_client(client: ClientBilling) -> BilledClient:
    return BilledClient(
        client_id=client.client_id or "",
        name=one_line(client.name),
        archived=client.archived,
        currency=client.currency,
        minor_units=client.minor_units,
        running=client.running,
        billable_hours=float(client.billable_hours),
        non_billable_hours=float(client.non_billable_hours),
        unpriced_hours=float(client.unpriced_hours),
        amount_minor=client.amount_minor,
        lines=[_billed_line(line) for line in client.lines],
    )


def _owed(row: BilledClient | BilledCurrency) -> str:
    """ "EUR 482.50 for 5.5h", and the hours in no amount."""
    owed = f"{_money(row.amount_minor, row.currency)} for {_h(row.billable_hours)}"
    if row.unpriced_hours:
        owed += f", {_h(row.unpriced_hours)} of them with no rate and in no amount"
    return owed


def _line_text(line: BilledLine, currency: str) -> str:
    text = f"  - {line.project_name}, {line.first} to {line.last}: {_h(line.hours)}"
    if line.rate_minor is None or line.amount_minor is None:
        return f"{text} with no rate"
    return (
        f"{text} at {_money(line.rate_minor, currency)} an hour (the {line.source}'s rate),"
        f" {_money(line.amount_minor, currency)}"
    )


def _client_lines(client: BilledClient) -> list[str]:
    text = f"- {client.name}{' (archived)' if client.archived else ''}: {_owed(client)}"
    if client.non_billable_hours:
        text += f"; {_h(client.non_billable_hours)} more not billable"
    if client.running:
        text += "; a billable timer is running, which counts once it stops"
    return [text, *(_line_text(line, client.currency) for line in client.lines)]


async def _get_billing(ctx: ToolContext, tool_input: dict) -> Answer:
    month = _month_argument(ctx, tool_input)
    try:
        period = await (await ctx.billing()).month(month, ctx.tz)
    except MonthNotStarted as exc:
        raise ToolInputError(f"{exc}; this month is {ctx.today:%Y-%m}") from None
    data = BilledMonth(
        **ctx.clock,
        month=f"{month:%Y-%m}",
        first=period.first,
        last=period.last,
        totals=[
            BilledCurrency(
                currency=total.currency,
                minor_units=total.minor_units,
                billable_hours=float(total.billable_hours),
                unpriced_hours=float(total.unpriced_hours),
                amount_minor=total.amount_minor,
            )
            for total in period.totals
        ],
        clients=[_billed_client(client) for client in period.clients],
        unattached=[
            UnbilledProject(
                project_id=row.project_id, name=one_line(row.name), hours=float(row.hours)
            )
            for row in period.unattached
        ],
    )
    so_far = " (so far)" if data.last == data.today else ""
    lines = [f"Billing for {data.first} to {data.last}{so_far}:"]
    lines += [f"Total in {total.currency}: {_owed(total)}" for total in data.totals]
    if not data.totals:
        lines.append(f"Nothing to bill{data.on_given}.")
    idle = [c for c in data.clients if not (c.lines or c.non_billable_hours or c.running)]
    for client in data.clients:
        if client not in idle:
            lines += _client_lines(client)
    if idle:
        lines.append(f"Clients with no hours: {'; '.join(client.name for client in idle)}")
    if data.unattached:
        lines.append("Freelance hours billed to no one, in no figure above:")
        lines += [f"- {row.name}: {_h(row.hours)}" for row in data.unattached]
    return Answer("\n".join(lines), data)


GET_BILLING = Tool(
    name="get_billing",
    title="A month's billing",
    description="What each client owes for one month of the person's freelance work: each "
    "client's lines (project, days, hours, rate, amount), the hours with no rate and those not "
    "billable, a total per currency, and the freelance hours billed to no one. A running timer "
    f"is in no figure. It does not know what was invoiced or paid. {MONEY}",
    input_schema={
        "type": "object",
        "properties": {
            "month": {
                "type": "string",
                "description": "The month, YYYY-MM. Default this month, through today.",
            },
        },
        "required": [],
    },
    output=BilledMonth,
    handler=_get_billing,
    scope=READ,
    by_project=True,
    doors=ASSISTANTS,
)


# ── get_billing_budgets ──────────────────────────────────────────────


class BudgetTimer(BaseModel):
    """A running timer that counts on the budget and is in none of its
    figures. The two moments are of the timer left running, and about right."""

    project_id: str
    project_name: str | None
    since: datetime
    priced: bool = Field(description="Whether it has a rate. Without one it spends no money.")
    near_at: datetime | None = Field(
        description="When it reaches the warning. Null when that is passed already, or it spends "
        "nothing of this budget yet."
    )
    over_at: datetime | None = Field(description="When it reaches the limit, by the same rule.")


class BudgetStanding(BaseModel):
    """One billing budget as of today, for a client's projects all together or
    for one project."""

    scope: Literal["client", "project"]
    scope_id: str = Field(description="The client's id, or the project's.")
    client_id: str
    client_name: str
    name: str = Field(description="The client's name, or the project's.")
    active: bool = Field(
        description="False when the client or the project is archived: it no longer warns."
    )
    currency: str
    minor_units: int = Field(description=MINOR_UNITS)
    unit: Literal["hours", "money"] = Field(description="What the limit is in.")
    period: Literal["monthly", "total"]
    limit_hours: float | None
    limit_minor: int | None
    starts_on: date | None = Field(description="Of a total.")
    warn_at_percent: int
    upcoming: bool = Field(description="A total that starts after today: nothing counts yet.")
    first: date
    last: date | None = Field(description="Null on a total, which has no end.")
    through: date | None = Field(description="The last day counted.")
    billable_hours: float = Field(description="Spent so far, in hours whatever the unit.")
    unpriced_hours: float = Field(
        description="The part of billable_hours with no rate, so in no amount."
    )
    amount_minor: int = Field(description="Spent so far, in money whatever the unit.")
    remaining_hours: float | None = Field(
        description="What is left of a limit in hours, below 0 when it is passed."
    )
    remaining_minor: int | None = Field(
        description="What is left of a limit in money, below 0 when it is passed."
    )
    percent_used: int
    state: Literal["under", "near", "used_up"] = Field(
        description="near is at or past the warning, used_up at or past the limit."
    )
    runs_out_on: date | None = Field(
        description="About when, at the pace of the last four weeks at most. Null when that "
        "cannot be said or it lasts its month."
    )
    running: BudgetTimer | None


class BillingBudgets(Reading):
    """Every limit the person set on what a client or a project is billed."""

    budgets: list[BudgetStanding]


def _timer(
    ctx: ToolContext, running: BillingBudgetRunning, names: dict[str | None, str]
) -> BudgetTimer:
    return BudgetTimer(
        project_id=running.project_id,
        project_name=names.get(running.project_id),
        since=ctx.local(running.since),
        priced=running.priced,
        near_at=ctx.local(running.near_at) if running.near_at else None,
        over_at=ctx.local(running.over_at) if running.over_at else None,
    )


def _standing(
    ctx: ToolContext, status: BillingBudgetStatus, names: dict[str | None, str]
) -> BudgetStanding:
    return BudgetStanding(
        scope=status.scope.value,
        scope_id=status.scope_id,
        client_id=status.client_id or "",
        client_name=one_line(status.client_name),
        name=one_line(status.name),
        active=status.active,
        currency=status.currency,
        minor_units=status.minor_units,
        unit=status.unit.value,
        period=status.period.value,
        limit_hours=float(status.limit_hours) if status.limit_hours is not None else None,
        limit_minor=status.limit_minor,
        starts_on=status.starts_on,
        warn_at_percent=status.warn_at_percent,
        upcoming=status.upcoming,
        first=status.first,
        last=status.last,
        through=status.through,
        billable_hours=float(status.billable_hours),
        unpriced_hours=float(status.unpriced_hours),
        amount_minor=status.amount_minor,
        remaining_hours=(
            float(status.remaining_hours) if status.remaining_hours is not None else None
        ),
        remaining_minor=status.remaining_minor,
        percent_used=status.percent_used,
        state=status.state.value,
        runs_out_on=status.runs_out_on,
        running=_timer(ctx, status.running, names) if status.running is not None else None,
    )


def _left(row: BudgetStanding) -> str:
    """ "EUR 30.00 left of EUR 200.00", "2h over a limit of 40h"."""
    if row.limit_minor is not None and row.remaining_minor is not None:
        left, limit = (
            _money(amount, row.currency) for amount in (abs(row.remaining_minor), row.limit_minor)
        )
        over = row.remaining_minor < 0
    else:
        left, limit = (_h(hours or 0) for hours in (abs(row.remaining_hours or 0), row.limit_hours))
        over = (row.remaining_hours or 0) < 0
    return f"{left} over a limit of {limit}" if over else f"{left} left of {limit}"


def _timer_text(ctx: ToolContext, timer: BudgetTimer) -> str:
    text = (
        f"a timer on {timer.project_name or 'one of its projects'} has run since"
        f" {timer.since:%Y-%m-%d %H:%M} and is not counted until it stops"
    )
    if not timer.priced:
        text += "; it has no rate"
    for at, what in ((timer.near_at, "the warning"), (timer.over_at, "the limit")):
        if at is not None:
            reached = "reached" if at <= ctx.now else "left running, it reaches"
            text += f"; {reached} {what} around {at:%Y-%m-%d %H:%M}"
    return text


def _budget_line(ctx: ToolContext, row: BudgetStanding) -> str:
    whose = (
        f"{row.name}, all its projects"
        if row.scope == "client"
        else f"{row.name}, a project for {row.client_name}"
    )
    when = f"{row.first} to {row.last}" if row.period == "monthly" else f"in all from {row.first}"
    text = f"- {whose}, {when}: {_left(row)}"
    if row.upcoming:
        text += "; not started, so nothing is counted yet"
    else:
        text += (
            f"; {row.percent_used}% used,"
            f" {_h(row.billable_hours)} and {_money(row.amount_minor, row.currency)} so far"
        )
        if row.unpriced_hours:
            text += f", {_h(row.unpriced_hours)} of them with no rate and in no amount"
        if row.state == "used_up":
            text += "; used up"
        elif row.state == "near":
            text += f"; past the warning at {row.warn_at_percent}%"
        else:
            text += f"; the warning is at {row.warn_at_percent}%"
    if row.runs_out_on is not None:
        text += f"; at the recent pace it runs out around {row.runs_out_on}"
    if not row.active:
        text += "; archived, so it no longer warns"
    if row.running is not None:
        text += f"; {_timer_text(ctx, row.running)}"
    return text


async def _get_billing_budgets(ctx: ToolContext, _tool_input: dict) -> Answer:
    statuses = await (await ctx.billing()).billing_budget_statuses(ctx.tz)
    names = {p.id: p.name for p in await ctx.every_project()}
    data = BillingBudgets(
        **ctx.clock, budgets=[_standing(ctx, status, names) for status in statuses]
    )
    if not data.budgets:
        return Answer(f"No billing budgets{data.on_given}.", data)
    lines = [f"Billing budgets as of {data.today}:"]
    return Answer("\n".join([*lines, *(_budget_line(ctx, row) for row in data.budgets)]), data)


GET_BILLING_BUDGETS = Tool(
    name="get_billing_budgets",
    title="Billing budgets",
    description="How much is left of every billing budget as of today: the limits, in hours or "
    "in money, that the person set on a client or on one billed project. Each with what is "
    "spent, when it may run out, and when a running timer, which is in no figure, would reach "
    "the warning and the limit. An assistant given some projects only is shown a client's budget "
    f"only if every project billed to that client is among them. {MONEY}",
    input_schema=NO_ARGUMENTS,
    output=BillingBudgets,
    handler=_get_billing_budgets,
    scope=READ,
    by_project=True,
    doors=ASSISTANTS,
)
