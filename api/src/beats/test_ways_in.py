"""Removing a way into an account: the rule, and what keeps an account from
being emptied by two removals at once. The database's half is asked at the end,
and whole removals, signed by real passkeys, in `test_api_ways_in.py`."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId

from beats.domain.models import LinkedIdentity, ProvedAddress, User
from beats.domain.ways_in import (
    WAIT,
    AccountWays,
    Going,
    NoSuchWayIn,
    NotForThisOne,
    OnlyWayIn,
    WayIn,
    goes_at,
    left_without,
    still_there,
)
from beats.infrastructure.addresses import MongoAddresses
from beats.infrastructure.database import Database
from beats.infrastructure.ways_in import MongoWaysIn
from beats.settings import settings

NOW = datetime.now(UTC)


def way(id: str, days: float, **fields) -> WayIn:
    """A passkey added so many days ago."""
    return WayIn("passkey", id, NOW - timedelta(days=days), **fields)


def asked(of: WayIn, by: WayIn, days: float = 0) -> WayIn:
    """`of`, as it is so many days after `by` asked for it to go."""
    at = NOW + WAIT - timedelta(days=days)
    return replace(of, going=Going(at=at, asked_by=(by.added_at,)))


class TestWhenItGoes:
    @pytest.mark.parametrize(
        ("going", "by", "at_once"),
        [
            (10, 11, True),  # what came before removes what came after
            (11, 10, False),
            (10, 10, False),  # itself: what a stranger holds must not shut the person out
            (200, 91, True),  # both long there
            (200, 89, False),
            (91, 91, True),
        ],
    )
    def test_the_older_way_in_wins(self, going, by, at_once):
        at = goes_at(way("a", going), way("b", by), NOW)
        assert at == (NOW if at_once else NOW + WAIT)


class TestWhatIsLeft:
    def test_not_one_that_is_going_or_signs_nobody_in(self):
        mine = way("mine", 10)
        newer = way("newer", 1)
        assert left_without([mine, way("dropped", 5, works=False)], mine) == []
        assert left_without([mine, way("held", 5, held=True)], mine) == []
        assert left_without([mine, asked(way("other", 5), by=mine), newer], newer) == [mine]

    def test_the_person_can_throw_out_who_asked_for_theirs_to_go(self):
        """The stranger's removal of the person's only passkey goes with the
        stranger. Else the person could not remove theirs."""
        stranger = way("stranger", 1)
        mine = asked(way("mine", 10), by=stranger)
        assert left_without([mine, stranger], stranger) == [replace(mine, going=None)]


class MemoryStore:
    """The two collections as one list, each write in one step."""

    def __init__(self, *ways: WayIn):
        self.ways = {w.id: w for w in ways}
        self.marks: dict[str, set[str]] = {w.id: set() for w in ways}
        self.is_suspended = False

    async def suspended(self, user_id: str) -> bool:
        return self.is_suspended

    async def read(self, user_id: str) -> list[WayIn]:
        return [replace(w, held=bool(self.marks[w.id])) for w in self.ways.values()]

    async def mark(self, user_id: str, way: WayIn, removal: str) -> bool:
        if way.id not in self.ways:
            return False
        self.marks[way.id].add(removal)
        return True

    async def unmark(self, user_id: str, way: WayIn, removal: str) -> None:
        self.marks[way.id].discard(removal)

    async def set_going(self, user_id: str, way: WayIn, going: Going | None) -> bool:
        if way.id not in self.ways:
            return False
        self.ways[way.id] = replace(self.ways[way.id], going=going)
        return True

    async def delete_marked(
        self, user_id: str, way: WayIn, removal: str, going: Going | None
    ) -> bool:
        there = self.ways.get(way.id)
        if there is None or (going is not None and there.going != going):
            return False
        assert removal in self.marks[way.id]
        del self.ways[way.id]
        return True


async def ids(store: MemoryStore) -> list[str]:
    return [w.id for w in await AccountWays(store).of("u")]


class TestRemoving:
    old, new = way("old", 10), way("new", 1)

    async def test_an_older_one_takes_it_away_there_and_then(self):
        store = MemoryStore(self.old, self.new)
        assert await AccountWays(store).remove("u", "passkey", "new", self.old) is None
        assert await ids(store) == ["old"]

    async def test_a_newer_one_has_it_go_in_seven_days(self):
        store = MemoryStore(self.old, self.new)
        ways = AccountWays(store)
        at = await ways.remove("u", "passkey", "old", self.new)
        assert at is not None
        assert timedelta(days=6, hours=23) < at - datetime.now(UTC) <= WAIT
        assert await ids(store) == ["old", "new"]
        # Asked again, nothing is put off.
        assert await ways.remove("u", "passkey", "old", self.new) == at
        # On the day, it has gone by the time anybody asks.
        await store.set_going("u", self.old, Going(at=NOW, asked_by=(self.new.added_at,)))
        assert await ids(store) == ["new"]

    @pytest.mark.parametrize("by", [way("new", 1), way("older", 20)], ids=["itself", "older"])
    async def test_nor_the_last_one(self, by):
        store = MemoryStore(self.new, way("dropped", 5, works=False))
        with pytest.raises(OnlyWayIn):
            await AccountWays(store).remove("u", "passkey", "new", by)
        assert "new" in await ids(store)

    async def test_one_that_waits_does_not_count_as_left(self):
        asker = way("asker", 0.5, works=False)
        store = MemoryStore(asked(self.old, by=asker), self.new, asker)
        with pytest.raises(OnlyWayIn):
            await AccountWays(store).remove("u", "passkey", "new", self.old)

    async def test_it_stays_if_the_others_went_meanwhile(self):
        dropped = replace(self.new, works=False)
        store = MemoryStore(asked(self.old, by=dropped, days=8), dropped)
        assert await ids(store) == ["old", "new"]
        assert store.ways["old"].going is None

    async def test_a_removal_goes_with_the_one_that_asked(self):
        """Seven days on, a stranger's passkey that was thrown out the same
        evening must not take the person's with it."""
        store = MemoryStore(self.old, way("third", 5), self.new)
        ways = AccountWays(store)
        await ways.remove("u", "passkey", "old", self.new)
        await ways.remove("u", "passkey", "new", self.old)
        assert [w.going for w in await ways.of("u")] == [None, None]

    async def test_nor_when_nobody_looked_until_both_were_due(self):
        """The stranger's was to go first, and what it asked for with it. That
        must not hang on when somebody opens the app."""
        phone, stranger = way("phone", 8), way("stranger", 9)
        mine = asked(way("mine", 30), by=stranger, days=7.5)
        store = MemoryStore(mine, asked(stranger, by=phone, days=8), phone)
        assert [w.id for w in still_there(await store.read("u"), NOW)] == ["mine", "phone"]
        assert await ids(store) == ["mine", "phone"]

    async def test_it_outlives_the_first_to_ask_if_another_did(self):
        phone, tablet = way("phone", 5), way("tablet", 2)
        store = MemoryStore(self.old, phone, tablet)
        ways = AccountWays(store)
        at = await ways.remove("u", "passkey", "old", tablet)
        assert await ways.remove("u", "passkey", "old", phone) == at
        await ways.remove("u", "passkey", "tablet", phone)
        assert [w.going and w.going.at for w in await ways.of("u")] == [at, None]

    async def test_none_goes_while_the_account_is_suspended(self):
        store = MemoryStore(asked(self.old, by=self.new, days=8), self.new)
        store.is_suspended = True
        assert await ids(store) == ["old", "new"]
        store.is_suspended = False
        assert await ids(store) == ["new"]

    async def test_nothing_to_remove(self):
        with pytest.raises(NoSuchWayIn):
            await AccountWays(MemoryStore(self.old)).remove("u", "passkey", "gone", self.old)

    async def test_two_at_once_never_empty_the_account(self):
        """Each sees the other's if it looks before both are marked. An account
        emptied that way was anybody's to sign up for again."""
        both_marked = asyncio.Barrier(2)

        class AtOnce(MemoryStore):
            async def mark(self, user_id, way, removal):
                marked = await super().mark(user_id, way, removal)
                await both_marked.wait()
                return marked

        long = [way("a", 100), way("b", 101)]
        store = AtOnce(*long)
        ways = AccountWays(store)
        done = await asyncio.gather(
            *(ways.remove("u", "passkey", w.id, w) for w in long), return_exceptions=True
        )
        assert [type(d) for d in done].count(OnlyWayIn) >= 1
        assert await ids(store)


