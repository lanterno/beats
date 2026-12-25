"""The person's keys for scripts of their own: made, listed and revoked in
Settings (docs/public-api.md).

An assistant's token in all but what it opens (`routers/mcp_tokens.py`): made
under `/api/account`, which no key reaches, after a fresh sign-in, shown once,
and never changed later. A key only reads, and has nothing here to say so with.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, StringConstraints

from beats.api.dependencies import CurrentUserId, McpTokenRepoDep, ProjectRepoDep, known_zone
from beats.api.fresh_sign_in import require_fresh_sign_in
from beats.api.notices import NoticesDep
from beats.api.rate_limits import account_key
from beats.api.routers.auth import limiter
from beats.api.routers.mcp_tokens import MAX_MCP_TOKEN_PROJECTS, chosen_projects
from beats.auth.mcp_tokens import API_KEY_PREFIX, MAX_API_KEYS, live_tokens, new_token
from beats.domain.models import MCP_TOKEN_DEFAULT_LIFETIME_DAYS, McpToken
from beats.infrastructure.database import Database

router = APIRouter(prefix="/api/account/api-keys", tags=["account"])


class ApiKeyCreate(BaseModel):
    # What the person calls it ("Spreadsheet", "Kitchen display").
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    # Kept in step with MCP_TOKEN_LIFETIME_DAYS, which the type cannot name.
    lifetime_days: Literal[30, 90, 365] = MCP_TOKEN_DEFAULT_LIFETIME_DAYS
    # The projects it may read; left out, every one, those made later included.
    project_ids: (
        Annotated[
            list[Annotated[str, StringConstraints(max_length=100)]],
            Field(min_length=1, max_length=MAX_MCP_TOKEN_PROJECTS),
        ]
        | None
    ) = None
    # The person's timezone, for a call that names none.
    tz: str


class ApiKeyInfo(BaseModel):
    id: str
    name: str
    created_at: datetime
    last_used_on: date | None
    # The end of the lifetime chosen when it was made.
    expires_at: datetime
    # The UTC day it stops working: the lifetime's end, or 90 days after it was
    # last used (or made), whichever comes first (`McpToken.ends_at`).
    expires_on: date
    # The projects it may read; null, every one. An id stays when the person
    # can no longer open its project, and then reads nothing.
    project_ids: list[str] | None
    tz: str


class ApiKeyCreated(ApiKeyInfo):
    # Shown once. Only its hash is kept, so it cannot be read back later.
    key: str


def _info(key: McpToken) -> ApiKeyInfo:
    return ApiKeyInfo(
        id=key.id or "",
        name=key.name,
        created_at=key.created_at,
        last_used_on=key.last_used_on,
        expires_at=key.expires_at,
        expires_on=key.ends_at().date(),
        project_ids=key.project_ids,
        tz=key.tz or "UTC",
    )


@router.get("", response_model=list[ApiKeyInfo])
async def list_api_keys(user_id: CurrentUserId) -> list[ApiKeyInfo]:
    """The account's keys that still work, oldest first."""
    return [_info(k) for k in await live_tokens(Database.get_db(), user_id, "key")]


@router.post("", response_model=ApiKeyCreated, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute", key_func=account_key)
async def create_api_key(
    request: Request,
    body: ApiKeyCreate,
    user_id: CurrentUserId,
    repo: McpTokenRepoDep,
    projects: ProjectRepoDep,
    notices: NoticesDep,
) -> ApiKeyCreated:
    """Make a key that reads every project, or those named in `project_ids`.
    The response is the only place the key is ever shown. Refused with 403
    REAUTH_REQUIRED unless the session signed in within the last ten minutes."""
    # Taken before the account is read, as an assistant's token is: a sign-out
    # everywhere that lands after that read ends the key made here.
    asked_at = datetime.now(UTC)
    await require_fresh_sign_in(request, user_id, "make an API key")
    tz = str(known_zone(body.tz))
    project_ids = await chosen_projects(projects, body.project_ids)
    if len(await live_tokens(Database.get_db(), user_id, "key")) >= MAX_API_KEYS:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "API_KEY_LIMIT",
                "message": f"An account holds at most {MAX_API_KEYS} API keys. "
                "Revoke one you no longer use first.",
            },
        )
    key, key_hash = new_token(API_KEY_PREFIX)
    stored = await repo.create(
        McpToken(
            kind="key",
            user_id=user_id,
            name=body.name,
            token_hash=key_hash,
            created_at=asked_at,
            expires_at=asked_at + timedelta(days=body.lifetime_days),
            project_ids=project_ids,
            tz=tz,
        )
    )
    if notices:
        await notices.tell(user_id, "api_key_made")
    return ApiKeyCreated(**_info(stored).model_dump(), key=key)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(key_id: str, user_id: CurrentUserId, repo: McpTokenRepoDep) -> None:
    """Revoke a key: it is deleted, and the next call that presents it is refused."""
    if not await repo.delete(key_id, user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Key not found")
