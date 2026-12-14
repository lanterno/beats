"""The MCP server and the tokens outside assistants present to it (docs/mcp.md).

Three things a client on the other end depends on: the token routes' contract
(shown once, stored hashed, revoked at once); the wall around the token (it
reaches `/api/mcp` and nothing else, and `/api/mcp` takes nothing else); and
the protocol over HTTP against real Mongo, the person's own figures, in their
timezone, and no one else's.
"""

import hashlib

import pytest

from api_helpers import _create_project, _log, _pair_device

ACCEPT = {"Accept": "application/json, text/event-stream"}


@pytest.fixture(autouse=True)
def _no_tokens(mongo):
    """Each test mints its own; the class's user would otherwise reach the
    ten-token ceiling partway through a class."""
    mongo.mcp_tokens.delete_many({})


def _mint(client, headers, name: str = "Claude Code") -> dict:
    resp = client.post("/api/account/mcp-tokens", json={"name": name}, headers=headers)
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
