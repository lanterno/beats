"""Where an account's access to its Google Health is kept, and the service over it."""

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument

from beats.domain.google_health import GoogleHealth, HealthConnection, HealthConnectionStore
from beats.infrastructure.database import Database
from beats.infrastructure.repositories import MongoStore
from beats.infrastructure.signal_repositories import MongoBiometricDayRepository
from beats.settings import settings


class MongoHealthConnections(MongoStore[HealthConnection], HealthConnectionStore):
    """One document an account."""

    model = HealthConnection
    dump_mode = "python"

    async def get(self) -> HealthConnection | None:
        return await self._find_one()

    async def put(self, connection: HealthConnection, /) -> HealthConnection:
        """In place of the one before, under an id of its own: a read through the old
        one then finds that it is over."""
        await self._delete_one()
        return await self._insert(connection)

    async def change(self, connection: HealthConnection, /, **fields: Any) -> bool:
        """Set these on this connection, if it is still the account's."""
        result = await self.collection.update_one(
            self._q({"_id": ObjectId(connection.id)}), {"$set": fields}
        )
        return result.matched_count > 0

    async def claim(self, now: datetime, before: datetime) -> HealthConnection | None:
        """The connection, to whoever is the first to ask since `before`."""
        doc = await self.collection.find_one_and_update(
            self._q({"ended_at": None, "$or": [{"asked_at": None}, {"asked_at": {"$lt": before}}]}),
            {"$set": {"asked_at": now}},
            return_document=ReturnDocument.AFTER,
        )
        return self._load(doc) if doc else None

    async def delete(self) -> bool:
        return await self._delete_one()


def google_health_of(user_id: str) -> GoogleHealth:
    db = Database.get_db()
    return GoogleHealth(
        settings,
        user_id,
        MongoHealthConnections(db.google_health_connections, user_id=user_id),
        MongoBiometricDayRepository(db.biometric_days, user_id=user_id),
    )
