"""Account router for authenticated user endpoints (profile, credentials, session)."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from beats.api.dependencies import CurrentUserId, McpTokenRepoDep
from beats.api.fresh_sign_in import require_fresh_sign_in, require_live_session
from beats.api.mail import MailDep
from beats.api.notices import NoticesDep
from beats.api.rate_limits import account_key
from beats.api.routers.auth import UserRepoDep, WebAuthnDep, _session_manager, limiter
from beats.api.routers.sso import (
    SSOFlowsDep,
    SSOStartRequest,
    SSOStartResponse,
    provider_or_404,
    start_flow,
)
from beats.api.second_factor import SecondFactorDep, SecondFactorInfo, second_factor_info
from beats.api.ways_in import RegistryDep, WaysInDep
from beats.auth import account_access
from beats.auth.oidc import OIDCRegistry
from beats.auth.session import session_id_of
from beats.domain.accounts import AccountService
from beats.domain.addresses import is_invented, normal_form
from beats.domain.models import User
from beats.domain.ways_in import WayIn, WayKind, goes_at, left_without
from beats.infrastructure.addresses import MongoAddresses
from beats.infrastructure.database import Database

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/account", tags=["account"])


class LinkedIdentityInfo(BaseModel):
    """An identity at a provider that signs into this account."""

    provider: str
    # The provider's display name, or its id once it is no longer configured.
    provider_name: str
    name: str | None
    email: str | None
    linked_at: str
    # False once its provider is no longer configured. Read by web apps from
    # before `ways_in`, which says the same.
    signs_in: bool


class WayInRef(BaseModel):
    kind: WayKind
    # The passkey's id, the provider's, or the address in its normal form.
    id: str


class WayInInfo(WayInRef):
    """A passkey, a linked identity or an address that signs in, and what may be done
    about it. The web app goes by this and works none of it out
    (`beats/domain/ways_in.py`)."""

    # What the passkey is called, the address or name at the provider, or the address.
    name: str | None
    # A linked identity's: what its provider is called.
    provider_name: str | None
    added_at: datetime
    # Whether it signs the person in, and whether it can confirm that it's them.
    signs_in: bool
    confirms: bool
    # Nothing else would be left without it, so it can't be removed.
    only: bool
    # What the account has to remove it with at once: with the others it goes in
    # seven days.
    goes_now_with: list[WayInRef]
    # When it goes, if that has been asked for.
    goes_at: datetime | None


class AddressInfo(BaseModel):
    """An address of the account's. One that nobody has proved is there only as the
    main one, and never one that was invented, which is nobody's."""

    address: str
    main: bool
    proved_at: datetime | None
    signs_in_since: datetime | None


class UserResponse(BaseModel):
    email: str
    display_name: str | None
    # Whether an address can be proved here, which takes a mail.
    sends_mail: bool
    # The main one first, then in the order they were proved.
    addresses: list[AddressInfo]
    identities: list[LinkedIdentityInfo]
    ways_in: list[WayInInfo]
    second_factor: SecondFactorInfo
    # True when a provider created this account.
    sso_provisioned: bool


class RefreshResponse(BaseModel):
    token: str


def _addresses(user: User) -> list[AddressInfo]:
    main = normal_form(user.email)
    proved = [
        AddressInfo(
            # As the person wrote it, where that is what they know it by.
            address=user.email if one.address == main else one.address,
            main=one.address == main,
            proved_at=one.proved_at,
            signs_in_since=one.signs_in_since,
        )
        for one in user.emails
    ]
    if not any(one.main for one in proved) and not is_invented(user.email):
        proved.append(
            AddressInfo(address=user.email, main=True, proved_at=None, signs_in_since=None)
        )
    return sorted(proved, key=lambda one: not one.main)


