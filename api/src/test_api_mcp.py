"""The MCP server and the tokens outside assistants present to it (docs/mcp.md).

Three things a client on the other end depends on: the token routes' contract
(shown once, stored hashed, revoked at once); the wall around the token (it
reaches `/api/mcp` and nothing else, and `/api/mcp` takes nothing else); and
the protocol over HTTP against real Mongo, the person's own figures, in their
timezone, and no one else's.
"""

import hashlib
import secrets
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId

from api_helpers import _create_project, _day_job, _log, _pair_device, signed_in

ACCEPT = {"Accept": "application/json, text/event-stream"}


@pytest.fixture(autouse=True)
def _no_tokens(mongo):
    """Each test mints its own; the class's user would otherwise reach the
    ten-token ceiling partway through a class."""
    mongo.mcp_tokens.delete_many({})


@pytest.fixture
def auth_headers(auth_info) -> dict[str, str]:
    """A session signed in just now, since making a token takes a fresh
    sign-in; conftest's is as old as the class."""
    return signed_in(auth_info["user_id"])


def _mint(client, headers, name: str = "Claude Code", **body) -> dict:
    resp = client.post("/api/account/mcp-tokens", json={"name": name, **body}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", **ACCEPT}


def _rpc(client, headers, method: str, params: dict | None = None, tz: str | None = None):
    """One JSON-RPC request, as a 2025-11-25 client sends it after its
    handshake: the server is stateless, so no session id is needed."""
    return client.post(
        "/api/mcp" + (f"?tz={tz}" if tz else ""),
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
        headers={**headers, "MCP-Protocol-Version": "2025-11-25"},
    )


def _call(client, headers, tool: str, arguments: dict | None = None, tz: str | None = None):
    resp = _rpc(client, headers, "tools/call", {"name": tool, "arguments": arguments or {}}, tz)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _text(result: dict) -> str:
    return result["result"]["content"][0]["text"]


def _data(result: dict) -> dict:
    return result["result"]["structuredContent"]


class TestMcpTokensAPI:
    def test_a_token_is_shown_once_and_stored_only_as_its_hash(self, client, auth_headers, mongo):
        made = _mint(client, auth_headers, "  Claude Code  ")
        assert made["token"].startswith("lpm_")
        assert made["name"] == "Claude Code"
        assert made["last_used_on"] is None

        listed = client.get("/api/account/mcp-tokens", headers=auth_headers).json()
        assert [t["id"] for t in listed] == [made["id"]]
        assert "token" not in listed[0]

        doc = mongo.mcp_tokens.find_one({})
        assert doc["token_hash"] == hashlib.sha256(made["token"].encode()).hexdigest()
        assert made["token"] not in str(doc)

    def test_a_blank_name_is_refused(self, client, auth_headers):
        resp = client.post("/api/account/mcp-tokens", json={"name": "   "}, headers=auth_headers)
        assert resp.status_code == 422

    def test_an_account_holds_ten(self, client, auth_headers, auth_info, mongo):
        # Seeded rather than minted: ten mints in a minute meet the route's
        # rate limit first.
        mongo.mcp_tokens.insert_many(
            [
                {"user_id": auth_info["user_id"], "name": f"a{n}", "token_hash": f"h{n}"}
                for n in range(10)
            ]
        )
        resp = client.post(
            "/api/account/mcp-tokens", json={"name": "one more"}, headers=auth_headers
        )
        assert resp.status_code == 409
        assert resp.json()["code"] == "MCP_TOKEN_LIMIT"

    def test_revoking_stops_the_token_on_its_next_call(self, client, auth_headers):
        made = _mint(client, auth_headers)
        assert _rpc(client, _bearer(made["token"]), "tools/list").status_code == 200

        resp = client.delete(f"/api/account/mcp-tokens/{made['id']}", headers=auth_headers)
        assert resp.status_code == 204

        resp = _rpc(client, _bearer(made["token"]), "tools/list")
        assert resp.status_code == 401
        assert resp.json()["code"] == "INVALID_TOKEN"

    def test_someone_elses_token_reads_as_not_found(self, client, auth_headers, other_auth_headers):
        made = _mint(client, auth_headers)
        resp = client.delete(f"/api/account/mcp-tokens/{made['id']}", headers=other_auth_headers)
        assert resp.status_code == 404
        assert client.get("/api/account/mcp-tokens", headers=other_auth_headers).json() == []
        assert _rpc(client, _bearer(made["token"]), "tools/list").status_code == 200

    def test_a_call_stamps_the_day_it_was_used(self, client, auth_headers):
        made = _mint(client, auth_headers)
        _rpc(client, _bearer(made["token"]), "tools/list")
        listed = client.get("/api/account/mcp-tokens", headers=auth_headers).json()
        (row,) = [t for t in listed if t["id"] == made["id"]]
        assert row["last_used_on"] is not None


class TestMakingATokenTakesAFreshSignIn:
    def test_a_sign_in_older_than_ten_minutes_is_refused(self, client, auth_info):
        stale = signed_in(auth_info["user_id"], timedelta(minutes=11))
        resp = client.post("/api/account/mcp-tokens", json={"name": "x"}, headers=stale)
        assert resp.status_code == 403
        assert resp.json()["code"] == "REAUTH_REQUIRED"

        # A refresh keeps the sign-in's time, so it does not make it fresh.
        refreshed = client.post("/api/account/refresh", headers=stale).json()["token"]
        resp = client.post(
            "/api/account/mcp-tokens",
            json={"name": "x"},
            headers={"Authorization": f"Bearer {refreshed}"},
        )
        assert resp.status_code == 403
        assert resp.json()["code"] == "REAUTH_REQUIRED"

    @pytest.fixture
    def cut_elsewhere(self, mongo, auth_info) -> Iterator[None]:
        """A sign-out everywhere another instance took: the cut written to
        the account, this instance's cached entry left as it was."""
        from beats.auth import account_access

        yield
        mongo.users.update_one(
            {"_id": ObjectId(auth_info["user_id"])}, {"$unset": {"sessions_valid_after": ""}}
        )
        account_access.clear()

    def test_a_sign_out_on_another_instance_stops_a_mint_here(
        self, client, auth_headers, auth_info, mongo, cut_elsewhere
    ):
        """This instance holds the account for up to 30 seconds, so it still
        lets through a session another instance has just signed out; a token
        made then would outlive the sign-out that was to revoke every one."""
        assert client.get("/api/account/me", headers=auth_headers).status_code == 200
        mongo.users.update_one(
            {"_id": ObjectId(auth_info["user_id"])},
            {"$set": {"sessions_valid_after": datetime.now(UTC) + timedelta(seconds=5)}},
        )
        resp = client.post("/api/account/mcp-tokens", json={"name": "x"}, headers=auth_headers)
        assert resp.status_code == 401
        assert resp.json()["code"] == "INVALID_TOKEN"
        assert mongo.mcp_tokens.count_documents({}) == 0

    def test_an_account_without_a_passkey_is_sent_to_its_provider(self, client, auth_headers):
        resp = client.post("/api/account/reauth/options", headers=auth_headers)
        assert resp.status_code == 409
        assert resp.json()["code"] == "NO_PASSKEY"

    @pytest.fixture
    def passkeys(self, mongo, auth_info) -> Iterator[tuple[str, str]]:
        """One passkey of this account's and one of someone else's."""
        mine, theirs = secrets.token_urlsafe(16), secrets.token_urlsafe(16)
        for user_id, credential_id in ((auth_info["user_id"], mine), (str(ObjectId()), theirs)):
            mongo.credentials.insert_one(
                {
                    "user_id": user_id,
                    "credential_id": credential_id,
                    "public_key": "pk",
                    "sign_count": 0,
                    "created_at": "2026-12-01T00:00:00",
                }
            )
        yield mine, theirs
        mongo.credentials.delete_many({"credential_id": {"$in": [mine, theirs]}})

    @pytest.fixture
    def any_signature_passes(self, monkeypatch):
        """No authenticator signs in a test, so the signature check is told
        to pass: what is under test is whose passkey may be checked at all,
        and what the session answered afterwards says."""
        from beats.auth import webauthn

        class _Verified:
            new_sign_count = 1

        monkeypatch.setattr(webauthn, "verify_authentication_response", lambda **_: _Verified())

    def test_another_accounts_passkey_is_refused(
        self, client, auth_info, passkeys, any_signature_passes
    ):
        mine, theirs = passkeys
        stale = signed_in(auth_info["user_id"], timedelta(hours=2))
        options = client.post("/api/account/reauth/options", headers=stale).json()["options"]
        assert [c["id"] for c in options["allowCredentials"]] == [mine]

        resp = client.post(
            "/api/account/reauth/verify", json={"credential": {"id": theirs}}, headers=stale
        )
        assert resp.status_code == 400
        assert resp.json()["code"] == "REAUTH_FAILED"
        assert "token" not in resp.json()

    def test_a_passkey_of_ones_own_makes_the_session_fresh(
        self, client, auth_info, passkeys, any_signature_passes
    ):
        from beats.auth.session import SessionManager
        from beats.settings import settings

        mine, _ = passkeys
        stale = signed_in(auth_info["user_id"], timedelta(hours=2))
        client.post("/api/account/reauth/options", headers=stale)
        resp = client.post(
            "/api/account/reauth/verify", json={"credential": {"id": mine}}, headers=stale
        )
        assert resp.status_code == 200, resp.text
        fresh = resp.json()["token"]

        sm = SessionManager(settings.jwt_secret)
        old = sm.validate_session_token(stale["Authorization"][7:])
        new = sm.validate_session_token(fresh)
        assert old is not None
        assert new is not None
        assert new["sub"] == auth_info["user_id"]
        assert new["sid"] == old["sid"]
        assert new["auth_time"] > old["auth_time"]
        fresh_headers = {"Authorization": f"Bearer {fresh}"}
        _mint(client, fresh_headers)

        # The session it replaces is revoked, as a refresh revokes it; and the
        # challenge is used once, whatever came of it.
        assert client.get("/api/account/me", headers=stale).status_code == 401
        resp = client.post(
            "/api/account/reauth/verify", json={"credential": {"id": mine}}, headers=fresh_headers
        )
        assert resp.json()["code"] == "REAUTH_FAILED"


class TestTokenLifetimes:
    def test_a_token_lasts_the_lifetime_chosen_and_never_forever(self, client, auth_headers):
        made = _mint(client, auth_headers, lifetime_days=30)
        expires_at = datetime.fromisoformat(made["expires_at"])
        assert abs(expires_at - (datetime.now(UTC) + timedelta(days=30))) < timedelta(minutes=1)
        assert made["expires_on"] == expires_at.date().isoformat()

        default = _mint(client, auth_headers)
        default_ends = datetime.fromisoformat(default["expires_at"])
        assert abs(default_ends - (datetime.now(UTC) + timedelta(days=90))) < timedelta(minutes=1)
        for never in (0, None, 3650):
            resp = client.post(
                "/api/account/mcp-tokens",
                json={"name": "x", "lifetime_days": never},
                headers=auth_headers,
            )
            assert resp.status_code == 422

    def test_an_idle_token_ends_sooner_than_its_lifetime(self, client, auth_headers, mongo):
        made = _mint(client, auth_headers, lifetime_days=365)
        last_used = datetime.now(UTC).date() - timedelta(days=10)
        mongo.mcp_tokens.update_one(
            {"_id": ObjectId(made["id"])}, {"$set": {"last_used_on": last_used.isoformat()}}
        )
        (row,) = client.get("/api/account/mcp-tokens", headers=auth_headers).json()
        assert row["expires_on"] == (last_used + timedelta(days=90)).isoformat()

    @pytest.mark.parametrize(
        "lapse",
        [
            {"expires_at": datetime.now(UTC) - timedelta(seconds=1)},
            {"last_used_on": (datetime.now(UTC).date() - timedelta(days=90)).isoformat()},
        ],
        ids=["lifetime over", "unused for 90 days"],
    )
    def test_a_lapsed_token_is_refused_and_gone(self, client, auth_headers, mongo, lapse):
        made = _mint(client, auth_headers)
        mongo.mcp_tokens.update_one({"_id": ObjectId(made["id"])}, {"$set": lapse})

        resp = _rpc(client, _bearer(made["token"]), "tools/list")
        assert resp.status_code == 401
        assert resp.json()["code"] == "INVALID_TOKEN"
        assert "expired" in resp.json()["detail"]
        assert mongo.mcp_tokens.find_one({"_id": ObjectId(made["id"])}) is None

    def test_a_token_never_used_lapses_90_days_after_it_was_made(
        self, client, auth_headers, auth_info, mongo
    ):
        """Never presented, so the middleware never deletes it: the list must
        not show it, nor count it against the ceiling."""
        made_on = datetime.now(UTC) - timedelta(days=91)
        mongo.mcp_tokens.insert_one(
            {
                "user_id": auth_info["user_id"],
                "name": "forgotten",
                "token_hash": "h-forgotten",
                "created_at": made_on.isoformat(),
                "expires_at": made_on + timedelta(days=365),
            }
        )
        assert client.get("/api/account/mcp-tokens", headers=auth_headers).json() == []
        assert mongo.mcp_tokens.count_documents({}) == 0


class TestTokenFormat:
    def test_a_new_token_carries_a_checksum(self, client, auth_headers):
        from beats.auth.mcp_tokens import is_well_formed

        token = _mint(client, auth_headers)["token"]
        assert is_well_formed(token)
        position = 20
        changed = "A" if token[position] != "A" else "B"
        assert not is_well_formed(token[:position] + changed + token[position + 1 :])
        assert not is_well_formed(token[:-1])

    def test_a_token_made_before_the_checksum_still_works(self, client, auth_info, mongo):
        from beats.auth.mcp_tokens import is_well_formed

        old = "lpm_" + secrets.token_urlsafe(32)
        assert not is_well_formed(old)
        mongo.mcp_tokens.insert_one(
            {
                "user_id": auth_info["user_id"],
                "name": "older",
                "token_hash": hashlib.sha256(old.encode()).hexdigest(),
                "created_at": datetime.now(UTC).isoformat(),
                "expires_at": datetime.now(UTC) + timedelta(days=90),
            }
        )
        assert _rpc(client, _bearer(old), "tools/list").status_code == 200


class TestMcpTokenWall:
    """An assistant token reads through the MCP server and nowhere else, and
    the MCP server takes nothing but one."""

    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("GET", "/api/projects/"),
            ("GET", "/api/timer/status"),
            ("GET", "/api/billing/projects"),
            ("GET", "/api/account/me"),
            # Not even more tokens, or its own revocation's list.
            ("POST", "/api/account/mcp-tokens"),
            ("GET", "/api/mcp-anything"),
        ],
    )
    def test_the_token_reaches_nothing_but_the_server(self, client, auth_headers, method, path):
        made = _mint(client, auth_headers)
        resp = client.request(method, path, headers=_bearer(made["token"]), json={"name": "x"})
        assert resp.status_code == 403
        assert resp.json()["code"] == "MCP_PATH_FORBIDDEN"

    def test_a_session_is_refused_at_the_server(self, client, auth_headers):
        resp = _rpc(client, {**auth_headers, **ACCEPT}, "tools/list")
        assert resp.status_code == 403
        assert resp.json()["code"] == "MCP_TOKEN_REQUIRED"

    def test_a_device_token_is_refused_at_the_server(self, client, auth_headers):
        _token, device_headers = _pair_device(client, auth_headers)
        resp = _rpc(client, {**device_headers, **ACCEPT}, "tools/list")
        assert resp.status_code == 403
        assert resp.json()["code"] == "MCP_TOKEN_REQUIRED"

    def test_no_token_and_a_made_up_one_are_refused(self, client):
        assert _rpc(client, ACCEPT, "tools/list").status_code == 401
        resp = _rpc(client, _bearer("lpm_not-a-token"), "tools/list")
        assert resp.status_code == 401
        assert resp.json()["code"] == "INVALID_TOKEN"

    def test_a_suspended_account_is_refused(self, client, auth_headers, auth_info, mongo):
        from bson import ObjectId

        from beats.auth import account_access

        made = _mint(client, auth_headers)
        user = {"_id": ObjectId(auth_info["user_id"])}
        mongo.users.update_one(user, {"$set": {"suspended_at": "2026-12-01T00:00:00+00:00"}})
        account_access.clear()
        try:
            resp = _rpc(client, _bearer(made["token"]), "tools/list")
            assert resp.status_code == 403
            assert resp.json()["code"] == "ACCOUNT_SUSPENDED"
        finally:
            mongo.users.update_one(user, {"$set": {"suspended_at": None}})
            account_access.clear()


