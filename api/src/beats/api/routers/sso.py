"""Single sign-on through OpenID Connect — the second front door.

Public, like the rest of `/api/auth`. Three steps, the same for every provider:

1. `POST /{provider}/start` keeps a fresh state, nonce and PKCE verifier
   server-side and answers with the provider's authorization URL. The web app
   keeps the state too (sessionStorage), then sends the browser there.
2. The provider sends the browser back to the web app's `/auth/callback`
   (`OIDC_REDIRECT_URI`), or to `/auth/callback/<id>` where it has one of its own,
   with a code and the state.
3. The web app checks the state is the one it sent — a callback this browser
   didn't start is refused there, which stops anyone signing a victim into
   the attacker's account with a link — and posts both to `POST /complete`.
   That takes the flow (once), redeems the code, and signs in. A flow a
   signed-in person started links the identity instead (`account.py`), or
   confirms that it's them (`ways_in.py`).

The code is redeemed here rather than at the API's own URL so one setup works
whether the web app and the API share an origin (the self-hosted stack) or not
(lifepete.com, where nothing the API sets in the browser would reach the web
app).

From the token on, nothing else in the API knows which door was used.
"""

import hashlib
import logging
import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from beats import platform_controls
from beats.api.fresh_sign_in import require_live_session
from beats.api.notices import NoticesDep
from beats.api.routers.auth import (
    UserRepoDep,
    limiter,
    refuse_suspended,
    renewed_session,
)
from beats.api.second_factor import (
    SecondFactorDep,
    SecondStep,
    act_on,
    second_factor_required,
    signed_in,
)
from beats.api.ways_in import RegistryDep, WayInActResponse, WaysInDep
from beats.auth import signup_networks
from beats.auth.oidc import (
    OIDCProvider,
    OIDCRegistry,
    OIDCRejected,
    OIDCUnavailable,
    new_pkce_pair,
)
from beats.auth.sso_accounts import (
    SSOAccountError,
    SSOAccountService,
    SSOAlreadyLinked,
    SSOProviderLinked,
    SSOSignupClosed,
)
from beats.domain.models import SSOFlow, WayInAct
from beats.infrastructure.database import Database
from beats.infrastructure.repositories import (
    MongoSSOFlowRepository,
    SSOFlowRepository,
)
from beats.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth/sso", tags=["sso"])


def get_sso_flows() -> SSOFlowRepository:
    return MongoSSOFlowRepository(Database.get_db().sso_flows)


def get_sso_accounts(user_repo: UserRepoDep, ways_in: WaysInDep) -> SSOAccountService:
    return SSOAccountService(user_repo, ways_in)


SSOFlowsDep = Annotated[SSOFlowRepository, Depends(get_sso_flows)]
SSOAccountsDep = Annotated[SSOAccountService, Depends(get_sso_accounts)]


class SSOProviderInfo(BaseModel):
    id: str
    name: str


class SSOProvidersResponse(BaseModel):
    providers: list[SSOProviderInfo]


class SSOStartRequest(BaseModel):
    # Whether this web app has `/auth/callback/<id>`: one from before doesn't, and
    # says nothing.
    own_callback: bool = False


class SSOStartResponse(BaseModel):
    # Where to send the browser.
    authorize_url: str
    # Echoed back by the provider. The web app keeps it to check that the
    # callback it receives is one it started.
    state: str


class SSOCameBack(BaseModel):
    """How the browser came back, as the web app reads it off the address."""

    # The provider its callback is named for. None on the one they share.
    provider: str | None = Field(default=None, max_length=32)
    iss: str | None = Field(default=None, max_length=2048)


class SSOCompleteRequest(BaseModel):
    code: str = Field(min_length=1, max_length=4096)
    state: str = Field(min_length=1, max_length=512)
    # A web app from before this doesn't say.
    came_back: SSOCameBack | None = None
    # Whether whoever asks knows what to do with `second_factor`: a web app from
    # before there was any would find no session and not say why.
    can_second_factor: bool = False


class SSOCompleteResponse(BaseModel):
    intent: Literal["sign_in", "link", "confirm"]
    provider: str
    # A beats session token, for a sign-in and for one renewed by a
    # confirmation. None for a sign-in with a step to go (`second_factor`), and
    # where the session that started it is still the one in use: after a link, and
    # after a confirmation that was for something.
    token: str | None = None
    # For a sign-in to an account with an authenticator app: what is left to do.
    second_factor: SecondStep | None = None
    # What that something came to.
    done: WayInActResponse | None = None
    # True when this sign-in created the account.
    created: bool = False


def _state_hash(state: str) -> str:
    return hashlib.sha256(state.encode()).hexdigest()


