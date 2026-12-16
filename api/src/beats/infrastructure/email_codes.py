"""The codes sent by mail, and how many were sent (`beats/auth/email_codes.py`).

Not user-scoped: a sign-up's is asked for before there is an account. What each
step decides by is one write, so two requests at once cannot have one try between
them, or both be the one that used a code.
"""

from datetime import datetime

from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from beats.domain.models import EmailCode


class MongoEmailCodes:
    def __init__(self, db: AsyncDatabase):
        self._codes = db.email_codes
        self._counts = db.email_code_counts

    async def add(self, code: EmailCode) -> None:
        # Native datetimes, here and below: the TTL indexes act on dates only.
        doc = code.model_dump(exclude={"ticket_hash"}, exclude_none=True)
        await self._codes.insert_one({"_id": code.ticket_hash, **doc})

    async def spend_try(
        self, ticket_hash: str, asked_by: dict[str, str], now: datetime
    ) -> EmailCode | None:
        """The code with a try taken off it, before anybody looks whether the try is
        right. None when there is none for this ticket that was `asked_by` them, it
        is over, or its tries are."""
        doc = await self._codes.find_one_and_update(
            {
                **asked_by,
                "_id": ticket_hash,
                "tries_left": {"$gt": 0},
                "expires_at": {"$gt": now},
            },
            {"$inc": {"tries_left": -1}},
            return_document=ReturnDocument.AFTER,
        )
        return EmailCode(ticket_hash=doc["_id"], **doc) if doc else None

    async def mark_proved(
        self, ticket_hash: str, now: datetime, until: datetime
    ) -> EmailCode | None:
        """Write down that a code was right, keep it `until` then, and
        answer with it as it is now. A second right answer moves neither."""
        await self._codes.update_one(
            {"_id": ticket_hash, "proved_at": None},
            {"$set": {"proved_at": now, "expires_at": until}},
        )
        doc = await self._codes.find_one({"_id": ticket_hash})
        return EmailCode(ticket_hash=doc["_id"], **doc) if doc else None

    async def proved(self, ticket_hash: str, purpose: str, now: datetime) -> EmailCode | None:
        """A code that was right, while it is kept, for what it was sent for alone."""
        right = {"purpose": purpose, "proved_at": {"$ne": None}, "expires_at": {"$gt": now}}
        doc = await self._codes.find_one({"_id": ticket_hash, **right})
        return EmailCode(ticket_hash=doc["_id"], **doc) if doc else None

    async def sign_up_waits(self, address: str, now: datetime) -> bool:
        waiting = {"purpose": "sign_up", "address": address, "expires_at": {"$gt": now}}
        return await self._codes.find_one(waiting, {"_id": 1}) is not None

    async def remove(self, ticket_hash: str) -> bool:
        """Whether this was the call that removed it."""
        return (await self._codes.delete_one({"_id": ticket_hash})).deleted_count == 1

    async def count(self, key: str, most: int, expires_at: datetime) -> int | None:
        """One more under `key`, and how many that makes. None at `most` already."""
        for _ in range(2):
            try:
                doc = await self._counts.find_one_and_update(
                    {"_id": key, "n": {"$lt": most}},
                    {"$inc": {"n": 1}, "$setOnInsert": {"expires_at": expires_at}},
                    upsert=True,
                    return_document=ReturnDocument.AFTER,
                )
            except DuplicateKeyError:
                # The document is there and not under `most`, or two at once made
                # it: the second time round says which.
                continue
            if doc is not None:
                return doc["n"]
        return None