class TestMcpServer:
    @pytest.fixture
    def token_headers(self, client, auth_headers) -> dict[str, str]:
        return _bearer(_mint(client, auth_headers)["token"])

    def test_the_handshake_names_the_product(self, client, token_headers):
        from beats.brand import APP_NAME

        resp = client.post(
            "/api/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            },
            headers=token_headers,
        )
        assert resp.status_code == 200, resp.text
        result = resp.json()["result"]
        assert result["serverInfo"]["name"] == APP_NAME
        assert "tools" in result["capabilities"]

    def test_it_lists_the_registrys_mcp_tools_as_reads(self, client, token_headers):
        from beats.coach.tools import tools_for

        tools = _rpc(client, token_headers, "tools/list").json()["result"]["tools"]
        assert [t["name"] for t in tools] == [t.name for t in tools_for("mcp")]
        assert all(t["annotations"]["readOnlyHint"] for t in tools)

    def test_a_tool_answers_with_the_persons_own_data_only(
        self, client, auth_headers, other_auth_headers, token_headers
    ):
        mine = _create_project(client, auth_headers, name="Harbour")
        _create_project(client, other_auth_headers, name="Lighthouse")
        _log(client, auth_headers, mine["id"], "2026-03-03T09:00:00+00:00", 90)

        projects = _text(_call(client, token_headers, "get_projects"))
        assert "Harbour" in projects
        assert "Lighthouse" not in projects

        beats = _text(
            _call(
                client,
                token_headers,
                "get_beats",
                {"start_date": "2026-03-03", "end_date": "2026-03-03"},
            )
        )
        assert "Harbour | 1h 30m" in beats

    def test_the_urls_timezone_decides_the_day(self, client, auth_headers, token_headers):
        project = _create_project(client, auth_headers, name="Night shift")
        # 23:30 UTC on March 9 is 08:30 on March 10 in Tokyo.
        _log(client, auth_headers, project["id"], "2026-03-09T23:30:00+00:00", 30)
        args = {"start_date": "2026-03-10", "end_date": "2026-03-10", "project_name": "Night shift"}

        assert "No sessions found." in _text(_call(client, token_headers, "get_beats", args))
        tokyo = _text(_call(client, token_headers, "get_beats", args, tz="Asia/Tokyo"))
        assert "2026-03-10 08:30 | Night shift" in tokyo

    def test_an_unknown_timezone_is_refused_before_the_server(self, client, token_headers):
        resp = _rpc(client, token_headers, "tools/list", tz="Mars/Olympus")
        assert resp.status_code == 400
        assert resp.json()["code"] == "INVALID_TIMEZONE"

    def test_an_unknown_tool_is_a_protocol_error(self, client, token_headers):
        body = _call(client, token_headers, "delete_everything")
        assert "result" not in body
        assert "Unknown tool" in body["error"]["message"]

    def test_an_argument_it_cannot_read_is_a_tool_error_the_assistant_sees(
        self, client, token_headers
    ):
        result = _call(client, token_headers, "get_beats", {"start_date": "last tuesday"})["result"]
        assert result["isError"] is True
        assert "last tuesday" in result["content"][0]["text"]

    def test_get_is_refused_rather_than_held_open(self, client, token_headers):
        resp = client.get("/api/mcp", headers=token_headers)
        assert resp.status_code == 405
        assert resp.headers["allow"] == "POST"


