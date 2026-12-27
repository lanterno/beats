"""The routes that hand out a credential outliving the session that asks.

Letting an assistant in, by a token or by signing in, adding a passkey, linking
a single sign-on identity, pairing a device and staying signed in each leave whoever holds the
session with something that lasts after it: a session borrowed for a few minutes
(a script injected into the page, a laptop left open) must not leave with one. So
each takes a fresh sign-in, not only a live session (docs/account-controls.md
§ Fresh sign-in). They have to take the same proof: were adding a passkey easier,
a stale session would add its own and use it for the fresh sign-in the others ask.

A person gets a fresh sign-in without signing out through
`POST /api/account/reauth/*`: with a passkey, with a code where the authenticator app
is on, or where it is off with a linked identity's provider or a code sent to an
address that opens the account.
"""

import time

from fastapi import HTTPException, Request, status

from beats.auth import account_access
from beats.infrastructure.database import Database

FRESH_SIGN_IN_SECONDS = 10 * 60
"""How recent the session's sign-in must be. A refresh copies the sign-in's
time (`auth_time`), so an old session kept alive is not fresh."""


async def require_fresh_sign_in(request: Request, user_id: str, action: str) -> None:
    """Refuse with 403 REAUTH_REQUIRED unless the session signed in within the
    last ten minutes; `action` finishes "Sign in again to …".

    Where the credential is stored by a second request, as a passkey and a
    linked identity are, that one calls `require_live_session` again.
    """
    auth_time = getattr(request.state, "auth_time", None)
    if auth_time is None or time.time() - auth_time > FRESH_SIGN_IN_SECONDS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "REAUTH_REQUIRED", "message": f"Sign in again to {action}."},
        )
    await require_live_session(request, user_id)


async def require_live_session(request: Request, user_id: str) -> None:
    """Refuse a session that has been ended, right before a credential is made.

    The account is read again, past the middleware's cache: a sign-out
    everywhere or a logout taken by another instance reaches this one's cache
    only within `account_access.TTL_SECONDS`, and a credential made in that
    window would outlive the sign-out that was meant to end it. A session the
    read shows ended is 401 INVALID_TOKEN, as the middleware will answer it.
    """
    auth_time = getattr(request.state, "auth_time", None)
    access = await account_access.lookup(Database.get_db(), user_id)
    cut = access.sessions_valid_after
    if (
        not access.exists
        or access.suspended
        or auth_time is None
        or (cut is not None and auth_time < int(cut.timestamp()))
        or getattr(request.state, "session_id", None) in access.ended_sessions
    ):
        account_access.forget(user_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Invalid or expired session token"},
        )
