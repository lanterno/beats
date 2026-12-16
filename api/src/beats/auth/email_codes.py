"""Codes sent by mail: eight digits that show somebody reads an address.

- **Bound to the browser that asked.** It is given a ticket, and the code works with
  that ticket alone: a code talked out of somebody is no use in another browser. One
  asked for behind a session works in that sign-in alone too.
- **Five tries**, taken off before the answer is looked at, and ten minutes.
- **Counted before it is sent**, by network, by mailbox and for everybody, in the
  database, so that every instance counts together. A count that cannot be written
  sends nothing. The network is first: somebody at their network's limit can use up
  no mailbox's. A mail that then fails gives nothing back, or a sender in trouble
  would be asked without end.
- **Counted apart where it confirms that it's the person**, by network, sign-in and
  account. Anybody can use up a mailbox's codes, and somebody who has to say no to a
  removal still needs one.
- **Nothing to read back.** The ticket is kept under its SHA-256 and the code as an
  HMAC under a key made from `JWT_SECRET`. The counts' keys are HMACs too, new each
  day, and name neither an address nor a network.
"""

import hashlib
import hmac
import logging
import re
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal

from beats.auth.signup_networks import network_of
from beats.domain.addresses import may_be_mailed, normal_form, one_mailbox
from beats.domain.mails import (
    confirm_code,
    let_in_code,
    prove_code,
    sign_in_code,
    sign_up_code,
)
from beats.domain.models import EmailCode
from beats.domain.ports import MailFailed, MailSender
from beats.infrastructure.email_codes import MongoEmailCodes

logger = logging.getLogger(__name__)

CODE_LASTS = timedelta(minutes=10)
# How long a sign-up whose code was right has for its passkey, and somebody whose address
# is on no account for what they want.
PROVED_LASTS = timedelta(minutes=15)
TRIES = 5

# A UTC day's codes. The last is well under what the sender takes (1,000 a day at
# Cloudflare), so that a flood of codes leaves room for the mails that warn people.
A_DAY_FROM_A_NETWORK = 30
A_DAY_TO_A_MAILBOX = 10
A_DAY = 300

# And those that confirm it's the person, which only who is signed in can ask for. Many
# more on an account than in a sign-in: a stranger has as many of those as they like.
CONFIRMS_FROM_A_NETWORK = 30
CONFIRMS_IN_A_SIGN_IN = 10
CONFIRMS_ON_AN_ACCOUNT = 100
CONFIRMS_A_DAY = 200

_COUNTS_LAST = timedelta(hours=48)

_TEXTS = {
    "sign_up": sign_up_code,
    "provider_sign_up": sign_up_code,
    "sign_in": sign_in_code,
    "prove": prove_code,
    "let_in": let_in_code,
    "confirm": confirm_code,
}
# Those by which an account may be made, which is known by the address as it was typed.
_SIGNS_UP = ("sign_up", "provider_sign_up", "sign_in")


class CodesSpent(Exception):
    """As many codes were sent today as may be: to this mailbox, for this network or
    in all. Which is not said."""


class CodeExpired(Exception):
    """No code to compare with: over, used, out of tries, or never this browser's."""


class CodeWrong(Exception):
    def __init__(self, tries_left: int) -> None:
        super().__init__(f"{tries_left} tries left")
        self.tries_left = tries_left


@dataclass(frozen=True)
class CodeFor:
    """What a code is asked for. A sign-up has no session, and brings what the person
    typed, with a passkey to follow or a provider that vouched for them; so does a
    sign-in, which may turn out to be one. Proving an
    address, letting it sign in and confirming with it have the sign-in they were asked
    for in."""

    purpose: Literal["sign_up", "provider_sign_up", "sign_in", "prove", "let_in", "confirm"]
    address: str = field(repr=False)
    user_id: str
    session_id: str | None = None
    display_name: str | None = field(default=None, repr=False)


