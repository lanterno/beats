"""Mapping an identity a provider vouched for onto a beats account.

- `known` — a verified identity arrives cold. If it is linked, its account is who
            signs in.
- `make`  — no account has it, and the person asked for one of their own
            (`api/routers/sso_sign_ups.py`). The only place an account comes of a
            provider's word.
- `link`  — the person is signed in to beats already and puts an identity on that
            account: one they went to the provider for from there, or the one they
            arrived with before they signed in. Both take a recent sign-in, and the
            second that they say so once more.

Detaching one is removing a way in, as it is for a passkey (`domain/ways_in.py`).

What is deliberately absent is matching an arriving identity against an existing
account by its email and linking them, or offering to: the standard account-takeover
bug in federated login. A provider's `email` is whatever that provider lets its users
set, so "same address" proves nothing about "same person". An identity reaches an
existing account only from inside it, and whose account that is nobody is told
outside it.
"""

import logging
from datetime import datetime

from pymongo.errors import DuplicateKeyError

from beats.auth.oidc import OIDCIdentity
from beats.brand import APP_NAME
from beats.domain.addresses import invented_address, normal_form
from beats.domain.models import LinkedIdentity, ProvedAddress, User
from beats.domain.ways_in import WaysInReader
from beats.infrastructure.repositories import UserRepository

logger = logging.getLogger(__name__)


class SSOAccountError(Exception):
    """Base for account-mapping failures."""


class SSOAlreadyMade(SSOAccountError):
    """This sign-up made its account already, or the identity is on another."""


class SSOAddressTaken(SSOAccountError):
    """An account has proved the address already."""


class SSOAlreadyLinked(SSOAccountError):
    """The identity is already linked to a different beats account."""


class SSOProviderLinked(SSOAccountError):
    """This account already has a different identity at the same provider."""


class SSOAccountService:
    """Resolves verified identities to beats users."""

    def __init__(self, user_repo: UserRepository, ways_in: WaysInReader):
        self._users = user_repo
        self._ways_in = ways_in

    async def known(self, identity: OIDCIdentity) -> User | None:
        """Whose this identity is, with what the provider says of it brought up to
        date. None where no account has it."""
        holder = await self._holder(identity)
        return await self._refresh_claims(holder, identity) if holder else None

    async def make(
        self,
        identity: OIDCIdentity,
        *,
        user_id: str,
        email: str | None = None,
        proved_at: datetime | None = None,
    ) -> User:
        """An account of their own, with an address they have proved, or one invented
        where none was asked for.

        The insert decides: by its id one sign-up makes one account, and by the indexes
        an identity and a proved address are each on one. Whoever loses is refused, and
        never signed in to the account that was there first.
        """
        proved = (
            [ProvedAddress(address=normal_form(email), proved_at=proved_at)]
            if (email and proved_at)
            else []
        )
        try:
            created = await self._users.create(
                User(
                    id=user_id,
                    email=email or invented_address(),
                    display_name=identity.name,
                    emails=proved,
                    identities=[_linked(identity)],
                    sso_provisioned=True,
                )
            )
        except DuplicateKeyError as e:
            taken = (e.details or {}).get("keyPattern") or {}
            # Two sign-ups by one person differ in neither, and which index says so is
            # the database's choice.
            theirs = "emails.address" not in taken or await self.known(identity)
            raise (SSOAlreadyMade() if theirs else SSOAddressTaken()) from e
        logger.info("Created account %s through %s", created.id, identity.provider)
        return created

    async def link(self, user_id: str, identity: OIDCIdentity) -> tuple[User, bool]:
        """Attach a verified identity to an existing, authenticated account, and
        whether it was not there before."""
        holder = await self._holder(identity)
        if holder is not None and holder.id != user_id:
            raise SSOAlreadyLinked(
                f"That identity is already linked to another {APP_NAME} account."
            )

        user = await self._users.get_by_id(user_id)
        if user is None:
            raise SSOAccountError("User not found")

        current = user.identity_for(identity.provider)
        theirs = (identity.issuer, identity.subject)
        if current is not None and (current.issuer, current.subject) != theirs:
            raise SSOProviderLinked(
                "This account is already linked to a different identity at that provider. "
                "Unlink it first."
            )
        if current is not None:
            return await self._refresh_claims(user, identity), False

        linked = _linked(identity)
        try:
            added = await self._users.add_identity(user_id, linked)
        except DuplicateKeyError as e:
            # Since it was looked for above.
            raise SSOAlreadyLinked(
                f"That identity is already linked to another {APP_NAME} account."
            ) from e
        if not added:
            raise SSOProviderLinked("Another identity at that provider was just linked.")
        user.identities.append(linked)
        logger.info("Linked %s to %s", identity.provider, user_id)
        return user, True

    async def _holder(self, identity: OIDCIdentity) -> User | None:
        """The account this identity signs in to, if it still does: one whose
        removal is due goes as the ways into its account are read."""
        holder = await self._users.get_by_identity(identity.issuer, identity.subject)
        if holder is None:
            return None
        ways = await self._ways_in.of(holder.id or "")
        mine = (identity.issuer, identity.subject)
        return holder if any(way.identity == mine for way in ways) else None

    async def _refresh_claims(self, user: User, identity: OIDCIdentity) -> User:
        """Re-sync what the provider owns on each sign-in.

        The name and address shown for the identity, and the provider id it
        arrived through (which changes if an operator renames a provider). The
        account's own `display_name` follows only the identity the account was
        made with; one that was linked later has no say, and where the name was
        set here, none has.
        """
        linked = next(
            i
            for i in user.identities
            if i.issuer == identity.issuer and i.subject == identity.subject
        )
        fresh = (identity.provider, identity.name, identity.email)
        if (linked.provider, linked.name, linked.email) == fresh:
            return user
        was_called = linked.name
        linked.provider, linked.name, linked.email = fresh
        await self._users.refresh_identity(user.id or "", linked)
        # The identity it was made with is never newer than the account.
        made_with = user.sso_provisioned and linked.linked_at <= user.created_at
        # A name that is not the provider's last one was set here, by the person.
        if made_with and identity.name and user.display_name == was_called:
            user.display_name = identity.name
            await self._users.update(user, "display_name")
        return user


def _linked(identity: OIDCIdentity) -> LinkedIdentity:
    return LinkedIdentity(
        provider=identity.provider,
        issuer=identity.issuer,
        subject=identity.subject,
        name=identity.name,
        email=identity.email,
    )
