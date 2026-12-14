"""The person's MCP tokens: made, listed and revoked in Settings (docs/mcp.md).

Under `/api/account`, which neither a device token nor an MCP token reaches,
so only a signed-in browser can mint or revoke one. The token is returned once,
by the POST that makes it; every other read has its name and dates only.
"""

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, StringConstraints

from beats.api.dependencies import CurrentUserId, McpTokenRepoDep
from beats.api.rate_limits import account_key
from beats.api.routers.auth import limiter
from beats.auth.mcp_tokens import new_token
from beats.domain.models import McpToken

router = APIRouter(prefix="/api/account/mcp-tokens", tags=["account"])

MAX_MCP_TOKENS = 10
"""One for each assistant a person uses, with room to spare: past this, a
script minting tokens is more likely than a person."""


class McpTokenCreate(BaseModel):
    # What the person calls the assistant ("Claude Code", "claude.ai").
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class McpTokenInfo(BaseModel):
    id: str
    name: str
    created_at: datetime
    last_used_on: date | None


class McpTokenCreated(McpTokenInfo):
    # Shown once. Only its hash is kept, so it cannot be read back later.
    token: str


def _info(token: McpToken) -> McpTokenInfo:
    return McpTokenInfo(
        id=token.id or "",
        name=token.name,
        created_at=token.created_at,
        last_used_on=token.last_used_on,
    )


@router.get("", response_model=list[McpTokenInfo])
async def list_mcp_tokens(user_id: CurrentUserId, repo: McpTokenRepoDep) -> list[McpTokenInfo]:
    """The account's tokens, oldest first, with when each was last used."""
    return [_info(t) for t in await repo.list_by_user(user_id)]


@router.post("", response_model=McpTokenCreated, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute", key_func=account_key)
async def create_mcp_token(
    request: Request, body: McpTokenCreate, user_id: CurrentUserId, repo: McpTokenRepoDep
) -> McpTokenCreated:
    """Make a token for one assistant. The response is the only place the
    token is ever shown."""
    if await repo.count_by_user(user_id) >= MAX_MCP_TOKENS:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "MCP_TOKEN_LIMIT",
                "message": f"An account holds at most {MAX_MCP_TOKENS} assistant tokens. "
                "Revoke one you no longer use first.",
            },
        )
    token, token_hash = new_token()
    stored = await repo.create(McpToken(user_id=user_id, name=body.name, token_hash=token_hash))
    return McpTokenCreated(**_info(stored).model_dump(), token=token)


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_mcp_token(token_id: str, user_id: CurrentUserId, repo: McpTokenRepoDep) -> None:
    """Revoke a token: it is deleted, and the next call that presents it is
    refused. Nothing caches a token's verdict, so this holds at once."""
    if not await repo.delete(token_id, user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")
