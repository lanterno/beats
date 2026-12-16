"""An assistant that signs in to LifePete (docs/mcp.md).

What each side depends on: the client, that it finds its way from a 401 to a
token by the standards' names; the person, that nobody is let in but by them,
to more than they chose or for longer, and that the list in Settings ends it.
The refusals are most of it, since each is a way in for somebody else.

`beats/test_client_metadata.py` holds how a client's own document is fetched;
here it is handed over (`describing`), and no test opens a connection.
"""

import asyncio
import hashlib
from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId

from api_helpers import _create_project, _pair_device, signed_in
from beats.auth import account_access, oauth
from beats.auth.mcp_tokens import is_well_formed
from beats.infrastructure.database import Database
from beats.infrastructure.erasure import erase_account
from beats.settings import settings
from conftest import OPERATOR_ORIGIN
from mcp_helpers import (
    ACCEPT,
    CLIENT_ID,
    LOOPBACK,
    VERIFIER,
    WEBSITE,
    _approve,
    _asking,
    _bearer,
    _call,
    _data,
    _document,
    _exchange,
    _landed,
    _mint,
    _rpc,
    _sign_in,
    describing,
)

ISSUER = "http://localhost:8080"
CHECK = "/api/oauth/authorization/check"
DECLINE = "/api/oauth/authorization/decline"
TOKENS = "/api/account/mcp-tokens"


@pytest.fixture(autouse=True)
def _nobody_signed_in(mongo):
    for collection in (mongo.mcp_tokens, mongo.oauth_tokens, mongo.oauth_codes):
        collection.delete_many({})


@pytest.fixture
def auth_headers(auth_info) -> dict[str, str]:
    """A session signed in just now, which letting an assistant in takes."""
    return signed_in(auth_info["user_id"])


@pytest.fixture
def somebody(mongo) -> tuple[str, dict[str, str]]:
    """An account of its own, for what would end everybody else's: its id and
    a session."""
    user_id = str(ObjectId())
    mongo.users.insert_one({"_id": ObjectId(user_id), "email": f"{user_id}@example.com"})
    return user_id, signed_in(user_id)


@pytest.fixture
def described(client):
    with describing(client, _document()) as fetched:
        yield fetched


def _code(client, session, query: str | None = None, **choices) -> str:
    resp = _approve(client, session, query, **choices)
    assert resp.status_code == 200, resp.text
    return _landed(resp.json()["redirect_to"])["code"]


def _refresh(client, token: str, **fields):
    sent = {
        "grant_type": "refresh_token",
        "refresh_token": token,
        "client_id": CLIENT_ID,
        **fields,
    }
    return client.post("/api/oauth/token", data=sent)


def _command(operator_client, name: str, user_id: str, **args):
    """The operator's act on an account, its address typed back."""
    resp = operator_client.post(
        f"/api/operator/commands/{name}",
        json={"args": {"user_id": user_id, **args}, "confirmation": f"{user_id}@example.com"},
        headers={"Origin": OPERATOR_ORIGIN},
    )
    assert resp.status_code == 200, resp.text
    return resp


def _works(client, token: str) -> bool:
    status = _rpc(client, _bearer(token), "tools/list").status_code
    assert status in (200, 401)
    return status == 200


def _refused(resp, error: str) -> None:
    """RFC 6749's refusal, and not this API's envelope."""
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"] == error
    assert set(resp.json()) == {"error", "error_description"}
    assert resp.headers["cache-control"] == "no-store"


