"""The person's MCP tokens: made, listed and revoked in Settings (docs/mcp.md).

Under `/api/account`, which neither a device token nor an MCP token reaches,
so only a signed-in browser can mint or revoke one. The token is returned once,
by the POST that makes it; every other read has its name and dates only.

Making one takes a fresh sign-in, not only a live session
(`beats/api/fresh_sign_in.py`).
"""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, StringConstraints

from beats.api.dependencies import CurrentUserId, McpTokenRepoDep
from beats.api.fresh_sign_in import require_fresh_sign_in
from beats.api.rate_limits import account_key
from beats.api.routers.auth import limiter
from beats.auth import account_access
from beats.auth.mcp_tokens import new_token
from beats.domain.models import MCP_TOKEN_DEFAULT_LIFETIME_DAYS, McpToken
from beats.infrastructure.database import Database
from beats.infrastructure.repositories import McpTokenRepository

router = APIRouter(prefix="/api/account/mcp-tokens", tags=["account"])

MAX_MCP_TOKENS = 10
"""One for each assistant a person uses, with room to spare: past this, a
script minting tokens is more likely than a person."""


class McpTokenCreate(BaseModel):
    # What the person calls the assistant ("Claude Code", "claude.ai").
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    # Kept in step with MCP_TOKEN_LIFETIME_DAYS, which the type cannot name.
    lifetime_days: Literal[30, 90, 365] = MCP_TOKEN_DEFAULT_LIFETIME_DAYS


class McpTokenInfo(BaseModel):
    id: str
    name: str
    created_at: datetime
    last_used_on: date | None
    # The end of the lifetime chosen when it was made.
    expires_at: datetime
    # The UTC day it stops working: the lifetime's end, or 90 days after it
    # was last used (or made), whichever comes first (`McpToken.ends_at`).
    expires_on: date


class McpTokenCreated(McpTokenInfo):
    # Shown once. Only its hash is kept, so it cannot be read back later.
    token: str


def _info(token: McpToken) -> McpTokenInfo:
    return McpTokenInfo(
        id=token.id or "",
        name=token.name,
        created_at=token.created_at,
        last_used_on=token.last_used_on,
        expires_at=token.expires_at,
        expires_on=token.ends_at().date(),
    )


async def _live(repo: McpTokenRepository, user_id: str) -> list[McpToken]:
    """The account's tokens that still work, oldest first. Those that have
    lapsed, or that the operator's sign-out everywhere ended, are deleted on
    the way: the TTL index removes a token whose lifetime is over, but
    nothing else removes these, and a token the list does not show must not
    count against the ceiling. The cut is read past the middleware's cache,
    so a list opened right after a sign-out shows no token it ended."""
    now = datetime.now(UTC)
    cut = (await account_access.lookup(Database.get_db(), user_id)).assistants_valid_after
    live = []
    for token in await repo.list_by_user(user_id):
        if token.has_lapsed(now) or token.revoked_by(cut):
            await repo.delete(token.id or "", user_id)
        else:
            live.append(token)
    return live


@router.get("", response_model=list[McpTokenInfo])
async def list_mcp_tokens(user_id: CurrentUserId, repo: McpTokenRepoDep) -> list[McpTokenInfo]:
    """The account's tokens that still work, oldest first, with when each
    was last used and when it stops working."""
    return [_info(t) for t in await _live(repo, user_id)]


@router.post("", response_model=McpTokenCreated, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute", key_func=account_key)
async def create_mcp_token(
    request: Request, body: McpTokenCreate, user_id: CurrentUserId, repo: McpTokenRepoDep
) -> McpTokenCreated:
    """Make a token for one assistant. The response is the only place the
    token is ever shown. Refused with 403 REAUTH_REQUIRED unless the session
    signed in within the last ten minutes."""
    # Taken before the account is read: a sign-out everywhere that lands
    # after that read is later than this, so it ends the token made here.
    asked_at = datetime.now(UTC)
    await require_fresh_sign_in(request, user_id, "make an assistant token")
    if len(await _live(repo, user_id)) >= MAX_MCP_TOKENS:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "MCP_TOKEN_LIMIT",
                "message": f"An account holds at most {MAX_MCP_TOKENS} assistant tokens. "
                "Revoke one you no longer use first.",
            },
        )
    token, token_hash = new_token()
    stored = await repo.create(
        McpToken(
            user_id=user_id,
            name=body.name,
            token_hash=token_hash,
            created_at=asked_at,
            expires_at=asked_at + timedelta(days=body.lifetime_days),
        )
    )
    return McpTokenCreated(**_info(stored).model_dump(), token=token)


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_mcp_token(token_id: str, user_id: CurrentUserId, repo: McpTokenRepoDep) -> None:
    """Revoke a token: it is deleted, and the next call that presents it is
    refused. Nothing caches a token's verdict, so this holds at once."""
    if not await repo.delete(token_id, user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")