def _key_of(jwt_secret: str) -> bytes:
    """A key of its own: what signs sessions signs nothing else."""
    return hmac.digest(jwt_secret.encode(), b"email-code", "sha256")


class MailsOfTheDay:
    """How many mails went out on a UTC day, of a kind and for somebody, kept under a
    key that names neither them nor their address. The codes of an authenticator app
    that are tried are counted in the same way (`beats/auth/second_factor.py`)."""

    def __init__(self, codes: MongoEmailCodes, jwt_secret: str) -> None:
        self._counts = codes
        self._key = _key_of(jwt_secret)

    async def one_more(self, kind: str, of: str, most: int, now: datetime) -> int | None:
        """How many that makes, or None at `most` already."""
        day = now.date().isoformat()
        opaque = hmac.new(self._key, f"{day}:{kind}:{of}".encode(), hashlib.sha256).hexdigest()
        return await self._counts.count(f"{day}:{kind}:{opaque[:32]}", most, now + _COUNTS_LAST)


class EmailCodes:
    def __init__(self, codes: MongoEmailCodes, mail: MailSender, jwt_secret: str) -> None:
        self._codes = codes
        self._mail = mail
        self._day = MailsOfTheDay(codes, jwt_secret)
        self._key = _key_of(jwt_secret)

    async def send(self, asked: CodeFor, visitor: str | None) -> str:
        """Mail a code and answer with its ticket. `CodesSpent` at a limit, and
        `MailFailed` when the server did not take it. Ask `may_be_mailed` first."""
        if not may_be_mailed(asked.address):
            raise ValueError("not an address mail can be sent to")
        address = normal_form(asked.address)
        now = datetime.now(UTC)
        if asked.purpose == "confirm":
            await self._count_confirming(asked, visitor, now)
        else:
            await self._count(address, visitor, now)
        ticket, digits = secrets.token_urlsafe(32), f"{secrets.randbelow(10**8):08d}"
        ticket_hash = _hashed(ticket)
        await self._codes.add(
            EmailCode(
                ticket_hash=ticket_hash,
                purpose=asked.purpose,
                code=self._code(ticket_hash, digits),
                address=address,
                user_id=asked.user_id,
                session_id=asked.session_id,
                typed=asked.address if asked.purpose in _SIGNS_UP else None,
                display_name=asked.display_name,
                tries_left=TRIES,
                asked_at=now,
                expires_at=now + CODE_LASTS,
            )
        )
        try:
            await self._mail.send(_TEXTS[asked.purpose](address, digits))
        except MailFailed:
            await self._codes.remove(ticket_hash)
            raise
        return ticket

    async def check_sign_up(self, ticket: str, typed: str) -> EmailCode:
        """What the person signed up with and when they proved the address, if this
        is the code. It stays right for as long as they have to make a passkey,
        within its tries."""
        now = datetime.now(UTC)
        code = await self._right(ticket, typed, {"purpose": "sign_up"}, now)
        proved = await self._codes.mark_proved(code.ticket_hash, now, now + PROVED_LASTS)
        if proved is None:
            raise CodeExpired
        return proved

    async def proved_sign_up(self, ticket: str) -> EmailCode:
        """The same once the code was right, without it: for options again."""
        return await self._proved(ticket, "sign_up")

    async def check_sign_in(self, ticket: str, typed: str) -> EmailCode:
        """Whose address it was sent to, if this is the code. It is for the caller to
        `use_up`, or to `keep_proved` where that is nobody's."""
        return await self._right(ticket, typed, {"purpose": "sign_in"}, datetime.now(UTC))

    async def keep_proved(self, code: EmailCode) -> None:
        """For what somebody answers whose address is on no account."""
        now = datetime.now(UTC)
        if await self._codes.mark_proved(code.ticket_hash, now, now + PROVED_LASTS) is None:
            raise CodeExpired

    async def proved_sign_in(self, ticket: str) -> EmailCode:
        return await self._proved(ticket, "sign_in")

    async def use_up(self, code: EmailCode) -> None:
        """Of two requests with one right code, the other gets `CodeExpired`."""
        if not await self._codes.remove(code.ticket_hash):
            raise CodeExpired

    async def _proved(self, ticket: str, purpose: str) -> EmailCode:
        code = await self._codes.proved(_hashed(ticket), purpose, datetime.now(UTC))
        if code is None:
            raise CodeExpired
        return code

    async def sign_up_waits(self, address: str) -> bool:
        """Whether a sign-up with this address is under way already."""
        return await self._codes.sign_up_waits(normal_form(address), datetime.now(UTC))

    async def check_provider_sign_up(self, ticket: str, typed: str, user_id: str) -> EmailCode:
        """The address this shows to be theirs, if this is the code and was sent for the
        account `user_id` will be. It stays right within its tries, since the account
        may fail to be made; and works at no other door, a passkey's sign-up included."""
        asked_by = {"purpose": "provider_sign_up", "user_id": user_id}
        return await self._right(ticket, typed, asked_by, datetime.now(UTC))

    async def check_proof(
        self,
        ticket: str,
        typed: str,
        user_id: str,
        session_id: str,
        purpose: Literal["prove", "let_in", "confirm"] = "prove",
    ) -> EmailCode:
        """The address this shows to be theirs, if this is the code; it is used up.
        Both names are asked for: a session from before `sid` has one that another
        account's may share."""
        asked_by = {"purpose": purpose, "user_id": user_id, "session_id": session_id}
        code = await self._right(ticket, typed, asked_by, datetime.now(UTC))
        await self.use_up(code)
        return code

    async def _right(
        self, ticket: str, typed: str, asked_by: dict[str, str], now: datetime
    ) -> EmailCode:
        ticket_hash = _hashed(ticket)
        code = await self._codes.spend_try(ticket_hash, asked_by, now)
        if code is None:
            raise CodeExpired
        # As people type it: with the space it is written with, or without.
        digits = re.sub(r"[\s-]", "", typed)
        if not hmac.compare_digest(self._code(ticket_hash, digits), code.code):
            raise CodeWrong(code.tries_left)
        return code

    def _code(self, ticket_hash: str, digits: str) -> str:
        return hmac.new(self._key, f"{ticket_hash}:{digits}".encode(), hashlib.sha256).hexdigest()

    async def _count(self, address: str, visitor: str | None, now: datetime) -> None:
        # No network is a caller with no address, which only a test is.
        network = network_of(visitor) if visitor else None
        if network is not None:
            await self._one_more("network", network, A_DAY_FROM_A_NETWORK, now)
        await self._one_more("mailbox", one_mailbox(address), A_DAY_TO_A_MAILBOX, now)
        try:
            sent = await self._one_more("all", "", A_DAY, now)
        except CodesSpent:
            logger.error("MAIL_SPENT")
            raise
        if sent == A_DAY // 2:
            logger.warning("MAIL_HALF_SPENT")

    async def _count_confirming(self, asked: CodeFor, visitor: str | None, now: datetime) -> None:
        network = network_of(visitor) if visitor else None
        if network is not None:
            await self._one_more("confirm_network", network, CONFIRMS_FROM_A_NETWORK, now)
        sign_in = f"{asked.user_id}:{asked.session_id}"
        await self._one_more("confirm_sign_in", sign_in, CONFIRMS_IN_A_SIGN_IN, now)
        await self._one_more("confirm_account", asked.user_id, CONFIRMS_ON_AN_ACCOUNT, now)
        try:
            await self._one_more("confirm_all", "", CONFIRMS_A_DAY, now)
        except CodesSpent:
            logger.error("CONFIRMS_SPENT")
            raise

    async def _one_more(self, kind: str, of: str, most: int, now: datetime) -> int:
        count = await self._day.one_more(kind, of, most, now)
        if count is None:
            raise CodesSpent
        return count


def _hashed(ticket: str) -> str:
    return hashlib.sha256(ticket.encode()).hexdigest()
