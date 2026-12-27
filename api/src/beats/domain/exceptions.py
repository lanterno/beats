"""Domain exceptions - unified exception hierarchy for business rule violations."""

import calendar
from collections.abc import Sequence
from datetime import date

from beats.brand import ASSISTANT_NAME

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_MONTH_NAMES = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def _spoken(day: date) -> str:
    """A date the way a message says it, "Mar 2, 2026" — spelled out here
    rather than with `%b`, which follows the process locale."""
    return f"{_MONTHS[day.month - 1]} {day.day}, {day.year}"


def _spoken_month(day: date) -> str:
    """The month of `day` the way a message says it, "March 2026"."""
    return f"{_MONTH_NAMES[day.month - 1]} {day.year}"


def _spoken_range(first: date, last: date) -> str:
    """The days `first` through `last` the way a message says them, as short
    as reads unambiguously: whole months as "Oct 2026", "Sep–Oct 2026" or
    "Dec 2025–Jan 2026"; any other run as "Mar 2, 2026", "Mar 2–15, 2026",
    "Sep 20–Oct 15, 2026" or "Dec 20, 2025–Jan 15, 2026"."""
    month, last_month = _MONTHS[first.month - 1], _MONTHS[last.month - 1]
    if first.day == 1 and last.day == calendar.monthrange(last.year, last.month)[1]:
        if first.year != last.year:
            return f"{month} {first.year}–{last_month} {last.year}"
        if first.month != last.month:
            return f"{month}–{last_month} {last.year}"
        return f"{month} {last.year}"
    if first.year != last.year:
        return f"{_spoken(first)}–{_spoken(last)}"
    if first.month != last.month:
        return f"{month} {first.day}–{last_month} {last.day}, {last.year}"
    if first.day != last.day:
        return f"{month} {first.day}–{last.day}, {last.year}"
    return _spoken(first)


class DomainException(Exception):
    """Base exception for all domain-level errors.

    Subclasses should define status_code and message as class attributes.
    These are used by the API layer to generate appropriate HTTP responses.
    `code` is the machine-readable name in the error envelope; left None, the
    envelope falls back to the status default (BAD_REQUEST, NOT_FOUND, ...).
    Set it where a client has to tell this failure from the others behind the
    same status.
    """

    status_code: int = 400
    message: str = "A domain error occurred"
    code: str | None = None

    def __init__(self, message: str | None = None):
        self.message = message or self.__class__.message
        super().__init__(self.message)


# Timer-related exceptions
class NoActiveTimer(DomainException):
    """Raised when attempting to stop a timer but none is running."""

    message = "No timer is currently running"


class TimerAlreadyRunning(DomainException):
    """Raised when attempting to start a timer while one is already active."""

    message = "A timer is already running"

    def __init__(
        self,
        project_name: str | None = None,
        beat: dict | None = None,
    ):
        msg = (
            f"'{project_name}' already has a beat in progress"
            if project_name
            else self.__class__.message
        )
        super().__init__(msg)
        self.detail = {}
        if beat is not None:
            self.detail["beat"] = beat
        if project_name is not None:
            self.detail["project_name"] = project_name


class InvalidEndTime(DomainException):
    """Raised when the end time is before the start time."""

    message = "End time must be after start time"


class StartInFuture(DomainException):
    """Raised when a timer would start at a time still to come: it would run
    with negative time, and could not be stopped until then."""

    status_code = 422
    message = "A timer can't start in the future. Choose a start time of now or earlier."
    code = "START_IN_FUTURE"


class TimerChanged(DomainException):
    """Raised when a stop names the timer it was meant for and a different
    one is running: another device changed the timer after the client last
    saw it. A stop replayed from an offline queue must not stop that one."""

    status_code = 409
    message = "A different timer is running now"
    code = "TIMER_CHANGED"


# Project-related exceptions
class ProjectNotFound(DomainException):
    """Raised when a project cannot be found by ID."""

    status_code = 404
    message = "Project not found"

    def __init__(self, project_id: str | None = None):
        if project_id:
            super().__init__(f"Project not found: {project_id}")
        else:
            super().__init__()


