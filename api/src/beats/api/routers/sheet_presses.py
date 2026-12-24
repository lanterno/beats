"""A press on one of the month sheet's three links (PRIVACY.md, *The month sheet*).

Public: whoever reads that page has no account. It adds one to this week's count of the
link, and nothing about the visitor is stored; the address is used for the rate limit alone.
"""

import http
from datetime import UTC, datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel

from beats.api.routers.auth import limiter
from beats.domain.presses import Link, SheetLanguage
from beats.infrastructure.database import Database
from beats.infrastructure.weekly_counts import add_one

router = APIRouter(prefix="/api/sheet-presses", tags=["public"])


class SheetPressRequest(BaseModel):
    link: Link
    language: SheetLanguage


@router.post("", status_code=http.HTTPStatus.NO_CONTENT)
@limiter.limit("10/hour")
async def pressed(request: Request, body: SheetPressRequest) -> None:
    answer = {"link": body.link.value, "language": body.language.value}
    await add_one(Database.get_db().sheet_presses, "presses", answer, datetime.now(UTC))
