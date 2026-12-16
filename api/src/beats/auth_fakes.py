"""Fakes and factories the auth suites share — no tests of their own.

`test_auth.py` grew past the size ceiling (CLAUDE.md § Conventions) and split
into its session and WebAuthn halves; the fixed secret, the session
manager factory and the in-memory credential and user stores are used by
both. Not `test_`-prefixed, so pytest does not collect it.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import datetime
from typing import Any

from webauthn.helpers import bytes_to_base64url

from beats.auth.challenges import PasskeyChallenge
from beats.auth.storage import StoredCredential
from beats.domain.mails import Mail
from beats.domain.ports import MailFailed
from beats.domain.ways_in import WayIn

JWT_SECRET = "test-secret-do-not-use-in-prod-this-is-a-fixed-string-32+bytes"


def _sm(session_ttl: int = 3600):
    """Build a SessionManager with a fixed JWT secret."""
    from beats.auth.session import SessionManager

    return SessionManager(JWT_SECRET, session_ttl=session_ttl)


class _FakeCredentialStorage:
    """In-memory credential storage. Mirrors MongoCredentialStorage's
    surface — the methods WebAuthnManager calls."""

    def __init__(self):
        self._creds: list[tuple[str, StoredCredential]] = []

    async def is_registered(self, user_id: str | None = None) -> bool:
        if user_id:
            return any(uid == user_id for uid, _ in self._creds)
        return len(self._creds) > 0

    async def get_credentials(self, user_id: str | None = None):
        if user_id:
            return [c for uid, c in self._creds if uid == user_id]
        return [c for _, c in self._creds]

    async def get_credential_ids(self, user_id: str | None = None) -> list[str]:
        creds = await self.get_credentials(user_id)
        return [c.credential_id for c in creds]

    async def get_credential_by_id(self, credential_id: str):
        for _, c in self._creds:
            if c.credential_id == credential_id:
                return c
        return None

    async def save_credential(
        self, user_id, credential_id, public_key, sign_count, device_name=None
    ):
        cred = StoredCredential(
            user_id=user_id,
            credential_id=credential_id,
            public_key=public_key,
            sign_count=sign_count,
            created_at="2026-04-01T00:00:00",
            device_name=device_name,
        )
        self._creds.append((user_id, cred))
        return cred

    async def delete_credential(self, credential_id, user_id) -> bool:
        for i, (uid, c) in enumerate(self._creds):
            if uid == user_id and c.credential_id == credential_id:
                self._creds.pop(i)
                return True
        return False

    async def count_credentials(self, user_id: str) -> int:
        return sum(1 for uid, _ in self._creds if uid == user_id)

    async def update_sign_count(self, credential_id, user_id, new_sign_count) -> bool:
        for uid, c in self._creds:
            if uid == user_id and c.credential_id == credential_id:
                c.sign_count = new_sign_count
                return True
        return False


class _FakeChallengeStore:
    """The ceremonies under way, by challenge. Who may finish one is
    `MongoChallengeStore`'s to say, and `test_api_passkeys.py` asks it."""

    def __init__(self):
        self.waiting: dict[str, PasskeyChallenge] = {}

    async def add(self, challenge):
        self.waiting[challenge.challenge] = challenge

    async def has_sign_up(self, email):
        return any(c.email == email for c in self.waiting.values())

    async def take(self, challenge, kind, *, user_id=None, session_id=None):
        return self.waiting.pop(challenge, None)


def _answer(options: dict[str, Any], credential_id: str) -> dict[str, Any]:
    """A browser's answer to `options`, unsigned: enough to find the ceremony."""
    data = json.dumps({"challenge": options["challenge"]}).encode()
    return {
        "id": credential_id,
        "response": {"clientDataJSON": bytes_to_base64url(data)},
    }


class _FakeUserRepo:
    def __init__(self, users: list | None = None):
        self._users = users or []

    async def get_by_id(self, user_id: str):
        for u in self._users:
            if u.id == user_id:
                return u
        return None


class _FakeWaysIn:
    """Every passkey in the storage, none of them on its way out."""

    def __init__(self, storage):
        self._storage = storage

    async def of(self, user_id: str) -> list[WayIn]:
        return [
            WayIn("passkey", c.credential_id, datetime.fromisoformat(c.created_at))
            for c in await self._storage.get_credentials(user_id)
        ]


def _wam(
    *,
    storage=None,
    session=None,
    user_repo=None,
    rp_id="beats.test",
    rp_name="Beats",
    origin="https://beats.test",
):
    from beats.auth.webauthn import WebAuthnManager

    storage = storage or _FakeCredentialStorage()
    return WebAuthnManager(
        rp_id=rp_id,
        rp_name=rp_name,
        origin=origin,
        credential_storage=storage,
        session_manager=session or _sm(),
        user_repo=user_repo or _FakeUserRepo(),
        challenges=_FakeChallengeStore(),
        ways_in=_FakeWaysIn(storage),
    )


def _user(
    id_: str = "user-1",
    email: str = "ahmed@example.com",
    display_name: str | None = "Ahmed",
):
    from beats.domain.models import User

    return User(id=id_, email=email, display_name=display_name)


class Outbox:
    """A sender that keeps what it is given, or fails."""

    def __init__(self) -> None:
        self.sent: list[Mail] = []
        self.down = False
        self.refuses: set[str] = set()
        self.takes = 0.0

    async def send(self, mail: Mail, within: float = 20) -> None:
        await asyncio.sleep(self.takes)
        if self.down or mail.to in self.refuses:
            raise MailFailed("Down")
        self.sent.append(mail)

    def kinds(self, count: int) -> list[str]:
        """Of what was sent, once there are so many: some go out after the answer."""
        until = time.monotonic() + 5
        while len(self.sent) < count and time.monotonic() < until:
            time.sleep(0.01)
        return [mail.kind for mail in self.sent]

    @property
    def code(self) -> str:
        found = re.search(r"\d{4} \d{4}", self.sent[-1].text)
        assert found
        return found[0]
