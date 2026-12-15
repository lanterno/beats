"""What the MCP server's suites share: no tests of their own.

`test_api_mcp.py` holds the tokens, the wall and the protocol;
`test_api_mcp_reads.py` holds single tools against the routes they answer
for; `test_api_mcp_resources.py` holds the resources and the prompts;
`test_api_mcp_reach.py` holds a token limited to some projects;
`test_api_mcp_writes.py` holds what an assistant may change,
`test_api_mcp_notes.py` the notes it leaves and reads, and
`test_api_mcp_requests.py` what it asks the person to approve. Not
`test_`-prefixed, so pytest does not collect it.
"""

ACCEPT = {"Accept": "application/json, text/event-stream"}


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
