"""The account routes, the authentication middleware, logout and token
revocation, the registration doors and the rate limits.

Split out of `test_api.py` at the size ceiling (CLAUDE.md § Conventions); the
harness is `conftest.py`'s and the shared fixtures `api_helpers.py`'s.
"""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from api_helpers import arriving_from, signed_in


class TestAuthenticationMiddleware:
    """Test suite for authentication middleware"""

    def test_all_requests_require_auth(self, client):
        """Test that all requests (including GET) require authentication"""
        response = client.get("/api/projects/")
        assert response.status_code == 401

    def test_post_requests_require_auth(self, client):
        """Test POST requests require authentication"""
        response = client.post("/api/projects/", json={"name": "test", "description": "test"})
        assert response.status_code == 401

    def test_put_requests_require_auth(self, client):
        """Test PUT requests require authentication"""
        response = client.put(
            "/api/projects/", json={"id": "test", "name": "test", "description": "test"}
        )
        assert response.status_code == 401

    def test_invalid_bearer_token(self, client):
        """Test invalid Bearer token is rejected"""
        response = client.get(
            "/api/projects/",
            headers={"Authorization": "Bearer invalid-jwt-token"},
        )
        assert response.status_code == 401
        body = response.json()
        assert "Invalid or expired" in body["detail"]
        assert body["code"] == "INVALID_TOKEN"

    def test_public_endpoints_no_auth(self, client):
        """Test public endpoints don't require auth"""
        response = client.get("/health")
        assert response.status_code == 200

    def test_auth_endpoints_no_auth(self, client):
        """Test auth endpoints are accessible without auth (no 401)"""
        response = client.get("/api/auth/login/options")
        # 200 if credentials exist, 400 if no credentials — either way, not 401
        assert response.status_code != 401


class TestLogoutAndTokenRevocation:
    """Test the logout endpoint and token revocation."""

    def _make_token(self, user_id: str, email: str = "test@example.com") -> str:
        from beats.auth.session import SessionManager
        from beats.settings import settings

        sm = SessionManager(settings.jwt_secret)
        return sm.create_session_token(user_id)

    def test_logout_revokes_token(self, client, auth_info):
        """POST /api/account/logout revokes the token so it can't be used again."""
        token = self._make_token(auth_info["user_id"])
        headers = {"Authorization": f"Bearer {token}"}

        # Token works before logout
        assert client.get("/api/projects/", headers=headers).status_code == 200

        # Logout
        response = client.post("/api/account/logout", headers=headers)
        assert response.status_code == 204

        # Token is now rejected
        assert client.get("/api/projects/", headers=headers).status_code == 401

    def test_logout_without_token_requires_auth(self, client):
        """POST /api/account/logout without a token returns 401."""
        response = client.post("/api/account/logout")
        assert response.status_code == 401

    def test_other_tokens_unaffected_by_logout(self, client, auth_info):
        """Revoking one token doesn't affect other tokens for the same user."""
        token_a = self._make_token(auth_info["user_id"])
        token_b = self._make_token(auth_info["user_id"])

        # Revoke token A
        client.post("/api/account/logout", headers={"Authorization": f"Bearer {token_a}"})

        # Token B still works
        assert (
            client.get("/api/projects/", headers={"Authorization": f"Bearer {token_b}"}).status_code
            == 200
        )


