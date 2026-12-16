"""An account's passkeys, its linked identities and the addresses that sign in, read
as its ways in.

They are in two collections: a passkey is a document of `credentials`, a linked
identity an element of `identities` on the user, and an address one of `emails` that
has `signs_in_since`. Neither the mark of a removal under way
(`infrastructure/leaving.py`) nor the removal that waits (`going`) is in a model, so
nothing writes them back from a read made earlier.
"""

from collections.abc import Collection
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.second_factor import NEW_FOR
from beats.domain.ways_in import WAIT, Going, WayIn
from beats.infrastructure import leaving

_UNNAMED = [
    *(f"identities.{f}" for f in ("provider", "issuer", "subject", "linked_at")),
    *(f"emails.{f}" for f in ("address", "signs_in_since")),
    *(f"{listed}.{f}" for listed in ("identities", "emails") for f in ("going", "leaving")),
]


class MongoWaysIn:
    def __init__(
        self,
        db: AsyncDatabase,
        configured: Collection[str],
        *,
        email_signs_in: bool = False,
        sends_mail: bool = False,
    ):
        """`configured` is the providers that sign people in here."""
        self._credentials = db.credentials
        self._users = db.users
        self._second_factors = db.second_factors
        self._configured = configured
        self._email_signs_in = email_signs_in
        self._sends_mail = sends_mail

    async def read(self, user_id: str, *, named: bool = True) -> list[WayIn]:
        """Without what each is called where `named` is False, which then never
        leaves the database. But an address is its own id."""
        of_passkeys = None if named else {"device_name": 0}
        of_user = ["identities", "emails"] if named else _UNNAMED
        passkeys = await self._credentials.find({"user_id": user_id}, of_passkeys).to_list()
        user = await self._users.find_one({"_id": ObjectId(user_id)}, of_user) or {}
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
        ways += [
            WayIn(
                kind="provider",
                id=doc["provider"],
                added_at=_moment(doc["linked_at"]),
                name=doc.get("email") or doc.get("name"),
                works=doc["provider"] in self._configured,
                confirms=doc["provider"] in self._configured,
                going=read_going(doc),
                held=leaving.is_held(doc),
                identity=(doc["issuer"], doc["subject"]),
            )
            for doc in user.get("identities", [])
        ]
        return ways + [
            WayIn(
                kind="address",
                id=doc["address"],
                added_at=_moment(doc["signs_in_since"]),
                name=doc["address"],
                works=self._email_signs_in,
                confirms=self._sends_mail,
                going=read_going(doc),
                held=leaving.is_held(doc),
            )
            for doc in user.get("emails", [])
            if doc.get("signs_in_since")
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
        if way.kind == "passkey":
            result = await self._credentials.delete_one(
                {
                    **_passkey(user_id, way),
                    **due,
                    "$expr": leaving.may_still_act("$leaving", removal),
                }
            )
            return result.deleted_count > 0
        listed, this = _listed(way)
        may = leaving.any_of(f"${listed}", "one", leaving.may_still_act("$$one.leaving", removal))
        marked = {**this, **due, "leaving.mark": removal}
        theirs = {"_id": ObjectId(user_id), "$expr": may, listed: {"$elemMatch": marked}}
        if way.kind == "provider":
            change = {"$pull": {listed: marked}}
        else:
            # The removal with it, or it would still wait once the address is let in again.
            ended = ("signs_in_since", "going", "leaving")
            change = {"$unset": {f"{listed}.$.{field}": "" for field in ended}}
        return (await self._users.update_one(theirs, change)).modified_count > 0

    async def call_off(self, address: str) -> tuple[str, Going] | None:
        """Have this address go on opening the account it was to stop opening, and answer
        whose that is and what was called off. One write for every address, so that how
        long it takes says nothing of who has one."""
        waits = {"address": address, "going.at": {"$gt": datetime.now(UTC).isoformat()}}
        user = await self._users.find_one_and_update(
            {"emails": {"$elemMatch": waits}}, {"$unset": {"emails.$.going": ""}}, {"emails.$": 1}
        )
        going = read_going(user["emails"][0]) if user else None
        return (str(user["_id"]), going) if user and going else None

    async def stay_new(self, address: str) -> None:
        """Start the first week of the authenticator app again on the account this address
        opens, if the address is older and the week isn't over: in it the address turns
        the app off at once (`domain/second_factor.py`). An app past it stays so, or
        anybody could make an old one easier to turn off. As many calls for every address,
        as above."""
        now = datetime.now(UTC)
        opens = {"address": address, "signs_in_since": {"$ne": None}}
        user = await self._users.find_one({"emails": {"$elemMatch": opens}}, {"emails.$": 1})
        since = _moment(user["emails"][0]["signs_in_since"]) if user else now
        await self._second_factors.update_one(
            {
                "user_id": str(user["_id"]) if user else "",
                "added_at": {"$gt": since.isoformat()},
                "$or": [
                    {"added_at": {"$gt": (now - NEW_FOR).isoformat()}},
                    {"new_until": {"$gt": now.isoformat()}},
                ],
            },
            {"$set": {"new_until": (now + NEW_FOR).isoformat()}},
        )

    async def _update(
        self, user_id: str, way: WayIn, operator: str, field: str, value: object
    ) -> bool:
        if way.kind == "passkey":
            result = await self._credentials.update_one(
                _passkey(user_id, way), {operator: {field: value}}
            )
        else:
            listed, this = _listed(way)
            result = await self._users.update_one(
                {"_id": ObjectId(user_id), listed: {"$elemMatch": this}},
                {operator: {f"{listed}.$.{field}": value}},
            )
        return result.matched_count > 0


def _passkey(user_id: str, way: WayIn) -> dict[str, Any]:
    return {"user_id": user_id, "credential_id": way.id}


def _listed(way: WayIn) -> tuple[str, dict[str, Any]]:
    """The list on the user that has it, and what it alone in there matches."""
    if way.kind == "address":
        return "emails", {"address": way.id, "signs_in_since": {"$ne": None}}
    # With the provider: one that was renamed can be there under both names.
    assert way.identity is not None
    issuer, subject = way.identity
    return "identities", {"provider": way.id, "issuer": issuer, "subject": subject}


async def call_off_while_closed(db: AsyncDatabase) -> None:
    """Where no address signs in, none is to stop: its person can't sign in to keep it,
    and the days would be over by the time that they can. Run at every such start, and a
    removal that would wait is refused meanwhile (`domain/ways_in.py`). Not one whose
    days are over, which goes as the account is next read."""
    waits = {"$gt": datetime.now(UTC).isoformat()}
    await db.users.update_many(
        {"emails.going.at": waits},
        {"$unset": {"emails.$[one].going": ""}},
        array_filters=[{"one.going.at": waits}],
    )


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
