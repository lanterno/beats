"""The answer to "Where did you hear of LifePete?" (PRIVACY.md).

It adds one to this week's count of a place. The account is read by the middleware, as on
every route, and used for the rate limit alone: nothing stored or logged here names it. No
device token and no MCP token reaches it.
"""

import http
from datetime import UTC, datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel

from beats.api.rate_limits import account_key
from beats.api.routers.auth import limiter
from beats.domain.heard_of import Place
from beats.infrastructure.database import Database
from beats.infrastructure.weekly_counts import add_one

router = APIRouter(prefix="/api/heard-of", tags=["account"])


class HeardOfRequest(BaseModel):
    place: Place


@router.post("", status_code=http.HTTPStatus.NO_CONTENT)
@limiter.limit("3/day", key_func=account_key)
async def heard(request: Request, body: HeardOfRequest) -> None:
    counts = Database.get_db().heard_of
    await add_one(counts, "people", {"place": body.place.value}, datetime.now(UTC))