class UnknownHolidayRegion(DomainException):
    """Raised when a contract names a holiday region the calendar library does not know."""

    message = "Unknown holiday region"
    code = "UNKNOWN_HOLIDAY_REGION"

    def __init__(self, country: str, subdivision: str | None):
        where = country if subdivision is None else f"{country} / {subdivision}"
        super().__init__(f"Unknown holiday region: {where}")


class NotADayJob(DomainException):
    """Raised when a contract, its week, or an absence is asked of a project
    that is not a day job. A conflict with the project's kind, not a bad
    request: the same call is valid once the kind is changed."""

    status_code = 409
    message = "Only a day-job project has a contract"
    code = "NOT_A_DAY_JOB"


class NoContract(DomainException):
    """Raised when a day job's week, or a balance adjustment, is asked for
    before it has a contract."""

    status_code = 409
    message = "This day job has no contract yet"
    code = "NO_CONTRACT"


class MonthOutsideContract(DomainException):
    """Raised when a timesheet is asked for a month with no finished day
    inside the contract: wholly before its first term or after `ended_on`,
    still to come, or the current month on its first day."""

    status_code = 409
    message = "No finished day of that month falls in the contract"
    code = "OUTSIDE_CONTRACT"


class VacationOpeningOutsideContract(DomainException):
    """Raised when a contract write leaves the vacation count's opening date
    outside the contract's dates — before the first term, or after
    `ended_on`. A stored entitlement is kept when a write leaves it out, so
    this is how a term removed, a term inserted earlier, or an end moved
    surfaces, rather than the count being silently reinterpreted."""

    status_code = 409
    message = "The vacation count starts outside the contract's dates"
    code = "VACATION_OPENING_OUTSIDE_CONTRACT"

    def __init__(self, opening_on: date):
        super().__init__(
            f"The vacation count starts on {_spoken(opening_on)}, outside the contract's "
            "dates; change it in the project settings first"
        )


class NoVacationEntitlement(DomainException):
    """Raised when a day job's vacation year is asked for and its contract
    tracks no vacation entitlement."""

    status_code = 409
    message = "This contract has no vacation entitlement"
    code = "NO_VACATION_ENTITLEMENT"


class VacationYearOutOfRange(DomainException):
    """Raised when a vacation year is asked for outside the years counted:
    before the opening's, or after the year the contract ends."""

    status_code = 409
    message = "Vacation is not counted in that year"
    code = "VACATION_YEAR_OUT_OF_RANGE"

    def __init__(self, first: int, last: int | None):
        if last is None:
            span = f"from {first} on"
        elif last == first:
            span = f"in {first} only"
        else:
            span = f"from {first} through {last}"
        super().__init__(f"Vacation is counted {span}")


class AbsenceNotFound(DomainException):
    """Raised when an absence cannot be found by ID."""

    status_code = 404
    message = "Absence not found"

    def __init__(self, absence_id: str | None = None):
        if absence_id:
            super().__init__(f"Absence not found: {absence_id}")
        else:
            super().__init__()


class AdjustmentOutsideBalance(DomainException):
    """Raised when a balance adjustment is dated where there is no balance to
    adjust: before the contract's first day, or after today in the caller's
    timezone."""

    status_code = 409
    message = "A balance adjustment must be dated from the contract's first day through today"
    code = "ADJUSTMENT_OUTSIDE_BALANCE"


class AdjustmentBeforeStart(DomainException):
    """Raised when a contract write moves the first day later past a balance
    adjustment: the adjustment would silently stop counting."""

    status_code = 409
    message = "Move or remove the balance adjustments dated before the contract's first day"
    code = "ADJUSTMENT_BEFORE_START"


class AdjustmentNotFound(DomainException):
    """Raised when a balance adjustment cannot be found by ID on the project."""

    status_code = 404
    message = "Balance adjustment not found"

    def __init__(self, adjustment_id: str | None = None):
        if adjustment_id:
            super().__init__(f"Balance adjustment not found: {adjustment_id}")
        else:
            super().__init__()


class ClientNotFound(DomainException):
    """Raised when a client cannot be found by ID among the caller's own."""

    status_code = 404
    message = "Client not found"
    code = "CLIENT_NOT_FOUND"

    def __init__(self, client_id: str | None = None):
        if client_id:
            super().__init__(f"Client not found: {client_id}")
        else:
            super().__init__()