ALL_TOOLS = {
    "get_projects": {"include_archived": True},
    "get_beats": {"start_date": "2026-03-01"},
    "get_productivity_score": {},
    "get_patterns": {},
    "search_beats": {"query": "pier"},
    "get_week": {},
    "get_today": {},
    "get_nudges": {},
}


class TestStructuredResults:
    """Through the SDK's own client, which lists the tools and refuses a
    result that does not match the schema its tool declared."""

    @pytest.fixture
    def a_working_life(self, client, auth_headers, auth_info, mongo) -> None:
        """Something in every tool's answer: a day job behind its week, a
        goal, a running timer, and a note somebody else entered."""
        mongo.timeLogs.delete_many({"user_id": auth_info["user_id"]})
        job = _day_job(client, auth_headers, name="Harbour")
        side = _create_project(client, auth_headers, name="Side", weekly_goal=40)
        now = datetime.now(UTC)
        for hours_ago in (2, 30, 60):
            mongo.timeLogs.insert_one(
                {
                    "user_id": auth_info["user_id"],
                    "project_id": job["id"],
                    "start": now - timedelta(hours=hours_ago),
                    "end": now - timedelta(hours=hours_ago - 1),
                    "note": "the pier\nand the crane",
                    "tags": ["pier"],
                    "entered_by": "somebody",
                }
            )
        resp = client.post(f"/api/projects/{side['id']}/start", json={}, headers=auth_headers)
        assert resp.status_code == 200, resp.text

    def test_every_tool_is_listed(self):
        from beats.coach.tools import tools_for

        assert set(ALL_TOOLS) == {tool.name for tool in tools_for("mcp")}

    @pytest.mark.parametrize(
        ("mode", "revision"), [("legacy", "2025-11-25"), ("2026-07-28", "2026-07-28")]
    )
    def test_every_answer_matches_the_schema_its_tool_declares(
        self, client, auth_headers, a_working_life, mode, revision
    ):
        import httpx2
        import jsonschema
        from mcp import Client
        from mcp.client.streamable_http import streamable_http_client

        token = _mint(client, auth_headers)["token"]

        async def ask_everything():
            http = httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=client.app),
                headers={"Authorization": f"Bearer {token}"},
            )
            url = "http://testserver/api/mcp?tz=Europe/Berlin"
            async with (
                http,
                Client(streamable_http_client(url, http_client=http), mode=mode) as assistant,
            ):
                listed = await assistant.list_tools()
                answers = {
                    name: await assistant.call_tool(name, arguments)
                    for name, arguments in ALL_TOOLS.items()
                }
                return assistant.protocol_version, listed, answers

        # In the app's own event loop, where its transport runs.
        spoken, listed, answers = client.portal.call(ask_everything)

        assert spoken == revision
        for tool in listed.tools:
            answer = answers[tool.name]
            assert tool.title, tool.name
            assert tool.output_schema["type"] == "object", tool.name
            assert not answer.is_error, answer.content
            assert answer.content[0].text
            jsonschema.validate(answer.structured_content, tool.output_schema)
            assert answer.structured_content["timezone"] == "Europe/Berlin"
        today = answers["get_today"].structured_content
        assert today["running_timer"]["project_name"] == "Side"

    def test_the_2026_revision_carries_its_result_fields(self, client, auth_headers):
        """`resultType` on every result; a freshness on the list, which is the
        same for every account, and none on an answer, which is not."""
        headers = {
            **_bearer(_mint(client, auth_headers)["token"]),
            "MCP-Protocol-Version": "2026-07-28",
        }
        meta = {
            "io.modelcontextprotocol/protocolVersion": "2026-07-28",
            "io.modelcontextprotocol/clientCapabilities": {},
        }

        def ask(method: str, params: dict, **routing: str) -> dict:
            resp = client.post(
                "/api/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": method,
                    "params": {**params, "_meta": meta},
                },
                headers={**headers, "Mcp-Method": method, **routing},
            )
            assert resp.status_code == 200, resp.text
            return resp.json()["result"]

        listed = ask("tools/list", {})
        assert listed["resultType"] == "complete"
        assert listed["ttlMs"] > 0
        assert listed["cacheScope"] == "public"

        called = ask(
            "tools/call", {"name": "get_today", "arguments": {}}, **{"Mcp-Name": "get_today"}
        )
        assert called["resultType"] == "complete"
        assert "ttlMs" not in called
        assert called["structuredContent"]["timezone"] == "UTC"

    def test_a_tool_that_could_not_work_it_out_is_an_error_without_figures(
        self, client, auth_headers, monkeypatch
    ):
        from beats.domain.intelligence import IntelligenceService

        async def boom(_self, tz):
            raise ValueError("score broke")

        monkeypatch.setattr(IntelligenceService, "compute_productivity_score", boom)
        headers = _bearer(_mint(client, auth_headers)["token"])
        result = _call(client, headers, "get_productivity_score")["result"]
        assert result["isError"] is True
        assert "structuredContent" not in result
        assert "score broke" not in str(result)


