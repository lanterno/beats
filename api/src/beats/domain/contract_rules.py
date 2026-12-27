"""What a contract write must satisfy, whoever makes it (docs/organisations.md,
decision 21): the member's own project write and the employer's contract on an
assignment go through the same checks, keep the same fields when they are left
out, and do the same to the balance adjustments. No arithmetic: that is
`contracts.py`.
"""

from beats.domain.ceilings import check_contract_range
from beats.domain.contracts import within_contract
from beats.domain.exceptions import (
    AdjustmentBeforeStart,
    NotADayJob,
    VacationOpeningOutsideContract,
)
from beats.domain.holidays import check_region
from beats.domain.models import Contract, Project, ProjectKind
from beats.domain.ports import ContractAdjustments


def check_contract(project: Project, stored: Contract | None = None) -> None:
    """What a project write must satisfy beyond the model's own validators.

    A contract lives only on a day job: sent with any other kind it is refused
    (409), on the project routes as on `PUT /{id}/contract`, rather than kept
    dormant on a project that cannot read it. And its holiday region must be
    one the calendar library knows — deliberately not a validator on
    `Contract`: the model is re-validated on every read, and which codes the
    library knows moves with its version. A code it stops recognising must
    make one contract un-editable until it is fixed, not every project of the
    user unreadable.

    The vacation count's opening must fall inside the contract's dates, and
    is checked here for the same reason, and because it runs after the
    keep-unsent merge (`keep_unsent_contract_fields`): an older client that
    removes the first term, inserts an earlier one or moves `ended_on`
    sends no entitlement, keeps the stored one, and must be refused (409)
    rather than have the count's start silently fall outside the job.
    """
    contract = project.contract
    if contract is None:
        return
    check_contract_range(contract, stored)
    if project.kind is not ProjectKind.DAY_JOB:
        raise NotADayJob()
    if contract.holiday_country is not None:
        check_region(contract.holiday_country, contract.holiday_subdivision)
    vacation = contract.vacation
    if vacation is not None and not within_contract(contract, vacation.opening_on):
        raise VacationOpeningOutsideContract(vacation.opening_on)


def check_contract_rules_for(contract: Contract, stored: Contract | None) -> None:
    """The member's own contract checks, on the employer's write: a region
    the calendar knows, a vacation opening inside the contract's dates."""
    # Reuse the project write's checks through a shell project: the rules are
    # the contract's own, not the shell's.
    check_contract(Project(name="-", kind=ProjectKind.DAY_JOB, contract=contract), stored)


_KEPT_WHEN_UNSENT = ("company_holidays", "holidays_not_given", "vacation")


def keep_unsent_contract_fields(incoming: Contract, stored: Contract | None) -> Contract:
    """`incoming`, with each later-added field it left out taken from `stored`.

    Omitted is not cleared: a client that predates a field (an old SPA tab,
    which rebuilds the whole contract on every term edit) does not send it,
    and must not delete it; an explicit empty value clears. Which keys were
    sent is the model's `model_fields_set`.

    `model_copy` does not re-validate, and that is safe only because each
    kept field's rules are its own (see `Contract`): the stored value passed
    them on its way in and on every read since, so any incoming contract
    plus a stored value is valid. A model rule tying one to another field
    would need this merge to re-validate and turn a failure into a 422. The
    entitlement's one tie to the rest, its opening inside the contract's
    dates, is a write-time check after the merge instead (`check_contract`).
    """
    if stored is None:
        return incoming
    unsent = {
        field: getattr(stored, field)
        for field in _KEPT_WHEN_UNSENT
        if field not in incoming.model_fields_set
    }
    return incoming.model_copy(update=unsent) if unsent else incoming


async def reconcile_adjustments(
    adjustments: ContractAdjustments,
    project_id: str | None,
    previous: Contract | None,
    new: Contract | None,
) -> bool:
    """What a contract write does to the balance adjustments, before the
    write; True when they are to be purged after it.

    - The contract goes (a kind change, `contract: null`): they go with
      it, after the write, since they only mean something against its
      balance. Nothing dormant is kept for an undo.
    - A contract arrives where there was none: anything left over is
      purged first. No adjustment can be live without a contract, so
      this clears whatever a failed purge left.
    - The first day moves later past an adjustment: 409, rather than
      the adjustment silently dropping out of the balance.

    Anything else (a rename or a colour change resending the contract
    unchanged, a first day moved earlier) reads nothing.

    A free function, not a method, because the employer writes contracts
    too (`EmploymentService.set_contract`) and decision 21 says one set of
    rules validates a contract whoever writes it. It takes the adjustment
    port, which each side binds to the member whose balance it is.
    """
    if project_id is None:
        return False
    if previous is not None and new is None:
        return True
    if previous is None and new is not None:
        await adjustments.delete_by_project(project_id)
    elif previous is not None and new is not None and new.starts_on > previous.starts_on:
        earliest = await adjustments.earliest(project_id, previous.starts_on)
        if earliest is not None and earliest < new.starts_on:
            raise AdjustmentBeforeStart()
    return False