class UnknownTimezone(DomainException):
    """Raised when a write names an IANA zone `zoneinfo` does not know.

    Same status and code as the `tz` query parameter's refusal in
    `api/dependencies.py`, so a client sees one answer for one mistake
    wherever the zone came from.
    """

    status_code = 400
    message = "Unknown timezone"
    code = "INVALID_TIMEZONE"

    def __init__(self, tz: str):
        super().__init__(f"Unknown timezone: {tz}")


class ReportNotFound(DomainException):
    """Raised for every way a report link fails to resolve: no such token, a
    mistyped one, a revoked one, or one whose client has since been deleted.

    One answer for all of them, with no id echoed back and no code naming
    which: the reader has no session, and must not learn from the difference
    between "never existed" and "revoked yesterday" (docs/billing.md, 1c
    decision 9).
    """

    status_code = 404
    message = "This report link is no longer available"
    code = "REPORT_NOT_FOUND"


class UnknownCurrency(DomainException):
    """Raised when a client names a currency `domain/currencies.py` does not
    know: the table is the one source of a currency's minor units."""

    message = "Unknown currency"
    code = "UNKNOWN_CURRENCY"

    def __init__(self, currency: str):
        super().__init__(f"Unknown currency: {currency}")


class CurrencyInUse(DomainException):
    """Raised when a client's currency is changed once something is priced in
    it — a rate of the client's, or of any of its projects' — or a money
    billing budget on it or one of its projects is in it: every amount would
    silently be read in the new currency."""

    status_code = 409
    message = (
        "This client's rates or billing budgets are in its currency; its currency can no "
        "longer change"
    )
    code = "CURRENCY_IN_USE"


class CurrencyMismatch(DomainException):
    """Raised when a project is moved to a client in another currency while
    it carries a rate of its own, or billable terms before the current
    month: either would be re-denominated in the other currency."""

    status_code = 409
    message = (
        "This project is billed in its client's currency; stop billing it before "
        "moving it to a client in another currency"
    )
    code = "CURRENCY_MISMATCH"


class BillingBudgetCurrencyMismatch(CurrencyMismatch):
    """Raised when a project with a money billing budget is moved to a client
    in another currency: its limit was set in the old one. The same code as
    any other such move, with the reason named."""

    def __init__(self, currency: str):
        super().__init__(
            f"This project's billing budget is in {currency}; remove it before moving the "
            "project to a client in another currency"
        )


class ClientHasProjects(DomainException):
    """Raised when a client is deleted while a project is billed to it.
    Archive is the way out: past reports keep the client's name and currency."""

    status_code = 409
    message = "Projects are billed to this client; archive it instead"
    code = "CLIENT_HAS_PROJECTS"


class NotFreelance(DomainException):
    """Raised when billing is asked of a project that is not freelance. A
    conflict with the project's kind, as `NotADayJob` is for a contract."""

    status_code = 409
    message = "Only a freelance project is billed"
    code = "NOT_FREELANCE"


class ProjectHasBilling(DomainException):
    """Raised when a billed project's kind is changed away from freelance: its
    billing would sit dormant on a project that cannot read it."""

    status_code = 409
    message = "Stop billing this project before changing its kind"
    code = "PROJECT_HAS_BILLING"


class ProjectHasContracts(DomainException):
    """Raised when an organisation's day job would become another kind while
    somebody's contract is on it, a former member's too: the member's pages
    would stop reading it, and the record would go on with its balance."""

    status_code = 409
    message = (
        "Somebody has a contract on this project, now or from before, so it has to stay a day job"
    )
    code = "PROJECT_HAS_CONTRACTS"