class TestFindingTheWay:
    def test_a_401_from_the_server_leads_to_the_documents(self, client):
        refused = _rpc(client, ACCEPT, "tools/list")
        assert refused.status_code == 401
        assert refused.json()["code"] == "MISSING_TOKEN"
        challenge = refused.headers["www-authenticate"]
        metadata = f"{ISSUER}/.well-known/oauth-protected-resource/api/mcp"
        assert challenge.startswith("Bearer ")
        assert f'resource_metadata="{metadata}"' in challenge
        # What it does not name, a client does not ask for, and the person
        # could not allow.
        assert 'scope="read write:timer write:notes write:time"' in challenge

        at_path = client.get("/.well-known/oauth-protected-resource/api/mcp")
        assert at_path.json()["resource"] == f"{ISSUER}/api/mcp"
        assert at_path.json()["authorization_servers"] == [ISSUER]
        assert at_path.json() == client.get("/.well-known/oauth-protected-resource").json()

        server = client.get("/.well-known/oauth-authorization-server").json()
        assert server["issuer"] == ISSUER
        assert server["token_endpoint"] == f"{ISSUER}/api/oauth/token"

    def test_a_token_that_does_not_work_is_told_so_too(self, client):
        for token in ("lpm_made-up", "lpa_made-up", "lpr_made-up", "lpc_made-up"):
            refused = _rpc(client, _bearer(token), "tools/list")
            assert refused.status_code == 401
            assert refused.json()["code"] == "INVALID_TOKEN"
            assert 'error="invalid_token"' in refused.headers["www-authenticate"]

    def test_no_other_routes_401_says_it(self, client):
        for headers in ({}, _bearer("lpa_made-up")):
            refused = client.get("/api/projects/", headers=headers)
            assert refused.status_code == 401
            assert "www-authenticate" not in refused.headers

    def test_the_api_and_the_web_app_may_be_on_two_origins(self, client, monkeypatch):
        monkeypatch.setattr(settings, "api_origin", "https://api.example.test")
        monkeypatch.setattr(settings, "webauthn_origin", "https://example.test")
        server = client.get(
            "/.well-known/oauth-authorization-server", headers={"Host": "evil.example"}
        ).json()
        assert server["issuer"] == "https://api.example.test"
        assert server["authorization_endpoint"] == "https://example.test/connect-assistant"
        assert server["token_endpoint"] == "https://api.example.test/api/oauth/token"

    def test_an_address_in_the_clear_offers_none_of_it(
        self, client, auth_headers, described, monkeypatch
    ):
        monkeypatch.setattr(settings, "api_origin", "http://192.168.1.20:6008")
        asked = (
            client.get("/.well-known/oauth-protected-resource/api/mcp"),
            client.get("/.well-known/oauth-authorization-server"),
            client.post(CHECK, json={"query": _asking()}, headers=auth_headers),
            _exchange(client, "lpc_x"),
        )
        for resp in asked:
            assert resp.status_code == 404
            assert resp.json()["code"] == "OAUTH_NOT_SERVED"
        assert "www-authenticate" not in _rpc(client, ACCEPT, "tools/list").headers
        # A pasted token works there as it did.
        assert _works(client, _mint(client, auth_headers)["token"])


