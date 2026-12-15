"""What the MCP server's suites share: no tests of their own.

`test_api_mcp.py` holds the tokens, the wall and the protocol;
`test_api_mcp_reads.py` holds single tools against the routes they answer
for; `test_api_mcp_resources.py` holds the resources and the prompts;
`test_api_mcp_reach.py` holds a token limited to some projects;
`test_api_mcp_writes.py` holds what an assistant may change,
`test_api_mcp_notes.py` the notes it leaves and reads, and
`test_api_mcp_requests.py` what it asks the person to approve.
`test_api_oauth.py` holds an assistant that signs in. Not `test_`-prefixed, so
pytest does not collect it.
"""

import json
from collections.abc import Generator
from contextlib import contextmanager
from urllib.parse import parse_qs, urlencode, urlsplit

from beats.api.routers.oauth import get_client_reader
from beats.auth.client_metadata import ClientReader, ClientUnreadable
from beats.auth.oauth import challenge_of

ACCEPT = {"Accept": "application/json, text/event-stream"}


def _mint(client, headers, name: str = "Claude Code", **body) -> dict:
    resp = client.post("/api/account/mcp-tokens", json={"name": name, **body}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", **ACCEPT}


def _rpc(
    client,
    headers,
    method: str,
    params: dict | None = None,
    tz: str | None = None,
    revision: str = "2025-11-25",
):
    """One JSON-RPC request, as a client of that revision sends it after its
    handshake: the server is stateless, so no session id is needed."""
    return client.post(
        "/api/mcp" + (f"?tz={tz}" if tz else ""),
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
        headers={**headers, "MCP-Protocol-Version": revision},
    )


def _call(client, headers, tool: str, arguments: dict | None = None, tz: str | None = None):
    resp = _rpc(client, headers, "tools/call", {"name": tool, "arguments": arguments or {}}, tz)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _text(result: dict) -> str:
    return result["result"]["content"][0]["text"]


def _data(result: dict) -> dict:
    return result["result"]["structuredContent"]


# ── An assistant that signs in ───────────────────────────────────────

CLIENT_ID = "https://assistant.example/oauth/client.json"
LOOPBACK = "http://127.0.0.1:53682/callback"
WEBSITE = "https://assistant.example/callback"
VERIFIER = "v" * 43


def _document(**fields) -> dict:
    return {
        "client_id": CLIENT_ID,
        "client_name": "Desk Assistant",
        # As Claude Code's has it: the port is picked when the app starts.
        "redirect_uris": ["http://127.0.0.1/callback", WEBSITE],
        "token_endpoint_auth_method": "none",
        **fields,
    }


@contextmanager
def describing(client, document: dict | bytes | None) -> Generator[list[str]]:
    """The API reads this document for every client, and no network; what it
    fetched is listed. None is a client that cannot be read."""
    fetched: list[str] = []

    async def fetch(client_id: str) -> bytes:
        fetched.append(client_id)
        if document is None:
            raise ClientUnreadable("nothing there")
        return document if isinstance(document, bytes) else json.dumps(document).encode()

    overrides = client.app.dependency_overrides
    reader = ClientReader(fetch)
    overrides[get_client_reader] = lambda: reader
    try:
        yield fetched
    finally:
        del overrides[get_client_reader]


def _asking(**parameters) -> str:
    """The query string an assistant sends the browser with; None leaves a
    parameter out."""
    sent = {
        "response_type": "code",
        "client_id": CLIENT_ID,
        "redirect_uri": LOOPBACK,
        "code_challenge": challenge_of(VERIFIER),
        "code_challenge_method": "S256",
        "state": "st/ate+1 =",
        **parameters,
    }
    return "?" + urlencode({name: value for name, value in sent.items() if value is not None})


def _landed(redirect_to: str) -> dict[str, str]:
    """What the assistant reads at the address the browser was sent to."""
    return {name: value for name, (value,) in parse_qs(urlsplit(redirect_to).query).items()}


def _approve(client, session, query: str | None = None, **choices):
    return client.post(
        "/api/oauth/authorization/approve",
        json={"query": query or _asking(), **choices},
        headers=session,
    )


def _exchange(client, code: str, **fields):
    sent = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": CLIENT_ID,
        "redirect_uri": LOOPBACK,
        "code_verifier": VERIFIER,
        **fields,
    }
    return client.post("/api/oauth/token", data={n: v for n, v in sent.items() if v is not None})


def _sign_in(client, session, **choices) -> dict:
    """An assistant signed in with what the person chose, every permission
    asked for: the token endpoint's answer."""
    with describing(client, _document()):
        approved = _approve(client, session, **choices)
    assert approved.status_code == 200, approved.text
    resp = _exchange(client, _landed(approved.json()["redirect_to"])["code"])
    assert resp.status_code == 200, resp.text
    return resp.json()