class RetroactiveChange(DomainException):
    """Raised when a write would change billable figures before the current
    month and the caller did not say `rewrite_past`. Those months may have
    been invoiced; the 409 names the first one touched.

    A report link freezes its range, not its figures, so the same write
    changes what a link over those months shows its client. `links` — each
    its client's name and its range — are named after the month: the first
    `NAMED_LINKS`, then how many more. A link has no label, so its client
    and its range are what tell it from another."""

    status_code = 409
    message = "This changes billable figures in a month that has ended"
    code = "RETROACTIVE_CHANGE"

    NAMED_LINKS = 3

    def __init__(self, first_day: date, links: Sequence[tuple[str, date, date]] = ()):
        message = (
            f"This changes billable figures from {_spoken_month(first_day)}, which may "
            "already have been invoiced."
        )
        if links:
            shows = (
                "what a report link shows"
                if len(links) == 1
                else f"what {len(links)} report links show"
            )
            named = [
                f"{name}, {_spoken_range(first, last)}"
                for name, first, last in links[: self.NAMED_LINKS]
            ]
            if len(links) > self.NAMED_LINKS:
                named.append(f"and {len(links) - self.NAMED_LINKS} more")
            message += f" It also changes {shows}: {'; '.join(named)}."
        super().__init__(f"{message} Confirm to apply it.")


class ProjectNotBilled(DomainException):
    """Raised when billing is stopped on a project that is not billed. A
    project of someone else's, or none at all, is not billed either."""

    status_code = 404
    message = "This project is not billed"


class BillingBudgetNeedsBilling(DomainException):
    """Raised when a billing budget is set on a project that is not billed:
    no figure on it could ever spend one. A conflict with the project's
    billing, named for budgets so it is never mistaken for `ProjectNotBilled`,
    which stopping billing answers."""

    status_code = 409
    message = "Bill this project to a client before giving it a budget"
    code = "BILLING_BUDGET_NEEDS_BILLING"


class ProjectHasBillingBudget(DomainException):
    """Raised when billing is stopped on a project with a billing budget and
    the caller did not say `remove_billing_budget`: the budget would go with
    it, and is never lost without being named."""

    status_code = 409
    message = (
        "This project has a billing budget; stop billing it with its budget, or remove the "
        "budget first"
    )
    code = "PROJECT_HAS_BILLING_BUDGET"

    def __init__(self, project: str | None = None):
        if project:
            super().__init__(
                f"{project} has a billing budget; stop billing it with its budget, or remove "
                "the budget first"
            )
        else:
            super().__init__()


class MonthNotStarted(DomainException):
    """Raised when a billing month after the current one is asked for."""

    status_code = 409
    message = "That month has not started yet"
    code = "MONTH_NOT_STARTED"

    def __init__(self, month: date):
        super().__init__(f"{_spoken_month(month)} has not started yet")


# Assistants' notes
class NotesForTodayUsedUp(DomainException):
    """Raised when the account's assistants have left as many notes in a UTC
    day as it takes."""

    status_code = 429
    message = "Assistants have left as many notes today as an account takes in a day"
    code = "ASSISTANT_NOTES_LIMIT"

    def __init__(self, a_day: int):
        super().__init__(
            f"Assistants have left {a_day} notes today, which is as many as an account takes in "
            "a day (the day is UTC's)"
        )


# What assistants ask the person to approve
class AssistantRequestNotFound(DomainException):
    """Raised for a request that is not there: somebody else's, one that has
    gone by itself, or one whose assistant's token has stopped working."""

    status_code = 404
    message = "Request not found"
    code = "ASSISTANT_REQUEST_NOT_FOUND"


class AssistantRequestDecided(DomainException):
    """Raised when a request is approved or declined a second time."""

    status_code = 409
    message = "This request has already been decided"
    code = "ASSISTANT_REQUEST_DECIDED"


class AssistantRequestExpired(DomainException):
    """Raised when a request is decided after it stopped waiting."""

    status_code = 409
    message = "This request has expired; ask the assistant to send it again"
    code = "ASSISTANT_REQUEST_EXPIRED"


class AssistantRequestPartlyWritten(DomainException):
    """Raised when days off were approved and something failed between two of
    them. The ones marked stay, and it says which: they are on the page, and
    the rest can be marked there."""

    status_code = 409
    code = "ASSISTANT_REQUEST_PARTLY_WRITTEN"

    def __init__(self, marked: list[date], asked: int):
        days = ", ".join(day.isoformat() for day in marked)
        super().__init__(
            f"{len(marked)} of the {asked} days off were marked ({days}) and the rest were not. "
            "Mark those on the project's page"
        )


