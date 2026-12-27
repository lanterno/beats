"""The session manager: JWT session and device tokens, revocation,
refresh and `auth_time`.

Split from the WebAuthn half at the size ceiling (CLAUDE.md § Conventions).
"""

from __future__ import annotations

import time

import jwt

from beats.auth.session import session_id_of
from beats.auth_fakes import JWT_SECRET, _sm

# SessionManager — JWT tokens, revocation


class TestSessionManagerSessionTokens:
    """create_session_token / validate_session_token round-trip,
    plus the four error paths: expired, wrong type, revoked,
    malformed. Pin every path — auth bugs ship silently."""

    def test_create_validate_round_trip(self):
        sm = _sm()
        token = sm.create_session_token("user-1")
        payload = sm.validate_session_token(token)
        assert payload is not None
        assert payload["sub"] == "user-1"
        assert payload["type"] == "session"
        # jti is per-token unique — pin so two issuances differ
        assert "jti" in payload

    def test_token_without_email_omits_email_claim(self):
        """Pin: an empty email kwarg results in NO email field on
        the payload (not "" — absent). Lets the consumer branch
        on `.get("email")` cleanly."""
        sm = _sm()
        token = sm.create_session_token("user-2")
        payload = sm.validate_session_token(token)
        assert payload is not None
        assert "email" not in payload

    def test_two_tokens_have_distinct_jtis(self):
        """jti is a per-token uuid — two tokens for the same user
        are distinct by jti. Pin so the revocation list can't
        accidentally revoke ALL sessions for a user just because
        one was revoked."""
        sm = _sm()
        a = sm.create_session_token("user-1")
        b = sm.create_session_token("user-1")
        pa = sm.validate_session_token(a)
        pb = sm.validate_session_token(b)
        assert pa is not None
        assert pb is not None
        assert pa["jti"] != pb["jti"]

    def test_validate_returns_none_for_expired_token(self):
        """An expired session token must validate to None, not
        raise. Pin so middleware can branch on None rather than
        catch jwt.ExpiredSignatureError."""
        sm = _sm(session_ttl=1)
        token = sm.create_session_token("user-1")
        # Sleep past expiry
        time.sleep(1.1)
        assert sm.validate_session_token(token) is None

    def test_validate_returns_none_for_device_token(self):
        """A device token presented at a session-only endpoint
        must validate to None — pin the type field check so a
        compromised device token can't be reused as a session
        token."""
        sm = _sm()
        device_token = sm.create_device_token("user-1", "device-abc")
        assert sm.validate_session_token(device_token) is None

    def test_validate_returns_none_for_garbage(self):
        sm = _sm()
        assert sm.validate_session_token("not-a-jwt") is None
        assert sm.validate_session_token("") is None

    def test_validate_returns_none_for_wrong_secret(self):
        """A token signed with secret A must not validate against
        secret B. Pin so a leaked secret rotation actually
        invalidates outstanding tokens."""
        from beats.auth.session import SessionManager

        sm_a = SessionManager("secret-a-first-deploy-with-enough-length-bytes")
        sm_b = SessionManager("secret-b-second-deploy-with-enough-length-bytes")
        token = sm_a.create_session_token("user-1")
        assert sm_b.validate_session_token(token) is None


class TestSessionManagerDeviceTokens:
    """Device tokens (daemon JWTs) are long-lived (no exp) and
    carry a device_id. Pin both the type check and the absence
    of an exp claim — otherwise a long-running daemon would silently
    stop talking to the API after token expiry."""

    def test_device_token_round_trip(self):
        sm = _sm()
        token = sm.create_device_token("user-1", "device-abc")
        payload = sm.validate_device_token(token)
        assert payload is not None
        assert payload["sub"] == "user-1"
        assert payload["device_id"] == "device-abc"
        assert payload["type"] == "device"

    def test_device_token_has_no_exp_claim(self):
        """Daemons run for months — pin no exp claim is set so
        they don't surprise-fail at a deploy boundary."""
        sm = _sm()
        token = sm.create_device_token("user-1", "device-abc")
        # Decode without expiry verification to inspect raw payload
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"], options={"verify_exp": False})
        assert "exp" not in payload

    def test_session_token_rejected_by_validate_device(self):
        """Type confusion the other direction — a session token
        must not pass validate_device_token. Pin so the device
        endpoints can't accept user-session JWTs."""
        sm = _sm()
        session_token = sm.create_session_token("user-1")
        assert sm.validate_device_token(session_token) is None

    def test_validate_device_returns_none_for_garbage(self):
        sm = _sm()
        assert sm.validate_device_token("not-a-jwt") is None


