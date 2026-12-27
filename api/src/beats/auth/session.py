"""Session management with JWT tokens."""

import logging
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

logger = logging.getLogger(__name__)

# Session token TTL in seconds (1 hour)
SESSION_TTL = 3600
# The same for a browser whose person said it is theirs (docs/account-controls.md
# § Staying signed in): 30 days from when it was last open, and one more, since the
# web app swaps the token once a day and not each time.
STAY_TTL = 31 * 24 * 3600
# How long a token goes on after a refresh replaced it. The browser's other tabs
# still hold it, and are asking at that moment when all of them open at once.
REPLACED_GRACE = 60


def session_id_of(payload: dict[str, Any]) -> str:
    """The sign-in a validated session token belongs to.

    Its `sid` claim; a token minted before the claim existed is named by its
    `auth_time` instead, which its refreshes copy too, and the next refresh
    writes that name into `sid`. Two such sign-ins by one account in the same
    second share the name, so a logout of one ends both: the safe side.
    """
    return payload.get("sid") or f"signed-in-{payload['auth_time']}"


class SessionManager:
    """Manages JWT sessions."""

    def __init__(self, jwt_secret: str, session_ttl: int = SESSION_TTL):
        self._jwt_secret = jwt_secret
        self._session_ttl = session_ttl
        # Revoked tokens: token -> (refused from, expiry), as timestamps (auto-cleaned)
        self._revoked_tokens: dict[str, tuple[float, float]] = {}
        self._cleaned_at = 0.0

    @property
    def longest_ttl(self) -> int:
        """Seconds after which no session token made by now is still good."""
        return max(self._session_ttl, STAY_TTL)

    def create_session_token(
        self,
        user_id: str,
        *,
        auth_time: int | None = None,
        session_id: str | None = None,
        stays: bool = False,
    ) -> str:
        """Create a JWT session token.

        `auth_time` is when the passkey or SSO sign-in behind this session
        happened, as epoch seconds. A fresh sign-in leaves it unset (now);
        `refresh_token` passes the old token's through unchanged, so however
        often a session is refreshed it stays exactly as old as its sign-in.
        That is what lets a sign-out-everywhere cut (`sessions_valid_after`
        on the account) hold: compared against `iat`, which every refresh
        renews, an actively refreshed session would outlive it for good.

        `session_id` (the `sid` claim) names the sign-in the same way: new at
        sign-in, copied by every refresh. A logout ends that one sign-in on
        every instance by recording it on the account (`end_session` in
        auth/account_access.py), where `jti`, new on every refresh, could
        only ever name one token.

        `stays` (the `stay` claim, copied too) gives it `STAY_TTL` in place of an hour.
        It changes nothing about what the sign-in may do: what asks for a recent one
        reads `auth_time`.
        """
        now = datetime.now(UTC)
        payload: dict[str, Any] = {
            "sub": user_id,
            "iat": now,
            "exp": now + timedelta(seconds=STAY_TTL if stays else self._session_ttl),
            "auth_time": int(now.timestamp()) if auth_time is None else auth_time,
            "sid": session_id or uuid.uuid4().hex,
            "type": "session",
            "jti": str(uuid.uuid4()),
        }
        if stays:
            payload["stay"] = True
        token = jwt.encode(payload, self._jwt_secret, algorithm="HS256")
        # No log line naming the account. On a sign-in it lands beside the
        # door's own line, passkey or single sign-on, and the pair is a record
        # of which door this person used — which PRIVACY.md promises nothing
        # downstream keeps (the comment above the sign-in line in
        # `routers/sso.py`).
        return token

    def create_device_token(self, user_id: str, device_id: str) -> str:
        """Create a long-lived JWT device token for daemon authentication."""
        now = datetime.now(UTC)
        payload: dict[str, Any] = {
            "sub": user_id,
            "iat": now,
            "type": "device",
            "jti": str(uuid.uuid4()),
            "device_id": device_id,
        }
        token = jwt.encode(payload, self._jwt_secret, algorithm="HS256")
        logger.info("Created device token for user: %s, device: %s", user_id, device_id)
        return token

    def validate_device_token(self, token: str) -> dict | None:
        """Validate a JWT device token and return the payload."""
        try:
            payload = jwt.decode(
                token,
                self._jwt_secret,
                algorithms=["HS256"],
                options={"verify_exp": False},
            )
            if payload.get("type") != "device":
                return None
            return payload
        except jwt.InvalidTokenError as e:
            logger.warning("Invalid device token: %s", e)
            return None

    def validate_session_token(self, token: str) -> dict | None:
        """Validate a JWT session token and return the payload."""
        self._cleanup_revoked_tokens()

        refused_from, _ = self._revoked_tokens.get(token, (None, None))
        if refused_from is not None and time.time() >= refused_from:
            logger.debug("Token has been revoked")
            return None

        try:
            payload = jwt.decode(token, self._jwt_secret, algorithms=["HS256"])

            if payload.get("type") != "session":
                # Routine, not a warning: the middleware tries every bearer
                # token as a session first, so each request with a device
                # token lands here before its own check (server.py). As a
                # warning it was nearly every line the API logged.
                logger.debug("Token type is not 'session'")
                return None

            # A token minted before `auth_time` existed. Refused rather than
            # read by its `iat`: a refresh would have nothing to copy, and a
            # tab that renews such a token every 55 minutes would outlive
            # every sign-out for as long as it stayed open. Whoever is signed
            # in when this ships signs in once more.
            if "auth_time" not in payload:
                logger.debug("Session token has no auth_time claim")
                return None

            return payload
        except jwt.ExpiredSignatureError:
            logger.debug("Session token expired")
            return None
        except jwt.InvalidTokenError as e:
            logger.warning("Invalid session token: %s", e)
            return None

    def refresh_token(self, token: str, *, stays: bool = False) -> str | None:
        """Issue a new token from a valid existing one, whose own goes on for a minute.
        It stays signed in if the old one did, or with `stays` from now on."""
        payload = self.validate_session_token(token)
        if payload is None:
            return None

        user_id = payload["sub"]

        # Revoke the old token and issue a new one. The sign-in behind the
        # session travels with it: see create_session_token on auth_time and
        # sid.
        self.revoke_token(token, after=REPLACED_GRACE)
        return self.create_session_token(
            user_id,
            auth_time=payload["auth_time"],
            session_id=session_id_of(payload),
            stays=stays or payload.get("stay") is True,
        )

    def revoke_token(self, token: str, *, after: float = 0) -> None:
        """Add a token to the revocation list, refused `after` seconds from now or from
        when it was already. It stays until its natural expiry."""
        try:
            # Decode without verification to read the expiry time
            payload = jwt.decode(
                token, self._jwt_secret, algorithms=["HS256"], options={"verify_exp": False}
            )
            exp = payload.get("exp", time.time())
            refused_from = time.time() + after
            if token in self._revoked_tokens:
                refused_from = min(refused_from, self._revoked_tokens[token][0])
            self._revoked_tokens[token] = (refused_from, float(exp))
            # No account id, and below INFO, which production keeps: a refresh
            # revokes the token it replaces, about hourly or daily while the app is open,
            # so a line per revocation naming the account would be a log of when
            # each person works, which PRIVACY.md says the operator cannot read.
            logger.debug("Revoked a session token")
        except jwt.InvalidTokenError:
            pass  # Invalid token, nothing to revoke

    def _cleanup_revoked_tokens(self) -> None:
        """Remove expired entries from the revocation list, once a minute at most: the
        list holds a month of them, and this runs with every request."""
        now = time.time()
        if now - self._cleaned_at < 60:
            return
        self._cleaned_at = now
        expired = [t for t, (_, exp) in self._revoked_tokens.items() if now > exp]
        for t in expired:
            del self._revoked_tokens[t]