class TooManyAssistantRequests(DomainException):
    """Raised when an account's assistants have as many requests waiting as it
    takes at once."""

    status_code = 429
    code = "ASSISTANT_REQUESTS_LIMIT"

    def __init__(self, waiting: int):
        super().__init__(
            f"{waiting} requests are waiting for the person already, which is as many as an "
            "account takes: they approve or decline some first"
        )


class DayOffAlreadyMarked(DomainException):
    """Raised when an assistant asks for a day off on a day that has one.
    Written again it would replace the first, and the person's note with it."""

    status_code = 409
    code = "DAY_OFF_ALREADY_MARKED"

    def __init__(self, day: date):
        super().__init__(f"{day.isoformat()} is marked as a day off already")


class DayOffOutsideContract(DomainException):
    """Raised when an assistant asks for a day off before the contract starts
    or after it ends, where it would take nothing off what is owed."""

    status_code = 409
    code = "DAY_OFF_OUTSIDE_CONTRACT"

    def __init__(self, day: date):
        super().__init__(f"{day.isoformat()} is outside the contract's dates")


# Beat-related exceptions
class BeatNotFound(DomainException):
    """Raised when a beat cannot be found by ID."""

    status_code = 404
    message = "Beat not found"

    def __init__(self, beat_id: str | None = None):
        if beat_id:
            super().__init__(f"Beat not found: {beat_id}")
        else:
            super().__init__()


class BeatChanged(DomainException):
    """Raised when an edit names the session as it was when the edit was made
    and the stored one no longer matches: another device changed it since.
    An edit replayed from an offline queue must not overwrite that change."""

    status_code = 409
    message = "This session was changed after the edit was made"
    code = "BEAT_CHANGED"


# General data exceptions
class NoObjectMatched(DomainException):
    """Raised when a query returns no results."""

    status_code = 404
    message = "No matching record found"


# Organisations (docs/organisations.md)
class OrganisationNotFound(DomainException):
    """An organisation the caller is not an active member of — one that does
    not exist, one they left, one they were never in — all read the same:
    not found, never forbidden, so a non-member learns nothing from the
    difference. A malformed id too."""

    status_code = 404
    message = "Organisation not found"
    code = "ORGANISATION_NOT_FOUND"


class OrganisationRoleRequired(DomainException):
    """The caller is a member, but the action needs a higher role."""

    status_code = 403
    message = "This needs a higher role in the organisation"
    code = "ORGANISATION_ROLE_REQUIRED"

    def __init__(self, role: str):
        super().__init__(f"This needs the {role} role in the organisation")


class OrganisationProject(DomainException):
    """A write a member may not make to an organisation's project: its name,
    colour, kind, description, repository, category and archive flag are the
    organisation's; billing it to a client, or connecting it again, is
    refused too."""

    status_code = 409
    message = "This project belongs to an organisation"
    code = "ORGANISATION_PROJECT"


class InviteNotFound(DomainException):
    """No open invite with this token, or one not addressed to the caller:
    one answer for every way a token fails, as a report link's is."""

    status_code = 404
    message = "Invite not found"
    code = "INVITE_NOT_FOUND"


class InviteExpired(DomainException):
    """An invite that was real and is no longer usable: expired, revoked or
    already taken. Told apart from an unknown token so the page can say so."""

    status_code = 410
    message = "This invite is no longer valid"
    code = "INVITE_EXPIRED"


class AlreadyAMember(DomainException):
    status_code = 409
    message = "Already a member of this organisation"
    code = "ALREADY_A_MEMBER"


class JoinRequestPending(DomainException):
    status_code = 409
    message = "A request to join this organisation is already waiting"
    code = "JOIN_REQUEST_PENDING"


class JoinRequestNotFound(DomainException):
    status_code = 404
    message = "Join request not found"
    code = "JOIN_REQUEST_NOT_FOUND"


class MemberNotFound(DomainException):
    status_code = 404
    message = "Not a member of this organisation"
    code = "MEMBER_NOT_FOUND"


class LastOwner(DomainException):
    """An organisation always has an owner: the last one cannot leave, be
    removed or be demoted until another is named."""

    status_code = 409
    message = "An organisation needs at least one owner"
    code = "LAST_OWNER"


class OwnerRoleReserved(DomainException):
    """Only an owner grants or takes the owner role, and no invite carries it."""

    status_code = 403
    message = "Only an owner can give or take the owner role"
    code = "OWNER_ROLE_RESERVED"