class TestSessionManagerRevocation:
    """revoke_token + the validate-rejects-revoked path. Pin so a
    "logout" actually invalidates the token rather than just
    clearing the client-side cookie."""

    def test_revoked_token_no_longer_validates(self):
        sm = _sm()
        token = sm.create_session_token("user-1")
        assert sm.validate_session_token(token) is not None  # baseline
        sm.revoke_token(token)
        assert sm.validate_session_token(token) is None

    def test_revoke_invalid_token_is_silent(self):
        """Revoking a malformed token is a no-op (doesn't raise) —
        pin so a logout endpoint can call revoke unconditionally."""
        sm = _sm()
        sm.revoke_token("not-a-jwt")
        sm.revoke_token("")

    def test_revocation_list_self_cleans_after_natural_expiry(self):
        """An expired token's entry is removed from the revocation
        list on next cleanup — keeps memory bounded. Pin so a
        long-running process doesn't grow the revoked dict
        unboundedly."""
        sm = _sm(session_ttl=1)
        token = sm.create_session_token("user-1")
        sm.revoke_token(token)
        # internals exposed — _revoked_tokens dict
        assert token in sm._revoked_tokens
        time.sleep(1.1)
        # Validation triggers cleanup
        sm.validate_session_token("trigger-cleanup")
        assert token not in sm._revoked_tokens


class TestSessionManagerRefresh:
    """refresh_token issues a new token from a valid one, and the
    old one ends a minute later."""

    def test_refresh_issues_a_new_token(self):
        sm = _sm()
        old = sm.create_session_token("user-1")
        new = sm.refresh_token(old)
        assert new is not None
        assert new != old
        # New token validates with the same identity
        payload = sm.validate_session_token(new)
        assert payload is not None
        assert payload["sub"] == "user-1"

    def test_the_old_token_goes_on_for_a_minute_and_no_longer(self, monkeypatch):
        """The browser's other tabs still hold it: refused at once, they sign out."""
        sm = _sm()
        old = sm.create_session_token("user-1")
        sm.refresh_token(old)
        assert sm.validate_session_token(old) is not None
        now = time.time()
        monkeypatch.setattr(time, "time", lambda: now + 61)
        assert sm.validate_session_token(old) is None

    def test_a_logout_ends_a_replaced_token_at_once(self):
        sm = _sm()
        old = sm.create_session_token("user-1")
        sm.refresh_token(old)
        sm.revoke_token(old)
        assert sm.validate_session_token(old) is None
        # And nothing gives it its minute back.
        sm.revoke_token(old, after=60)
        assert sm.validate_session_token(old) is None

    def test_refresh_invalid_token_returns_none(self):
        """Refreshing an expired or garbage token returns None
        — pin so the refresh endpoint maps that to 401 rather
        than silently issuing a fresh token to an unauthenticated
        caller."""
        sm = _sm(session_ttl=1)
        token = sm.create_session_token("user-1")
        time.sleep(1.1)
        assert sm.refresh_token(token) is None
        assert sm.refresh_token("garbage") is None


class TestStayingSignedIn:
    @staticmethod
    def _life(sm, token: str) -> int:
        payload = sm.validate_session_token(token)
        assert payload is not None
        return payload["exp"] - payload["iat"]

    def test_a_refresh_keeps_it_and_begins_the_30_days_again(self):
        sm = _sm()
        stays = sm.refresh_token(sm.create_session_token("user-1"), stays=True)
        assert self._life(sm, stays) == 31 * 24 * 3600
        assert self._life(sm, sm.refresh_token(stays)) == 31 * 24 * 3600