class TestAsking:
    def _check(self, client, session, query: str):
        return client.post(CHECK, json={"query": query}, headers=session)

    def test_the_page_is_told_who_asks_for_what_and_where_the_answer_goes(
        self, client, auth_headers, described, mongo
    ):
        asked = _asking(scope="read write:notes offline_access")
        shown = self._check(client, auth_headers, asked).json()
        assert shown == {
            "client_name": "Desk Assistant",
            "client_domain": "assistant.example",
            "redirect_host": "127.0.0.1",
            "redirect_is_local": True,
            "scopes": ["read", "write:notes"],
            "redirect_to": None,
            "error": None,
        }
        site = self._check(client, auth_headers, _asking(redirect_uri=WEBSITE)).json()
        assert (site["redirect_host"], site["redirect_is_local"]) == ("assistant.example", False)
        # A client that names nothing asks for everything.
        assert site["scopes"] == ["read", "write:timer", "write:notes", "write:time"]
        assert mongo.oauth_codes.count_documents({}) == 0
        assert len(described) == 1, "the second is answered from what was read for the first"

    @pytest.mark.parametrize(
        "uri",
        [
            "http://127.0.0.1:53682/callback?more",
            "http://127.0.0.1:53682/other",
            "http://localhost:53682/callback",
            "http://127.0.0.1.evil.example/callback",
            "http://127.0.0.1@evil.example/callback",
            "https://127.0.0.1/callback",
            "https://assistant.example:8443/callback",
            "https://assistant.example/callback/",
            "https://assistant.example/callback?x=1",
            "https://ASSISTANT.example/callback",
            "https://evil.example\\@assistant.example/callback",
            "http://assistant.example/callback",
            "javascript:alert(1)",
            "cursor://callback",
            None,
        ],
    )
    def test_an_address_the_client_does_not_list_is_sent_nothing(
        self, client, auth_headers, described, uri
    ):
        for path in (CHECK, DECLINE, "/api/oauth/authorization/approve"):
            resp = client.post(
                path, json={"query": _asking(redirect_uri=uri)}, headers=auth_headers
            )
            assert resp.status_code == 400
            assert resp.json()["code"] == "OAUTH_REDIRECT_REFUSED"

    @pytest.mark.parametrize(
        "uri", ["http://assistant.example/callback", "cursor://callback", "javascript:alert(1)"]
    )
    def test_nor_one_it_lists_that_is_neither_https_nor_this_computer(
        self, client, auth_headers, uri
    ):
        with describing(client, _document(redirect_uris=[uri])):
            resp = self._check(client, auth_headers, _asking(redirect_uri=uri))
        assert resp.json()["code"] == "OAUTH_REDIRECT_REFUSED"

    def test_a_client_that_cannot_be_read_is_refused_in_one_sentence(self, client, auth_headers):
        said = set()
        for document in (None, b"<html>", _document(client_id=CLIENT_ID + "x")):
            with describing(client, document):
                resp = self._check(client, auth_headers, _asking())
            assert resp.status_code == 400
            assert resp.json()["code"] == "OAUTH_CLIENT_REFUSED"
            said.add(resp.json()["detail"])
        assert len(said) == 1

    @pytest.mark.parametrize(
        "query",
        [
            "",
            _asking(client_id=None),
            _asking() + "&state=again",
            _asking() + "&redirect_uri=https%3A%2F%2Fevil.example",
            _asking() + "&other=%ff",
            _asking(state="s" * 2049),
        ],
    )
    def test_half_a_request_or_one_that_says_a_thing_twice_goes_nowhere(
        self, client, auth_headers, described, query
    ):
        resp = self._check(client, auth_headers, query)
        assert resp.status_code == 400
        assert resp.json()["code"] == "OAUTH_REQUEST_INVALID"
        assert described == []

    @pytest.mark.parametrize(
        ("wrong", "error"),
        [
            ({"response_type": "token"}, "unsupported_response_type"),
            ({"response_type": None}, "invalid_request"),
            ({"code_challenge": None}, "invalid_request"),
            ({"code_challenge": "short"}, "invalid_request"),
            ({"code_challenge_method": "plain"}, "invalid_request"),
            ({"code_challenge_method": None}, "invalid_request"),
            ({"resource": "https://other.example/api/mcp"}, "invalid_target"),
            ({"resource": ISSUER}, "invalid_target"),
            ({"resource": f"{ISSUER}/api/mcp?tz=UTC&x=1"}, "invalid_target"),
            ({"resource": f"{ISSUER}/api/mcp#here"}, "invalid_target"),
            ({"resource": "http://[oops/api/mcp"}, "invalid_target"),
        ],
    )
    def test_what_the_client_has_to_hear_is_sent_back_to_it(
        self, client, auth_headers, described, mongo, wrong, error
    ):
        query = _asking(**wrong)
        shown = self._check(client, auth_headers, query).json()
        assert shown["error"]
        # Approving the same is answered the same way, whatever the page was told.
        approved = _approve(client, auth_headers, query).json()
        assert approved["redirect_to"] == shown["redirect_to"]
        assert shown["redirect_to"].startswith(LOOPBACK + "?")
        landed = _landed(shown["redirect_to"])
        assert (landed["error"], landed["state"]) == (error, "st/ate+1 =")
        assert landed["iss"] == ISSUER
        assert mongo.oauth_codes.count_documents({}) == 0

    @pytest.mark.parametrize(
        "resource",
        [
            f"{ISSUER}/api/mcp",
            f"{ISSUER}/api/mcp/",
            "HTTP://LocalHost:8080/api/mcp",
            f"{ISSUER}/api/mcp?tz=Europe%2FBerlin",
            None,
        ],
    )
    def test_the_server_by_any_address_settings_gave(
        self, client, auth_headers, described, resource
    ):
        assert self._check(client, auth_headers, _asking(resource=resource)).json()["error"] is None

    def test_it_takes_a_session(self, client, auth_headers, described):
        _token, device = _pair_device(client, auth_headers)
        for path in (CHECK, DECLINE, "/api/oauth/authorization/approve"):
            assert client.post(path, json={"query": _asking()}).status_code == 401
            resp = client.post(path, json={"query": _asking()}, headers=device)
            assert (resp.status_code, resp.json()["code"]) == (403, "DEVICE_PATH_FORBIDDEN")


