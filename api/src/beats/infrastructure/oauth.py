"""What an assistant that signs in is given: codes and tokens (docs/mcp.md).

Each is kept under its SHA-256, which is the document's id, and never itself.
Not user-scoped, as `MongoMcpTokenRepository` is not: one is presented before
its owner is known. What each step decides by is one write, so two requests at
once cannot both be the first to use a code or a refresh token.
"""

from datetime import datetime
from typing import Any

from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.models import OAuthCode, OAuthToken


class MongoOAuthRepository:
    def __init__(self, db: AsyncDatabase):
        self.codes = db.oauth_codes
        self.tokens = db.oauth_tokens

    async def add_code(self, code: OAuthCode) -> None:
        # Native datetimes, here and below: the TTL indexes act on dates only.
        doc = code.model_dump(exclude={"code_hash"}, exclude_none=True)
        await self.codes.insert_one({"_id": code.code_hash, **doc})

    async def use_code(self, code_hash: str, now: datetime) -> OAuthCode | None:
        """The code, for whoever presents it first; None for everyone after."""
        return await self._change_code({"_id": code_hash, "used_at": None}, {"used_at": now})

    async def replay_code(self, code_hash: str) -> OAuthCode | None:
        """Mark a used code as presented again. Its `grant_id` is what the
        first use led to, if that has come so far; if not, `name_grant` will
        tell it."""
        return await self._change_code(
            {"_id": code_hash, "used_at": {"$ne": None}}, {"replayed": True}
        )

    async def name_grant(self, code_hash: str, grant_id: str) -> OAuthCode | None:
        """Write down the grant a code led to, and answer with the code as it
        is now."""
        return await self._change_code({"_id": code_hash}, {"grant_id": grant_id})

    async def _change_code(self, which: dict[str, Any], fields: dict[str, Any]) -> OAuthCode | None:
        doc = await self.codes.find_one_and_update(
            which, {"$set": fields}, return_document=ReturnDocument.AFTER
        )
        return OAuthCode(code_hash=doc["_id"], **doc) if doc else None

    async def add_tokens(self, *tokens: OAuthToken) -> None:
        """Keep these. One kept already stays as it is: a refresh sent again
        is given the same refresh token, which may have been used."""
        for token in tokens:
            doc = token.model_dump(exclude={"token_hash"}, exclude_none=True)
            await self.tokens.update_one(
                {"_id": token.token_hash}, {"$setOnInsert": doc}, upsert=True
            )

    async def get_token(self, token_hash: str) -> OAuthToken | None:
        doc = await self.tokens.find_one({"_id": token_hash})
        return OAuthToken(token_hash=doc["_id"], **doc) if doc else None

    async def use_refresh(self, token_hash: str, now: datetime) -> OAuthToken | None:
        """Mark a refresh token used, and answer with it: its `used_at` is
        `now` for whoever is first. None when it is gone."""
        await self.tokens.update_one(
            {"_id": token_hash, "used_at": None}, {"$set": {"used_at": now}}
        )
        return await self.get_token(token_hash)

    async def mark_answered(self, token_hash: str) -> None:
        """Write down that what this refresh token gave has been presented,
        conditionally, so that it is one write however often that is."""
        await self.tokens.update_one(
            {"_id": token_hash, "answered": {"$ne": True}}, {"$set": {"answered": True}}
        )