def _user_response(
    user: User,
    ways: list[WayIn],
    registry: OIDCRegistry,
    second_factor: SecondFactorInfo,
    sends_mail: bool,
) -> UserResponse:
    """Render a user for the API, with the ways into the account."""
    now = datetime.now(UTC)
    return UserResponse(
        email=user.email,
        display_name=user.display_name,
        sends_mail=sends_mail,
        addresses=_addresses(user),
        identities=[
            LinkedIdentityInfo(
                provider=i.provider,
                provider_name=registry.name_of(i.provider),
                name=i.name,
                email=i.email,
                linked_at=i.linked_at.isoformat(),
                signs_in=registry.get(i.provider) is not None,
            )
            for i in user.identities
        ],
        ways_in=[
            WayInInfo(
                kind=way.kind,
                id=way.id,
                name=way.name,
                provider_name=registry.name_of(way.id) if way.kind == "provider" else None,
                added_at=way.added_at,
                signs_in=way.works,
                confirms=way.confirms,
                only=not left_without(ways, way),
                goes_now_with=[
                    WayInRef(kind=w.kind, id=w.id)
                    for w in ways
                    if w.confirms and goes_at(way, w, now) <= now
                ],
                goes_at=way.going.at if way.going else None,
            )
            for way in ways
        ],
        second_factor=second_factor,
        sso_provisioned=user.sso_provisioned,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("10/minute")
async def logout(request: Request, user_id: CurrentUserId) -> None:
    """End the current sign-in: this token, and every token refreshed from
    the same sign-in, on every instance (docs/account-controls.md § Logout).
    The account's other sign-ins are untouched."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return
    token = auth_header[7:]
    payload = _session_manager.validate_session_token(token)
    # At once on this instance; through the account on every other one.
    _session_manager.revoke_token(token)
    if payload is None:
        return
    await _end_sign_in(user_id, session_id_of(payload))


async def _end_sign_in(user_id: str, session_id: str) -> None:
    """Have every instance refuse this sign-in's tokens."""
    # The last token this sign-in could hold was refreshed no later than an
    # instance's cached account entry is stale. It may be one that stays signed in,
    # whatever the one in hand is. To the end of that day (UTC), so that the entry
    # doesn't say at what time somebody stopped working.
    last = datetime.now(UTC) + timedelta(
        seconds=_session_manager.longest_ttl + account_access.TTL_SECONDS
    )
    until = (last + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    await account_access.end_session(Database.get_db(), user_id, session_id, until)


class SignOutEverywhereRequest(BaseModel):
    # Leave the account's assistant tokens working. Off unless the person
    # ticks it: a sign-out everywhere is usually the answer to a lost device
    # or a borrowed session, and a token minted by one would be among them.
    keep_assistants: bool = False


class SignOutEverywhereResponse(BaseModel):
    assistant_tokens_revoked: int


@router.post("/sign-out-everywhere", response_model=SignOutEverywhereResponse)
@limiter.limit("5/minute", key_func=account_key)
async def sign_out_everywhere(
    request: Request,
    body: SignOutEverywhereRequest,
    user_id: CurrentUserId,
    user_repo: UserRepoDep,
    tokens: McpTokenRepoDep,
) -> SignOutEverywhereResponse:
    """End every sign-in of this account, this one included, and revoke
    every assistant token unless `keep_assistants` (docs/account-controls.md
    § Sign-out everywhere, and auth_time; the operator's command does the
    same, always with the tokens). Paired devices stay paired.

    The cut on the account ends both; the tokens it ends are also deleted
    here, so they stop at once on every instance and leave the Settings list.
    The sessions stop at once on this instance, whose cached account entry is
    dropped here; another instance reads the new cut when its entry expires,
    within `account_access.TTL_SECONDS`, the same bound every sign-out
    everywhere has had.
    """
    await AccountService(user_repo).sign_out_everywhere(
        user_id, keep_assistants=body.keep_assistants
    )
    account_access.forget(user_id)
    revoked = 0 if body.keep_assistants else await tokens.delete_for_user(user_id)
    # The cut is compared in whole seconds, so a sign-in in the same second
    # as it would pass; the caller's own token at least ends here outright.
    _session_manager.revoke_token(request.headers.get("Authorization", "")[7:])
    return SignOutEverywhereResponse(assistant_tokens_revoked=revoked)


@router.post("/refresh", response_model=RefreshResponse)
@limiter.limit("10/minute")
async def refresh_token(request: Request) -> RefreshResponse:
    """Exchange a valid session token for a new one."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token required",
        )
    token = auth_header[7:]

    new_token = _session_manager.refresh_token(token)
    if new_token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    return RefreshResponse(token=new_token)


class StaySignedInRequest(BaseModel):
    stay: bool


@router.post("/stay-signed-in", response_model=RefreshResponse)
@limiter.limit("10/minute", key_func=account_key)
async def stay_signed_in(
    request: Request, body: StaySignedInRequest, user_id: CurrentUserId
) -> RefreshResponse:
    """Stay signed in on this browser until 30 days go by without it, or no longer.
    Answers the token that takes the place of the one presented (docs/account-controls.md
    § Staying signed in). Every door signs in for an hour, and this is asked for
    afterwards, with the sign-in still fresh."""
    if not body.stay:
        # A sign-in of its own: what lives for 30 days ends with the one before, on
        # every instance, where a replaced token ends on this one alone.
        await _end_sign_in(user_id, request.state.session_id)
        return RefreshResponse(
            token=_session_manager.create_session_token(user_id, auth_time=request.state.auth_time)
        )
    await require_fresh_sign_in(request, user_id, "stay signed in here")
    token = _session_manager.refresh_token(request.headers.get("Authorization", "")[7:], stays=True)
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    return RefreshResponse(token=token)


@router.get("/me", response_model=UserResponse)
async def get_current_user(
    user_id: CurrentUserId,
    user_repo: UserRepoDep,
    ways: WaysInDep,
    second_factor: SecondFactorDep,
    registry: RegistryDep,
    mail: MailDep,
) -> UserResponse:
    """Get the currently authenticated user's info."""
    # First: one whose removal is due goes as they are read.
    ways_in = await ways.of(user_id)
    app = await second_factor.of(user_id)
    user = await user_repo.get_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    info = second_factor_info(second_factor, app, ways_in)
    return _user_response(user, ways_in, registry, info, sends_mail=mail is not None)


class NameRequest(BaseModel):
    """What the person is called, to an organisation they are in and on a month they
    print. Nothing in it takes the name away, and the address stands there again."""

    display_name: str = Field(max_length=100)


@router.put("/name", status_code=status.HTTP_204_NO_CONTENT)
async def set_name(body: NameRequest, user_id: CurrentUserId) -> None:
    """Set it, also where an organisation the person is in shows it."""
    name = " ".join(body.display_name.split()) or None
    if not await MongoAddresses(Database.get_db()).rename(user_id, name):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")


# Linking identities
#
# Linking requires a signed-in beats session. Somebody who arrives with an identity no
# account knows may link it too, but only once they have signed in to the account they
# say is theirs (`routers/sso_sign_ups.py`). None is ever suggested to them: "we see
# identity X, is this your account?" is the shape that turns a settable attribute into
# account takeover. See `beats.auth.sso_accounts` for the full reasoning.


@router.post("/sso/{provider_id}/link", response_model=SSOStartResponse)
@limiter.limit("10/minute")
async def start_link(
    request: Request,
    provider_id: str,
    user_id: CurrentUserId,
    registry: RegistryDep,
    flows: SSOFlowsDep,
    body: SSOStartRequest | None = None,
) -> SSOStartResponse:
    """Begin linking an identity at a provider to this account.

    Finished by `POST /api/auth/sso/complete`, sent with this same session.
    Refused with 403 REAUTH_REQUIRED unless the session signed in within the
    last ten minutes: a linked identity signs in long after the session ends.
    """
    provider = provider_or_404(registry, provider_id)
    await require_fresh_sign_in(request, user_id, "link an account")
    return await start_flow(
        provider,
        flows,
        "link",
        user_id=user_id,
        session_id=request.state.session_id,
        own_callback=body is not None and body.own_callback,
    )


@router.delete("/sso/{provider_id}", status_code=status.HTTP_204_NO_CONTENT)
@router.delete("/credentials/{credential_id}", status_code=status.HTTP_204_NO_CONTENT)
async def removing_moved(user_id: CurrentUserId) -> None:
    """Where a way in was removed until 2026-12-16, with nothing but a session.
    It takes the person confirming it's them now (`POST /api/account/ways-in`),
    which a web app from before then, still open in a tab, can't ask for."""
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "code": "REAUTH_REQUIRED",
            "message": "Removing this now asks you to confirm it's you. "
            "Reload the page and try again.",
        },
    )


