"""The authenticator app (docs/account-controls.md § The authenticator app).

`/auth/second-factor` is the second step of a sign-in, and public: the ticket its
first step gave is what it goes by. The rest is behind a session.

What turns the app off, or makes new recovery codes, takes a code there and then and
not only a recent sign-in, which a passkey newer than the app gives too: that one has
to wait seven days (`beats/domain/second_factor.py`).
"""

import logging
from datetime import datetime

from fastapi import APIRouter, Request, status
from pydantic import BaseModel, Field

from beats.api.dependencies import CurrentUserId
from beats.api.fresh_sign_in import require_fresh_sign_in, require_live_session
from beats.api.notices import NoticesDep
from beats.api.rate_limits import session_key
from beats.api.routers.auth import UserRepoDep, limiter, renewed_session
from beats.api.second_factor import (
    SecondFactorDep,
    act_on,
    may_be_offered,
    not_offered,
    past_first_step,
    second_factor_refusals,
    session_after,
)
from beats.api.ways_in import WaysInDep
from beats.auth import account_access
from beats.brand import APP_NAME
from beats.domain.accounts import AccountService
from beats.domain.addresses import is_invented
from beats.domain.models import User, WayInAct

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["second-factor"])


class CodeRequest(BaseModel):
    # From the app, or a recovery code, as the person typed it.
    code: str = Field(min_length=1, max_length=64)


class TicketRequest(BaseModel):
    ticket: str = Field(min_length=1, max_length=128)


class SecondStepRequest(CodeRequest, TicketRequest):
    pass


class SessionResponse(BaseModel):
    token: str


class GoesOffResponse(BaseModel):
    # None where it is off already.
    goes_at: datetime | None


class SetupResponse(BaseModel):
    # For the app: as text, and as the address behind the QR code.
    secret: str
    uri: str
    # Goes back with the app's first code. Nothing is kept until then.
    setup: str


class TurnOnRequest(CodeRequest):
    setup: str = Field(min_length=1, max_length=1024)


class RecoveryCodesResponse(BaseModel):
    """Shown once: only their hashes are kept."""

    recovery_codes: list[str]


class TurnedOnResponse(RecoveryCodesResponse):
    # Every other sign-in was ended, so this one goes on with a new token.
    token: str


# -------- signing in --------


@router.post("/auth/second-factor", response_model=SessionResponse)
@limiter.limit("10/minute")
async def second_step(
    request: Request, body: SecondStepRequest, ways: WaysInDep, second_factor: SecondFactorDep
) -> SessionResponse:
    """Finish a sign-in with a code from the app, or a recovery code."""
    waiting, _ = await past_first_step(second_factor, ways, body.ticket)
    with second_factor_refusals(waiting.tries_left):
        await second_factor.finish(waiting, body.code)
    # Nobody's name, nor which door: the line in `sso.py` says why.
    logger.info("Second step completed")
    return SessionResponse(token=session_after(waiting))


@router.post("/auth/second-factor/turn-off", response_model=GoesOffResponse)
@limiter.limit("10/minute")
async def turn_off_signing_in(
    request: Request,
    body: TicketRequest,
    ways: WaysInDep,
    second_factor: SecondFactorDep,
    notices: NoticesDep,
) -> GoesOffResponse:
    """For somebody who has no code: turn the app off with the way in they came by, at
    once in its first week if that one is older, else in seven days. It signs nobody
    in. Once the app is off, signing in again does."""
    waiting, by = await past_first_step(second_factor, ways, body.ticket)
    act = WayInAct(act="remove", kind="second_factor", id="app")
    done = await act_on(ways, second_factor, notices, waiting.user_id, act, by, signing_in=True)
    return GoesOffResponse(goes_at=done.goes_at)


# -------- from inside --------


@router.post("/account/reauth/code", response_model=SessionResponse)
@limiter.limit("5/minute", key_func=session_key)
async def reauth_with_code(
    request: Request, body: CodeRequest, user_id: CurrentUserId, second_factor: SecondFactorDep
) -> SessionResponse:
    """Renew the sign-in with a code, as `/reauth/verify` does with a passkey."""
    await require_live_session(request, user_id)
    with second_factor_refusals():
        await second_factor.confirm(user_id, request.state.session_id, body.code)
    # Again, since a mail may have gone out: one ended meanwhile would come back to life.
    await require_live_session(request, user_id)
    return SessionResponse(token=renewed_session(request, user_id))


