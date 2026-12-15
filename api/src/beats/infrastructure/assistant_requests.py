"""The changes assistants ask a person to approve (docs/mcp.md).

One collection, scoped by `user_id` like every other of the person's. A request
goes by itself some days after it stopped waiting (`ensure_indexes`).
"""

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from beats.domain.models import AssistantRequest, AssistantRequestState
from beats.domain.ports import AssistantRequestStore
from beats.infrastructure.repositories import MongoStore

_DATES = {"at", "decided_at", "expires_at"}


class MongoAssistantRequestRepository(MongoStore[AssistantRequest], AssistantRequestStore):
    model = AssistantRequest

    def _dump(self, model: AssistantRequest) -> dict[str, Any]:
        """The JSON form, which the days inside the change need, with the
        request's own instants as BSON dates: a TTL index expires only those."""
        dates = model.model_dump(include=_DATES, exclude_none=True)
        return {**super()._dump(model), **dates}

    async def create(self, request: AssistantRequest) -> AssistantRequest | None:
        try:
            return await self._insert(request)
        except DuplicateKeyError:
            return None

    async def get(self, request_id: str) -> AssistantRequest | None:
        if not ObjectId.is_valid(request_id):
            return None
        return await self._find_one({"_id": ObjectId(request_id)})

    async def of_token(self, token_id: str) -> list[AssistantRequest]:
        return await self._find_many({"token_id": token_id}, sort=("at", -1))

    async def pending(self, now: datetime) -> list[AssistantRequest]:
        return await self._find_many(
            {"state": "pending", "expires_at": {"$gt": now}}, sort=("at", -1)
        )

    async def decide(
        self, request_id: str, state: AssistantRequestState, at: datetime
    ) -> AssistantRequest | None:
        doc = await self.collection.find_one_and_update(
            self._q({"_id": ObjectId(request_id), "state": "pending", "expires_at": {"$gt": at}}),
            {"$set": {"state": state, "decided_at": at}},
            return_document=ReturnDocument.AFTER,
        )
        return None if doc is None else self._load(doc)

    async def reopen(self, request_id: str) -> None:
        await self.collection.update_one(
            self._q({"_id": ObjectId(request_id)}),
            {"$set": {"state": "pending"}, "$unset": {"decided_at": ""}},
        )

    async def wrote(self, request_id: str, written: list[str]) -> None:
        await self.collection.update_one(
            self._q({"_id": ObjectId(request_id)}), {"$set": {"written": written}}
        )
