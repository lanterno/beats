"""Account router for authenticated user endpoints (profile, credentials, session)."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from beats.api.dependencies import CurrentUserId, McpTokenRepoDep
from beats.api.fresh_sign_in import require_fresh_sign_in
from beats.api.rate_limits import account_key
from beats.api.routers.auth import UserRepoDep, WebAuthnDep, _session_manager, limiter
from beats.api.routers.sso import (
    RegistryDep,
    SSOAccountsDep,
    SSOFlowsDep,
    SSOStartResponse,
    provider_or_404,
    sso_error,
    start_flow,
)
from beats.auth import account_access
from beats.auth.oidc import OIDCRegistry
from beats.auth.session import session_id_of
from beats.auth.sso_accounts import SSOAccountError, SSOLastCredential, SSONotLinked
from beats.domain.accounts import AccountService
from beats.domain.models import User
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
    # False once its provider is no longer configured: it signs nobody in, so
    # it is no way back into an account that has nothing else.
    signs_in: bool


class UserResponse(BaseModel):
    email: str
    display_name: str | None
    identities: list[LinkedIdentityInfo]
    # True when a provider created this account. Such an account has no
    # passkey until its owner registers one, which is what the unlink guard
    # checks.
    sso_provisioned: bool


class RefreshResponse(BaseModel):
    token: str


def _user_response(user: User, registry: OIDCRegistry) -> UserResponse:
    """Render a user for the API, including the identities linked to it."""
    return UserResponse(
        email=user.email,
        display_name=user.display_name,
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
    # The last token this sign-in could hold was refreshed no later than an
    # instance's cached account entry is stale, and lives a session's TTL.
    until = datetime.now(UTC) + timedelta(
        seconds=_session_manager.session_ttl + account_access.TTL_SECONDS
    )
    await account_access.end_session(Database.get_db(), user_id, session_id_of(payload), until)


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


class ReauthOptionsResponse(BaseModel):
    options: dict[str, Any]


class ReauthVerifyRequest(BaseModel):
    credential: dict[str, Any]


class ReauthVerifyResponse(BaseModel):
    verified: bool
    token: str


# A fresh sign-in without signing out: a passkey assertion behind the
# session, asked for before letting an assistant in, adding a passkey or
# linking an identity (beats/api/fresh_sign_in.py).
# `/credentials/*` registers a passkey and proves nothing about the person at
# the keyboard; this asserts one. The account is the session's and only its
# own passkeys can pass. An account with no passkey signs in again through
# its provider instead, which already gives a fresh sign-in.


@router.post("/reauth/options", response_model=ReauthOptionsResponse)
@limiter.limit("10/minute", key_func=account_key)
async def reauth_options(
    request: Request, user_id: CurrentUserId, webauthn: WebAuthnDep
) -> ReauthOptionsResponse:
    """Options for an assertion by one of the account's own passkeys. 409
    NO_PASSKEY for an account that has none."""
    try:
        options = await webauthn.get_reauthentication_options(user_id)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "NO_PASSKEY",
                "message": "This account has no passkey. Sign in again through your provider.",
            },
        ) from e
    return ReauthOptionsResponse(options=options)


@router.post("/reauth/verify", response_model=ReauthVerifyResponse)
@limiter.limit("5/minute", key_func=account_key)
async def reauth_verify(
    request: Request,
    body: ReauthVerifyRequest,
    user_id: CurrentUserId,
    user_repo: UserRepoDep,
    webauthn: WebAuthnDep,
) -> ReauthVerifyResponse:
    """Check the assertion and answer a session token for the same account
    and the same sign-in, signed in now; the token presented is revoked, as a
    refresh revokes it. A failed check is 400 REAUTH_FAILED, never 401: the
    session it was made in is still good."""
    user = await user_repo.get_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    try:
        token = await webauthn.verify_reauthentication(
            body.credential,
            user_id=user_id,
            email=user.email,
            session_id=request.state.session_id,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "REAUTH_FAILED", "message": "That passkey could not sign you in."},
        ) from e
    _session_manager.revoke_token(request.headers.get("Authorization", "")[7:])
    return ReauthVerifyResponse(verified=True, token=token)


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


@router.get("/me", response_model=UserResponse)
async def get_current_user(
    user_id: CurrentUserId,
    user_repo: UserRepoDep,
    registry: RegistryDep,
) -> UserResponse:
    """Get the currently authenticated user's info."""
    user = await user_repo.get_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return _user_response(user, registry)


