"""The notes assistants leave on a person's projects and sessions (docs/mcp.md).

One collection, scoped by `user_id` like every other of the person's: no
organisation reads it, whoever owns the project a note is on. A session's
notes are found by its id and carry its project's, which follows it
(`follow_beat`), so a project's notes are one query.
"""

from collections.abc import Collection, Iterable
from datetime import datetime
from typing import Any, Protocol

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from beats.domain.models import AssistantNote
from beats.domain.ports import (
    AssistantNoteReader,
    AssistantNoteStore,
    NotesOfBeats,
    NotesOnBeat,
    PagePosition,
)
from beats.infrastructure.repositories import MongoStore


class AssistantNoteRepository(AssistantNoteReader, NotesOfBeats, Protocol):
    """What the app does with them: lists and deletes them, and backs them up.
    Its lists can also be of some sessions, or of every project but some."""

    async def page(
        self,
        *,
        limit: int,
        project_ids: Collection[str] | None = None,
        since: datetime | None = None,
        after: PagePosition | None = None,
        beat_ids: Collection[str] | None = None,
        not_on: Collection[str] | None = None,
    ) -> tuple[list[AssistantNote], bool]: ...
    async def delete(self, note_id: str) -> bool: ...
    async def list_all(self) -> list[AssistantNote]: ...
    async def restore(self, note: AssistantNote) -> None: ...
    async def ids_held_elsewhere(self, ids: Iterable[str]) -> set[str]: ...


class MongoAssistantNoteRepository(
    MongoStore[AssistantNote], AssistantNoteRepository, AssistantNoteStore
):
    model = AssistantNote
    # `at` as a BSON date, which the lists are ordered and bounded by.
    dump_mode = "python"

    async def create(self, note: AssistantNote) -> AssistantNote | None:
        try:
            return await self._insert(note)
        except DuplicateKeyError:
            return None

    async def same_since(self, note: AssistantNote, since: datetime) -> AssistantNote | None:
        # A field left out is stored as nothing, which None matches.
        said = {"token_id", "project_id", "beat_id", "summary", "status", "next_step", "references"}
        found = await self._find_many(
            {**note.model_dump(include=said), "at": {"$gte": since}}, sort=("at", -1), limit=1
        )
        return next(iter(found), None)

    async def count_since(self, since: datetime) -> int:
        return await self.collection.count_documents(self._q({"at": {"$gte": since}}))

    async def page(
        self,
        *,
        limit: int,
        project_ids: Collection[str] | None = None,
        since: datetime | None = None,
        after: PagePosition | None = None,
        beat_ids: Collection[str] | None = None,
        not_on: Collection[str] | None = None,
    ) -> tuple[list[AssistantNote], bool]:
        query: dict[str, Any] = {}
        project: dict[str, Any] = {}
        if project_ids is not None:
            project["$in"] = list(project_ids)
        if not_on is not None:
            project["$nin"] = list(not_on)
        if project:
            query["project_id"] = project
        if beat_ids is not None:
            query["beat_id"] = {"$in": list(beat_ids)}
        at: dict[str, Any] = {}
        if since is not None:
            at["$gte"] = since
        if after is not None:
            at["$lte"] = after.at
            query["$or"] = [{"at": {"$lt": after.at}}, {"_id": {"$lt": ObjectId(after.id)}}]
        if at:
            query["at"] = at
        docs = (
            await self.collection.find(self._q(query))
            .sort([("at", -1), ("_id", -1)])
            .limit(limit + 1)
            .to_list(length=None)
        )
        return [self._load(doc) for doc in docs[:limit]], len(docs) > limit

    async def on_beats(self, beat_ids: Collection[str], each: int) -> dict[str, NotesOnBeat]:
        if not beat_ids:
            return {}
        latest = {"n": each, "sortBy": {"at": -1, "_id": -1}, "output": "$$ROOT"}
        groups = await self.collection.aggregate(
            [
                {"$match": self._q({"beat_id": {"$in": list(beat_ids)}})},
                {"$group": {"_id": "$beat_id", "count": {"$sum": 1}, "latest": {"$topN": latest}}},
            ]
        )
        return {
            group["_id"]: NotesOnBeat([self._load(doc) for doc in group["latest"]], group["count"])
            for group in await groups.to_list(length=None)
        }

    async def delete(self, note_id: str) -> bool:
        if not ObjectId.is_valid(note_id):
            return False
        return await self._delete_one({"_id": ObjectId(note_id)})

    async def delete_for_beat(self, beat_id: str) -> None:
        await self.collection.delete_many(self._q({"beat_id": beat_id}))

    async def follow_beat(self, beat_id: str, project_id: str) -> None:
        await self.collection.update_many(
            self._q({"beat_id": beat_id, "project_id": {"$ne": project_id}}),
            {"$set": {"project_id": project_id}},
        )

    async def list_all(self) -> list[AssistantNote]:
        return await self._find_many(sort=("at", 1))

    async def restore(self, note: AssistantNote) -> None:
        """Write a note read from a backup under its own id, as a session is
        (`MongoBeatRepository.restore`)."""
        await self.collection.replace_one(
            self._q({"_id": ObjectId(note.id)}), self._dump(note), upsert=True
        )

    async def ids_held_elsewhere(self, ids: Iterable[str]) -> set[str]:
        return await self._ids_held_elsewhere(ids)