def sso_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def provider_or_404(registry: OIDCRegistry, provider_id: str) -> OIDCProvider:
    provider = registry.get(provider_id)
    if provider is None:
        raise sso_error(
            status.HTTP_404_NOT_FOUND,
            "SSO_UNKNOWN_PROVIDER",
            f"No sign-in provider called {provider_id!r} is set up here.",
        )
    return provider


def unavailable(provider: OIDCProvider, e: OIDCUnavailable) -> HTTPException:
    logger.warning("SSO provider unavailable: %s", e)
    return sso_error(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "SSO_UNAVAILABLE",
        f"{provider.name} can't be reached right now. Try again shortly.",
    )


def provider_renews_nothing() -> HTTPException:
    """With the authenticator app on. A click on an open session at the provider shows
    only the first step, and what a recent sign-in allows lasts longer than that."""
    return second_factor_required(
        "Confirm it's you with a passkey or with a code from your authenticator app."
    )


def _callback(provider: OIDCProvider, own: bool) -> str:
    return provider.config.redirect_uri if own else settings.oidc_redirect_uri


async def start_flow(
    provider: OIDCProvider,
    flows: SSOFlowRepository,
    intent: Literal["sign_in", "link", "confirm"],
    user_id: str | None = None,
    session_id: str | None = None,
    act: WayInAct | None = None,
    own_callback: bool = False,
) -> SSOStartResponse:
    """Keep a new flow and return where to send the browser. `own_callback` is
    whether the web app has one for each provider."""
    own = own_callback and bool(provider.config.redirect_uri)
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier, challenge = new_pkce_pair()
    try:
        url = await provider.authorization_url(
            redirect_uri=_callback(provider, own),
            state=state,
            nonce=nonce,
            code_challenge=challenge,
        )
    except OIDCUnavailable as e:
        raise unavailable(provider, e) from e
    await flows.create(
        SSOFlow(
            state_hash=_state_hash(state),
            provider=provider.id,
            nonce=nonce,
            code_verifier=verifier,
            intent=intent,
            user_id=user_id,
            session_id=session_id,
            act=act,
            own_callback=own,
        )
    )
    return SSOStartResponse(authorize_url=url, state=state)


async def _signups_closed(visitor: str | None) -> bool:
    """Whether the operator has paused or slowed sign-ups (docs/backoffice.md
    § Controls), for everyone or for this visitor's network. Asked before the
    exchange's outcome is known, and applied only on the branch that would
    create an account — never a sign-in.

    The whole check, slow-downs included, because for a provider the
    sign-up starts and finishes in one step: nothing has counted this
    visitor yet, so the ceiling cannot refuse them against their own start
    (the reason `/register/verify` leaves the network's out)."""
    try:
        await platform_controls.refuse_if_signups_closed(
            Database.get_db(), signup_networks.key_for(visitor)
        )
    except platform_controls.SignupsPaused:
        return True
    return False


@router.get("/providers", response_model=SSOProvidersResponse)
async def list_providers(registry: RegistryDep) -> SSOProvidersResponse:
    """The providers people can sign in with here, in configured order.

    Always 200: the login screen asks on every load, and an instance with
    none configured answers with an empty list.
    """
    return SSOProvidersResponse(
        providers=[SSOProviderInfo(id=p.id, name=p.name) for p in registry.all()]
    )


@router.post("/{provider_id}/start", response_model=SSOStartResponse)
@limiter.limit("10/minute")
async def start_sign_in(
    request: Request,
    provider_id: str,
    registry: RegistryDep,
    flows: SSOFlowsDep,
    body: SSOStartRequest | None = None,
) -> SSOStartResponse:
    """Begin signing in through a provider."""
    provider = provider_or_404(registry, provider_id)
    own_callback = body is not None and body.own_callback
    return await start_flow(provider, flows, "sign_in", own_callback=own_callback)


