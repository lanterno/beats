"""The `state` of connecting a service: which account asked for it.

Google and GitHub send the browser back to the web app with a code, and
the web app posts it. Nothing in the code says who asked, so a link carrying a
stranger's would put the stranger's account on whoever opened it. The address
the browser is sent out with therefore carries a `state`, which the service
returns and `/connect` checks.

It is signed and not stored: an expiry, and a MAC over it with the service and
the account. Bound to the account and not to the browser tab, because the
companion opens the same address in a browser where the web app finishes it.
"""

import hashlib
import hmac
import time
from typing import Literal

from fastapi import HTTPException, status

from beats.settings import settings

Service = Literal["calendar", "github", "google_health", "google_health_assistant"]

STATE_TTL_SECONDS = 15 * 60
"""Long enough to sign in to the service and read what it asks."""


def _mac(service: Service, user_id: str, expires: int) -> str:
    message = f"integration-state:{service}:{user_id}:{expires}".encode()
    return hmac.new(settings.jwt_secret.encode(), message, hashlib.sha256).hexdigest()


def new_state(service: Service, user_id: str) -> str:
    expires = int(time.time()) + STATE_TTL_SECONDS
    return f"{expires}.{_mac(service, user_id, expires)}"


def is_state(state: str | None, service: Service, user_id: str) -> bool:
    """Whether this account started connecting this service, not too long ago."""
    expires, _, mac = (state or "").partition(".")
    return (
        expires.isascii()
        and expires.isdigit()
        and len(expires) <= 12
        and int(expires) >= time.time()
        and hmac.compare_digest(mac.encode(), _mac(service, user_id, int(expires)).encode())
    )


def require_state(state: str | None, service: Service, user_id: str) -> None:
    """Refuse with 400 INTEGRATION_STATE_INVALID a connection this account
    didn't start, or started too long ago."""
    if is_state(state, service, user_id):
        return
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail={
            "code": "INTEGRATION_STATE_INVALID",
            "message": "This connection wasn't started from your account just now. "
            "Press Connect again.",
        },
    )