class TestDeciding:
    def test_no_is_sent_back_and_nothing_is_kept(self, client, auth_headers, described, mongo):
        resp = client.post(DECLINE, json={"query": _asking()}, headers=auth_headers)
        landed = _landed(resp.json()["redirect_to"])
        assert (landed["error"], landed["state"]) == ("access_denied", "st/ate+1 =")
        assert landed["iss"] == ISSUER
        assert mongo.oauth_codes.count_documents({}) == 0

    def test_yes_sends_a_code_and_settings_lists_nothing_yet(
        self, client, auth_headers, described, mongo
    ):
        query = _asking(redirect_uri=WEBSITE)
        to = _approve(client, auth_headers, query).json()["redirect_to"]
        assert to.startswith(WEBSITE + "?")
        landed = _landed(to)
        assert set(landed) == {"code", "state", "iss"}
        assert is_well_formed(landed["code"])
        assert client.get(TOKENS, headers=auth_headers).json() == []
        kept = mongo.oauth_codes.find_one({})
        assert kept["_id"] == hashlib.sha256(landed["code"].encode()).hexdigest()
        assert landed["code"] not in str(kept)

    def test_an_old_sign_in_lets_nobody_in(self, client, auth_info, described, mongo):
        stale = signed_in(auth_info["user_id"], ago=timedelta(minutes=11))
        assert client.post(CHECK, json={"query": _asking()}, headers=stale).status_code == 200
        resp = _approve(client, stale)
        assert (resp.status_code, resp.json()["code"]) == (403, "REAUTH_REQUIRED")
        assert mongo.oauth_codes.count_documents({}) == 0

    def test_no_more_is_given_than_was_asked_or_is_theirs(
        self, client, auth_headers, other_auth_headers, described, mongo
    ):
        theirs = _create_project(client, other_auth_headers)["id"]
        for choices, status, code in (
            ({"scopes": ["write:time"]}, 422, "OAUTH_SCOPE_NOT_ASKED"),
            ({"project_ids": [theirs]}, 422, "MCP_TOKEN_PROJECT_NOT_FOUND"),
            ({"project_ids": []}, 422, "VALIDATION_ERROR"),
            ({"lifetime_days": 36500}, 422, "VALIDATION_ERROR"),
            ({"tz": "Mars/Olympus"}, 400, "INVALID_TIMEZONE"),
        ):
            resp = _approve(client, auth_headers, _asking(scope="read write:notes"), **choices)
            assert (resp.status_code, resp.json()["code"]) == (status, code)
        assert mongo.oauth_codes.count_documents({}) == 0

    def test_it_counts_against_the_ten_both_times(
        self, client, auth_headers, auth_info, described, mongo
    ):
        code = _code(client, auth_headers)
        mongo.mcp_tokens.insert_many(
            [
                {"user_id": auth_info["user_id"], "name": f"a{n}", "token_hash": f"h{n}"}
                for n in range(10)
            ]
        )
        resp = _approve(client, auth_headers)
        assert (resp.status_code, resp.json()["code"]) == (409, "MCP_TOKEN_LIMIT")
        _refused(_exchange(client, code), "invalid_grant")


