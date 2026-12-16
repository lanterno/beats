"""Confirming it's you, and removing a way into the account.

A fresh sign-in without signing out, behind the session: by a passkey, in two
calls here, or through a linked identity's provider, which starts here and is
finished by `POST /api/auth/sso/complete`. With the authenticator app on, a provider
renews no sign-in and a code from the app does (`routers/second_factor.py`). The
account is the session's, and only what is on it already can pass.

Asked for before an assistant is let in, a passkey added, an identity linked or a
device paired (`beats/api/fresh_sign_in.py`), it renews the sign-in. Removing a way in and
keeping one that is to go take it there and then, however recent the sign-in is:
what may be removed depends on which way in signs for it
(`beats/domain/ways_in.py`), and the session doesn't know how it was signed in to.
"""

from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel

from beats.api.dependencies import CurrentUserId
from beats.api.fresh_sign_in import require_live_session
from beats.api.notices import NoticesDep
from beats.api.rate_limits import session_key
from beats.api.routers.auth import WebAuthnDep, limiter, renewed_session
from beats.api.routers.sso import (
    SSOFlowsDep,
    SSOStartRequest,
    SSOStartResponse,
    provider_or_404,
    provider_renews_nothing,
    start_flow,
)
from beats.api.second_factor import SecondFactorDep, act_on
from beats.api.ways_in import RegistryDep, WayInActResponse, WaysInDep
from beats.domain.models import WayInAct
from beats.domain.ways_in import WayIn

router = APIRouter(prefix="/api/account", tags=["account"])


class ReauthOptionsResponse(BaseModel):
    options: dict[str, Any]


class ReauthVerifyRequest(BaseModel):
    credential: dict[str, Any]


class ReauthVerifyResponse(BaseModel):
    verified: bool
    token: str


class ReauthThroughProviderRequest(SSOStartRequest):
    # What to do once they are back, for which the confirmation is.
    act: WayInAct | None = None


class WayInActRequest(WayInAct):
    # The passkey's answer to `/reauth/options`.
    credential: dict[str, Any]


@router.post("/reauth/options", response_model=ReauthOptionsResponse)
@limiter.limit("10/minute", key_func=session_key)
async def reauth_options(
    request: Request, user_id: CurrentUserId, webauthn: WebAuthnDep
) -> ReauthOptionsResponse:
    """Options for an assertion by one of the account's own passkeys. 409
    NO_PASSKEY for an account that has none, which confirms through its provider."""
    try:
        options = await webauthn.get_reauthentication_options(user_id, request.state.session_id)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "NO_PASSKEY",
                "message": "This account has no passkey. Sign in again through your provider.",
            },
        ) from e
    return ReauthOptionsResponse(options=options)


async def _confirmed(
    request: Request, user_id: str, webauthn: WebAuthnDep, credential: dict[str, Any]
) -> WayIn:
    """The passkey that answered. A failed check is 400 REAUTH_FAILED, never
    401: the session it was made in is still good."""
    try:
        return await webauthn.verify_reauthentication(
            credential, user_id=user_id, session_id=request.state.session_id
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "REAUTH_FAILED", "message": "That passkey could not sign you in."},
        ) from e


@router.post("/reauth/verify", response_model=ReauthVerifyResponse)
@limiter.limit("5/minute", key_func=session_key)
async def reauth_verify(
    request: Request, body: ReauthVerifyRequest, user_id: CurrentUserId, webauthn: WebAuthnDep
) -> ReauthVerifyResponse:
    """Check the assertion and answer a session token for the same account
    and the same sign-in, signed in now; the token presented is revoked, as a
    refresh revokes it. Never for a session ended meanwhile, which would come back
    to life with it."""
    await _confirmed(request, user_id, webauthn, body.credential)
    await require_live_session(request, user_id)
    return ReauthVerifyResponse(verified=True, token=renewed_session(request, user_id))


@router.post("/reauth/provider/{provider_id}", response_model=SSOStartResponse)
@limiter.limit("10/minute", key_func=session_key)
async def reauth_through_provider(
    request: Request,
    provider_id: str,
    body: ReauthThroughProviderRequest,
    user_id: CurrentUserId,
    registry: RegistryDep,
    flows: SSOFlowsDep,
    second_factor: SecondFactorDep,
) -> SSOStartResponse:
    """Begin confirming through a provider. Finished with the same session, by
    an identity the account has already. How hard the provider looks is its own
    matter: one the browser is signed in to may ask for nothing. So where the
    authenticator app is on it renews no sign-in, and signs only for an `act`,
    which goes by how old the identity is."""
    provider = provider_or_404(registry, provider_id)
    if body.act is None and await second_factor.of(user_id):
        raise provider_renews_nothing()
    return await start_flow(
        provider,
        flows,
        "confirm",
        user_id=user_id,
        session_id=request.state.session_id,
        act=body.act,
        own_callback=body.own_callback,
    )


@router.post("/ways-in", response_model=WayInActResponse)
@limiter.limit("5/minute", key_func=session_key)
async def act_on_way_in(
    request: Request,
    body: WayInActRequest,
    user_id: CurrentUserId,
    webauthn: WebAuthnDep,
    ways: WaysInDep,
    second_factor: SecondFactorDep,
    notices: NoticesDep,
) -> WayInActResponse:
    """Remove a way in, or keep one that is to go, signed for with a passkey.

    A removal signed for by one that was added before it is done at once. With
    any other it is done in seven days, and `goes_at` says when. 409 ONLY_WAY_IN
    where nothing else would be left, and MAIL_FAILED where the seven days can't
    begin because the person could not be written to.
    """
    await require_live_session(request, user_id)
    by = await _confirmed(request, user_id, webauthn, body.credential)
    act = WayInAct(act=body.act, kind=body.kind, id=body.id)
    return await act_on(ways, second_factor, notices, user_id, act, by)
