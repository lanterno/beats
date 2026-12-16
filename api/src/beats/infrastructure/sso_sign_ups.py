"""The questions asked of somebody no account knows (`beats/domain/sso_sign_ups.py`).

Not user-scoped: there is no account yet. Found by the hash of a ticket that one
browser holds."""

from dataclasses import asdict
from datetime import UTC, datetime

from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.sso_sign_ups import ProviderSignUp


class MongoProviderSignUps:
    def __init__(self, db: AsyncDatabase) -> None:
        self._rows = db.sso_sign_ups

    async def add(self, asked: ProviderSignUp) -> None:
        # Native datetimes: the TTL index acts on dates only.
        doc = asdict(asked)
        await self._rows.insert_one({"_id": doc.pop("ticket_hash"), **doc})

    async def read(self, ticket_hash: str, now: datetime) -> ProviderSignUp | None:
        doc = await self._rows.find_one({"_id": ticket_hash, "expires_at": {"$gt": now}})
        if doc is None:
            return None
        # Mongo gives them back without the zone they were in.
        at = {name: doc.pop(name).replace(tzinfo=UTC) for name in ("asked_at", "expires_at")}
        return ProviderSignUp(ticket_hash=doc.pop("_id"), **doc, **at)

    async def keep_until(self, ticket_hash: str, until: datetime) -> None:
        """Never shorter than it was kept for already."""
        await self._rows.update_one({"_id": ticket_hash}, {"$max": {"expires_at": until}})

    async def remove(self, ticket_hash: str) -> None:
        await self._rows.delete_one({"_id": ticket_hash})
