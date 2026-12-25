"""The tokens outside assistants present to the MCP server (docs/mcp.md), and
the keys a person's own scripts present to the public API (docs/public-api.md).

Opaque, not a JWT: a token is a prefix, 256 random bits and a checksum, and
only its SHA-256 is stored. A fast hash is enough for a value with that much
entropy; there is no password here to stretch. The prefix is how the auth
middleware tells one from a session or a device token before reading
anything, and how a person (or a secret scanner) recognises one pasted
somewhere it should not be. What an assistant that signs in is given
(`auth/oauth_grants.py`) has the same shape under prefixes of its own.

When a token stops working is the model's rule (`McpToken.ends_at`), which
the operator's side reads too and so cannot live in this package.
"""

import base64
import hashlib
import hmac
import re
import secrets
import zlib
from datetime import UTC, datetime

from pymongo.asynchronous.database import AsyncDatabase

from beats.auth import account_access
from beats.domain.models import McpToken, McpTokenKind
from beats.infrastructure.repositories import MongoMcpTokenRepository

MCP_TOKEN_PREFIX = "lpm_"
ACCESS_PREFIX = "lpa_"
REFRESH_PREFIX = "lpr_"
CODE_PREFIX = "lpc_"
ASSISTANT_PREFIXES = (MCP_TOKEN_PREFIX, ACCESS_PREFIX, REFRESH_PREFIX, CODE_PREFIX)
"""A token from Settings, and the three kinds an assistant that signed in gets."""

API_KEY_PREFIX = "lpk_"
"""A key for the person's own scripts. Never among `ASSISTANT_PREFIXES`: the
two open different doors, and neither opens the other's."""

MCP_PATH = "/api/mcp"
"""The one path an MCP token reaches, and the one path that takes nothing else."""

MAX_MCP_TOKENS = 10
"""One for each assistant a person uses, with room to spare: past this, a
script minting tokens is more likely than a person."""

PUBLIC_API_PATH = "/api/v1/"
"""What a key reaches, and what takes nothing else. One router has every route
under it (`api/routers/public_api.py`), all of which only read."""

MAX_API_KEYS = 10
"""Counted apart from the assistants, for the same reason."""

_RANDOM_LENGTH = 43  # secrets.token_urlsafe(32): 32 bytes, base64url, unpadded
_CHECKSUM_LENGTH = 6
_BASE62 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_WELL_FORMED = re.compile(
    rf"(?:{'|'.join((*ASSISTANT_PREFIXES, API_KEY_PREFIX))})"
    rf"([A-Za-z0-9_-]{{{_RANDOM_LENGTH}}})([0-9A-Za-z]{{{_CHECKSUM_LENGTH}}})"
)


def is_mcp_path(path: str) -> bool:
    """Exactly the server's path: a prefix match would let a token reach any
    route someone later puts under `/api/mcp…`."""
    return path in (MCP_PATH, MCP_PATH + "/")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _checksum(random_part: str) -> str:
    """The CRC32 of the random part in six base62 digits, zero-padded, as
    GitHub's token format has it. 62⁶ is more than 2³², so six always fit."""
    value = zlib.crc32(random_part.encode())
    digits = []
    for _ in range(_CHECKSUM_LENGTH):
        value, digit = divmod(value, 62)
        digits.append(_BASE62[digit])
    return "".join(reversed(digits))


def is_well_formed(token: str) -> bool:
    """Whether a string is a token this format could have made: the prefix,
    43 base64url characters, then the six-character checksum of those 43.

    A secret scanner finds candidates with

        lp[ackmr]_[A-Za-z0-9_-]{43}[0-9A-Za-z]{6}(?![A-Za-z0-9_-])

    and keeps the ones this accepts, without asking the API: a lookalike or a
    token with one character changed fails the checksum. Tokens made before
    the checksum (the prefix and 43 characters) are not well formed and still
    work; the middleware finds every token by its hash, never by its shape.
    """
    match = _WELL_FORMED.fullmatch(token)
    return match is not None and _checksum(match.group(1)) == match.group(2)


def new_token(prefix: str = MCP_TOKEN_PREFIX) -> tuple[str, str]:
    """A fresh token and its hash: the token is shown to the person once, or
    handed to the assistant that signed in; the hash is what is kept."""
    return _token(prefix, secrets.token_urlsafe(32))


def following_token(refresh_token: str, secret: str) -> tuple[str, str]:
    """The refresh token that comes after this one, and its hash. Always the
    same one, so that a refresh sent again is given what it was given before;
    nobody without `secret` can work it out."""
    said = f"refresh-token-after:{refresh_token}".encode()
    digest = hmac.digest(secret.encode(), said, "sha256")
    return _token(REFRESH_PREFIX, base64.urlsafe_b64encode(digest).decode().rstrip("="))


def _token(prefix: str, random_part: str) -> tuple[str, str]:
    token = prefix + random_part + _checksum(random_part)
    return token, hash_token(token)


async def find_key(db: AsyncDatabase, token: str) -> McpToken | None:
    """The row behind an API key a script presents."""
    stored = await MongoMcpTokenRepository(db.mcp_tokens).get_by_hash(hash_token(token))
    return stored if stored is not None and stored.kind == "key" else None


async def live_tokens(
    db: AsyncDatabase, user_id: str, kind: McpTokenKind = "assistant"
) -> list[McpToken]:
    """The account's tokens of one kind that still work, oldest first. Those that have
    lapsed, or that a sign-out everywhere ended, are deleted on the way: the
    TTL index removes a token whose lifetime is over, but nothing else removes
    these, and a token Settings does not show must not count against the
    ceiling. The cut is read past the middleware's cache, so a list opened
    right after a sign-out shows no token it ended."""
    now = datetime.now(UTC)
    tokens = MongoMcpTokenRepository(db.mcp_tokens)
    cut = (await account_access.lookup(db, user_id)).assistants_valid_after
    live = []
    for token in await tokens.list_by_user(user_id):
        if token.has_lapsed(now) or token.revoked_by(cut):
            await tokens.delete(token.id or "", user_id)
        elif token.kind == kind:
            live.append(token)
    return live