class NotAssigned(DomainException):
    """A member who is not on the project: assigning needs an active member,
    unassigning needs an active assignment."""

    status_code = 404
    message = "Not assigned to this project"
    code = "NOT_ASSIGNED"


class ShareFromInFuture(DomainException):
    """A connected project shares history from a day already begun, not one
    to come: tomorrow's hours are shared by being tracked."""

    status_code = 409
    message = "The day to share from cannot be after today"
    code = "SHARE_FROM_IN_FUTURE"


class MergeIntoItself(DomainException):
    """A merge names one project twice. Nothing to fold."""

    status_code = 409
    message = "A project cannot be merged into itself"
    code = "MERGE_INTO_ITSELF"


class CloseNoticeTooShort(DomainException):
    """Closing an organisation needs real notice: members export on their
    own clock, not the owner's."""

    status_code = 409
    code = "CLOSE_NOTICE_TOO_SHORT"

    def __init__(self, minimum_days: int):
        super().__init__(f"Closing needs at least {minimum_days} days' notice")


class OrganisationHasOwner(DomainException):
    """The operator acts only for an organisation with no owner, and only
    when asked: while an owner exists the organisation can act for itself,
    and an operator who acts there is taking a side in its dispute. A
    suspended owner counts."""

    status_code = 409
    message = "The organisation has an owner, who can act for it"
    code = "ORGANISATION_HAS_OWNER"


class RequesterNotHighest(DomainException):
    """The owner role goes to the requester, nobody else — and only to a
    requester holding the highest role any active member holds: picking
    among members is taking a side, and the requester must be the person
    the organisation already trusted most."""

    status_code = 409
    message = "Another active member outranks the requester"
    code = "REQUESTER_NOT_HIGHEST"


class OrganisationNotClosing(DomainException):
    """Deletion and cancel both need a closing under way."""

    status_code = 409
    message = "The organisation is not closing"
    code = "ORGANISATION_NOT_CLOSING"


class OrganisationStillClosing(DomainException):
    """Deletion waits for the notice to run out."""

    status_code = 409
    code = "ORGANISATION_STILL_CLOSING"

    def __init__(self, closes_on):
        super().__init__(f"The organisation closes on {closes_on}; deletion waits for that day")


class OrganisationReadOnly(DomainException):
    """A change to an organisation whose seats are not paid for (decision 40)."""

    status_code = 409
    code = "ORGANISATION_READ_ONLY"

    def __init__(self, name: str):
        super().__init__(
            f"{name} is read-only, because its seats are not paid for. Its record can still be "
            "read and downloaded, and everybody's own hours go on as before"
        )


class OrganisationNotJoinable(DomainException):
    """An invitation taken to an organisation whose seats are not paid for. Who
    asks is no member, so it does not say why."""

    status_code = 409
    code = "ORGANISATION_NOT_JOINABLE"

    def __init__(self, name: str):
        super().__init__(f"{name} is not taking new members at the moment. Ask whoever invited you")


class RetentionBelowFloor(DomainException):
    """A retention setting under the jurisdiction's statutory minimum. The
    floor is the law's, not ours; the message names it."""

    status_code = 409
    code = "RETENTION_BELOW_FLOOR"

    def __init__(self, country: str | None, floor: int):
        where = country or "an organisation without a country"
        super().__init__(f"The working-time record must be kept at least {floor} years for {where}")


class CoachRefusal(DomainException):
    """The coach answering for himself instead of asking the model. His routes
    pass each one on as it is; in the chat, where the status has gone once the
    stream began, it is an event with its message and its status."""


class CoachNotConfigured(CoachRefusal):
    """The coach needs an Anthropic API key and this deployment has none.
    Every route that would call the model answers this instead of trying,
    and `GET /api/coach/status` says so up front, so a client can leave the
    coach out rather than offer it and fail."""

    status_code = 503
    message = f"{ASSISTANT_NAME} is not set up on this server: no ANTHROPIC_API_KEY is configured"
    code = "COACH_NOT_CONFIGURED"


class CoachQuestionTooLong(CoachRefusal):
    """A question over `MAX_QUESTION_LENGTH` (coach/chat.py)."""

    status_code = 422
    code = "COACH_QUESTION_TOO_LONG"