class TestTheCode:
    def test_it_becomes_what_the_person_chose(self, client, auth_headers, described, mongo):
        project = _create_project(client, auth_headers)["id"]
        code = _code(
            client,
            auth_headers,
            scopes=["write:notes"],
            project_ids=[project],
            lifetime_days=30,
            tz="Pacific/Kiritimati",
        )
        resp = _exchange(client, code, resource=f"{ISSUER}/api/mcp")
        assert resp.headers["cache-control"] == "no-store"
        given = resp.json()
        assert (given["token_type"], given["expires_in"]) == ("Bearer", 3600)
        assert given["scope"] == "read write:notes"
        assert is_well_formed(given["access_token"])
        assert is_well_formed(given["refresh_token"])

        (listed,) = client.get(TOKENS, headers=auth_headers).json()
        assert (listed["name"], listed["connected_by"]) == ("Desk Assistant", "sign_in")
        assert listed["client_domain"] == "assistant.example"
        assert listed["scopes"] == ["read", "write:notes"]
        assert listed["project_ids"] == [project]
        assert listed["last_used_on"] is None
        lasts = datetime.fromisoformat(listed["expires_at"]) - datetime.now(UTC)
        assert timedelta(days=29) < lasts < timedelta(days=30)

        # No byte of either token is kept.
        stored = str([*mongo.oauth_tokens.find(), *mongo.mcp_tokens.find()])
        for token in (given["access_token"], given["refresh_token"]):
            assert token not in stored
            assert hashlib.sha256(token.encode()).hexdigest() in stored

    @pytest.mark.parametrize(
        "wrong",
        [
            {"code_verifier": "w" * 43},
            {"code_verifier": None},
            {"client_id": CLIENT_ID + "x"},
            {"redirect_uri": WEBSITE},
        ],
    )
    def test_it_is_for_who_asked_and_one_try_spends_it(
        self, client, auth_headers, described, mongo, wrong
    ):
        code = _code(client, auth_headers)
        _refused(_exchange(client, code, **wrong), "invalid_grant")
        _refused(_exchange(client, code), "invalid_grant")
        assert mongo.mcp_tokens.count_documents({}) == 0

    def test_a_client_of_oauth_2_1_need_not_repeat_the_address(
        self, client, auth_headers, described
    ):
        code = _code(client, auth_headers)
        assert _exchange(client, code, redirect_uri=None).status_code == 200

    def test_it_lasts_a_minute(self, client, auth_headers, described, mongo):
        code = _code(client, auth_headers)
        kept = mongo.oauth_codes.find_one({})
        assert kept["expires_at"] - kept["approved_at"] < timedelta(seconds=65)
        mongo.oauth_codes.update_one({}, {"$set": {"expires_at": datetime.now(UTC)}})
        _refused(_exchange(client, code), "invalid_grant")

    def test_presented_twice_it_ends_what_it_gave(self, client, auth_headers, described):
        code = _code(client, auth_headers)
        given = _exchange(client, code).json()
        assert _works(client, given["access_token"])
        _refused(_exchange(client, code), "invalid_grant")
        assert not _works(client, given["access_token"])
        _refused(_refresh(client, given["refresh_token"]), "invalid_grant")
        assert client.get(TOKENS, headers=auth_headers).json() == []

    def test_presented_twice_at_once_it_gives_nothing_that_lasts(
        self, client, auth_headers, described, mongo
    ):
        from beats.auth.oauth_grants import TokenRefused, exchange_code

        code = _code(client, auth_headers)
        sent = {"code": code, "client_id": CLIENT_ID, "code_verifier": VERIFIER}

        async def connected(_user_id: str) -> None:
            """Nobody to tell here."""

        async def both():
            calls = [exchange_code(Database.get_db(), sent, connected) for _ in range(2)]
            return await asyncio.gather(*calls, return_exceptions=True)

        outcomes = client.portal.call(both)
        assert any(isinstance(o, TokenRefused) for o in outcomes)
        assert mongo.mcp_tokens.count_documents({}) == 0

    def test_a_sign_out_everywhere_before_it_is_used_ends_it(
        self, client, auth_headers, auth_info, described, mongo
    ):
        code = _code(client, auth_headers)
        out = client.post("/api/account/sign-out-everywhere", json={}, headers=auth_headers)
        assert out.status_code == 200
        _refused(_exchange(client, code), "invalid_grant")
        assert mongo.mcp_tokens.count_documents({}) == 0

    def test_another_resource_is_refused(self, client, auth_headers, described):
        code = _code(client, auth_headers)
        resp = _exchange(client, code, resource="https://other.example/api/mcp")
        _refused(resp, "invalid_target")


