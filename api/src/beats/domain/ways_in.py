"""The ways into an account: which sign in, which confirm it's the person, and
what it takes to remove one (docs/account-controls.md § The ways into an account).

Everything that has to know asks here: removing one, confirming it's you, what
`/api/account/me` tells the web app, and the sign-ins themselves.

**The older way in wins.** Somebody who got in for a minute can leave a way in
of their own, and must not be able to take the person's away with it. So a
removal is signed for by one of the ways in. One that was there before the one
going removes it at once. Any other has it go in seven days, in which it works
as before and can be kept.

An address is a way in once the person let it be, which is not as it was proved.
What is removed is that alone: the address stays on the account.
"""

import secrets
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol

WAIT = timedelta(days=7)
# Two that are both this old count as equally old. Else the first way in could
# never be taken from whoever runs it, a past employer say.
LONG_STANDING = timedelta(days=90)

WayKind = Literal["passkey", "provider", "address"]


@dataclass(frozen=True)
class Going:
    """A removal that waits. `asked_by` is when each way in that asked for it was
    added, the first to ask first: enough to compare, and no record of who signed
    in how."""

    at: datetime
    asked_by: tuple[datetime, ...]


@dataclass(frozen=True)
class WayIn:
    kind: WayKind
    # A passkey's credential id, a linked identity's provider, an address in its
    # normal form.
    id: str
    # For an address, since when it signs in.
    added_at: datetime
    name: str | None = None
    # Whether it signs in here now. Not an identity whose provider is no longer
    # configured, nor an address where none does (`beats/api/mail.py`).
    works: bool = True
    # Whether it can confirm that it's the person. An address still can where it no
    # longer signs in, as long as mail is sent, so that who is in can add another way.
    confirms: bool = True
    going: Going | None = None
    # Another request is removing it at this moment (`infrastructure/leaving.py`).
    held: bool = False
    # A linked identity's issuer and subject.
    identity: tuple[str, str] | None = None

    def is_the(self, other: WayIn) -> bool:
        """The same one, read at another time. With the date: whoever adds a
        passkey chooses its id, and could choose that of one that is gone."""
        return (self.kind, self.id, self.added_at) == (other.kind, other.id, other.added_at)


class MayGo(Protocol):
    """What goes by the rule: a way in, or the authenticator app."""

    @property
    def added_at(self) -> datetime: ...
    @property
    def going(self) -> Going | None: ...


def standing(ways: Sequence[WayIn]) -> list[WayIn]:
    """The ways in with the removals that still count. One that nothing still on
    the account asked for doesn't: a stranger's passkey, once removed, must not
    take the person's with it a week later."""
    there = {way.added_at for way in ways}
    return [
        replace(way, going=None) if way.going and there.isdisjoint(way.going.asked_by) else way
        for way in ways
    ]


def first_due(ways: Sequence[WayIn], now: datetime) -> WayIn | None:
    """The one whose seven days were over first. One at a time, the rest asked
    again without it: with it goes what it had asked for. Not asked of a suspended
    account, where the days don't run, since its person can keep nothing."""
    due = [(way.going.at, n) for n, way in enumerate(ways) if way.going and way.going.at <= now]
    return ways[min(due)[1]] if due else None


def still_there(ways: Sequence[WayIn], now: datetime) -> list[WayIn]:
    """What the account has without those that are due, for who only looks."""
    ways = standing(ways)
    while way := first_due(ways, now):
        ways = standing([other for other in ways if other is not way])
    return ways


def left_without(ways: Sequence[WayIn], gone: WayIn) -> list[WayIn]:
    """What would still sign the person in, and stay, with this one gone."""
    others = standing([way for way in ways if not way.is_the(gone)])
    return [way for way in others if way.works and not way.held and way.going is None]


def goes_at(way: MayGo, by: WayIn, now: datetime) -> datetime:
    """When a removal signed for with `by` takes effect: now, or in seven days."""
    if by.added_at < way.added_at:
        return now
    if isinstance(way, WayIn) and by.kind == "address" and by.is_the(way):
        # A passkey asks for the person's finger or PIN. A mailbox left open asks for
        # nothing, and would let whoever sits there shut them out for good.
        return now + WAIT
    long_ago = now - LONG_STANDING
    if by.added_at < long_ago and way.added_at < long_ago:
        return now
    return now + WAIT


def may_keep(way: MayGo, by: WayIn) -> bool:
    """Whether `by` can call off the removal `way` waits for: the one that is
    going, one that was there before it, or the one that asked first. Not one
    that asked after it, or asking would be a way to call it off."""
    return by.added_at <= way.added_at or (
        way.going is not None and by.added_at == way.going.asked_by[0]
    )


class NoSuchWayIn(Exception):
    """It is not on the account, or not any more."""


