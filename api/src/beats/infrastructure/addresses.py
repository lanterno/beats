"""The addresses an account has proved, changed one at a time (`User.emails`).

Each change is one write that asks for what it rests on, never the list written back
from a read made earlier. So of two at once neither undoes the other, and the main
address can't be made of one that is being removed.

One taken off is kept for 30 days in `former_addresses`, apart from the account: it
is the account's no more, and may be what its owner writes in from after a stranger
took it off.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from beats.domain.addresses import KEPT_AFTER, is_invented, normal_form
from beats.domain.models import OrgJoinRequest, OrgMembership, ProvedAddress, User
from beats.infrastructure.repositories import serialize_from_document

# What an account may have. A person has a few, and each is one more to write to.
MOST = 10

# How many of those taken off it are told of a way in that is to go.
FORMER_TOLD = 3

Added = Literal["added", "there", "full", "another_accounts"]
Removed = Literal["removed", "not_there", "main", "opens_the_account"]


class MongoAddresses:
    def __init__(self, db: AsyncDatabase):
        self._users = db.users
        self._former = db.former_addresses
        self._members = db.org_members
        self._requests = db.org_join_requests

    async def of(self, user_id: str) -> User | None:
        doc = await self._users.find_one(
            {"_id": ObjectId(user_id)}, {"email": 1, "emails": 1, "display_name": 1}
        )
        return User(**serialize_from_document(doc)) if doc else None

    async def add(self, user_id: str, proved: ProvedAddress) -> Added:
        room = {
            # The unique index doesn't stop one document from having it twice.
            "emails.address": {"$ne": proved.address},
            f"emails.{MOST - 1}": {"$exists": False},
        }
        try:
            result = await self._users.update_one(
                {"_id": ObjectId(user_id), **room},
                {"$push": {"emails": proved.model_dump(mode="json", exclude_none=True)}},
            )
        except DuplicateKeyError:
            return "another_accounts"
        if result.matched_count:
            return "added"
        user = await self.of(user_id)
        there = user is not None and any(one.address == proved.address for one in user.emails)
        return "there" if there else "full"

    async def let_in(self, user_id: str, address: str, now: datetime) -> ProvedAddress | None:
        """Have it open the account from `now` on, and answer it as it is then: with the
        day it was let in before, if it was. None where the account hasn't proved it."""
        since = ProvedAddress(address=address, proved_at=now, signs_in_since=now)
        waits = {"address": address, "signs_in_since": None}
        await self._users.update_one(
            {"_id": ObjectId(user_id), "emails": {"$elemMatch": waits}},
            {"$set": {"emails.$.signs_in_since": since.model_dump(mode="json")["signs_in_since"]}},
        )
        user = await self.of(user_id)
        return next((one for one in user.emails if one.address == address), None) if user else None

    async def mark_proved(self, rows: Sequence[OrgMembership | OrgJoinRequest]) -> None:
        """Mark those proved, here and where they are stored, whose person has proved
        the address the organisation knows them by. Asked as the organisation reads
        them and not as an address is proved, so that nobody joining or being let in
        at that moment is missed."""
        rows = [row for row in rows if not row.email_proved]
        users = self._users.find(
            {"_id": {"$in": [ObjectId(row.user_id) for row in rows]}}, {"emails.address": 1}
        )
        proved = {
            (str(user["_id"]), one["address"])
            async for user in users
            for one in user.get("emails", [])
        }
        for row in rows:
            # Written down as it was typed.
            if (row.user_id, normal_form(row.email)) in proved:
                row.email_proved = True
                kept = self._members if isinstance(row, OrgMembership) else self._requests
                await kept.update_one({"_id": ObjectId(row.id)}, {"$set": {"email_proved": True}})

    async def rename(self, user_id: str, name: str | None) -> bool:
        """What the person is called from now on, here and in the organisations they are
        in, which with no name go by the address they know them by. One they left keeps
        the name it knew. False for nobody's account."""
        user = await self._users.update_one(
            {"_id": ObjectId(user_id)}, {"$set": {"display_name": name}}
        )
        # A name may begin with a dollar, which would read as a field.
        shown = {"$literal": name} if name else "$email"
        await self._members.update_many(
            {"user_id": user_id, "left_at": None}, [{"$set": {"name": shown}}]
        )
        return user.matched_count == 1

    async def _keep(self, user_id: str, address: str, proved_at: datetime | None) -> None:
        """Written before it is taken off, so that it can't go unrecorded. What is on
        the account still isn't read as a former one. One proved again since it was last
        taken off keeps its first day, or a stranger's would be the older one."""
        now = datetime.now(UTC)
        await self._former.update_one(
            {"user_id": user_id, "address": address},
            # Of a day and none, `$min` here takes the day.
            [{"$set": {"proved_at": {"$min": ["$proved_at", proved_at]}, "removed_at": now}}],
            upsert=True,
        )

    async def former(self, user_id: str) -> list[str]:
        """Those proved and taken off since less than `KEPT_AFTER`, and not back. The
        few proved longest ago: a stranger's are newer, and any number of them could
        use up everybody's mails of the day."""
        user = await self.of(user_id)
        rows = self._former.find(
            {
                "user_id": user_id,
                "address": {"$nin": [one.address for one in user.emails] if user else []},
                "proved_at": {"$ne": None},
                "removed_at": {"$gt": datetime.now(UTC) - KEPT_AFTER},
            }
        )
        return [row["address"] async for row in rows.sort("proved_at", 1).limit(FORMER_TOLD)]

    async def make_main(self, user_id: str, address: str) -> bool:
        """False where the account hasn't proved it."""
        user = await self.of(user_id)
        if user is None or all(one.address != address for one in user.emails):
            return False
        typed = normal_form(user.email)
        if all(one.address != typed for one in user.emails) and not is_invented(typed):
            await self._keep(user_id, typed, None)
        result = await self._users.update_one(
            {"_id": ObjectId(user_id), "emails.address": address}, {"$set": {"email": address}}
        )
        return result.matched_count > 0

    async def remove(self, user_id: str, address: str) -> Removed:
        """Only one that is not the main one and opens nothing."""
        while True:
            user = await self.of(user_id)
            if user is None:
                return "not_there"
            found = next((one for one in user.emails if one.address == address), None)
            if found is None:
                return "not_there"
            if normal_form(user.email) == address:
                return "main"
            if found.signs_in_since is not None:
                return "opens_the_account"
            await self._keep(user_id, address, found.proved_at)
            result = await self._users.update_one(
                {
                    "_id": ObjectId(user_id),
                    "email": user.email,
                    "emails": {"$elemMatch": {"address": address, "signs_in_since": None}},
                },
                {"$pull": {"emails": {"address": address}}},
            )
            if result.matched_count:
                return "removed"
            # One of the three changed since it was read: look again.