class CoachTooMuchToRead(CoachRefusal):
    """A call over `MAX_REQUEST_BYTES` (coach/gateway.py), whatever fills it."""

    status_code = 422
    message = f"That is more than {ASSISTANT_NAME} can read at once. Ask about less."
    code = "COACH_TOO_MUCH_TO_READ"


class CoachBusy(CoachRefusal):
    """An account that has `MAX_AT_ONCE` calls under way (coach/gateway.py).
    425, since clients read a 409 as paused for everyone and a 429 as the budget."""

    status_code = 425
    message = f"{ASSISTANT_NAME} is still busy with what you asked before. Try again in a moment."
    code = "COACH_BUSY"


# Employment (docs/organisations.md, stage 3)
class ContractManaged(DomainException):
    """The employer owns this assignment's contract: the contract, the
    absences and the balance adjustments are written through the
    organisation's routes, and an absence is asked for, not booked."""

    status_code = 409
    message = "The organisation manages this contract"
    code = "CONTRACT_MANAGED"


class MemberAdjustment(DomainException):
    """The employer's balance adjustment on a day that holds the member's own.
    What a person writes is deleted by them and nobody else (PRIVACY.md), so
    the employer's write never replaces it; the member changes theirs
    themselves, which they may do under management too."""

    status_code = 409
    message = "The member's own balance adjustment is on that day; only they can change it"
    code = "MEMBER_ADJUSTMENT"


class NotManaged(DomainException):
    """An absence request on an assignment the employer does not manage:
    the member books absences directly there."""

    status_code = 409
    message = "This assignment's contract is not managed by the organisation"
    code = "NOT_MANAGED"


class PeriodApproved(DomainException):
    """A write dated inside an approved timesheet month. The figure was
    frozen on approval; changing what it was made of needs the sheet
    reopened first, with a reason, by a decider.

    With `elsewhere`, the sheet is of another project, whose contract counts
    the hours on this one. The project is not named: the refusal is also read
    to an assistant that was given this one only."""

    status_code = 409
    message = "This month's timesheet is approved; ask for it to be reopened"
    code = "PERIOD_APPROVED"

    def __init__(self, month: date | None = None, *, elsewhere: bool = False):
        if month is not None and elsewhere:
            super().__init__(
                "The timesheet of the contract that counts these hours is approved for "
                f"{_spoken_month(month)}; ask for it to be reopened."
            )
        elif month is not None:
            super().__init__(
                f"The timesheet for {_spoken_month(month)} is approved; ask for it to be reopened"
            )
        else:
            super().__init__()


class CountingMonthApproved(PeriodApproved):
    """The same, to somebody who decides that sheet and may be told which it is."""

    def __init__(self, month: date, member: str, project: str):
        DomainException.__init__(
            self,
            f"{member}'s {_spoken_month(month)} on {project} is approved and counts these hours. "
            "Reopen it first.",
        )


class MonthNotEnded(DomainException):
    """A timesheet is submitted once its month is over."""

    status_code = 409
    message = "This month has not ended yet"
    code = "MONTH_NOT_ENDED"


class TimesheetNotFound(DomainException):
    status_code = 404
    message = "Timesheet not found"
    code = "TIMESHEET_NOT_FOUND"


class TimesheetAlreadyApproved(DomainException):
    """Submitted or decided again while approved: reopen it first."""

    status_code = 409
    message = "This timesheet is approved; reopen it first"
    code = "TIMESHEET_APPROVED"


class AbsenceRequestNotFound(DomainException):
    status_code = 404
    message = "Absence request not found"
    code = "ABSENCE_REQUEST_NOT_FOUND"


class RequestAlreadyDecided(DomainException):
    status_code = 409
    message = "This request has already been decided"
    code = "REQUEST_DECIDED"


class TeamNotFound(DomainException):
    status_code = 404
    message = "Team not found"
    code = "TEAM_NOT_FOUND"


class OutsideManagerScope(DomainException):
    """A manager deciding or reading for someone not in their teams. An
    admin is never scoped; a manager's scope is their teams' members."""

    status_code = 403
    message = "This member is not in one of your teams"
    code = "OUTSIDE_MANAGER_SCOPE"
