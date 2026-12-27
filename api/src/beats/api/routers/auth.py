"""Authentication router for WebAuthn/Passkey endpoints."""

import logging
from datetime import datetime
from typing import Annotated, Any

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from pymongo.errors import DuplicateKeyError
from slowapi import Limiter
from slowapi.util import get_remote_address

from beats import platform_controls
from beats.api.email_codes import RESEND_IN_SECONDS, EmailCodesDep, code_expired, code_refusals
from beats.api.ways_in import WaysInDep
from beats.auth import signup_networks
from beats.auth.challenges import MongoChallengeStore, PasskeyChallenge
from beats.auth.email_codes import CodeFor, EmailCodes
from beats.auth.session import SessionManager
from beats.auth.storage import MongoCredentialStorage
from beats.auth.webauthn import WebAuthnManager
from beats.domain.accounts import suspension_detail
from beats.domain.addresses import may_be_an_address, may_be_mailed, normal_form
from beats.domain.models import EmailCode, ProvedAddress, User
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
# It is the right trade when the limits are protecting something guessable or
# billed. These are not: the login and registration limits stand in front of a
# WebAuthn ceremony, the pairing exchange in front of a code that expires,
# and `/api/reports` in front of a 32-byte token. They are there so a leaked
# link or a stuck client cannot hammer the service, and 2× of that is still
# no hammering. The one code short enough to guess, the eight digits sent by
# mail, is not guarded here: its tries, and how many mails go out, are counted
# in Mongo for every instance together (`auth/email_codes.py`). What guards a
# password would have to be too. Revisit if slowapi grows an async storage
# path, which removes the cost of the fix.
limiter = Limiter(key_func=get_remote_address)

# Shared singleton for session manager (needed by middleware)
_session_manager = SessionManager(settings.jwt_secret)


def get_session_manager() -> SessionManager:
    """Get the session manager instance (for use in middleware)."""
    return _session_manager


def renewed_session(request: Request, user_id: str) -> str:
    """A token for the sign-in (`sid`) the request came in, signed in now, and staying
    signed in if that did. The one it came with is revoked at once."""
    _session_manager.revoke_token(request.headers.get("Authorization", "")[7:])
    return _session_manager.create_session_token(
        user_id, session_id=request.state.session_id, stays=request.state.stays
    )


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


def suspended(
    kind: str | None, at: datetime | None, account_id: str | None = None
) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "code": "ACCOUNT_SUSPENDED",
            "message": suspension_detail(kind, at, account_id),
        },
    )


def refuse_suspended(user: User | None, *, with_id: bool = True) -> None:
    """403 ACCOUNT_SUSPENDED for a suspended account, at a sign-in door.

    The middleware never sees these doors — they are public paths. At login,
    SSO complete and the pairing exchange it is called only after the
    ceremony or code exchange has succeeded, so only someone who can
    actually sign in learns that the account is suspended, and its id.
    Not the id where a second step is still to come.
    """
    if user is not None and user.suspended:
        raise suspended(user.suspended_kind, user.suspended_at, user.id if with_id else None)


class RegisterStartRequest(BaseModel):
    email: str
    display_name: str | None = None
    # Whether whoever asks knows what to do with a ticket: a web app from before
    # there were any would go on to the passkey and find no options.
    can_confirm: bool = False

    @field_validator("display_name")
    @classmethod
    def _no_longer_than_a_name(cls, name: str | None) -> str | None:
        # Cut, not refused: nothing tells the person which of the two it was.
        return name[:100] if name else name


class RegisterStartResponse(BaseModel):
    options: dict[str, Any]
    user_id: str


class CodeConfirmedResponse(BaseModel):
    confirmed: bool = True


class CodeSentResponse(BaseModel):
    ticket: str
    resend_in_seconds: int


class SignUpCodeRequest(BaseModel):
    ticket: str = Field(max_length=100)
    code: str = Field(max_length=100)


class SignUpOptionsRequest(BaseModel):
    ticket: str = Field(max_length=100)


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


async def _is_taken(address: str, user_repo: UserRepository, webauthn: WebAuthnManager) -> bool:
    """Whether a passkey sign-up with this address is refused, where no code shows
    that it is theirs: somebody proved it, or somebody's account was made with it."""
    if await user_repo.get_by_proved_address(normal_form(address)):
        return True
    for user in await user_repo.carrying(address):
        if not await was_abandoned(user, webauthn):
            return True
    return False