@router.post("/complete", response_model=SSOCompleteResponse)
@limiter.limit("10/minute")
async def complete(
    request: Request,
    body: SSOCompleteRequest,
    registry: RegistryDep,
    flows: SSOFlowsDep,
    accounts: SSOAccountsDep,
    ways: WaysInDep,
    second_factor: SecondFactorDep,
    notices: NoticesDep,
) -> SSOCompleteResponse:
    """Finish what was started, with the code the provider sent back."""
    flow = await flows.take(_state_hash(body.state))
    if flow is None:
        raise sso_error(
            status.HTTP_400_BAD_REQUEST,
            "SSO_FLOW_EXPIRED",
            "This sign-in has expired or was already used. Start again.",
        )

    # A link must finish in the sign-in that started it, which had to be a
    # recent one: the account alone would let an old session finish it. And a
    # confirmation is of the person in that session. The flow is already spent,
    # so a mismatch can't be retried with another token.
    asking = tuple(getattr(request.state, name, None) for name in ("user_id", "session_id"))
    if flow.intent != "sign_in" and asking != (flow.user_id, flow.session_id):
        raise sso_error(
            status.HTTP_403_FORBIDDEN,
            "SSO_SESSION_MISMATCH",
            "Finish this in the same signed-in session that started it.",
        )

    provider = provider_or_404(registry, flow.provider)
    try:
        # Before the code goes anywhere: it may be another provider's.
        came = body.came_back
        if (came.provider if came else None) != (provider.id if flow.own_callback else None):
            raise OIDCRejected(f"{provider.id}: the browser came back to another callback")
        if came:
            await provider.check_issuer(came.iss)
        identity = await provider.redeem(
            code=body.code,
            code_verifier=flow.code_verifier,
            redirect_uri=_callback(provider, flow.own_callback),
            nonce=flow.nonce,
        )
    except OIDCRejected as e:
        logger.info("SSO sign-in rejected: %s", e)
        # Never a 401: to somebody signed in the app would end a session that is
        # still good, and it takes one for a session that ended in any case.
        raise sso_error(
            status.HTTP_400_BAD_REQUEST,
            "SSO_REJECTED",
            f"{provider.name} didn't confirm this sign-in. Start again.",
        ) from e
    except OIDCUnavailable as e:
        raise unavailable(provider, e) from e

    if flow.intent == "link":
        assert flow.user_id is not None  # checked against the session above
        await require_live_session(request, flow.user_id)
        try:
            _, added = await accounts.link(flow.user_id, identity)
        except SSOAlreadyLinked as e:
            raise sso_error(status.HTTP_409_CONFLICT, "SSO_ALREADY_LINKED", str(e)) from e
        except SSOProviderLinked as e:
            raise sso_error(status.HTTP_409_CONFLICT, "SSO_PROVIDER_LINKED", str(e)) from e
        except SSOAccountError as e:
            raise sso_error(status.HTTP_400_BAD_REQUEST, "SSO_LINK_FAILED", str(e)) from e
        if added and notices:
            await notices.tell(flow.user_id, "sign_in_linked")
        return SSOCompleteResponse(intent="link", provider=provider.id)

    if flow.intent == "confirm":
        assert flow.user_id is not None  # checked against the session above
        theirs = (identity.issuer, identity.subject)
        by = next((w for w in await ways.of(flow.user_id) if w.identity == theirs), None)
        if by is None:
            raise sso_error(
                status.HTTP_403_FORBIDDEN,
                "SSO_NOT_YOURS",
                f"That {provider.name} account isn't linked to this one. Choose the one that is.",
            )
        await require_live_session(request, flow.user_id)
        if flow.act is not None:
            done = await act_on(ways, second_factor, notices, flow.user_id, flow.act, by)
            return SSOCompleteResponse(intent="confirm", provider=provider.id, done=done)
        if await second_factor.of(flow.user_id):
            # Turned on since this was started.
            raise provider_renews_nothing()
        token = renewed_session(request, flow.user_id)
        return SSOCompleteResponse(intent="confirm", provider=provider.id, token=token)

    visitor = request.client.host if request.client else None
    try:
        user, created = await accounts.sign_in(
            identity,
            allow_signup=provider.allow_signup,
            signups_paused=await _signups_closed(visitor),
        )
    except SSOSignupClosed as e:
        raise sso_error(status.HTTP_403_FORBIDDEN, "SSO_SIGNUP_CLOSED", str(e)) from e

    # After the exchange, like the passkey doors: only someone the provider
    # vouched for learns that the account is suspended.
    user_id = user.id or ""
    refuse_suspended(user, with_id=not await second_factor.is_on(user_id))
    if created:
        # Started and finished at once: counted as both, so an account a
        # provider creates counts against its network's slow-down — which
        # reads `started` — as a passkey's start does.
        await signup_networks.count_started(Database.get_db(), visitor)
        await signup_networks.count_completed(Database.get_db(), visitor)

    theirs = (identity.issuer, identity.subject)
    token, step = await signed_in(
        second_factor, ways, user_id, lambda way: way.identity == theirs, body.can_second_factor
    )
    # Neither the provider nor the person. PRIVACY.md promises that nothing
    # downstream records which door was used, and a line naming both on
    # every sign-in was exactly such a record — Cloud Logging keeps 30 days
    # of it, and #342 gates an organisation behind SSO on this promise
    # holding. What is left still says the exchange works, and `created`
    # still catches a provider left with `allow_signup` on by mistake.
    #
    # The link, unlink and account-creation lines in `auth/sso_accounts.py`
    # stay: they fire on account-lifecycle acts rather than sign-ins, and
    # name only what `identities[]` stores on the account permanently.
    logger.info("SSO sign-in completed (new account: %s)", created)
    return SSOCompleteResponse(
        intent="sign_in", provider=provider.id, token=token, second_factor=step, created=created
    )