class TestTheTokens:
    def test_only_the_access_token_opens_the_server_and_for_an_hour(
        self, client, auth_headers, mongo
    ):
        given = _sign_in(client, auth_headers)
        assert _works(client, given["access_token"])
        assert not _works(client, given["refresh_token"])
        (row,) = mongo.mcp_tokens.find()
        assert not _works(client, row["token_hash"].replace("oauth:", "lpa_"))

        (listed,) = client.get(TOKENS, headers=auth_headers).json()
        assert listed["last_used_on"] == datetime.now(UTC).date().isoformat()

        mongo.oauth_tokens.update_one(
            {"kind": "access"}, {"$set": {"expires_at": datetime.now(UTC)}}
        )
        assert not _works(client, given["access_token"])
        # The grant is untouched, and gives the next one.
        again = _refresh(client, given["refresh_token"]).json()
        assert _works(client, again["access_token"])

    def test_it_changes_what_the_person_let_it_and_no_more(self, client, auth_headers):
        def offered(**choices) -> set[str]:
            token = _sign_in(client, auth_headers, **choices)["access_token"]
            tools = _rpc(client, _bearer(token), "tools/list").json()["result"]["tools"]
            return {tool["name"] for tool in tools}

        assert "leave_note" not in offered()
        assert "leave_note" in (notes := offered(scopes=["write:notes"]))
        assert "start_timer" not in notes

    def test_what_it_changes_and_asks_for_says_where_it_comes_from(self, client, auth_headers):
        """It named itself, and anybody can take a name."""
        _create_project(client, auth_headers, name="Quay")
        token = _sign_in(client, auth_headers, scopes=["write:notes", "write:time"])["access_token"]
        _call(client, _bearer(token), "leave_note", {"project_name": "Quay", "summary": "Done"})
        session = {"start": "2026-03-03T09:00", "end": "2026-03-03T10:30"}
        _call(client, _bearer(token), "log_session", {"project_name": "Quay", **session})
        (asked,) = client.get("/api/assistant-requests", headers=auth_headers).json()
        assert (asked["assistant"], asked["client_domain"]) == (
            "Desk Assistant",
            "assistant.example",
        )
        path = f"/api/assistant-requests/{asked['id']}/approve"
        assert client.post(path, headers=auth_headers).status_code == 200
        changes = client.get("/api/account/assistant-changes", headers=auth_headers).json()
        assert [(c["action"], c["client_domain"]) for c in changes] == [
            ("session.log", "assistant.example"),
            ("note.leave", "assistant.example"),
        ]

    def test_the_days_are_the_persons_unless_the_address_says_otherwise(self, client, auth_headers):
        token = _sign_in(client, auth_headers, tz="Pacific/Kiritimati")["access_token"]
        here = _data(_call(client, _bearer(token), "get_today"))
        assert here["timezone"] == "Pacific/Kiritimati"
        there = _data(_call(client, _bearer(token), "get_today", tz="Europe/Berlin"))
        assert there["timezone"] == "Europe/Berlin"
        none = _data(
            _call(client, _bearer(_sign_in(client, auth_headers)["access_token"]), "get_today")
        )
        assert none["timezone"] == "UTC"

    def test_a_refresh_gives_a_new_pair_and_the_old_access_runs_on(self, client, auth_headers):
        first = _sign_in(client, auth_headers, scopes=["write:timer"])
        second = _refresh(client, first["refresh_token"]).json()
        assert second["refresh_token"] != first["refresh_token"]
        assert second["scope"] == "read write:timer"
        assert _works(client, first["access_token"])
        assert _works(client, second["access_token"])

    def _a_minute_later(self, mongo) -> None:
        mongo.oauth_tokens.update_many(
            {"used_at": {"$exists": True}},
            {"$set": {"used_at": datetime.now(UTC) - timedelta(seconds=61)}},
        )

    def test_two_refreshes_at_once_hold_the_same_next_one(self, client, auth_headers, mongo):
        """Both calls work, and there is no second line of refresh tokens that
        somebody else could go on with unseen."""
        first = _sign_in(client, auth_headers)["refresh_token"]
        second = _refresh(client, first).json()
        assert _works(client, second["access_token"])
        third = _refresh(client, first).json()
        assert _works(client, third["access_token"])
        assert third["refresh_token"] == second["refresh_token"]

        # One of the two goes on with it; the other, later, shows there are two.
        fourth = _refresh(client, second["refresh_token"]).json()
        assert _works(client, fourth["access_token"])
        self._a_minute_later(mongo)
        _refused(_refresh(client, third["refresh_token"]), "invalid_grant")
        assert not _works(client, fourth["access_token"])

    def test_one_sent_again_whose_answer_was_lost_still_works(self, client, auth_headers, mongo):
        first = _sign_in(client, auth_headers)["refresh_token"]
        _refresh(client, first)
        self._a_minute_later(mongo)
        again = _refresh(client, first)
        assert again.status_code == 200
        assert _works(client, again.json()["access_token"])
        assert _refresh(client, again.json()["refresh_token"]).status_code == 200

    @pytest.mark.parametrize("half", ["access_token", "refresh_token"])
    def test_once_its_answer_was_used_somebody_else_has_it_and_everything_ends(
        self, client, auth_headers, mongo, half
    ):
        first = _sign_in(client, auth_headers)["refresh_token"]
        second = _refresh(client, first).json()
        if half == "access_token":
            assert _works(client, second[half])
        else:
            assert _refresh(client, second[half]).status_code == 200
        self._a_minute_later(mongo)
        _refused(_refresh(client, first), "invalid_grant")
        assert not _works(client, second["access_token"])
        _refused(_refresh(client, second["refresh_token"]), "invalid_grant")
        assert client.get(TOKENS, headers=auth_headers).json() == []
        assert mongo.oauth_tokens.count_documents({}) == 0

    def test_what_a_refresh_may_ask_for(self, client, auth_headers, mongo):
        token = _sign_in(client, auth_headers, scopes=["write:timer", "write:notes"])[
            "refresh_token"
        ]
        # Refused before the token is spent.
        _refused(_refresh(client, token, scope="read write:time"), "invalid_scope")
        _refused(_refresh(client, token, client_id=CLIENT_ID + "x"), "invalid_grant")
        _refused(_refresh(client, token, resource="https://other.example/"), "invalid_target")
        assert mongo.oauth_tokens.count_documents({"used_at": {"$exists": True}}) == 0

        less = _refresh(client, token, scope="read write:notes").json()
        assert less["scope"] == "read write:notes"
        tools = _rpc(client, _bearer(less["access_token"]), "tools/list").text
        assert "leave_note" in tools
        assert "start_timer" not in tools
        # The next is for what the person chose again.
        assert _refresh(client, less["refresh_token"]).json()["scope"] == (
            "read write:timer write:notes"
        )

    def test_an_access_token_refreshes_nothing(self, client, auth_headers):
        token = _sign_in(client, auth_headers)["access_token"]
        _refused(_refresh(client, token), "invalid_grant")

    def test_a_suspended_account_is_given_nothing(self, client, auth_headers, auth_info, mongo):
        given = _sign_in(client, auth_headers)
        with describing(client, _document()):
            code = _code(client, auth_headers)
        user = {"_id": ObjectId(auth_info["user_id"])}
        mongo.users.update_one(user, {"$set": {"suspended_at": "2026-12-01T00:00:00+00:00"}})
        account_access.clear()
        try:
            _refused(_refresh(client, given["refresh_token"]), "invalid_grant")
            _refused(_exchange(client, code), "invalid_grant")
        finally:
            mongo.users.update_one(user, {"$set": {"suspended_at": None}})
            account_access.clear()
        # The token was not spent by that.
        assert _refresh(client, given["refresh_token"]).status_code == 200

    @pytest.mark.parametrize(
        ("sent", "error"),
        [
            ({"grant_type": "password"}, "unsupported_grant_type"),
            ({"grant_type": "client_credentials"}, "unsupported_grant_type"),
            ({"grant_type": ""}, "invalid_request"),
            ({"client_id": ""}, "invalid_request"),
            ({"client_id": [CLIENT_ID, CLIENT_ID]}, "invalid_request"),
            ({}, "invalid_grant"),
        ],
    )
    def test_a_call_that_makes_no_sense(self, client, sent, error):
        form = {"grant_type": "refresh_token", "client_id": CLIENT_ID, **sent}
        _refused(client.post("/api/oauth/token", data=form), error)

    def test_it_takes_a_form_and_no_json(self, client):
        resp = client.post("/api/oauth/token", json={"grant_type": "refresh_token"})
        _refused(resp, "invalid_request")