async def was_abandoned(user: User, webauthn: WebAuthnManager) -> bool:
    """Whether the row is a sign-up nobody finished, which keeps its address from
    nobody. A start used to leave such a row, and those are still there. It is
    left alone: an account is made beside it, never out of it.

    An account with no passkey is not enough: one that a provider made has none,
    nor has one that removed its last while a provider was linked. A linked
    identity counts whether or not its provider is still configured, so that
    changing the settings never hands an account over; so does a proved address,
    which may be all that opens it. Nor is one with no way in
    at all, if anybody was ever signed in to it: then it lost what it had, and
    is still theirs."""
    never_used = user.last_seen_on is None and not user.sso_provisioned and not user.suspended
    return (
        never_used
        and not user.identities
        and not user.emails
        and not await webauthn.get_credentials_info(user.id or "")
    )


def _conflict(code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT, detail={"code": code, "message": message}
    )


def _email_taken() -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")


def address_on_account() -> HTTPException:
    """Said only to somebody who showed that they read the address: by a code, or by a
    provider whose own it is."""
    return _conflict(
        "ADDRESS_ON_ACCOUNT", "There is an account with this address already. Sign in to it."
    )


def _sign_up_done() -> HTTPException:
    return _conflict(
        "SIGN_UP_DONE", "Your account is there already. Sign in with the passkey you just made."
    )


async def _options_for(
    new: User, webauthn: WebAuthnManager, proved_at: datetime | None = None
) -> RegisterStartResponse:
    try:
        options = await webauthn.get_registration_options(new, proved_at=proved_at)
        return RegisterStartResponse(options=options, user_id=new.id or "")
    except Exception as e:
        logger.error("Failed to generate registration options: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        ) from e


@router.post("/register/start", response_model=RegisterStartResponse | CodeSentResponse)
@limiter.limit("5/minute")
async def register_start(
    request: Request,
    body: RegisterStartRequest,
    user_repo: UserRepoDep,
    webauthn: WebAuthnDep,
    codes: EmailCodesDep,
) -> RegisterStartResponse | CodeSentResponse:
    """Start a sign-up: a code to the address, or where no mail is sent the options
    to make a passkey with.

    No account is made yet. Its address and name wait for `/register/verify`, with
    the code and then with the challenge, so a sign-up nobody finishes leaves
    nothing that a later one could be mistaken for. Its id is new each time: an id
    two sign-ups share is an account that one of them can be signed in to when the
    other gets it.
    """
    # The operator's pause on sign-ups (docs/backoffice.md § Controls). Never a
    # sign-in or an added passkey.
    visitor = request.client.host if request.client else None
    await platform_controls.refuse_if_signups_closed(
        Database.get_db(), signup_networks.key_for(visitor)
    )
    # The first is of the address as it is typed, which is kept; the second only
    # of the form a mail goes to.
    if not may_be_an_address(body.email) or (codes and not may_be_mailed(body.email)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "EMAIL_INVALID", "message": "That doesn't look like an email address."},
        )
    new = User(id=str(ObjectId()), email=body.email, display_name=body.display_name)
    if codes is not None:
        if not body.can_confirm:
            raise _conflict(
                "EMAIL_CODE_REQUIRED",
                "Reload the page to sign up. If you see this again, reload once more.",
            )
        return await _send_code(new, codes, visitor)

    if await _is_taken(body.email, user_repo, webauthn):
        raise _email_taken()
    # The network signal (docs/backoffice.md § Trust and safety): a counter per
    # hour per hashed network, never the address. Somebody who cancelled the
    # browser's prompt and tries again while the first start still waits is one
    # sign-up.
    if not await webauthn.challenges.has_sign_up(body.email):
        await signup_networks.count_started(Database.get_db(), visitor)
    return await _options_for(new, webauthn)


async def _send_code(new: User, codes: EmailCodes, visitor: str | None) -> CodeSentResponse:
    """The same for every address, so that nobody learns here who has an account:
    that is said once the code shows that the address is theirs."""
    # Another code while the first waits is the same sign-up, as above. One that
    # did not go has started nothing.
    waits = await codes.sign_up_waits(new.email)
    with code_refusals():
        ticket = await codes.send(
            CodeFor("sign_up", new.email, new.id or "", display_name=new.display_name), visitor
        )
    if not waits:
        await signup_networks.count_started(Database.get_db(), visitor)
    return CodeSentResponse(ticket=ticket, resend_in_seconds=RESEND_IN_SECONDS)


