"""The OAuth integration routers, and single sign-on over HTTP.

Split out of `test_api.py` at the size ceiling (CLAUDE.md § Conventions); the
harness is `conftest.py`'s and the shared fixtures `api_helpers.py`'s.
"""

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from bson import ObjectId

from api_helpers import signed_in
from beats.api.dependencies import get_settings
from beats.auth import account_access
from fake_idp import ISSUER, REDIRECT_URI, FakeIdP


class TestOAuthIntegrationRouters:
    """Cross-cutting tests for the OAuth integration routers
    (calendar, github), which follow one pattern: auth-url,
    connect, status, disconnect, plus a domain-specific fetch
    endpoint; and what is left of fitbit and oura, which can
    only be removed.

    These routers were at 56-74% coverage — most uncovered lines
    are simple thin-wrapper endpoint bodies that only run when an
    actual request hits them. Pin the URL/method mapping +
    response shape so a refactor of the dependency injection or
    response model can't silently break the OAuth callbacks.

    The auth-url + status-disconnected + disconnect-when-empty
    paths don't need any external HTTP and run against the empty
    auth_info user. Connected-state tests seed the integration
    doc directly in Mongo."""

    def _db(self):
        import os

        from pymongo import MongoClient

        dsn = os.environ.get("DB_DSN", "mongodb://localhost:27017")
        db_name = os.environ.get("DB_NAME", "beats_test")
        sync_client = MongoClient(dsn)
        return sync_client, sync_client[db_name]

    @pytest.fixture(autouse=True)
    def _reset_integrations(self, auth_info):
        """Drop all integration docs after each test — so the
        connected and disconnected variants don't bleed."""
        sync_client, db = self._db()
        try:
            yield
        finally:
            for coll in (
                "calendar_integrations",
                "github_integrations",
                "fitbit_integrations",
                "oura_integrations",
            ):
                db[coll].delete_many({"user_id": auth_info["user_id"]})
            sync_client.close()

    # -------- who asked --------

    @pytest.fixture
    def exchanged(self, monkeypatch) -> list[str]:
        """The codes that reached a service: none does in a test."""
        from beats.domain.calendar import CalendarService
        from beats.domain.github import GitHubService
        from beats.domain.models import CalendarIntegration, GitHubIntegration

        codes: list[str] = []
        for service, made in (
            (CalendarService, CalendarIntegration(access_token="t", refresh_token="r")),
            (GitHubService, GitHubIntegration(access_token="t")),
        ):

            async def exchange(_self, code: str, made=made):
                codes.append(code)
                return made

            monkeypatch.setattr(service, "exchange_code", exchange)
        return codes

    @staticmethod
    def _state(client, service: str, headers) -> str:
        url = client.get(f"/api/{service}/auth-url", headers=headers).json()["url"]
        (state,) = parse_qs(urlsplit(url).query)["state"]
        return state

    @pytest.mark.parametrize(
        ("service", "client_of"), [("calendar", "google"), ("github", "github")]
    )
    def test_a_service_is_available_with_its_id_and_its_secret(
        self, client, auth_info, monkeypatch, service, client_of
    ):
        """Without them its address leads to the provider's error page."""
        settings = get_settings()

        def available() -> bool:
            return client.get(f"/api/{service}/status", headers=auth_info["headers"]).json()[
                "available"
            ]

        monkeypatch.setattr(settings, f"{client_of}_client_id", "an-id")
        monkeypatch.setattr(settings, f"{client_of}_client_secret", "")
        assert available() is False
        monkeypatch.setattr(settings, f"{client_of}_client_secret", "a-secret")
        assert available() is True

    @pytest.mark.parametrize("service", ["calendar", "github"])
    def test_a_service_is_connected_by_the_account_that_asked(
        self, client, mongo, auth_info, exchanged, service
    ):
        """A link with a stranger's code would otherwise put the stranger's
        calendar or commits on the account of whoever opened it."""
        connect = f"/api/{service}/connect"
        mine = auth_info["headers"]
        another = "calendar" if service != "calendar" else "github"
        eve = mongo.users.insert_one({"email": f"eve-{service}@example.test"}).inserted_id
        stranger = signed_in(str(eve))
        for state in (
            None,
            "",
            "soon.x",
            "99999999999.x",
            self._state(client, service, stranger),
            self._state(client, another, mine),
        ):
            sent = {"code": "theirs"} | ({} if state is None else {"state": state})
            refused = client.post(connect, params=sent, headers=mine)
            assert refused.status_code == 400, (state, refused.text)
            assert refused.json()["code"] == "INTEGRATION_STATE_INVALID"
        assert exchanged == []

        sent = {"code": "mine", "state": self._state(client, service, mine)}
        assert client.post(connect, params=sent, headers=mine).status_code == 200
        assert exchanged == ["mine"]

    def test_and_not_long_after_asking(self, client, auth_info, exchanged, monkeypatch):
        from beats.auth import integration_state

        monkeypatch.setattr(integration_state, "STATE_TTL_SECONDS", -1)
        sent = {"code": "late", "state": self._state(client, "github", auth_info["headers"])}
        late = client.post("/api/github/connect", params=sent, headers=auth_info["headers"])
        assert late.json()["code"] == "INTEGRATION_STATE_INVALID"
        assert exchanged == []

    # -------- /api/calendar --------

    def test_calendar_auth_url_returns_google_consent_url(self, client, auth_info):
        """GET /api/calendar/auth-url returns the Google OAuth URL.
        Pin so a regression doesn't silently change the URL host
        or strip required params."""
        resp = client.get("/api/calendar/auth-url", headers=auth_info["headers"])
        assert resp.status_code == 200
        url = resp.json()["url"]
        assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
        # The two refresh-token-critical params must be in the URL
        assert "access_type=offline" in url
        assert "prompt=consent" in url

    def test_calendar_status_connected_when_integration_exists(self, client, auth_info):
        """GET /api/calendar/status with a connected integration →
        connected: True, provider: 'google'. Pin the response
        shape — the UI's Settings → Integrations panel binds
        directly to these keys."""
        sync_client, db = self._db()
        db.calendar_integrations.insert_one(
            {
                "user_id": auth_info["user_id"],
                "provider": "google",
                "access_token": "ya29",
                "refresh_token": "rt",
                "enabled": True,
            }
        )
        sync_client.close()
        resp = client.get("/api/calendar/status", headers=auth_info["headers"])
        assert resp.status_code == 200
        body = resp.json()
        assert body["connected"] is True
        assert body["provider"] == "google"

    def test_calendar_status_disconnected_when_no_doc(self, client, auth_info):
        """GET /api/calendar/status with no integration → connected:
        False, provider: None. Pin so the UI can render the
        "Connect Calendar" button on first load."""
        resp = client.get("/api/calendar/status", headers=auth_info["headers"])
        assert resp.status_code == 200
        body = resp.json()
        assert body["connected"] is False
        assert body["provider"] is None

    def test_calendar_events_empty_when_not_connected(self, client, auth_info):
        """GET /api/calendar/events without an integration → []
        (not 500, not "connection required" error). Pin so the
        coach's day context falls through gracefully when the
        user hasn't connected calendar."""
        resp = client.get("/api/calendar/events", headers=auth_info["headers"])
        assert resp.status_code == 200
        assert resp.json() == []

    def test_calendar_disconnect_returns_false_when_not_connected(self, client, auth_info):
        """DELETE /api/calendar/disconnect without an integration →
        disconnected: False (idempotent). Pin so a "disconnect"
        button click on an already-disconnected account doesn't
        500 the user."""
        resp = client.delete("/api/calendar/disconnect", headers=auth_info["headers"])
        assert resp.status_code == 200
        assert resp.json()["disconnected"] is False

    # -------- /api/github --------

    def test_github_auth_url_returns_github_consent_url(self, client, auth_info):
        """GET /api/github/auth-url returns the GitHub OAuth URL."""
        resp = client.get("/api/github/auth-url", headers=auth_info["headers"])
        assert resp.status_code == 200
        url = resp.json()["url"]
        assert url.startswith("https://github.com/login/oauth/authorize?")

    def test_github_status_connected_when_integration_exists(self, client, auth_info):
        """Status reports github_username when connected. Pin so
        the UI can show "Connected as @ahmed" rather than a
        generic "Connected" label. The key is `github_username`
        (not `username`) — pin so a UI rename can't drift."""
        sync_client, db = self._db()
        db.github_integrations.insert_one(
            {
                "user_id": auth_info["user_id"],
                "access_token": "gho_x",
                "github_username": "ahmed",
                "enabled": True,
            }
        )
        sync_client.close()
        resp = client.get("/api/github/status", headers=auth_info["headers"])
        assert resp.status_code == 200
        body = resp.json()
        assert body["connected"] is True
        assert body["github_username"] == "ahmed"

    def test_github_status_disconnected_when_no_doc(self, client, auth_info):
        resp = client.get("/api/github/status", headers=auth_info["headers"])
        assert resp.status_code == 200
        body = resp.json()
        assert body["connected"] is False
        assert body["github_username"] is None

    def test_github_disconnect_returns_true_when_connected(self, client, auth_info):
        """DELETE /api/github/disconnect with a connected integration
        → disconnected:True and the doc is gone. Pin so the
        Settings → Integrations panel's "Disconnect" button reflects
        actual state change (mirrors the calendar disconnect
        contract)."""
        sync_client, db = self._db()
        db.github_integrations.insert_one(
            {
                "user_id": auth_info["user_id"],
                "access_token": "gho_x",
                "github_username": "ahmed",
                "enabled": True,
            }
        )
        sync_client.close()
        resp = client.delete("/api/github/disconnect", headers=auth_info["headers"])
        assert resp.status_code == 200
        assert resp.json()["disconnected"] is True
        # Confirm the doc is gone
        sync_client, db = self._db()
        assert db.github_integrations.count_documents({"user_id": auth_info["user_id"]}) == 0
        sync_client.close()

    # -------- /api/fitbit --------

    @pytest.mark.parametrize(
        ("method", "path", "sent", "code"),
        [
            ("GET", "/api/fitbit/auth-url", {}, "FITBIT_CLOSED"),
            ("POST", "/api/fitbit/connect", {"params": {"code": "c"}}, "FITBIT_CLOSED"),
            ("POST", "/api/oura/connect", {"json": {"access_token": "pat"}}, "OURA_TOKENS_ENDED"),
        ],
    )
    def test_a_service_that_closed_says_so(
        self, client, mongo, auth_info, method, path, sent, code
    ):
        """The apps already installed still offer both, and show the API's words."""
        gone = client.request(method, path, headers=auth_info["headers"], **sent)
        assert gone.status_code == 410
        assert gone.json()["code"] == code
        assert "can't be connected any more" in gone.json()["detail"]
        assert mongo.oura_integrations.count_documents({}) == 0

    def test_fitbit_status_connected_reports_user_id(self, client, auth_info):
        """GET /api/fitbit/status with a connected integration →
        connected:True, fitbit_user_id from the doc. Pin the
        snake_case key (NOT camelCase) so the iOS companion's
        JSONDecodable model doesn't drift."""
        from datetime import UTC, datetime, timedelta

        sync_client, db = self._db()
        db.fitbit_integrations.insert_one(
            {
                "user_id": auth_info["user_id"],
                "access_token": "at",
                "refresh_token": "rt",
                "token_expiry": datetime.now(UTC) + timedelta(hours=1),
                "fitbit_user_id": "fb-user-99",
                "enabled": True,
            }
        )
        sync_client.close()
        resp = client.get("/api/fitbit/status", headers=auth_info["headers"])
        assert resp.status_code == 200
        body = resp.json()
        assert body["connected"] is True
        assert body["fitbit_user_id"] == "fb-user-99"

    def test_fitbit_disconnect_returns_true_when_connected(self, client, auth_info):
        """DELETE /api/fitbit/disconnect with an existing integration
        → disconnected:True (and the row is gone). Pin so the
        Settings → Integrations panel's "Disconnect" button reflects
        the actual state change."""
        from datetime import UTC, datetime, timedelta

        sync_client, db = self._db()
        db.fitbit_integrations.insert_one(
            {
                "user_id": auth_info["user_id"],
                "access_token": "at",
                "refresh_token": "rt",
                "token_expiry": datetime.now(UTC) + timedelta(hours=1),
                "fitbit_user_id": "fb",
                "enabled": True,
            }
        )
        sync_client.close()
        resp = client.delete("/api/fitbit/disconnect", headers=auth_info["headers"])
        assert resp.status_code == 200
        assert resp.json()["disconnected"] is True

    # -------- /api/oura --------

    def test_oura_status_connected_reports_user_id(self, client, auth_info):
        """GET /api/oura/status with a connected integration →
        connected:True, oura_user_id. Same shape pattern as Fitbit."""
        sync_client, db = self._db()
        db.oura_integrations.insert_one(
            {
                "user_id": auth_info["user_id"],
                "access_token": "pat",
                "oura_user_id": "oura-user-7",
                "enabled": True,
            }
        )
        sync_client.close()
        resp = client.get("/api/oura/status", headers=auth_info["headers"])
        assert resp.status_code == 200
        body = resp.json()
        assert body["connected"] is True
        assert body["oura_user_id"] == "oura-user-7"

    def test_oura_disconnect_returns_false_when_not_connected(self, client, auth_info):
        """DELETE /api/oura/disconnect without an integration →
        disconnected: False. Same idempotent contract as
        calendar/disconnect."""
        resp = client.delete("/api/oura/disconnect", headers=auth_info["headers"])
        assert resp.status_code == 200
        assert resp.json()["disconnected"] is False

    # -------- Auth wall — unauthenticated requests rejected --------

    def test_calendar_auth_url_requires_auth(self, client):
        """GET /api/calendar/auth-url without a token → 401.
        Pin the auth gate so an unauthenticated caller can't
        even discover the OAuth flow start URL."""
        resp = client.get("/api/calendar/auth-url")
        assert resp.status_code == 401

    def test_oura_status_requires_auth(self, client):
        resp = client.get("/api/oura/status")
        assert resp.status_code == 401