class OnlyWayIn(Exception):
    """With it gone nothing would sign the person in."""


class NotForThisOne(Exception):
    """A removal can't be called off with a way in that is newer."""


class NotTold(Exception):
    """The person couldn't be told that it is to go, so its week hasn't begun."""


class CannotBeKept(Exception):
    """It would go in seven days, in which nobody could sign in with it to keep it."""


class WaysInStore(Protocol):
    async def read(self, user_id: str) -> list[WayIn]: ...
    async def suspended(self, user_id: str) -> bool: ...
    async def mark(self, user_id: str, way: WayIn, removal: str) -> bool: ...
    async def unmark(self, user_id: str, way: WayIn, removal: str) -> None: ...
    async def delete_marked(
        self, user_id: str, way: WayIn, removal: str, going: Going | None
    ) -> bool: ...
    async def set_going(self, user_id: str, way: WayIn, going: Going | None) -> bool: ...


class WaysInReader(Protocol):
    """What the sign-ins ask: an account's ways in, without those that went."""

    async def of(self, user_id: str) -> list[WayIn]: ...


class AccountWays:
    """One account's ways in, read and removed."""

    def __init__(self, store: WaysInStore):
        self._store = store

    async def of(self, user_id: str) -> list[WayIn]:
        """Them all, oldest first, without those whose seven days are over.

        Those are deleted here, as somebody first asks after they are due, and
        so before any of them can sign in again. Nothing has to run on the day.

        In the order they were due, and read again after each: with one of them
        goes what it had asked for, and that must not depend on when somebody
        looks.
        """
        now = datetime.now(UTC)
        tried: set[tuple[WayKind, str]] = set()
        while True:
            ways = standing(await self._store.read(user_id))
            way = first_due([w for w in ways if (w.kind, w.id) not in tried], now)
            if way is None or await self._store.suspended(user_id):
                return sorted(ways, key=lambda way: way.added_at)
            tried.add((way.kind, way.id))
            try:
                await self._delete(user_id, way, way.going)
            except OnlyWayIn:
                # The others went meanwhile, so it stays.
                await self._store.set_going(user_id, way, None)

    async def suspended(self, user_id: str) -> bool:
        return await self._store.suspended(user_id)

    async def find(self, user_id: str, kind: WayKind, id: str) -> WayIn:
        for way in await self.of(user_id):
            if (way.kind, way.id) == (kind, id):
                return way
        raise NoSuchWayIn

    async def remove(
        self,
        user_id: str,
        kind: WayKind,
        id: str,
        by: WayIn,
        tell: Callable[[datetime], Awaitable[bool]] | None = None,
    ) -> datetime | None:
        """Remove it, or have it go in seven days, which is then the answer. The
        seven days begin only once `tell` says the person was told of them. One
        done at once waits for nobody: it is how somebody is thrown out."""
        way = await self.find(user_id, kind, id)
        now = datetime.now(UTC)
        at = goes_at(way, by, now)
        if at <= now:
            if not await self._delete(user_id, way, None):
                raise NoSuchWayIn
            return None
        if not left_without(await self._store.read(user_id), way):
            raise OnlyWayIn
        if way.kind == "address" and not way.works:
            raise CannotBeKept
        going = Going(at=at, asked_by=(by.added_at,))
        if way.going is not None:
            # Asked again, it goes no later than it was to. And it goes though
            # the first to ask has gone by then.
            if by.added_at in way.going.asked_by:
                return way.going.at
            going = replace(way.going, asked_by=(*way.going.asked_by, by.added_at))
        elif tell and not await tell(at):
            raise NotTold
        if not await self._store.set_going(user_id, way, going):
            raise NoSuchWayIn
        return going.at

    async def keep(self, user_id: str, kind: WayKind, id: str, by: WayIn) -> bool:
        """Call its removal off. False where there was none."""
        way = await self.find(user_id, kind, id)
        if not may_keep(way, by):
            raise NotForThisOne
        if way.going is None:
            return False
        if not await self._store.set_going(user_id, way, None):
            raise NoSuchWayIn
        return True

    async def _delete(self, user_id: str, way: WayIn, going: Going | None) -> bool:
        """Delete it unless it is the last, against two removals at once
        (`infrastructure/leaving.py`); with `going`, only while that removal
        still stands."""
        removal = secrets.token_hex(8)
        if not await self._store.mark(user_id, way, removal):
            return False
        ways = await self._store.read(user_id)
        if going is not None and not any(
            way.is_the(other) and other.going is not None and other.going.at == going.at
            for other in standing(ways)
        ):
            await self._store.unmark(user_id, way, removal)
            return False
        if not left_without(ways, way):
            await self._store.unmark(user_id, way, removal)
            raise OnlyWayIn
        return await self._store.delete_marked(user_id, way, removal, going)