class TestEnding:
    def _ended(self, client, given) -> None:
        assert not _works(client, given["access_token"])
        _refused(_refresh(client, given["refresh_token"]), "invalid_grant")

    def test_in_settings(self, client, auth_headers, other_auth_headers, mongo):
        given = _sign_in(client, auth_headers)
        (listed,) = client.get(TOKENS, headers=auth_headers).json()
        path = f"{TOKENS}/{listed['id']}"
        assert client.delete(path, headers=other_auth_headers).status_code == 404
        assert _works(client, given["access_token"])
        assert client.delete(path, headers=auth_headers).status_code == 204
        self._ended(client, given)
        assert mongo.oauth_tokens.count_documents({}) == 0

    def test_by_signing_out_everywhere(self, client, auth_headers, mongo):
        given = _sign_in(client, auth_headers)
        out = client.post("/api/account/sign-out-everywhere", json={}, headers=auth_headers)
        assert out.json()["assistant_tokens_revoked"] == 1
        self._ended(client, given)
        assert mongo.oauth_tokens.count_documents({}) == 0

    def test_by_the_operators_sign_out_which_deletes_nothing(
        self, client, operator_client, mongo, somebody
    ):
        """It is told how many it cuts off. A refresh reads the account itself,
        so the cut holds there at once; a call, when the cache lapses."""
        user_id, session = somebody
        given = _sign_in(client, session)
        assert _works(client, given["access_token"])
        done = _command(operator_client, "account.sign_out_everywhere", user_id).json()
        assert (done["before"]["assistant_tokens"], done["after"]["assistant_tokens"]) == (1, 0)
        assert mongo.mcp_tokens.count_documents({}) == 1
        _refused(_refresh(client, given["refresh_token"]), "invalid_grant")
        account_access.clear()
        assert not _works(client, given["access_token"])
        assert mongo.mcp_tokens.count_documents({}) == 0
        assert mongo.oauth_tokens.count_documents({}) == 0

    def test_a_suspension_holds_it_off_until_it_is_lifted(self, client, operator_client, somebody):
        user_id, session = somebody
        given = _sign_in(client, session)
        _command(operator_client, "account.suspend", user_id, reason="scraping")
        account_access.clear()
        refused = _rpc(client, _bearer(given["access_token"]), "tools/list")
        assert (refused.status_code, refused.json()["code"]) == (403, "ACCOUNT_SUSPENDED")
        _refused(_refresh(client, given["refresh_token"]), "invalid_grant")
        _command(operator_client, "account.unsuspend", user_id)
        account_access.clear()
        assert _works(client, given["access_token"])
        assert _refresh(client, given["refresh_token"]).status_code == 200

    def test_by_90_days_unused(self, client, auth_headers, mongo):
        given = _sign_in(client, auth_headers, lifetime_days=365)
        unused = (datetime.now(UTC) - timedelta(days=90)).date().isoformat()
        mongo.mcp_tokens.update_one({}, {"$set": {"last_used_on": unused}})
        _refused(_refresh(client, given["refresh_token"]), "invalid_grant")
        assert not _works(client, given["access_token"])
        assert mongo.mcp_tokens.count_documents({}) == 0

    def test_by_the_assistant_itself(self, client, auth_headers):
        given = _sign_in(client, auth_headers)

        def revoke(token: str, client_id: str = CLIENT_ID):
            sent = {"token": token, "client_id": client_id}
            return client.post("/api/oauth/revoke", data=sent)

        assert revoke("lpr_unknown").status_code == 200
        _refused(revoke(given["refresh_token"], CLIENT_ID + "x"), "invalid_client")
        assert _works(client, given["access_token"])
        assert revoke(given["refresh_token"]).status_code == 200
        self._ended(client, given)
        assert client.get(TOKENS, headers=auth_headers).json() == []

    def test_by_erasing_the_account(self, client, somebody):
        user_id, session = somebody
        _sign_in(client, session)
        with describing(client, _document()):
            _code(client, session)

        async def erase():
            return await erase_account(Database.get_db(), user_id)

        deleted = client.portal.call(erase).deleted
        assert (deleted["mcp_tokens"], deleted["oauth_tokens"], deleted["oauth_codes"]) == (1, 2, 2)