class TestListsOfSessions:
    """What the two lists read out of Mongo: the right days, every session
    once, and text that is never a pattern."""

    @pytest.fixture
    def token_headers(self, client, auth_headers) -> dict[str, str]:
        return _bearer(_mint(client, auth_headers)["token"])

    @pytest.fixture
    def insert(self, client, auth_headers, auth_info, mongo) -> Callable[..., str]:
        mongo.timeLogs.delete_many({"user_id": auth_info["user_id"]})
        project = _create_project(client, auth_headers)

        def insert(start: str | datetime, minutes: int = 30, **fields) -> str:
            begun = datetime.fromisoformat(start) if isinstance(start, str) else start
            doc = {
                "user_id": auth_info["user_id"],
                "project_id": project["id"],
                "start": begun,
                "end": begun + timedelta(minutes=minutes),
                **fields,
            }
            return str(mongo.timeLogs.insert_one(doc).inserted_id)

        return insert

    @pytest.mark.parametrize(
        ("tool", "arguments", "total", "page"),
        [
            ("get_beats", {"start_date": "2026-03-01", "end_date": "2026-03-31"}, 120, 50),
            ("search_beats", {"query": "crane"}, 50, 20),
        ],
    )
    def test_the_pages_visit_every_session_once(
        self, client, token_headers, insert, tool, arguments, total, page
    ):
        """Seven start together every time, so each page ends among sessions
        that share an instant. The note tells them apart."""
        begun = datetime(2026, 3, 2, 8, tzinfo=UTC)
        for n in range(total):
            insert(begun + timedelta(hours=n // 7), note=f"crane {n}")

        seen: list[dict] = []
        sizes: list[int] = []
        cursor = None
        while cursor or not sizes:
            extra = {"cursor": cursor} if cursor else {}
            answer = _data(_call(client, token_headers, tool, {**arguments, **extra}))
            assert answer.get("sessions_in_all", answer.get("matches_in_all")) == total
            seen += answer["sessions"]
            sizes.append(len(answer["sessions"]))
            cursor = answer["next_cursor"]

        assert sizes[:-1] == [page] * (len(sizes) - 1)
        assert sorted(s["note"] for s in seen) == sorted(f"crane {n}" for n in range(total))
        starts = [s["start"] for s in seen]
        assert starts == sorted(starts, reverse=tool == "search_beats")

    def test_the_day_the_clocks_change_is_the_persons(self, client, token_headers, insert):
        """29 March 2026 in Berlin runs from 23:00 UTC to 22:00 UTC: 23 hours,
        the first at +01:00 and the last at +02:00."""
        insert("2026-03-28T22:59:00+00:00", note="the evening before")
        insert("2026-03-28T23:00:00+00:00", note="its first minute")
        insert("2026-03-29T21:59:00+00:00", note="its last minute")
        insert("2026-03-29T22:00:00+00:00", note="the day after")

        day = {"start_date": "2026-03-29", "end_date": "2026-03-29"}
        answer = _data(_call(client, token_headers, "get_beats", day, tz="Europe/Berlin"))
        assert [(s["note"], s["start"]) for s in answer["sessions"]] == [
            ("its first minute", "2026-03-29T00:00:00+01:00"),
            ("its last minute", "2026-03-29T23:59:00+02:00"),
        ]
        assert answer["hours_in_all"] == 1.0

    @pytest.mark.parametrize(
        ("tz", "first", "last"),
        [
            ("Pacific/Kiritimati", "2026-03-09T10:00:00+00:00", "2026-03-10T09:59:00+00:00"),
            ("Pacific/Pago_Pago", "2026-03-10T11:00:00+00:00", "2026-03-11T10:59:00+00:00"),
        ],
    )
    def test_a_day_far_from_greenwich_is_the_persons(
        self, client, token_headers, insert, tz, first, last
    ):
        for edge, outward in ((first, -1), (last, 1)):
            instant = datetime.fromisoformat(edge)
            insert(instant, note="in")
            insert(instant + timedelta(minutes=outward), note="out")

        day = {"start_date": "2026-03-10", "end_date": "2026-03-10"}
        answer = _data(_call(client, token_headers, "get_beats", day, tz=tz))
        assert [s["note"] for s in answer["sessions"]] == ["in", "in"]

    def test_a_search_is_for_text_and_never_a_pattern(self, client, token_headers, insert):
        insert("2026-03-02T09:00:00+00:00", note="fix (a|b)* [draft].")
        insert("2026-03-03T09:00:00+00:00", note="Über die\nBrücke")
        insert("2026-03-04T09:00:00+00:00", tags=["C++"])
        insert("2026-03-05T09:00:00+00:00", note="Réunion\u00a0: client")
        insert("2026-03-06T09:00:00+00:00", note="会議\u3000資料")
        insert("2026-03-07T09:00:00+00:00", note="pay\u2028me\x85now")

        def found(query: str) -> list[str]:
            answer = _data(_call(client, token_headers, "search_beats", {"query": query}))
            assert answer["matches_in_all"] == len(answer["sessions"])
            return [s["start"][:10] for s in answer["sessions"]]

        assert found("(A|B)* [DRAFT].") == ["2026-03-02"]
        assert found(".*") == []
        assert found("c++") == ["2026-03-04"]
        # Printed on one line, so found as printed.
        assert found("über die brücke") == ["2026-03-03"]
        assert found("réunion : client") == ["2026-03-05"]
        assert found("会議 資料") == found("会議\u3000資料") == ["2026-03-06"]
        assert found("pay me now") == ["2026-03-07"]


class TestTheRoute:
    def test_the_ceiling_is_the_accounts_across_its_tokens(
        self, client, auth_headers, auth_info, other_auth_headers
    ):
        from limits import parse

        from beats.api.mcp_server import MCP_CALLS_PER_MINUTE_PER_ACCOUNT
        from beats.api.routers.auth import limiter
        from beats.auth.mcp_tokens import MCP_PATH

        one, two = (_bearer(_mint(client, auth_headers, n)["token"]) for n in ("one", "two"))
        someone_else = _bearer(_mint(client, other_auth_headers)["token"])
        # All but two of the minute's calls, spent without making them.
        ceiling = parse(MCP_CALLS_PER_MINUTE_PER_ACCOUNT)
        limiter.limiter.hit(ceiling, auth_info["user_id"], MCP_PATH, cost=ceiling.amount - 2)

        assert _rpc(client, one, "tools/list").status_code == 200
        assert _rpc(client, two, "tools/list").status_code == 200
        for headers in (one, two):
            resp = _rpc(client, headers, "tools/list")
            assert resp.status_code == 429
            assert resp.json()["code"] == "RATE_LIMITED"
        assert _rpc(client, someone_else, "tools/list").status_code == 200

    @pytest.mark.parametrize(
        ("origin", "answered"),
        [
            ("https://evil.example", False),
            ("http://localhost:9999", False),
            ("https://lifepete.com.evil.example", False),
            ("https://lifepete.com", True),
            ("vscode-webview://1a2b3c", True),
            ("null", True),
        ],
    )
    def test_a_page_on_another_site_is_refused(self, client, auth_headers, origin, answered):
        token = _bearer(_mint(client, auth_headers)["token"])
        resp = _rpc(client, {**token, "Origin": origin}, "tools/list")
        if answered:
            assert resp.status_code == 200
        else:
            assert resp.status_code == 403
            assert resp.json()["code"] == "ORIGIN_FORBIDDEN"
