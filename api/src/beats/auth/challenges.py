"""What a passkey ceremony was started for, kept until it is finished.

A browser signs a challenge the API made up, and sends the challenge back inside
what it signed (`clientDataJSON`), so the answer names the ceremony it belongs
to. Each is a document of its own (`webauthn_challenges`), found by that value
and deleted as it is used:

- **in Mongo**, because the two calls of a ceremony may reach two instances;
- **one each**, because "the latest one" is somebody else's when two people are
  at it, and lets an answer made for one ceremony finish another;
- **with who asked**: adding a passkey and confirming a sign-in are finished by
  the account and the sign-in (`sid`) that started them. Starting one takes a
  recent sign-in, and an old session must not finish what a stranger, freshly
  signed in to an account of their own, has started.
"""

import json
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field
from pymongo.asynchronous.collection import AsyncCollection
from webauthn.helpers import base64url_to_bytes

CHALLENGE_TTL = timedelta(minutes=5)
# Ours are 64 random bytes at most, 86 characters as base64url. The browser's
# answer is anyone's to write, and this much of it is looked up.
MAX_CHALLENGE_LENGTH = 128

CeremonyKind = Literal["registration", "add-credential", "authentication", "reauthentication"]


class PasskeyChallenge(BaseModel):
    """One ceremony under way. `challenge` is base64url, as the browser returns it."""

    challenge: str
    kind: CeremonyKind
    expires_at: datetime = Field(default_factory=lambda: datetime.now(UTC) + CHALLENGE_TTL)
    # The account the passkey is for. A sign-up's is not stored anywhere yet, and
    # its id is this sign-up's alone.
    user_id: str | None = None
    # The sign-in that asked, for the two ceremonies a session starts.
    session_id: str | None = None
    # A sign-up's: what the account is made with once its passkey checks out.
    email: str | None = None
    display_name: str | None = None
    # When a code sent to that address was right, if one was asked for.
    proved_at: datetime | None = None

    @property
    def raw(self) -> bytes:
        return base64url_to_bytes(self.challenge)


def challenge_in(credential: dict[str, Any]) -> str | None:
    """The challenge a browser's answer says it signed, or None for an answer
    that holds none. Only a way to find the ceremony: py_webauthn compares it
    with the stored one before it checks the signature."""
    try:
        data = json.loads(base64url_to_bytes(credential["response"]["clientDataJSON"]))
        challenge = data["challenge"]
    except KeyError, TypeError, ValueError, AttributeError, RecursionError:
        return None
    if not isinstance(challenge, str) or len(challenge) > MAX_CHALLENGE_LENGTH:
        return None
    return challenge


class ChallengeStore(Protocol):
    async def add(self, challenge: PasskeyChallenge) -> None: ...
    async def has_sign_up(self, email: str) -> bool: ...
    async def take(
        self,
        challenge: str,
        kind: CeremonyKind,
        *,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> PasskeyChallenge | None: ...


class MongoChallengeStore:
    """Not user-scoped: most ceremonies finish before anyone is signed in."""

    def __init__(self, collection: AsyncCollection):
        self.collection = collection

    async def add(self, challenge: PasskeyChallenge) -> None:
        # `expires_at` stays a BSON date: the TTL index expires nothing else.
        doc = challenge.model_dump(exclude={"challenge"}, exclude_none=True)
        await self.collection.insert_one({"_id": challenge.challenge, **doc})

    async def has_sign_up(self, email: str) -> bool:
        """Whether a sign-up with this address is already under way."""
        waiting = {
            "kind": "registration",
            "email": email,
            "expires_at": {"$gt": datetime.now(UTC)},
        }
        return await self.collection.find_one(waiting, {"_id": 1}) is not None

    async def take(
        self,
        challenge: str,
        kind: CeremonyKind,
        *,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> PasskeyChallenge | None:
        """Remove and return the ceremony, once, if it is this kind and was
        started by this account in this sign-in. One atomic delete, so two
        requests with one answer can't both have it; one that doesn't match
        leaves it for whoever started it."""
        wanted: dict[str, Any] = {
            "_id": challenge,
            "kind": kind,
            # The TTL monitor runs about once a minute.
            "expires_at": {"$gt": datetime.now(UTC)},
        }
        if user_id is not None:
            wanted["user_id"] = user_id
        if session_id is not None:
            wanted["session_id"] = session_id
        doc = await self.collection.find_one_and_delete(wanted)
        if doc is None:
            return None
        return PasskeyChallenge(challenge=doc.pop("_id"), **doc)
