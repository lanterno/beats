"""A day job's month at an address, and what every resource is made of.

It is apart from the other resources (`resources.py`) because a ledger's
answer links to it, and the ledger resource is that answer (docs/mcp.md,
*Resources*).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date
from functools import cached_property

from beats.brand import APP_NAME
from beats.coach.contract_section import absence_words
from beats.coach.reads.base import ToolContext
from beats.domain.contract_reach import ContractCountsOtherProjects
from beats.domain.exceptions import (
    MonthOutsideContract,
    NoContract,
    NotADayJob,
    UnknownHolidayRegion,
)
from beats.domain.models import Project, ProjectKind
from beats.domain.timesheet import first_of_month, timesheet_csv, timesheet_range

logger = logging.getLogger(__name__)

SCHEME = APP_NAME.lower()


class ResourceNotFound(Exception):
    """An address that names nothing the person can open: no such kind, a
    project that is not there or is somebody else's, a month that is not one
    or that the contract has no finished day in. Which of them is not said."""


class ResourceUnreadable(Exception):
    """A resource that is there and could not be worked out. Its message is
    written to be shown, as a tool's is when it has no figures to give."""


@dataclass(frozen=True)
class Resource:
    """One kind of resource. `uri` is its address, with a `{part}` for each
    argument `read` takes; without any, there is one of it for each person."""

    name: str
    title: str
    """What a client calls it on screen, before the project's name is known."""
    description: str
    uri: str
    mime_type: str
    read: Callable[..., Awaitable[str]]
    parts: str = ""
    """How to fill in the address, said of the template alone: a listed
    resource's is complete."""

    @cached_property
    def pattern(self) -> re.Pattern[str]:
        return re.compile(re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>[^/?#]+)", re.escape(self.uri)))


@dataclass(frozen=True, slots=True)
class Listed:
    """One resource as it is offered: its address and what to call it."""

    resource: Resource
    uri: str
    title: str

    @property
    def name(self) -> str:
        return self.uri.removeprefix(f"{SCHEME}://")


async def project_at(ctx: ToolContext, project_id: str) -> Project:
    """By its id alone, archived or not: `project_name` takes a name too."""
    for project in await ctx.every_project():
        if project.id == project_id:
            return project
    raise ResourceNotFound


async def _read_timesheet(ctx: ToolContext, project_id: str, month: str) -> str:
    """The project page's CSV, but for the absence's type: the tools say "day
    off" whatever it was, and so does this."""
    project = await project_at(ctx, project_id)
    try:
        first = first_of_month(month)
    except ValueError:
        raise ResourceNotFound from None
    try:
        sheet = await ctx.repos.contracts.timesheet(project_id, first, ctx.tz)
    except NotADayJob, NoContract, MonthOutsideContract:
        raise ResourceNotFound from None
    except ContractCountsOtherProjects as exc:
        raise ResourceUnreadable(f"{project.name}: {exc.message}") from None
    except UnknownHolidayRegion:
        # Its message names the country, which is not sent (PRIVACY.md).
        logger.warning("timesheet resource: unknown holiday region for %s", project_id)
        raise ResourceUnreadable(
            f"{project.name}: its month cannot be worked out, because the holidays of its "
            "contract's region are not known."
        ) from None
    return timesheet_csv(sheet, absence_word=absence_words(half_day=False))


TIMESHEET = Resource(
    name="timesheet",
    title="Timesheet",
    description="One month of a day job as CSV, a row per finished day under the contract: "
    "hours expected and worked, holidays, days off, adjustments and the balance, and last how "
    "many of the hours worked were on other projects, where the contract counts those too.",
    uri=f"{SCHEME}://timesheet/{{project_id}}/{{month}}",
    mime_type="text/csv",
    read=_read_timesheet,
    parts="Any day job, by the id get_projects gives, and any month of its contract, as YYYY-MM.",
)


def timesheet_listed(ctx: ToolContext, project: Project, month: date) -> Listed | None:
    """A project's timesheet of one month, as it is offered; None where there
    is none to read: no day job, no contract, or no finished day of it in the
    month; or a contract whose figures are not told."""
    if project.id in ctx.repos.withheld:
        return None
    if project.kind is not ProjectKind.DAY_JOB or project.contract is None:
        return None
    if timesheet_range(project.contract, month, ctx.today) is None:
        return None
    uri = TIMESHEET.uri.format(project_id=project.id, month=f"{month:%Y-%m}")
    return Listed(TIMESHEET, uri, f"{project.name}: timesheet, {month:%B %Y}")