@router.post("/register/code", response_model=CodeConfirmedResponse)
@limiter.limit("10/minute")
async def confirm_sign_up(
    request: Request,
    body: SignUpCodeRequest,
    user_repo: UserRepoDep,
    codes: EmailCodesDep,
) -> CodeConfirmedResponse:
    """The code. Once it was right, `/register/options` has what comes next. The same
    one again answers again, since an answer may be lost; each time costs a try."""
    await platform_controls.refuse_if_signups_closed(Database.get_db())
    if codes is None:
        raise code_expired()
    with code_refusals():
        proved = await codes.check_sign_up(body.ticket, body.code)
    await _refuse_if_there(proved, user_repo)
    return CodeConfirmedResponse()


@router.post("/register/options", response_model=RegisterStartResponse)
@limiter.limit("10/minute")
async def sign_up_options(
    request: Request,
    body: SignUpOptionsRequest,
    user_repo: UserRepoDep,
    webauthn: WebAuthnDep,
    codes: EmailCodesDep,
) -> RegisterStartResponse:
    """The options to make a passkey with, once the code was right: new ones for
    each, right before the device is asked.

    The account's id is the same each time, so that one account comes of it, and so
    the device replaces a passkey it made for this sign-up before. That is why they
    are asked for last: once the account is there, this refuses, and its passkey
    stays on the device."""
    await platform_controls.refuse_if_signups_closed(Database.get_db())
    if codes is None:
        raise code_expired()
    with code_refusals():
        proved = await codes.proved_sign_up(body.ticket)
    await _refuse_if_there(proved, user_repo)
    new = User(
        id=proved.user_id, email=proved.typed or proved.address, display_name=proved.display_name
    )
    return await _options_for(new, webauthn, proved.proved_at)


async def _refuse_if_there(proved: EmailCode, user_repo: UserRepository) -> None:
    if await user_repo.get_by_id(proved.user_id):
        raise _sign_up_done()
    if await user_repo.get_by_proved_address(proved.address):
        raise address_on_account()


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
    sign-up nobody finished; a passkey without its account signs nobody in.

    An address shown to be theirs by a code goes on the account as proved, and the
    index on those lets one account have it. Without a code, whether it is taken is
    read again here, since the five minutes since the start are long enough for
    somebody else to have finished; two that finish at the same moment each get an
    account of their own, which share a label and nothing else.
    """
    visitor = request.client.host if request.client else None
    try:
        started = await webauthn.take_registration(body.credential)
        # A sign-up's challenge always carries both.
        assert started.user_id is not None
        assert started.email is not None
        # The pause, and the slow-down for everyone once more: it counts accounts,
        # and a start makes none. The visitor's own network is held at the start,
        # where it is counted; here it would be refused against its own start. Not
        # for the second passkey of a sign-up (below), which makes no account.
        if not (started.proved_at and await user_repo.get_by_id(started.user_id)):
            await platform_controls.refuse_if_signups_closed(Database.get_db())
        if started.proved_at is None and await _is_taken(started.email, user_repo, webauthn):
            raise _email_taken()
        passkey = await webauthn.check_new_passkey(body.credential, started)
        credential_id = await webauthn.save_passkey(started.user_id, passkey, body.device_name)
        try:
            await user_repo.create(_made_by(started))
        except DuplicateKeyError as e:
            if await user_repo.get_by_id(started.user_id):
                # Two passkeys for one sign-up, asked for at the same moment. This
                # one stays: the device may have put it in the place of the first.
                raise _sign_up_done() from e
            await webauthn.take_back(credential_id, started.user_id)
            # Else an API from before 2026-12-16 that starts beside this one: it
            # builds its unique index on the address again, until the next start here.
            taken = (e.details or {}).get("keyPattern") or {}
            raise (address_on_account() if "emails.address" in taken else _email_taken()) from e
    except ValueError as e:
        logger.warning("Registration verification failed: %s", e)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    await signup_networks.count_completed(Database.get_db(), visitor)
    return RegistrationVerifyResponse(
        verified=True, token=_session_manager.create_session_token(started.user_id)
    )


def _made_by(started: PasskeyChallenge) -> User:
    email = started.email or ""
    proved = (
        [ProvedAddress(address=normal_form(email), proved_at=started.proved_at)]
        if started.proved_at
        else []
    )
    return User(id=started.user_id, email=email, display_name=started.display_name, emails=proved)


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