class TestLogoutOnEveryInstance:
    """A logout ends its sign-in on every instance, not only on the one that
    took it and holds the token in memory. Another instance is played by
    emptying this process's memory of revoked tokens and cached accounts:
    what is left is what every instance reads, the account."""

    def _sign_in(self, user_id: str) -> str:
        from beats.auth.session import SessionManager
        from beats.settings import settings

        return SessionManager(settings.jwt_secret).create_session_token(user_id)

    @staticmethod
    def _as_another_instance() -> None:
        from beats.api.routers.auth import _session_manager
        from beats.auth import account_access

        _session_manager._revoked_tokens.clear()
        account_access.clear()

    @staticmethod
    def _bearer(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def test_a_logged_out_token_is_refused_by_an_instance_that_did_not_take_it(
        self, client, auth_info
    ):
        token = self._sign_in(auth_info["user_id"])
        other_sign_in = self._sign_in(auth_info["user_id"])
        assert client.post("/api/account/logout", headers=self._bearer(token)).status_code == 204

        self._as_another_instance()

        assert client.get("/api/projects/", headers=self._bearer(token)).status_code == 401
        assert client.post("/api/account/refresh", headers=self._bearer(token)).status_code == 401
        # Only that sign-in ended.
        assert client.get("/api/projects/", headers=self._bearer(other_sign_in)).status_code == 200

    def test_a_copy_from_before_a_refresh_ends_with_the_logout(self, client, auth_info):
        """The copied token: someone holds the session's token from before
        the owner's tab refreshed it. The owner logs out with the new one;
        the copy, and anything refreshed from it elsewhere, is refused."""
        copy = self._sign_in(auth_info["user_id"])
        refreshed = client.post("/api/account/refresh", headers=self._bearer(copy))
        assert refreshed.status_code == 200
        current = refreshed.json()["token"]
        logout = client.post("/api/account/logout", headers=self._bearer(current))
        assert logout.status_code == 204

        self._as_another_instance()

        assert client.get("/api/projects/", headers=self._bearer(copy)).status_code == 401
        assert client.post("/api/account/refresh", headers=self._bearer(copy)).status_code == 401

    def test_a_logout_outlasts_a_token_that_stays_signed_in(self, client, auth_info, mongo):
        from bson import ObjectId

        def stay(token: str, on: bool) -> str:
            path = "/api/account/stay-signed-in"
            resp = client.post(path, json={"stay": on}, headers=self._bearer(token))
            assert resp.status_code == 200, resp.text
            return resp.json()["token"]

        def ended() -> list[dict]:
            found = mongo.users.find_one({"_id": ObjectId(auth_info["user_id"])})
            return found["ended_sessions"]

        first = self._sign_in(auth_info["user_id"])
        stays = stay(first, True)
        logout = client.post("/api/account/logout", headers=self._bearer(first))
        assert logout.status_code == 204
        until = ended()[-1]["until"].replace(tzinfo=UTC)
        assert until > datetime.now(UTC) + timedelta(days=31)
        # A day, not a time of day.
        assert (until.hour, until.minute, until.second) == (0, 0, 0)
        assert client.get("/api/projects/", headers=self._bearer(stays)).status_code == 401

        # And so does turning it off, which leaves an hour's.
        stays = stay(self._sign_in(auth_info["user_id"]), True)
        hour = stay(stays, False)
        self._as_another_instance()
        assert client.get("/api/projects/", headers=self._bearer(hour)).status_code == 200
        refused = client.post("/api/account/refresh", headers=self._bearer(stays))
        assert refused.status_code == 401

    def test_the_account_keeps_only_the_sign_ins_whose_tokens_may_still_live(
        self, client, auth_info, mongo
    ):
        """Each logout adds an entry; one past the last token it could cover
        is dropped by the next write, so the list cannot grow without end."""
        from bson import ObjectId

        oid = ObjectId(auth_info["user_id"])
        past = datetime(2020, 1, 1, tzinfo=UTC)
        mongo.users.update_one(
            {"_id": oid}, {"$set": {"ended_sessions": [{"session_id": "old", "until": past}]}}
        )
        token = self._sign_in(auth_info["user_id"])
        assert client.post("/api/account/logout", headers=self._bearer(token)).status_code == 204

        ended = mongo.users.find_one({"_id": oid})["ended_sessions"]
        assert "old" not in [e["session_id"] for e in ended]
        assert len(ended) == 1


class TestAccountAPI:
    """/api/account/{me,refresh,credentials} — auth-critical endpoints
    consumed by every authenticated client surface (UI, companion, daemon
    pair flow). Previously zero coverage — tests pin the contract so a
    future refactor can't quietly break passkey deletion semantics.
    """

    @pytest.fixture(autouse=True)
    def _reset_account_state(self, auth_info):
        """clean_db is class-scoped, so credentials seeded in one test
        leak into the next. Drop credentials and (re-)ensure the test
        user exists before every test in this class. Also clear the
        session manager's in-memory revoked-tokens set so a refresh-
        test that revokes auth_info's token doesn't 401 every later
        test that reuses auth_info["headers"]."""
        import os

        from bson import ObjectId
        from pymongo import MongoClient

        from beats.api.routers.auth import _session_manager

        dsn = os.environ.get("DB_DSN", "mongodb://localhost:27017")
        db_name = os.environ.get("DB_NAME", "beats_test")
        sync = MongoClient(dsn)
        db = sync[db_name]
        db.credentials.delete_many({})
        # test_me_404 deletes the user; restore it so the rest of the
        # tests can still resolve the JWT's sub.
        db.users.update_one(
            {"_id": ObjectId(auth_info["user_id"])},
            {
                "$set": {
                    "email": "test@example.com",
                    "display_name": "Test User",
                    "created_at": datetime.now(UTC),
                }
            },
            upsert=True,
        )
        sync.close()
        _session_manager._revoked_tokens.clear()
        return

    def _seed_credential(self, user_id: str, credential_id: str, device_name: str = "Test") -> None:
        """Insert a credential row directly to skip the WebAuthn ceremony.
        Schema is the same as auth/storage.py:save_credential writes."""
        import os

        from pymongo import MongoClient

        dsn = os.environ.get("DB_DSN", "mongodb://localhost:27017")
        db_name = os.environ.get("DB_NAME", "beats_test")
        sync_client = MongoClient(dsn)
        db = sync_client[db_name]
        db.credentials.insert_one(
            {
                "user_id": user_id,
                "credential_id": credential_id,
                "public_key": "fake-public-key-base64url",
                "sign_count": 0,
                "created_at": "2026-04-30T10:00:00",
                "device_name": device_name,
            }
        )
        sync_client.close()

    def test_a_name_is_set_and_taken_away_again(self, client, auth_info):
        headers = auth_info["headers"]

        def named(name: str) -> str | None:
            resp = client.put("/api/account/name", headers=headers, json={"display_name": name})
            assert resp.status_code == 204, resp.text
            return client.get("/api/account/me", headers=headers).json()["display_name"]

        assert named("  Robin   Example ") == "Robin Example"
        assert named(" ") is None
        assert named("Test User") == "Test User"

    def test_me_returns_current_user(self, client, auth_info):
        resp = client.get("/api/account/me", headers=auth_info["headers"])
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["email"] == "test@example.com"
        assert body["display_name"] == "Test User"
        assert body["identities"] == []
        assert body["sso_provisioned"] is False
        assert set(body) == {
            "email",
            "display_name",
            "sends_mail",
            "addresses",
            "identities",
            "second_factor",
            "sso_provisioned",
            "ways_in",
        }

    def test_me_401_when_user_deleted_under_token(self, client, auth_info):
        """Token still validates JWT-wise but the user row is gone — the
        middleware's account lookup answers 401 INVALID_TOKEN before any
        route runs: the session has ended with the account (an erasure), and
        a client's sign-out handling of a 401 is right for it. This used to
        reach the route and 404."""
        import os

        from bson import ObjectId
        from pymongo import MongoClient

        dsn = os.environ.get("DB_DSN", "mongodb://localhost:27017")
        db_name = os.environ.get("DB_NAME", "beats_test")
        sync_client = MongoClient(dsn)
        sync_client[db_name].users.delete_one({"_id": ObjectId(auth_info["user_id"])})
        sync_client.close()

        resp = client.get("/api/account/me", headers=auth_info["headers"])
        assert resp.status_code == 401
        assert resp.json()["code"] == "INVALID_TOKEN"

    def test_refresh_issues_a_new_working_token(self, client, auth_info):
        resp = client.post("/api/account/refresh", headers=auth_info["headers"])
        assert resp.status_code == 200, resp.text
        new_token = resp.json()["token"]
        assert new_token
        assert new_token != auth_info["headers"]["Authorization"].split(" ", 1)[1]

        # The new token actually works on a protected endpoint.
        new_headers = {"Authorization": f"Bearer {new_token}"}
        assert client.get("/api/projects/", headers=new_headers).status_code == 200

    def test_staying_signed_in_takes_a_fresh_sign_in_and_stopping_none(self, client, auth_info):
        stale = signed_in(auth_info["user_id"], timedelta(minutes=11))
        path = "/api/account/stay-signed-in"
        refused = client.post(path, json={"stay": True}, headers=stale)
        assert (refused.status_code, refused.json()["code"]) == (403, "REAUTH_REQUIRED")
        assert client.post(path, json={"stay": False}, headers=stale).status_code == 200

        fresh = signed_in(auth_info["user_id"], timedelta(minutes=1))
        token = client.post(path, json={"stay": True}, headers=fresh).json()["token"]
        payload = jwt.decode(token, options={"verify_signature": False})
        assert payload["exp"] - payload["iat"] == 31 * 24 * 3600
        # As old as the sign-in, so what asks for a recent one still does.
        assert payload["auth_time"] < payload["iat"]

    def test_refresh_without_bearer_returns_401(self, client):
        resp = client.post("/api/account/refresh")
        # The auth middleware fires before the handler — MISSING_TOKEN, not
        # the handler's "Bearer token required". Either way it's a 401.
        assert resp.status_code == 401

    def test_refresh_with_invalid_token_returns_401(self, client):
        resp = client.post(
            "/api/account/refresh",
            headers={"Authorization": "Bearer not-a-jwt"},
        )
        assert resp.status_code == 401

    def test_credentials_list_empty_for_fresh_user(self, client, auth_info):
        resp = client.get("/api/account/credentials", headers=auth_info["headers"])
        assert resp.status_code == 200
        assert resp.json() == []

    def test_credentials_list_returns_seeded_creds(self, client, auth_info):
        self._seed_credential(auth_info["user_id"], "cred-A", "Mac")
        self._seed_credential(auth_info["user_id"], "cred-B", "iPhone")

        resp = client.get("/api/account/credentials", headers=auth_info["headers"])
        assert resp.status_code == 200
        body = resp.json()
        ids = sorted(c["id"] for c in body)
        assert ids == ["cred-A", "cred-B"]
        names = sorted(c["device_name"] for c in body)
        assert names == ["Mac", "iPhone"]

    def test_add_credential_start_offers_options_for_the_session(self, client, auth_info):
        """The add-passkey door (#376). /api/auth/register/start cannot do
        this — it 409s for an email that already has a credential — so an
        account could hold exactly one passkey and no second device."""
        self._seed_credential(auth_info["user_id"], "AQIDBA", "Mac")

        resp = client.post("/api/account/credentials/start", headers=auth_info["headers"])

        assert resp.status_code == 200, resp.text
        options = resp.json()["options"]
        assert options["challenge"]
        assert options["user"]["name"] == "test@example.com"
        # The passkey already held is excluded, so the browser refuses to
        # enrol the same authenticator twice instead of making a duplicate.
        assert [c["id"] for c in options["excludeCredentials"]] == ["AQIDBA"]
        # No token: the caller already holds a session, and a second would
        # have to be revoked on logout like the first.
        assert "token" not in resp.json()

    def test_adding_a_passkey_takes_a_fresh_sign_in(self, client, auth_info):
        """A stale session that could add its own passkey would then pass
        the fresh sign-in that making an assistant token asks for, with it."""
        stale = signed_in(auth_info["user_id"], timedelta(minutes=11))
        resp = client.post("/api/account/credentials/start", headers=stale)
        assert resp.status_code == 403
        assert resp.json()["code"] == "REAUTH_REQUIRED"

    def test_add_credential_verify_without_a_start_is_400(self, client, auth_info):
        resp = client.post(
            "/api/account/credentials/verify",
            json={"credential": {"id": "whatever"}},
            headers=auth_info["headers"],
        )
        assert resp.status_code == 400, resp.text

    def test_a_passkeys_name_is_bounded(self, client, auth_info):
        """Every name is in the one list a passkey is removed from, so a name
        of megabytes would keep the person from seeing any of them."""
        resp = client.post(
            "/api/account/credentials/verify",
            json={"credential": {"id": "whatever"}, "device_name": "x" * 101},
            headers=auth_info["headers"],
        )
        assert resp.status_code == 422, resp.text

    def test_account_endpoints_require_auth(self, client):
        for method, path in [
            ("GET", "/api/account/me"),
            ("POST", "/api/account/refresh"),
            ("GET", "/api/account/credentials"),
            ("POST", "/api/account/credentials/start"),
            ("POST", "/api/account/credentials/verify"),
            ("DELETE", "/api/account/credentials/anything"),
        ]:
            resp = client.request(method, path)
            assert resp.status_code == 401, f"{method} {path} should require auth"


class TestAuthRouterErrorPaths:
    """Error-path coverage for the unauthenticated /api/auth/*
    endpoints that plain HTTP reaches; whole ceremonies are in
    `test_api_passkeys.py`."""

    def _db(self):
        import os

        from pymongo import MongoClient

        dsn = os.environ.get("DB_DSN", "mongodb://localhost:27017")
        db_name = os.environ.get("DB_NAME", "beats_test")
        sync_client = MongoClient(dsn)
        return sync_client, sync_client[db_name]

    def test_register_start_existing_email_with_credentials_returns_409(self, client):
        """A user row with at least one credential → 409 on
        register/start (the email is "really registered"). Pin the
        409 vs the 200 orphan-retry path (test_orphan_user_can_retry_register_start
        covers the 200 case)."""
        from bson import ObjectId

        sync_client, db = self._db()
        email = "already-registered@example.com"
        user_id = ObjectId()
        db.users.insert_one({"_id": user_id, "email": email, "display_name": "Already"})
        # Add a credential — turns the user from orphan into "real"
        db.credentials.insert_one(
            {
                "user_id": str(user_id),
                "credential_id": "cred-existing",
                "public_key": "pk",
                "sign_count": 0,
                "created_at": "2026-04-01T00:00:00",
            }
        )
        sync_client.close()

        resp = client.post(
            "/api/auth/register/start",
            json={"email": email, "display_name": "Retry"},
        )
        assert resp.status_code == 409
        assert "already registered" in resp.json()["detail"].lower()

    def test_register_verify_without_pending_returns_400(self, client):
        """POST /register/verify before /register/start was called
        → 400 "No pending registration found". Pin the user-facing
        envelope so an attacker who skips the challenge step gets
        a clear error rather than crashing the verify path."""
        resp = client.post(
            "/api/auth/register/verify",
            json={
                "credential": {
                    "id": "fake",
                    "rawId": "fake",
                    "response": {},
                    "type": "public-key",
                },
                "device_name": "Test",
            },
        )
        assert resp.status_code == 400
        assert "No pending registration" in resp.json()["detail"]

    def test_login_verify_with_invalid_credential_returns_401(self, client):
        """POST /login/verify without a pending challenge / with an
        unknown credential → 401. Pin the 401 envelope (ValueError
        from WebAuthnManager.verify_authentication maps to
        UNAUTHORIZED, not BAD_REQUEST)."""
        resp = client.post(
            "/api/auth/login/verify",
            json={
                "credential": {
                    "id": "nonexistent-cred",
                    "rawId": "nonexistent-cred",
                    "response": {},
                    "type": "public-key",
                }
            },
        )
        assert resp.status_code == 401

    def test_login_options_returns_options_dict(self, client):
        """GET /login/options returns a dict with rpId + challenge +
        empty allowCredentials. Pin the empty allowCredentials list
        so a regression doesn't start leaking registered credential
        IDs to unauthenticated callers (would let an attacker
        enumerate user existence)."""
        resp = client.get("/api/auth/login/options")
        assert resp.status_code == 200
        opts = resp.json()["options"]
        assert "challenge" in opts
        assert opts["allowCredentials"] == []
        assert "rpId" in opts


class TestRateLimiting:
    """Test that auth endpoints are rate-limited."""

    def test_login_options_rate_limited(self, client):
        """GET /api/auth/login/options is rate-limited after repeated requests."""
        for _ in range(10):
            client.get("/api/auth/login/options")

        response = client.get("/api/auth/login/options")
        assert response.status_code == 429

    def test_an_exhausted_auth_route_answers_in_the_envelope(self, client):
        """slowapi's own handler answered `{"error": ...}`, which none of the
        clients parse. A 429 is an error like any other: `{detail, code}`, and
        a `Retry-After` within the minute the limit counts over."""
        for _ in range(10):
            client.get("/api/auth/login/options")

        response = client.get("/api/auth/login/options")
        assert response.status_code == 429
        body = response.json()
        assert set(body) == {"detail", "code"}
        assert body["code"] == "RATE_LIMITED"
        assert "10 per 1 minute" in body["detail"]
        assert 1 <= int(response.headers["Retry-After"]) <= 60

    def test_pair_exchange_rate_limited(self, client):
        """POST /api/device/pair/exchange is rate-limited.

        Endpoint is unauthenticated and accepts a 6-char base32 pairing
        code (~30 bits of entropy). Without a rate limit, an attacker
        with network access could grind through the keyspace. Cap is
        10/min — eleventh request in the same window must 429.
        """
        for _ in range(10):
            client.post(
                "/api/device/pair/exchange",
                json={"code": "AAAAAA", "device_name": "test"},
            )

        response = client.post(
            "/api/device/pair/exchange",
            json={"code": "AAAAAA", "device_name": "test"},
        )
        assert response.status_code == 429

    # -------- whose address a limit counts --------

    # Cloud Run's front end, as the uvicorn access log shows it: a proxy
    # .env.test trusts, as terraform does.
    FRONT_END = "169.254.169.126"

    def test_visitors_behind_the_proxy_get_a_bucket_each(self, client):
        """Behind Cloud Run every request came from the front end's address, so
        every visitor shared one bucket: one script could lock everyone out of
        signing in. The limit counts per address the proxy appended."""
        first = {"X-Forwarded-For": "203.0.113.1"}
        second = {"X-Forwarded-For": "203.0.113.2"}
        with arriving_from(client, self.FRONT_END) as proxy:
            for _ in range(10):
                assert proxy.get("/api/auth/login/options", headers=first).status_code == 200
            assert proxy.get("/api/auth/login/options", headers=first).status_code == 429
            assert proxy.get("/api/auth/login/options", headers=second).status_code == 200

    def test_a_visitor_cannot_write_itself_a_fresh_bucket(self, client):
        """Entries left of the one the proxy appended are the client's own
        words; a new one on every request must not reset its count."""
        with arriving_from(client, self.FRONT_END) as proxy:
            for i in range(10):
                spoofed = {"X-Forwarded-For": f"198.51.100.{i}, 203.0.113.1"}
                proxy.get("/api/auth/login/options", headers=spoofed)

            again = {"X-Forwarded-For": "198.51.100.99, 203.0.113.1"}
            assert proxy.get("/api/auth/login/options", headers=again).status_code == 429

    def test_a_peer_that_is_no_trusted_proxy_is_not_believed(self, client):
        """Straight from a peer that is not a trusted proxy, X-Forwarded-For is
        only the caller's claim: the limit counts the peer."""
        for i in range(10):
            client.get("/api/auth/login/options", headers={"X-Forwarded-For": f"198.51.100.{i}"})

        claimed = {"X-Forwarded-For": "198.51.100.99"}
        assert client.get("/api/auth/login/options", headers=claimed).status_code == 429
