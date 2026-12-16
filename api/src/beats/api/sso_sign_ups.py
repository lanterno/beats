"""The question put to somebody a provider vouched for and no account knows: make an
account, or link this to the one they have. Asked by `routers/sso.py`, and answered at
`routers/sso_sign_ups.py`."""

import hashlib
import secrets
from datetime import UTC, datetime
from typing import Annotated, Literal

from bson import ObjectId
from fastapi import Depends, HTTPException, status
from pydantic import BaseModel

from beats import platform_controls
from beats.auth import signup_networks
from beats.auth.oidc import OIDCIdentity, OIDCProvider
from beats.brand import APP_NAME
from beats.domain.addresses import may_be_mailed
from beats.domain.sso_sign_ups import ASK_LASTS, ProviderSignUp
from beats.infrastructure.database import Database
from beats.infrastructure.sso_sign_ups import MongoProviderSignUps


def get_sign_ups() -> MongoProviderSignUps:
    return MongoProviderSignUps(Database.get_db())


SignUpsDep = Annotated[MongoProviderSignUps, Depends(get_sign_ups)]

# Why no account can be made: the operator's pause, or a provider that makes none.
Closed = Literal["paused", "provider"]


class FirstSignIn(BaseModel):
    """Who came, and what making them an account would take. Nothing is made yet."""

    # Goes back with the answer.
    ticket: str
    provider_name: str
    # As the provider gives them: anybody may have typed either, unless
    # `email_verified`.
    name: str | None
    email: str | None
    # Whether the provider says that it checked the address.
    email_verified: bool
    # Whether an employer or a school runs their account at the provider, and so can
    # open whatever it signs in to.
    managed: bool
    # What becomes of an address: none is asked for where no mail is sent, the
    # provider's is kept as it is, or a code confirms that one or another.
    address: Literal["none", "kept", "code"]
    # Linking to an account they have works all the same.
    closed: Closed | None


def ticket_hash(ticket: str) -> str:
    return hashlib.sha256(ticket.encode()).hexdigest()


def keeps_address(identity: OIDCIdentity) -> bool:
    return identity.keeps_address and may_be_mailed(identity.email or "")


async def ask(
    sign_ups: MongoProviderSignUps,
    provider: OIDCProvider,
    identity: OIDCIdentity,
    closed: Closed | None,
    sends_mail: bool,
) -> FirstSignIn:
    """Keep who came, and put the question to them."""
    ticket, now = secrets.token_urlsafe(32), datetime.now(UTC)
    kept = keeps_address(identity)
    await sign_ups.add(
        ProviderSignUp(
            ticket_hash=ticket_hash(ticket),
            user_id=str(ObjectId()),
            provider=identity.provider,
            issuer=identity.issuer,
            subject=identity.subject,
            name=identity.name,
            email=identity.email,
            keeps_address=kept,
            asked_at=now,
            expires_at=now + ASK_LASTS,
        )
    )
    return FirstSignIn(
        ticket=ticket,
        provider_name=provider.name,
        name=identity.name,
        email=identity.email,
        email_verified=identity.email_verified,
        managed=identity.managed,
        address=("kept" if kept else "code") if sends_mail else "none",
        closed=closed,
    )


def identity_of(asked: ProviderSignUp) -> OIDCIdentity:
    return OIDCIdentity(
        provider=asked.provider,
        issuer=asked.issuer,
        subject=asked.subject,
        name=asked.name,
        email=asked.email,
        keeps_address=asked.keeps_address,
    )


def sign_up_over() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail={
            "code": "SIGN_UP_OVER",
            "message": "This was finished already, or took too long. Sign in the same way again.",
        },
    )


async def closed_by(provider: OIDCProvider | None, visitor: str | None) -> Closed | None:
    """Whether no account can be made now for somebody who came through `provider`, or
    with none by an address (`routers/email_sign_in.py`).
    Asked only for one no account knows: never of a sign-in.

    The operator's pause and slow-downs are asked of this visitor's network too
    (docs/backoffice.md § Controls), each time: their sign-up is counted only once
    the account is made, so it can't be refused against its own count."""
    if provider and not provider.allow_signup:
        return "provider"
    try:
        await platform_controls.refuse_if_signups_closed(
            Database.get_db(), signup_networks.key_for(visitor)
        )
    except platform_controls.SignupsPaused:
        return "paused"
    return None


def refuse_closed(closed: Closed | None) -> None:
    if closed == "paused":
        raise platform_controls.SignupsPaused()
    if closed == "provider":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "SSO_SIGNUP_CLOSED",
                "message": f"No {APP_NAME} account is linked to this identity. Sign in to the "
                "account you have, then link it from Settings.",
            },
        )