class TestSessionManagerAuthTime:
    """auth_time is when the sign-in behind the session happened, and a
    refresh copies it unchanged. That is the claim sessions_valid_after
    compares against — iat cannot serve, since every refresh renews it —
    so pin the copy, and pin that a token without the claim (minted
    before it existed) is refused rather than read by its iat."""

    def test_fresh_token_carries_auth_time_of_now(self):
        sm = _sm()
        before = int(time.time())
        token = sm.create_session_token("user-1")
        payload = sm.validate_session_token(token)
        assert payload is not None
        assert before <= payload["auth_time"] <= int(time.time())

    def test_refresh_copies_auth_time_unchanged(self):
        """A session refreshed an hour after sign-in is still exactly as
        old as the sign-in. With iat-copying instead, a sign-out-everywhere
        would never catch an actively refreshed session."""
        sm = _sm()
        signed_in_at = int(time.time()) - 7200
        old = sm.create_session_token("user-1", auth_time=signed_in_at)
        new = sm.refresh_token(old)
        assert new is not None
        payload = sm.validate_session_token(new)
        assert payload is not None
        assert payload["auth_time"] == signed_in_at

    def test_token_without_auth_time_is_refused(self):
        """A token minted before the claim existed. Refused outright: a
        refresh would have nothing to copy, and falling back to iat would
        let a tab that renews every 55 minutes outlive every sign-out."""
        import uuid
        from datetime import UTC, datetime, timedelta

        sm = _sm()
        now = datetime.now(UTC)
        legacy = jwt.encode(
            {
                "sub": "user-1",
                "iat": now,
                "exp": now + timedelta(hours=1),
                "type": "session",
                "jti": str(uuid.uuid4()),
            },
            JWT_SECRET,
            algorithm="HS256",
        )
        assert sm.validate_session_token(legacy) is None
        assert sm.refresh_token(legacy) is None


class TestSessionManagerSessionId:
    """sid names the sign-in behind a session, as auth_time dates it: new at
    sign-in, copied by every refresh. A logout ends the sign-in by its sid on
    every instance, so a refresh that dropped or renewed it would let a copy
    of the token outlive the logout."""

    def test_two_sign_ins_in_the_same_second_are_told_apart(self):
        sm = _sm()
        a = sm.validate_session_token(sm.create_session_token("user-1"))
        b = sm.validate_session_token(sm.create_session_token("user-1"))
        assert a is not None
        assert b is not None
        assert session_id_of(a) != session_id_of(b)

    def test_refresh_copies_the_sign_in(self):
        sm = _sm()
        old = sm.create_session_token("user-1")
        new = sm.refresh_token(old)
        assert new is not None
        old_payload = jwt.decode(old, JWT_SECRET, algorithms=["HS256"])
        new_payload = sm.validate_session_token(new)
        assert new_payload is not None
        assert session_id_of(new_payload) == session_id_of(old_payload)

    def test_a_token_from_before_sid_is_named_by_its_sign_in_and_keeps_the_name(self):
        """Tokens minted before the claim existed must still be endable by a
        logout, and must not change name when refreshed, or the refreshed
        token would escape a logout taken with the old one."""
        import uuid
        from datetime import UTC, datetime, timedelta

        sm = _sm()
        now = datetime.now(UTC)
        signed_in_at = int(now.timestamp()) - 600
        legacy = jwt.encode(
            {
                "sub": "user-1",
                "iat": now,
                "exp": now + timedelta(hours=1),
                "auth_time": signed_in_at,
                "type": "session",
                "jti": str(uuid.uuid4()),
            },
            JWT_SECRET,
            algorithm="HS256",
        )
        legacy_payload = sm.validate_session_token(legacy)
        assert legacy_payload is not None
        refreshed = sm.refresh_token(legacy)
        assert refreshed is not None
        refreshed_payload = sm.validate_session_token(refreshed)
        assert refreshed_payload is not None
        assert session_id_of(refreshed_payload) == session_id_of(legacy_payload)
