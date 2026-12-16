"""Authentication router for WebAuthn/Passkey endpoints."""

import logging
from typing import Annotated, Any

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError
from slowapi import Limiter
from slowapi.util import get_remote_address

from beats import platform_controls
from beats.api.ways_in import WaysInDep
from beats.auth import signup_networks
from beats.auth.challenges import MongoChallengeStore
from beats.auth.session import SessionManager
from beats.auth.storage import MongoCredentialStorage
from beats.auth.webauthn import WebAuthnManager
from beats.domain.accounts import suspension_detail
from beats.domain.addresses import may_be_an_address
from beats.domain.models import User
from beats.infrastructure.database import Database
from beats.infrastructure.repositories import (
    MongoUserRepository,
    UserRepository,
)
from beats.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Every rate limit in the API is this one limiter, keyed on the visitor's
# address (`ProxyHeadersMiddleware` in src/server.py is what makes that the
# visitor's and not the proxy's).
#
# **The counts are per instance, and that is a decision, not an oversight**
# (#376). slowapi keeps them in the process's memory, so on Cloud Run with
# `max_instances = 2` every limit is worth up to twice what it says, and with
# `min_instances = 0` the counts go when the service scales to zero.
#
# Shared storage is available — `limits` has a MongoDB backend and slowapi
# takes a `storage_uri` — and it is not used, because slowapi builds the
# *synchronous* storage (`storage_from_string`), so every rate-limited
# request would make a blocking Mongo round-trip on the event loop of a
# 1-CPU instance that already runs out of capacity under the ledger reads
# (#376 item 3). Paying that on the sign-in path to tighten 10/min to 5/min
# is the wrong trade.
#
# It is the right trade when the limits are protecting something guessable.
# These are not: the login and registration limits stand in front of a
# WebAuthn ceremony, the pairing exchange in front of a code that expires,
# and `/api/reports` in front of a 32-byte token. They are there so a leaked
# link or a stuck client cannot hammer the service, and 2× of that is still
# no hammering. Revisit if a limit ever guards a password, a one-time code
# short enough to enumerate, or anything billed per request — or if slowapi
# grows an async storage path, which removes the cost of the fix.
limiter = Limiter(key_func=get_remote_address)

# Shared singleton for session manager (needed by middleware)
_session_manager = SessionManager(settings.jwt_secret)


def get_session_manager() -> SessionManager:
    """Get the session manager instance (for use in middleware)."""
    return _session_manager


def renewed_session(request: Request, user_id: str) -> str:
    """A token for the sign-in (`sid`) the request came in, signed in now. The
    one it came with is revoked, as a refresh revokes it."""
    _session_manager.revoke_token(request.headers.get("Authorization", "")[7:])
    return _session_manager.create_session_token(user_id, session_id=request.state.session_id)


def get_credential_storage() -> MongoCredentialStorage:
    db = Database.get_db()
    return MongoCredentialStorage(db.credentials)


def get_user_repository() -> UserRepository:
    db = Database.get_db()
    return MongoUserRepository(db.users)


# Type aliases for dependency injection
CredentialStorageDep = Annotated[MongoCredentialStorage, Depends(get_credential_storage)]
UserRepoDep = Annotated[UserRepository, Depends(get_user_repository)]


def get_webauthn_manager(
    credential_storage: CredentialStorageDep,
    user_repo: UserRepoDep,
    ways_in: WaysInDep,
) -> WebAuthnManager:
    return WebAuthnManager(
        rp_id=settings.webauthn_rp_id,
        rp_name=settings.webauthn_rp_name,
        origin=settings.webauthn_origin,
        credential_storage=credential_storage,
        session_manager=_session_manager,
        user_repo=user_repo,
        challenges=MongoChallengeStore(Database.get_db().webauthn_challenges),
        ways_in=ways_in,
    )


WebAuthnDep = Annotated[WebAuthnManager, Depends(get_webauthn_manager)]


def refuse_suspended(user: User | None) -> None:
    """403 ACCOUNT_SUSPENDED for a suspended account, at a sign-in door.

    The middleware never sees these doors — they are public paths. At login,
    SSO complete and the pairing exchange it is called only after the
    ceremony or code exchange has succeeded, so only someone who can
    actually sign in learns that the account is suspended; registration
    verify is the exception, where the check comes first — its ceremony
    proves nothing about the account (see the call site).
    """
    if user is not None and user.suspended:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ACCOUNT_SUSPENDED",
                "message": suspension_detail(user.suspended_kind, user.suspended_at),
            },
        )


class RegisterStartRequest(BaseModel):
    email: str
    display_name: str | None = None


class RegisterStartResponse(BaseModel):
    options: dict[str, Any]
    user_id: str


class RegistrationVerifyRequest(BaseModel):
    credential: dict[str, Any]
    device_name: str | None = Field(default=None, max_length=100)


class RegistrationVerifyResponse(BaseModel):
    verified: bool
    token: str


class LoginOptionsResponse(BaseModel):
    options: dict[str, Any]


class LoginVerifyRequest(BaseModel):
    credential: dict[str, Any]


class LoginVerifyResponse(BaseModel):
    verified: bool
    token: str