# Linking identities
#
# Both directions require a signed-in beats session. Linking from a cold
# sign-in — "we see identity X, is this your account?" — is the shape that
# turns a settable attribute into account takeover, and is not offered. See
# `beats.auth.sso_accounts` for the full reasoning.


@router.post("/sso/{provider_id}/link", response_model=SSOStartResponse)
@limiter.limit("10/minute")
async def start_link(
    request: Request,
    provider_id: str,
    user_id: CurrentUserId,
    registry: RegistryDep,
    flows: SSOFlowsDep,
) -> SSOStartResponse:
    """Begin linking an identity at a provider to this account.

    Finished by `POST /api/auth/sso/complete`, sent with this same session.
    Refused with 403 REAUTH_REQUIRED unless the session signed in within the
    last ten minutes: a linked identity signs in long after the session ends.
    """
    provider = provider_or_404(registry, provider_id)
    await require_fresh_sign_in(request, user_id, "link an account")
    return await start_flow(provider, flows, "link", user_id=user_id)


@router.delete("/sso/{provider_id}", response_model=UserResponse)
@limiter.limit("10/minute")
async def unlink_identity(
    request: Request,
    provider_id: str,
    user_id: CurrentUserId,
    accounts: SSOAccountsDep,
    webauthn: WebAuthnDep,
    registry: RegistryDep,
) -> UserResponse:
    """Detach the identity linked through a provider.

    Works for a provider that is no longer configured, too. Refused when it
    would leave no passkey and no other identity at a configured provider —
    no way back in.
    """
    passkeys = await webauthn.get_credentials_info(user_id)
    try:
        user = await accounts.unlink(
            user_id,
            provider_id,
            passkey_count=len(passkeys),
            configured={p.id for p in registry.all()},
        )
    except SSONotLinked as e:
        raise sso_error(status.HTTP_404_NOT_FOUND, "SSO_NOT_LINKED", str(e)) from e
    except SSOLastCredential as e:
        raise sso_error(status.HTTP_409_CONFLICT, "SSO_LAST_CREDENTIAL", str(e)) from e
    except SSOAccountError as e:
        raise sso_error(status.HTTP_400_BAD_REQUEST, "SSO_UNLINK_FAILED", str(e)) from e
    return _user_response(user, registry)


@router.get("/credentials")
async def list_credentials(
    user_id: CurrentUserId,
    webauthn: WebAuthnDep,
) -> list[dict[str, Any]]:
    """List registered credentials for the current user."""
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
# ceremony issues no second token, and why the two use separate challenge
# slots. Without this route an account could hold exactly one passkey, so a
# second device was impossible and losing the one locked the account out
# unless an SSO identity was linked (#376).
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
    fresh sign-in every other such route asks for. Only the start is gated;
    the ceremony's challenge lasts five minutes, which bounds the finish."""
    await require_fresh_sign_in(request, user_id, "add a passkey")
    user = await user_repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    options = await webauthn.get_registration_options(user, challenge_type="add-credential")
    return AddCredentialStartResponse(options=options)


@router.post("/credentials/verify", response_model=AddCredentialVerifyResponse)
@limiter.limit("5/minute")
async def add_credential_verify(
    request: Request,
    body: AddCredentialVerifyRequest,
    user_id: CurrentUserId,
    user_repo: UserRepoDep,
    webauthn: WebAuthnDep,
) -> AddCredentialVerifyResponse:
    """Store the passkey the signed-in account just created.

    The account is the session's, never the ceremony's: a verified credential
    is saved against `user_id` from the token and nowhere else.
    """
    user = await user_repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    try:
        result = await webauthn.verify_registration(
            credential=body.credential,
            user=user,
            device_name=body.device_name,
            challenge_type="add-credential",
            issue_token=False,
        )
    except ValueError as e:
        logger.warning("Adding a passkey failed: %s", e)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    return AddCredentialVerifyResponse(verified=result["verified"])


@router.delete("/credentials/{credential_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_credential(
    user_id: CurrentUserId,
    credential_id: str,
    user_repo: UserRepoDep,
    webauthn: WebAuthnDep,
    registry: RegistryDep,
) -> None:
    """Delete a registered credential for the current user.

    The only one is refused, unless an identity is linked through a provider
    that is still configured: one that isn't signs nobody in.
    """
    user = await user_repo.get_by_id(user_id)
    has_identity = user is not None and any(registry.get(i.provider) for i in user.identities)
    try:
        deleted = await webauthn.delete_credential(
            credential_id, user_id, has_identity=has_identity
        )
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Credential not found",
            )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
