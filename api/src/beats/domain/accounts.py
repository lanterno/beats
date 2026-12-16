"""Rules on the account itself: suspension and sign-out everywhere.

Driven by `api/scripts/suspend_account.py`, by the control plane's
`account.*` commands (docs/backoffice.md § Commands) and, for sign-out
everywhere, by the person in Settings (`POST /api/account/sign-out-everywhere`),
so the rule never lives in two places.
"""

from datetime import UTC, datetime, timedelta
from typing import Protocol

from beats.brand import CONTACT_EMAIL
from beats.domain.exceptions import DomainException
from beats.domain.models import AccountLimits, SuspensionKind, User


class AccountStore(Protocol):
    """The two calls this service makes. `MongoUserRepository` satisfies it
    structurally, like every port in `domain/ports.py`; declared here because
    accounts are not user-scoped data, so it is not one of that file's."""

    async def get_by_id(self, user_id: str) -> User | None: ...
    async def update(self, user: User, *fields: str) -> User: ...


class AccountLimitsStore(Protocol):
    """One account_limits document per account, present only when something
    is overridden. `MongoAccountLimitsStore` (infrastructure/operator_store.py)
    satisfies it structurally."""

    async def set(self, limits: AccountLimits) -> AccountLimits: ...
    async def clear(self, user_id: str) -> bool: ...


class WaitingRemovals(Protocol):
    """The removals of ways into an account that wait their seven days.
    `MongoWaysIn` (infrastructure/ways_in.py) satisfies it structurally."""

    async def wait_anew(self, user_id: str) -> None: ...


# The window between queueing an erasure and running it (the erasure job,
# docs/backoffice.md § Jobs). The
# suspension an erasure places starts when it is queued, so the refusal can
# name the day the window ends.
ERASURE_WINDOW_DAYS = 7


class AccountNotFound(DomainException):
    """No account with that id."""

    status_code = 404
    message = "Account not found"
    code = "ACCOUNT_NOT_FOUND"


def suspension_detail(
    kind: SuspensionKind | str | None,
    suspended_at: datetime | None,
    account_id: str | None = None,
) -> str:
    """The one sentence a suspended account is refused with, everywhere.

    It ends with the account's id, which the person may need to say which of two
    accounts with one address is theirs, and who can no longer read it in
    Settings. Left out where an assistant reads it.

    The operator's own reason is never in it — that lives in the audit. An
    erasure's wording differs so that an account holder whose address was
    impersonated in a deletion mail finds out the moment they next open the
    app, inside the week they have to stop it.
    """
    if kind == SuspensionKind.ERASURE and suspended_at is not None:
        ends = (suspended_at + timedelta(days=ERASURE_WINDOW_DAYS)).date().isoformat()
        says = f"is being deleted on {ends}. To keep it, write"
    else:
        says = "is suspended. Write"
    ask = f"This account {says} to {CONTACT_EMAIL} from this account's address"
    return f"{ask}, with its id: {account_id}" if account_id else f"{ask}."


_SUSPENSION_FIELDS = ("suspended_at", "suspended_by", "suspended_kind", "suspended_reason")


class AccountService:
    """Suspend, unsuspend and sign out everywhere.

    Enforcement happens in the auth middleware off a cached lookup
    (`beats.auth.account_access`), so a change made here — or by any other
    process against the same database — takes effect within the cache's TTL
    on every instance. Nothing needs invalidating from this side.
    """

    def __init__(
        self,
        users: AccountStore,
        limits: AccountLimitsStore | None = None,
        removals: WaitingRemovals | None = None,
    ):
        self._users = users
        self._limits = limits
        self._removals = removals

    async def _get(self, user_id: str) -> User:
        user = await self._users.get_by_id(user_id)
        if user is None:
            raise AccountNotFound()
        return user

    async def find(self, user_id: str) -> User | None:
        """The account, or None — for callers (the operator's commands) that
        render its state rather than act on it."""
        return await self._users.get_by_id(user_id)

    async def suspend(self, user_id: str, *, kind: SuspensionKind, reason: str, by: str) -> User:
        user = await self._get(user_id)
        user.suspended_at = datetime.now(UTC)
        user.suspended_by = by
        user.suspended_kind = kind
        user.suspended_reason = reason
        return await self._users.update(user, *_SUSPENSION_FIELDS)

    async def unsuspend(self, user_id: str) -> User:
        """A way in that was to be removed gets its seven days anew, since the
        person could keep nothing meanwhile (docs/account-controls.md § The ways
        into an account). First, so that none is due as the suspension ends."""
        user = await self._get(user_id)
        if self._removals is None:
            raise RuntimeError("AccountService was built without the removals that wait")
        await self._removals.wait_anew(user_id)
        user.suspended_at = None
        user.suspended_by = None
        user.suspended_kind = None
        user.suspended_reason = None
        return await self._users.update(user, *_SUSPENSION_FIELDS)

    async def set_limits(self, limits: AccountLimits) -> AccountLimits:
        """Replace the account's ceilings (docs/account-controls.md § Per-account limits).
        The whole document at once, never a field at a time: what is not sent
        reads as "the global setting decides", so a partial write would
        silently clear overrides the operator meant to keep. Enforcement
        reads it through the cached lookup; nothing to invalidate."""
        await self._get(limits.user_id)
        if self._limits is None:
            raise RuntimeError("AccountService was built without a limits store")
        return await self._limits.set(limits)

    async def clear_limits(self, user_id: str) -> bool:
        await self._get(user_id)
        if self._limits is None:
            raise RuntimeError("AccountService was built without a limits store")
        return await self._limits.clear(user_id)

    async def sign_out_everywhere(self, user_id: str, *, keep_assistants: bool = False) -> User:
        """End every session: a token whose sign-in is older than this moment
        is refused from here on, the caller's own included. Every assistant
        token made until now is refused too, unless the person chose to keep
        their assistants connected; the operator's sign-out, the answer to a
        taken-over account, never keeps them. Both cuts are one write, so a
        sign-out is never half done. Devices are untouched — revocation ends
        one device, suspension ends both."""
        user = await self._get(user_id)
        now = datetime.now(UTC)
        user.sessions_valid_after = now
        if keep_assistants:
            return await self._users.update(user, "sessions_valid_after")
        user.assistants_valid_after = now
        return await self._users.update(user, "sessions_valid_after", "assistants_valid_after")