@router.post("/account/second-factor/start", response_model=SetupResponse)
@limiter.limit("5/minute", key_func=session_key)
async def start_turning_on(
    request: Request,
    user_id: CurrentUserId,
    ways: WaysInDep,
    second_factor: SecondFactorDep,
    users: UserRepoDep,
) -> SetupResponse:
    """A new secret for an authenticator app. It is on once a code of it comes back,
    in the same sign-in and within ten minutes."""
    await require_fresh_sign_in(request, user_id, "turn on an authenticator app")
    if not may_be_offered(second_factor, await ways.of(user_id)):
        raise not_offered()
    with second_factor_refusals():
        await second_factor.may_be_set_up(user_id)
    user = await users.get_by_id(user_id)
    setup = second_factor.set_up(user_id, request.state.session_id, _named(user))
    return SetupResponse(secret=setup.secret, uri=setup.uri, setup=setup.sealed)


@router.post("/account/second-factor/turn-on", response_model=TurnedOnResponse)
@limiter.limit("5/minute", key_func=session_key)
async def turn_on(
    request: Request,
    body: TurnOnRequest,
    user_id: CurrentUserId,
    ways: WaysInDep,
    second_factor: SecondFactorDep,
    users: UserRepoDep,
    notices: NoticesDep,
) -> TurnedOnResponse:
    """Turn it on with its first code, and end every other sign-in: one that somebody
    has already made is asked for no code. Assistants stay connected."""
    await require_live_session(request, user_id)
    if not may_be_offered(second_factor, await ways.of(user_id)):
        raise not_offered()

    async def end_sign_ins() -> None:
        await AccountService(users).sign_out_everywhere(user_id, keep_assistants=True)
        account_access.forget(user_id)

    with second_factor_refusals():
        codes = await second_factor.turn_on(
            user_id, request.state.session_id, body.setup, body.code, end_sign_ins
        )
    token = renewed_session(request, user_id)
    if notices:
        await notices.tell(user_id, "second_factor_on")
    return TurnedOnResponse(recovery_codes=list(codes), token=token)


@router.post("/account/second-factor/recovery-codes", response_model=RecoveryCodesResponse)
@limiter.limit("5/minute", key_func=session_key)
async def new_recovery_codes(
    request: Request, body: CodeRequest, user_id: CurrentUserId, second_factor: SecondFactorDep
) -> RecoveryCodesResponse:
    """Ten new recovery codes, the old ones gone, for a code."""
    await require_live_session(request, user_id)
    with second_factor_refusals():
        codes = await second_factor.new_recovery_codes(user_id, request.state.session_id, body.code)
    return RecoveryCodesResponse(recovery_codes=list(codes))


@router.post("/account/second-factor/turn-off", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("5/minute", key_func=session_key)
async def turn_off(
    request: Request, body: CodeRequest, user_id: CurrentUserId, second_factor: SecondFactorDep
) -> None:
    """Turn it off at once, with a code. A passkey or a provider does it through
    `/ways-in` and `/reauth/provider/{id}`."""
    await require_live_session(request, user_id)
    with second_factor_refusals():
        await second_factor.turn_off(user_id, request.state.session_id, body.code)


@router.post("/account/second-factor/keep", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("5/minute", key_func=session_key)
async def keep(
    request: Request, body: CodeRequest, user_id: CurrentUserId, second_factor: SecondFactorDep
) -> None:
    """Call off its removal, with a code or a recovery code."""
    await require_live_session(request, user_id)
    with second_factor_refusals():
        await second_factor.keep(user_id, request.state.session_id, body.code)


def _named(user: User | None) -> str:
    """What the app lists the account as, under the product's name."""
    if user is None:
        return APP_NAME
    if not is_invented(user.email):
        return user.email
    at_provider = next((one.email for one in user.identities if one.email), None)
    return at_provider or user.display_name or APP_NAME