@router.get("/credentials")
async def list_credentials(
    user_id: CurrentUserId,
    webauthn: WebAuthnDep,
    ways: WaysInDep,
) -> list[dict[str, Any]]:
    """List registered credentials for the current user."""
    await ways.of(user_id)  # One whose removal is due goes as they are read.
    return await webauthn.get_credentials_info(user_id)


class AddCredentialStartResponse(BaseModel):
    options: dict[str, Any]


class AddCredentialVerifyRequest(BaseModel):
    credential: dict[str, Any]
    # Bounded, as at sign-up: every name is in the list the person removes a
    # passkey from, and one too long to answer would hide them all.
    device_name: str | None = Field(default=None, max_length=100)


class AddCredentialVerifyResponse(BaseModel):
    verified: bool


# Adding a passkey to an account that already has one. `/api/auth/register/*`
# cannot do this: it answers 409 for an email that already has a credential,
# because there it is the sign-up door and matching an existing account by
# email is how someone else's account would be taken over. Here the account
# is the session's, so there is nothing to match — which is also why the
# ceremony issues no second token. Without this route an account could hold
# exactly one passkey, so a second device was impossible and losing the one
# locked the account out unless an SSO identity was linked (#376).
@router.post("/credentials/start", response_model=AddCredentialStartResponse)
@limiter.limit("5/minute")
async def add_credential_start(
    request: Request,
    user_id: CurrentUserId,
    user_repo: UserRepoDep,
    webauthn: WebAuthnDep,
) -> AddCredentialStartResponse:
    """Start adding a passkey to the signed-in account. Refused with 403
    REAUTH_REQUIRED unless the session signed in within the last ten minutes:
    the passkey signs in long after the session ends, and would pass the
    fresh sign-in every other such route asks for. Only the start is gated: what
    it answers with is good for five minutes, and for this sign-in alone."""
    await require_fresh_sign_in(request, user_id, "add a passkey")
    user = await user_repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    options = await webauthn.get_registration_options(user, session_id=request.state.session_id)
    return AddCredentialStartResponse(options=options)


@router.post("/credentials/verify", response_model=AddCredentialVerifyResponse)
@limiter.limit("5/minute")
async def add_credential_verify(
    request: Request,
    body: AddCredentialVerifyRequest,
    user_id: CurrentUserId,
    user_repo: UserRepoDep,
    webauthn: WebAuthnDep,
    notices: NoticesDep,
) -> AddCredentialVerifyResponse:
    """Store the passkey the signed-in account just created.

    The account is the session's, never the ceremony's, and the ceremony has to
    be one this same sign-in started (`beats.auth.challenges` says why). That
    sign-in may have been ended since, on another instance.
    """
    await require_live_session(request, user_id)
    user = await user_repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    try:
        await webauthn.add_passkey(
            body.credential,
            user,
            session_id=request.state.session_id,
            device_name=body.device_name,
        )
    except ValueError as e:
        logger.warning("Adding a passkey failed: %s", e)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    if notices:
        await notices.tell(user_id, "passkey_added")
    return AddCredentialVerifyResponse(verified=True)