def test_the_sdks_own_client_signs_in_and_refreshes(client, auth_info, mongo):
    """From a 401 to a tool's answer by the protocol's own client, which knows
    the server's address and nothing else, and again once its hour is over."""
    import httpx2
    from mcp import Client
    from mcp.client.auth import OAuthClientProvider
    from mcp.client.streamable_http import streamable_http_client
    from mcp.shared.auth import AuthorizationCodeResult, OAuthClientMetadata
    from pydantic import AnyUrl

    session = signed_in(auth_info["user_id"])
    asked: list[str] = []

    class Storage:
        tokens = None
        info = None

        async def get_tokens(self):
            return self.tokens

        async def set_tokens(self, tokens):
            self.tokens = tokens

        async def get_client_info(self):
            return self.info

        async def set_client_info(self, client_info):
            self.info = client_info

    storage = Storage()

    async def open_browser(url: str) -> None:
        page, _, query = url.partition("?")
        assert page == f"{ISSUER}/connect-assistant"
        asked.append(query)

    async def come_back() -> AuthorizationCodeResult:
        # The person, on the page: they let it leave notes and no more.
        transport = httpx2.ASGITransport(app=client.app)
        async with httpx2.AsyncClient(transport=transport, base_url=ISSUER) as browser:
            resp = await browser.post(
                "/api/oauth/authorization/approve",
                json={"query": asked[-1], "scopes": ["write:notes"], "tz": "Europe/Berlin"},
                headers=session,
            )
        return AuthorizationCodeResult(**_landed(resp.json()["redirect_to"]))

    async def use_it():
        provider = OAuthClientProvider(
            f"{ISSUER}/api/mcp",
            OAuthClientMetadata(redirect_uris=[AnyUrl(LOOPBACK)]),
            storage,
            redirect_handler=open_browser,
            callback_handler=come_back,
            client_metadata_url=CLIENT_ID,
        )
        http = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=client.app), auth=provider)
        url = f"{ISSUER}/api/mcp"
        async with http, Client(streamable_http_client(url, http_client=http)) as assistant:
            first = await assistant.call_tool("get_today", {})
            given = storage.tokens
            provider.context.token_expiry_time = 1.0
            second = await assistant.call_tool("get_today", {})
            return first, given, second

    with describing(client, _document()):
        first, given, second = client.portal.call(use_it)

    assert len(asked) == 1, "a refresh does not ask the person again"
    assert first.structured_content["timezone"] == "Europe/Berlin"
    assert not second.is_error
    assert given.scope == "read write:notes"
    assert storage.tokens is not None
    assert storage.tokens.refresh_token != given.refresh_token
    assert mongo.oauth_tokens.count_documents({"kind": "refresh"}) == 2


def test_the_documents_name_the_paths_that_are_public(client):
    """Each is reachable with no session, and by its whole path alone."""
    for path in oauth.PUBLIC_PATHS:
        assert client.get(path).status_code != 401
        assert client.get(path + "-more").status_code == 401
