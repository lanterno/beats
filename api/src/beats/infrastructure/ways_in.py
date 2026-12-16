"""An account's passkeys and linked identities, read as its ways in.

They are in two collections: a passkey is a document of `credentials`, and a
linked identity an element of `identities` on the user. Neither the mark of a
removal under way (`infrastructure/leaving.py`) nor the removal that waits
(`going`) is in a model, so nothing writes them back from a read made earlier.
"""

from collections.abc import Collection
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.ways_in import WAIT, Going, WayIn
from beats.infrastructure import leaving

_UNNAMED = ("provider", "issuer", "subject", "linked_at", "going", "leaving")


class MongoWaysIn:
    def __init__(self, db: AsyncDatabase, configured: Collection[str]):
        """`configured` is the providers that sign people in here."""
        self._credentials = db.credentials
        self._users = db.users
        self._second_factors = db.second_factors
        self._configured = configured

    async def read(self, user_id: str, *, named: bool = True) -> list[WayIn]:
        """Without what each is called where `named` is False, which then never
        leaves the database."""
        of_passkeys = None if named else {"device_name": 0}
        of_identities = {"identities": 1} if named else {f"identities.{f}": 1 for f in _UNNAMED}
        passkeys = await self._credentials.find({"user_id": user_id}, of_passkeys).to_list()
        user = await self._users.find_one({"_id": ObjectId(user_id)}, of_identities) or {}
        ways = [
            WayIn(
                kind="passkey",
                id=doc["credential_id"],
                added_at=_moment(doc["created_at"]),
                name=doc.get("device_name"),
                going=read_going(doc),
                held=leaving.is_held(doc),
            )
            for doc in passkeys
        ]
        return ways + [
            WayIn(
                kind="provider",
                id=doc["provider"],
                added_at=_moment(doc["linked_at"]),
                name=doc.get("email") or doc.get("name"),
                works=doc["provider"] in self._configured,
                going=read_going(doc),
                held=leaving.is_held(doc),
                identity=(doc["issuer"], doc["subject"]),
            )
            for doc in user.get("identities", [])
        ]

    async def suspended(self, user_id: str) -> bool:
        found = {"_id": ObjectId(user_id), "suspended_at": {"$ne": None}}
        return await self._users.find_one(found, {"_id": 1}) is not None

    async def wait_anew(self, user_id: str) -> None:
        """Give every removal that waits its whole time again, in the order they
        were in, which decides what is left (`domain/ways_in.py`): each is due a
        microsecond after the one before. The last is written first, so that
        doing it again after it stopped halfway keeps the order too."""
        anew = datetime.now(UTC) + WAIT
        waiting = [(w.going, w) for w in await self.read(user_id, named=False) if w.going]
        waiting.sort(key=lambda each: each[0].at)
        for n, (going, way) in reversed(list(enumerate(waiting))):
            at = anew + timedelta(microseconds=n)
            await self.set_going(user_id, way, replace(going, at=at))
        # The authenticator app too. Read first, so that nothing is written, and no
        # right to is needed, where none waits.
        waits = {"user_id": user_id, "going": {"$exists": True}}
        if await self._second_factors.find_one(waits, {"_id": 1}):
            await self._second_factors.update_one(waits, {"$set": {"going.at": anew.isoformat()}})

    async def mark(self, user_id: str, way: WayIn, removal: str) -> bool:
        return await self._update(user_id, way, "$push", "leaving", leaving.new_mark(removal))

    async def unmark(self, user_id: str, way: WayIn, removal: str) -> None:
        await self._update(user_id, way, "$pull", "leaving", {"mark": removal})

    async def set_going(self, user_id: str, way: WayIn, going: Going | None) -> bool:
        value = None if going is None else stored_going(going)
        return await self._update(user_id, way, "$set", "going", value)

    async def delete_marked(
        self, user_id: str, way: WayIn, removal: str, going: Going | None
    ) -> bool:
        due = {} if going is None else {"going.at": going.at.isoformat()}
        if way.identity is None:
            result = await self._credentials.delete_one(
                {
                    **_passkey(user_id, way),
                    **due,
                    "$expr": leaving.may_still_act("$leaving", removal),
                }
            )
            return result.deleted_count > 0
        may = leaving.may_still_act("$$identity.leaving", removal)
        result = await self._users.update_one(
            {"_id": ObjectId(user_id), "$expr": leaving.any_of("$identities", "identity", may)},
            {"$pull": {"identities": {**_identity(way), **due, "leaving.mark": removal}}},
        )
        return result.modified_count > 0

    async def _update(
        self, user_id: str, way: WayIn, operator: str, field: str, value: object
    ) -> bool:
        if way.identity is None:
            result = await self._credentials.update_one(
                _passkey(user_id, way), {operator: {field: value}}
            )
        else:
            result = await self._users.update_one(
                {"_id": ObjectId(user_id), "identities": {"$elemMatch": _identity(way)}},
                {operator: {f"identities.$.{field}": value}},
            )
        return result.matched_count > 0


def _passkey(user_id: str, way: WayIn) -> dict[str, Any]:
    return {"user_id": user_id, "credential_id": way.id}


def _identity(way: WayIn) -> dict[str, Any]:
    """With the provider: one that was renamed can be there under both names."""
    assert way.identity is not None
    issuer, subject = way.identity
    return {"provider": way.id, "issuer": issuer, "subject": subject}


def _moment(stored: str) -> datetime:
    """A passkey's has no offset, and is UTC."""
    moment = datetime.fromisoformat(stored)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


# As text, which keeps the microseconds a BSON date drops: `asked_by` is compared
# with the moments the ways in were added.
def stored_going(going: Going) -> dict[str, Any]:
    asked_by = [moment.isoformat() for moment in going.asked_by]
    return {"at": going.at.isoformat(), "asked_by": asked_by}


def read_going(doc: dict[str, Any]) -> Going | None:
    stored = doc.get("going")
    if not stored:
        return None
    return Going(at=_moment(stored["at"]), asked_by=tuple(map(_moment, stored["asked_by"])))