# Single sign-on — the second front door


class TestSSOAPI:
    """/api/auth/sso/* and /api/account/sso/*.

    The provider is `fake_idp.FakeIdP` (a real token endpoint's checks, real
    RS256 tokens) swapped in through the `get_oidc_registry` dependency, so
    these exercise the real HTTP contract — the flow stored in Mongo and taken
    once, status codes, error envelope codes — with the browser's trip through
    the provider's login page played by `FakeIdP.issue_code`.
    """

    @pytest.fixture(autouse=True)
    def _sso_env(self, auth_info, mongo, monkeypatch):
        from bson import ObjectId

        from beats.api.ways_in import get_oidc_registry
        from beats.auth.oidc import OIDCRegistry
        from beats.settings import settings
        from server import app

        self.open_idp = FakeIdP(provider_id="open", name="Open IdP")
        self.closed_idp = FakeIdP(provider_id="closed", name="Closed IdP")
        self.closed = self.closed_idp.provider()
        registry = OIDCRegistry([self.open_idp.provider(allow_signup=True), self.closed])
        app.dependency_overrides[get_oidc_registry] = lambda: registry
        monkeypatch.setattr(settings, "oidc_redirect_uri", REDIRECT_URI)

        # Drop anything an earlier test in this class linked or created, but
        # keep the fixture user the JWT in auth_info points at.
        mongo.users.delete_many({"_id": {"$ne": ObjectId(auth_info["user_id"])}})
        mongo.users.update_one(
            {"_id": ObjectId(auth_info["user_id"])},
            {"$set": {"identities": []}, "$unset": {"sso_provisioned": ""}},
        )
        mongo.credentials.delete_many({})
        mongo.sso_flows.delete_many({})
        yield
        app.dependency_overrides.pop(get_oidc_registry, None)
        from beats import platform_controls

        mongo.platform_controls.delete_many({})
        mongo.signup_network_counts.delete_many({})
        platform_controls.clear()

    def _start(self, client, provider: str, headers=None) -> dict:
        path = f"/api/account/sso/{provider}/link" if headers else f"/api/auth/sso/{provider}/start"
        resp = client.post(path, headers=headers or {})
        assert resp.status_code == 200, resp.text
        return resp.json()

    def _round_trip(self, client, idp, *, headers=None, sub="idp-user-1", **claims):
        """Start, sign in at the provider, and post the code back."""
        started = self._start(client, idp.provider_id, headers)
        code = idp.issue_code(started["authorize_url"], sub=sub, **claims)
        return client.post(
            "/api/auth/sso/complete",
            json={"code": code, "state": started["state"]},
            headers=headers or {},
        )

    def _theirs(self, mongo, **fields) -> None:
        """Somebody else's account, which the open provider's usual user signs in to."""
        identity = {"provider": "open", "issuer": ISSUER, "subject": "idp-user-1"}
        linked = {**identity, "linked_at": "2026-12-01T00:00:00+00:00"}
        mongo.users.insert_one({"email": "eve@example.com", "identities": [linked], **fields})

    # -------- providers --------

    def test_lists_the_configured_providers_in_order(self, client):
        resp = client.get("/api/auth/sso/providers")
        assert resp.status_code == 200
        assert resp.json() == {
            "providers": [
                {"id": "open", "name": "Open IdP"},
                {"id": "closed", "name": "Closed IdP"},
            ]
        }

    def test_an_unknown_provider_is_404(self, client):
        resp = client.post("/api/auth/sso/nope/start")
        assert resp.status_code == 404
        assert resp.json()["code"] == "SSO_UNKNOWN_PROVIDER"

    def test_an_unreachable_provider_is_503(self, client):
        self.open_idp.discovery_issuer = "https://elsewhere.test"
        resp = client.post("/api/auth/sso/open/start")
        assert resp.status_code == 503
        assert resp.json()["code"] == "SSO_UNAVAILABLE"

    # -------- sign-in --------

    def test_a_web_app_that_cannot_ask_makes_no_account(self, client, mongo):
        """One from before the question: it says what to do (`test_api_sso_sign_ups.py`
        has the question)."""
        before = mongo.users.count_documents({})
        resp = self._round_trip(client, self.open_idp)
        assert (resp.status_code, resp.json()["code"]) == (409, "SSO_ASKS_FIRST")
        assert mongo.users.count_documents({}) == before

    def test_a_closed_provider_does_not_create_accounts(self, client):
        resp = self._round_trip(client, self.closed_idp)
        assert resp.status_code == 403
        assert resp.json()["code"] == "SSO_SIGNUP_CLOSED"

    def test_a_state_finishes_one_sign_in_and_no_more(self, client):
        started = self._start(client, "open")
        code = self.open_idp.issue_code(started["authorize_url"])
        body = {"code": code, "state": started["state"], "can_ask": True}
        assert client.post("/api/auth/sso/complete", json=body).status_code == 200
        replay = client.post("/api/auth/sso/complete", json=body)
        assert replay.status_code == 400
        assert replay.json()["code"] == "SSO_FLOW_EXPIRED"

    def test_an_expired_flow_is_refused(self, client, mongo):
        started = self._start(client, "open")
        code = self.open_idp.issue_code(started["authorize_url"])
        mongo.sso_flows.update_many(
            {}, {"$set": {"expires_at": datetime.now(UTC) - timedelta(seconds=1)}}
        )
        resp = client.post("/api/auth/sso/complete", json={"code": code, "state": started["state"]})
        assert resp.json()["code"] == "SSO_FLOW_EXPIRED"

    def test_a_callback_of_its_own_is_used_by_a_web_app_that_has_one(
        self, client, auth_info, monkeypatch
    ):
        own = f"{REDIRECT_URI}/closed"
        monkeypatch.setattr(self.closed, "config", self.closed_idp.settings(redirect_uri=own))
        mine = {"own_callback": True}
        shared, named = {"provider": None}, {"provider": "closed"}
        ours = {**named, "iss": self.closed.config.issuer}

        def finish(body, came_back):
            headers = auth_info["headers"]
            started = client.post("/api/account/sso/closed/link", headers=headers, json=body).json()
            code = self.closed_idp.issue_code(started["authorize_url"])
            sent = {"code": code, "state": started["state"], "came_back": came_back}
            return client.post("/api/auth/sso/complete", json=sent, headers=headers)

        assert finish(None, None).status_code == 200
        assert finish(mine, named).status_code == 200
        # And by every other door they leave through.
        for door in ("/api/auth/sso/closed/start", "/api/account/reauth/provider/closed"):
            started = client.post(door, headers=auth_info["headers"], json=mine).json()
            assert parse_qs(urlsplit(started["authorize_url"]).query)["redirect_uri"] == [own]

        traded = len(self.closed_idp.token_requests)
        for body, came_back, says_iss in (
            # Another provider's browser, or ours sent to the wrong one.
            (mine, shared, False),
            (mine, None, False),
            (None, named, False),
            (mine, {**named, "iss": "https://elsewhere.test"}, False),
            # One that always says who it is, and didn't.
            (mine, named, True),
        ):
            self.closed_idp.advertises_iss = says_iss
            self.closed._metadata = None
            assert finish(body, came_back).status_code == 400, came_back
        # Nor did the provider it was held against hear of a code that may be another's.
        assert len(self.closed_idp.token_requests) == traded
        assert finish(mine, ours).status_code == 200

    def test_a_code_the_provider_refuses_is_400(self, client):
        started = self._start(client, "open")
        resp = client.post(
            "/api/auth/sso/complete", json={"code": "forged", "state": started["state"]}
        )
        assert resp.status_code == 400
        assert resp.json()["code"] == "SSO_REJECTED"

    def test_a_sign_in_logs_nothing_that_names_the_account(self, client, auth_info, caplog):
        """PRIVACY.md promises that nothing downstream records which door was
        used. A line naming the account during this request — the door's own,
        or the session manager's beside it — is such a record, kept 30 days in
        Cloud Logging. The passkey door has the same pin in `test_webauthn.py`."""
        import logging

        linked = self._round_trip(client, self.closed_idp, headers=auth_info["headers"])
        assert linked.status_code == 200, linked.text

        caplog.clear()  # linking names the account, by design: that is not a sign-in
        with caplog.at_level(logging.INFO, logger="beats"):
            signed_in = self._round_trip(client, self.closed_idp)

        assert signed_in.status_code == 200, signed_in.text
        assert caplog.records, "the sign-in still says that it happened"
        for record in caplog.records:
            assert auth_info["user_id"] not in record.getMessage()
            assert "test@example.com" not in record.getMessage()

    # -------- linking --------

    def test_link_then_sign_in_with_the_identity(self, client, auth_info):
        resp = self._round_trip(client, self.closed_idp, headers=auth_info["headers"])
        assert resp.status_code == 200, resp.text
        assert resp.json() == {
            "intent": "link",
            "provider": "closed",
            "token": None,
            "first_time": None,
            "done": None,
            "second_factor": None,
        }

        before = client.get("/api/account/me", headers=auth_info["headers"]).json()

        # Linked, so even the provider that creates no accounts signs in.
        signed_in = self._round_trip(client, self.closed_idp, email="new@example.com")
        assert signed_in.status_code == 200
        token = signed_in.json()["token"]
        me = client.get("/api/account/me", headers={"Authorization": f"Bearer {token}"}).json()
        assert me["email"] == "test@example.com"
        # The sign-in wrote the identity's new address and left when it was
        # linked: the web app tells a new link by that.
        assert me["identities"][0]["email"] == "new@example.com"
        assert me["identities"][0]["linked_at"] == before["identities"][0]["linked_at"]

    def test_a_link_finishes_only_in_the_session_that_started_it(
        self, client, auth_info, other_auth_headers
    ):
        started = self._start(client, "closed", auth_info["headers"])
        code = self.closed_idp.issue_code(started["authorize_url"])
        body = {"code": code, "state": started["state"]}
        for headers in ({}, other_auth_headers):
            resp = client.post("/api/auth/sso/complete", json=body, headers=headers)
            assert resp.status_code in (400, 403)
        # The first attempt spent the flow; neither linked anything.
        me = client.get("/api/account/me", headers=auth_info["headers"]).json()
        assert me["identities"] == []

    def test_nor_once_that_session_was_ended_on_another_instance(self, client, auth_info, mongo):
        """This one still has the account in its cache, for half a minute."""
        started = self._start(client, "closed", auth_info["headers"])
        code = self.closed_idp.issue_code(started["authorize_url"])
        account = {"_id": ObjectId(auth_info["user_id"])}
        cut = datetime.now(UTC) + timedelta(seconds=2)
        mongo.users.update_one(account, {"$set": {"sessions_valid_after": cut}})
        try:
            body = {"code": code, "state": started["state"]}
            resp = client.post("/api/auth/sso/complete", json=body, headers=auth_info["headers"])
            assert resp.status_code == 401, resp.text
            assert not mongo.users.find_one(account).get("identities")
        finally:
            mongo.users.update_one(account, {"$unset": {"sessions_valid_after": ""}})
            account_access.clear()

    def test_an_identity_on_another_account_cannot_be_linked(self, client, mongo, auth_info):
        self._theirs(mongo)
        resp = self._round_trip(client, self.open_idp, headers=auth_info["headers"])
        assert resp.status_code == 409
        assert resp.json()["code"] == "SSO_ALREADY_LINKED"

    def test_linking_takes_a_fresh_sign_in(self, client, auth_info, mongo):
        """A linked identity signs in long after the session that linked it,
        so a stale session may not link one of its own."""
        stale = signed_in(auth_info["user_id"], timedelta(minutes=11))
        resp = client.post("/api/account/sso/open/link", headers=stale)
        assert resp.status_code == 403
        assert resp.json()["code"] == "REAUTH_REQUIRED"
        assert mongo.sso_flows.count_documents({}) == 0

    def test_a_link_is_finished_by_the_sign_in_that_started_it(self, client, auth_info, mongo):
        """Starting takes a recent sign-in, so an older session of the same
        account must not finish what that one began."""
        stale = signed_in(auth_info["user_id"], timedelta(hours=1))
        started = self._start(client, "open", auth_info["headers"])
        code = self.open_idp.issue_code(started["authorize_url"], sub="idp-user-1")
        body = {"code": code, "state": started["state"]}
        resp = client.post("/api/auth/sso/complete", json=body, headers=stale)
        assert resp.status_code == 403, resp.text
        assert resp.json()["code"] == "SSO_SESSION_MISMATCH"
        user = mongo.users.find_one({"_id": ObjectId(auth_info["user_id"])})
        assert not user.get("identities")

    def test_linking_needs_a_session(self, client):
        assert client.post("/api/account/sso/open/link").status_code == 401

    def test_a_suspended_account_cannot_sign_in_through_a_provider(self, client, mongo):
        """The door refuses after the code exchange, so only someone the
        provider vouched for learns that the account is suspended — and the
        refusal carries the address to write to."""
        from beats.brand import CONTACT_EMAIL

        self._theirs(
            mongo,
            suspended_at=datetime.now(UTC).isoformat(),
            suspended_kind="abuse",
            suspended_by="test",
            suspended_reason="testing",
        )

        resp = self._round_trip(client, self.open_idp)

        assert resp.status_code == 403, resp.text
        assert resp.json()["code"] == "ACCOUNT_SUSPENDED"
        assert CONTACT_EMAIL in resp.json()["detail"]
