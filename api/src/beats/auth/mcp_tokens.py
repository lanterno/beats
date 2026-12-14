"""The tokens outside assistants present to the MCP server (docs/mcp.md).

Opaque, not a JWT: a token is a prefix and 256 random bits, and only its
SHA-256 is stored. A fast hash is enough for a value with that much entropy;
there is no password here to stretch. The prefix is how the auth middleware
tells one from a session or a device token before reading anything, and how a
person (or a secret scanner) recognises one pasted somewhere it should not be.
"""

import hashlib
import secrets

MCP_TOKEN_PREFIX = "lpm_"

MCP_PATH = "/api/mcp"
"""The one path an MCP token reaches, and the one path that takes nothing else."""


def is_mcp_path(path: str) -> bool:
    """Exactly the server's path: a prefix match would let a token reach any
    route someone later puts under `/api/mcp…`."""
    return path in (MCP_PATH, MCP_PATH + "/")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> tuple[str, str]:
    """A fresh token and its hash: the token is shown to the person once,
    the hash is what is kept."""
    token = MCP_TOKEN_PREFIX + secrets.token_urlsafe(32)
    return token, hash_token(token)