class TestKeeping:
    oldest, going, newer, asker = (
        way("oldest", 30),
        way("going", 10),
        way("newer", 5),
        way("new", 1),
    )

    def _store(self) -> MemoryStore:
        going = asked(self.going, by=self.asker)
        return MemoryStore(self.oldest, going, self.newer, self.asker)

    @pytest.mark.parametrize("by", [oldest, going, asker], ids=["older", "itself", "who asked"])
    async def test_by(self, by):
        store = self._store()
        await AccountWays(store).keep("u", "passkey", "going", by)
        assert store.ways["going"].going is None

    async def test_not_by_another_that_is_newer(self):
        store = self._store()
        ways = AccountWays(store)
        # Nor once it has asked for the same: that would be a way to call it off.
        for _ in range(2):
            with pytest.raises(NotForThisOne):
                await ways.keep("u", "passkey", "going", self.newer)
            await ways.remove("u", "passkey", "going", self.newer)
        assert store.ways["going"].going is not None


class TestInTheDatabase:
    """A passkey is a document and a linked identity an element of the user's
    list, and both have to do what the memory above does in one step."""

    @pytest.fixture(autouse=True)
    async def _account(self):
        await Database.connect(settings.db_dsn, settings.db_name)
        self.db = Database.get_db()
        self.user_id = str(ObjectId())
        linked = LinkedIdentity(provider="a", issuer="https://i", subject="s")
        address = ProvedAddress(address="ways@example.test", proved_at=NOW, signs_in_since=NOW)
        user = User(id=self.user_id, email=address.address, identities=[linked], emails=[address])
        doc = user.model_dump(mode="json", exclude={"id"})
        await self.db.users.insert_one({"_id": ObjectId(self.user_id), **doc})
        await self.db.credentials.insert_one(
            {
                "user_id": self.user_id,
                "credential_id": "ways-1",
                "created_at": "2026-12-01T10:00:00.123456",
            }
        )
        self.store = MongoWaysIn(self.db, {"a"})
        yield
        await self.db.users.delete_one({"_id": ObjectId(self.user_id)})
        await self.db.credentials.delete_many({"user_id": self.user_id})
        await Database.disconnect()

    async def _way(self, kind: str) -> WayIn:
        return next(w for w in await self.store.read(self.user_id) if w.kind == kind)

    @pytest.mark.parametrize("kind", ["passkey", "provider", "address"])
    async def test_one_is_held_until_everybody_gave_up(self, kind):
        way = await self._way(kind)
        assert not way.held
        assert await self.store.mark("5" * 24, way, "x") is False
        for mark in ("x", "y"):
            assert await self.store.mark(self.user_id, way, mark) is True
        await self.store.unmark(self.user_id, way, "x")
        assert (await self._way(kind)).held
        assert await self.store.delete_marked(self.user_id, way, "x", None) is False
        assert await self.store.delete_marked(self.user_id, way, "y", None) is True
        assert kind not in [w.kind for w in await self.store.read(self.user_id)]

    @pytest.mark.parametrize("kind", ["passkey", "provider", "address"])
    async def test_a_removal_that_died_halfway_is_forgotten(self, kind):
        """Else it would stop counting for good, and the one a stranger added
        beside it could never be removed."""
        way = await self._way(kind)
        await self.store.mark(self.user_id, way, "x")
        for seconds, held in ((31, True), (61, False)):
            at = datetime.now(UTC) - timedelta(seconds=seconds)
            await self.db.credentials.update_one(
                {"leaving": {"$exists": True}}, {"$set": {"leaving.0.at": at}}
            )
            await self.db.users.update_one(
                {"identities.leaving": {"$exists": True}},
                {"$set": {"identities.0.leaving.0.at": at}},
            )
            await self.db.users.update_one(
                {"emails.leaving": {"$exists": True}}, {"$set": {"emails.0.leaving.0.at": at}}
            )
            assert (await self._way(kind)).held is held
            # And the removal, should it wake up after all, deletes nothing.
            assert await self.store.delete_marked(self.user_id, way, "x", None) is False

    @pytest.mark.parametrize("kind", ["passkey", "provider", "address"])
    async def test_one_that_waits_is_deleted_only_while_it_does(self, kind):
        way = await self._way(kind)
        going = Going(at=NOW, asked_by=(way.added_at,))
        assert await self.store.set_going(self.user_id, way, going)
        assert (await self._way(kind)).going == going
        # Kept, in the moment between its being read and deleted.
        await self.store.set_going(self.user_id, way, None)
        await self.store.mark(self.user_id, way, "x")
        assert await self.store.delete_marked(self.user_id, way, "x", going) is False
        assert (await self._way(kind)).going is None

    @pytest.mark.parametrize("first", ["passkey", "provider", "address"])
    async def test_those_that_wait_can_wait_anew_in_their_order(self, first):
        """Which goes first decides what is left."""
        for kind in ("passkey", "provider", "address"):
            way = await self._way(kind)
            at = NOW + timedelta(hours=-1 if kind == first else 1)
            await self.store.set_going(self.user_id, way, Going(at=at, asked_by=(way.added_at,)))
        await self.store.wait_anew(self.user_id)
        ways = await self.store.read(self.user_id)
        waiting = sorted((w.going.at, w.kind) for w in ways if w.going)
        assert len(waiting) == 3
        assert waiting[0][0] > NOW + WAIT
        assert waiting[0][1] == first

    async def test_a_provider_that_was_dropped_signs_nobody_in(self):
        (_, linked, _) = await MongoWaysIn(self.db, {"b"}).read(self.user_id)
        assert not linked.works

    async def test_an_address_let_in_again_has_no_old_removal(self):
        way = await self._way("address")
        going = Going(at=NOW, asked_by=(way.added_at,))
        await self.store.set_going(self.user_id, way, going)
        await self.store.mark(self.user_id, way, "x")
        assert await self.store.delete_marked(self.user_id, way, "x", going) is True
        await MongoAddresses(self.db).let_in(self.user_id, way.id, NOW + WAIT)
        again = await self._way("address")
        assert (again.added_at, again.going, again.held) == (NOW + WAIT, None, False)
