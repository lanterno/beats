"""How much one account may make (docs/account-controls.md § What an account can hold).

Many reads go over everything an account has, so without a ceiling one account
decides how long a request takes, and with that how the app is for everybody.
A contract is the dear part: its balance is counted from the first day at each
read. The numbers are far past what anybody works with, and are code rather
than a setting, since none of them is there to be tuned.

Only what is new is refused. An account past a ceiling keeps all it has, and
goes on editing it, its contracts included.
"""

from collections.abc import Iterable, Sequence
from datetime import date
from typing import Protocol

from beats.domain.exceptions import DomainException
from beats.domain.models import Contract, Project
from beats.domain.models_organisations import OrgAssignment, OrgMembership, OrgRole

MAX_PROJECTS = 1000
MAX_CONTRACTS = 30
MAX_ORGANISATIONS = 20
MAX_ORGANISATION_PROJECTS = 1000
MAX_WEBHOOKS = 20

EARLIEST_CONTRACT = date(1950, 1, 1)
MAX_TERMS = 100


class ProjectLimit(DomainException):
    status_code = 409
    message = f"There is room for {MAX_PROJECTS} projects, archived ones included"
    code = "PROJECT_LIMIT"


class ContractLimit(DomainException):
    status_code = 409
    message = f"One person can have {MAX_CONTRACTS} work contracts, archived projects included"
    code = "CONTRACT_LIMIT"


class ContractOutOfRange(DomainException):
    status_code = 409
    message = (
        f"A contract starts in {EARLIEST_CONTRACT.year} or later and has at most {MAX_TERMS} terms"
    )
    code = "CONTRACT_OUT_OF_RANGE"


class OrganisationLimit(DomainException):
    status_code = 409
    message = f"One person can own {MAX_ORGANISATIONS} organisations"
    code = "ORGANISATION_LIMIT"


class OrganisationProjectLimit(DomainException):
    status_code = 409
    message = (
        f"An organisation has room for {MAX_ORGANISATION_PROJECTS} projects, archived ones included"
    )
    code = "PROJECT_LIMIT"


class WebhookLimit(DomainException):
    status_code = 409
    message = f"There is room for {MAX_WEBHOOKS} webhooks"
    code = "WEBHOOK_LIMIT"


def check_projects_fit(held: Iterable[Project], written: Iterable[Project]) -> None:
    """Whether an account that reads `held` may write `written`, each a new
    project or, by its id, one it has."""
    written = list(written)
    stored = {p.id: p for p in held}
    for p in written:
        if p.contract is not None:
            was = stored.get(p.id)
            check_contract_range(p.contract, was.contract if was else None)
    before = list(stored.values())
    new = [p for p in written if p.id is None or p.id not in stored]
    after = [*(stored | {p.id: p for p in written if p.id in stored}).values(), *new]
    if new and sum(p.organisation is None for p in after) > MAX_PROJECTS:
        raise ProjectLimit()
    contracts = sum(p.contract is not None for p in after)
    if contracts > max(MAX_CONTRACTS, sum(p.contract is not None for p in before)):
        raise ContractLimit()


def check_contract_range(contract: Contract, stored: Contract | None) -> None:
    """Whether `contract` may take the place of `stored`, which may be past a
    limit itself and is then the limit: it can be edited, and grow no further."""
    terms = max(MAX_TERMS, len(stored.terms) if stored else 0)
    earliest = min(EARLIEST_CONTRACT, stored.starts_on if stored else EARLIEST_CONTRACT)
    if len(contract.terms) > terms or contract.starts_on < earliest:
        raise ContractOutOfRange()


class PersonsAssignments(Protocol):
    async def memberships_of(self, user_id: str) -> list[OrgMembership]: ...
    async def list_assignments(
        self, organisation_id: str, *, user_id: str | None = None
    ) -> list[OrgAssignment]: ...


async def check_assigned_contract_fits(store: PersonsAssignments, user_id: str) -> None:
    """Room for one more contract on a project an organisation put them on,
    whoever wrote those they have. In every organisation they are in, since
    their own reads go over all of them."""
    held = 0
    for membership in await store.memberships_of(user_id):
        assignments = await store.list_assignments(membership.organisation_id, user_id=user_id)
        held += sum(a.active and a.contract is not None for a in assignments)
    if held >= MAX_CONTRACTS:
        raise ContractLimit()


def check_organisation_fits(memberships: Sequence[OrgMembership]) -> None:
    if sum(m.active and m.role is OrgRole.OWNER for m in memberships) >= MAX_ORGANISATIONS:
        raise OrganisationLimit()


def check_organisation_project_fits(projects: Sequence[object]) -> None:
    if len(projects) >= MAX_ORGANISATION_PROJECTS:
        raise OrganisationProjectLimit()