async def _was_abandoned(user: User, webauthn: WebAuthnManager) -> bool:
    """Whether the row is a sign-up nobody finished, which gives way to the next
    person with the address. A start used to leave such a row, and those are
    still there.

    An account with no passkey is not enough: one that a provider made has none,
    nor has one that removed its last while a provider was linked. A linked
    identity counts whether or not its provider is still configured, so that
    changing the settings never hands an account over. Nor is one with no way in
    at all, if anybody was ever signed in to it: then it lost what it had, and
    is still theirs."""
    never_used = user.last_seen_on is None and not user.sso_provisioned and not user.suspended
    return (
        never_used
        and not user.identities
        and not await webauthn.get_credentials_info(user.id or "")
    )


def _email_taken() -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")


@router.post("/register/start", response_model=RegisterStartResponse)
@limiter.limit("5/minute")
async def register_start(
    request: Request,
    body: RegisterStartRequest,
    user_repo: UserRepoDep,
    webauthn: WebAuthnDep,
) -> RegisterStartResponse:
    """Start a sign-up: the options to make a passkey with.

    No account is made yet. Its address and name wait with the challenge for
    `/register/verify`, so a sign-up nobody finishes leaves nothing that a later
    one could be mistaken for. Its id is new each time, also where a row with
    the address is giving way: an id two sign-ups share is an account that one
    of them can be signed in to when the other gets it.
    """
    # The operator's pause on sign-ups (docs/backoffice.md § Controls). Never a
    # sign-in or an added passkey.
    visitor = request.client.host if request.client else None
    await platform_controls.refuse_if_signups_closed(
        Database.get_db(), signup_networks.key_for(visitor)
    )
    if not may_be_an_address(body.email):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "EMAIL_INVALID", "message": "That doesn't look like an email address."},
        )
    user = await user_repo.get_by_email(body.email)
    if user is not None and not await _was_abandoned(user, webauthn):
        raise _email_taken()
    # The network signal (docs/backoffice.md § Trust and safety): a counter per
    # hour per hashed network, never the address. Somebody who cancelled the
    # browser's prompt and tries again while the first start still waits is one
    # sign-up.
    if not await webauthn.challenges.has_sign_up(body.email):
        await signup_networks.count_started(Database.get_db(), visitor)

    new = User(id=str(ObjectId()), email=body.email, display_name=body.display_name)
    try:
        options = await webauthn.get_registration_options(new)
        return RegisterStartResponse(options=options, user_id=new.id or "")
    except Exception as e:
        logger.error("Failed to generate registration options: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        ) from e


@router.post("/register/verify", response_model=RegistrationVerifyResponse)
@limiter.limit("5/minute")
async def verify_registration(
    request: Request,
    body: RegistrationVerifyRequest,
    user_repo: UserRepoDep,
    webauthn: WebAuthnDep,
) -> RegistrationVerifyResponse:
    """Finish a sign-up: check the passkey, keep it, make the account.

    In that order. Nothing is written for a passkey that doesn't check out. And
    an account is never there without its passkey, which would look like a
    sign-up nobody finished and give way to another; a passkey without its
    account signs nobody in. Who holds the address is read again here, since the
    five minutes since the start are long enough for somebody else to have
    finished, and the index on it settles the rest.
    """
    visitor = request.client.host if request.client else None
    # The pause, and the slow-down for everyone once more: it counts accounts,
    # and a start makes none. The visitor's own network is held at the start,
    # where it is counted; here it would be refused against its own start.
    await platform_controls.refuse_if_signups_closed(Database.get_db())
    try:
        started = await webauthn.take_registration(body.credential)
        # A sign-up's challenge always carries both.
        assert started.user_id is not None
        assert started.email is not None
        user = await user_repo.get_by_email(started.email)
        if user is not None:
            # Before the ceremony, unlike the other doors: it proves that the
            # caller has a passkey, not that the account is theirs.
            refuse_suspended(user)
            if not await _was_abandoned(user, webauthn):
                raise _email_taken()
        passkey = await webauthn.check_new_passkey(body.credential, started)
        credential_id = await webauthn.save_passkey(started.user_id, passkey, body.device_name)
        if user is not None:
            await user_repo.delete_unused(user.id or "")
        try:
            await user_repo.create(
                User(id=started.user_id, email=started.email, display_name=started.display_name)
            )
        except DuplicateKeyError as e:
            # Only then: where the answer was lost the account may be there.
            await webauthn.take_back(credential_id, started.user_id)
            raise _email_taken() from e
    except ValueError as e:
        logger.warning("Registration verification failed: %s", e)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    await signup_networks.count_completed(Database.get_db(), visitor)
    return RegistrationVerifyResponse(
        verified=True, token=_session_manager.create_session_token(started.user_id)
    )


@router.get("/login/options", response_model=LoginOptionsResponse)
@limiter.limit("10/minute")
async def get_login_options(request: Request, webauthn: WebAuthnDep) -> LoginOptionsResponse:
    """Get WebAuthn authentication options for login."""
    try:
        options = await webauthn.get_authentication_options()
        return LoginOptionsResponse(options=options)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e


@router.post("/login/verify", response_model=LoginVerifyResponse)
@limiter.limit("5/minute")
async def verify_login(
    request: Request,
    body: LoginVerifyRequest,
    user_repo: UserRepoDep,
    webauthn: WebAuthnDep,
) -> LoginVerifyResponse:
    """Verify an authentication response and return a session token."""
    try:
        result = await webauthn.verify_authentication(credential=body.credential)
        refuse_suspended(await user_repo.get_by_id(result["user_id"]))
        return LoginVerifyResponse(
            verified=result["verified"],
            token=result["token"],
        )
    except ValueError as e:
        logger.warning("Login verification failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        ) from e
