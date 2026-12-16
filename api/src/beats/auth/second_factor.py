"""The code of an authenticator app, asked for after a provider's sign-in
(docs/account-controls.md § The authenticator app).

PyOTP makes the secret and checks a code (RFC 6238). What is here is what it leaves
to us:

- **A code works once**, and so does each earlier one: its step is raised in the write
  that uses it.
- **Guessing is counted** in the database, for every instance together. A sign-in has
  five tries and an account 20 a day, which only somebody past the first step can
  spend. From inside an account they are counted apart, by sign-in and for them all,
  so that whoever got in can't use up what its person signs in with.
- **The limit can't be used to turn the app off.** Whoever asked for that could spend
  the day's tries each day until the week is over, and the person's own code, which
  calls it off, would be refused. So a code that comes when they are spent calls it
  off too, right or wrong.
- **Nor can turning it on.** A stranger's app is turned off at the screen that asks for
  its code, where the person still has no session: theirs could be put straight back,
  time after time, and the person never get in. So none is turned on for a day after.
- **A recovery code is 80 random bits**, kept as a hash and gone as it is used. Nobody
  guesses one, so they are not counted, and work where the day's tries are spent or
  the key is lost.
"""

import base64
import hashlib
import logging
import re
import secrets
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

import pyotp
from pyotp.exceptions import OTPVerificationError

from beats.auth.email_codes import MailsOfTheDay
from beats.auth.sealed import Sealer, Unreadable
from beats.brand import APP_NAME
from beats.domain.mails import AccountNews
from beats.domain.second_factor import (
    AuthenticatorApp,
    WaitingSignIn,
    as_it_stands,
    goes_off_at,
)
from beats.domain.ways_in import (
    AccountWays,
    Going,
    NotForThisOne,
    NotTold,
    WayIn,
    may_keep,
)
from beats.infrastructure.second_factors import MongoSecondFactors

logger = logging.getLogger(__name__)

TICKET_LASTS = timedelta(minutes=10)
SETUP_LASTS = timedelta(minutes=10)
TRIES = 5

# A UTC day's codes. Three are right at any moment, one step either side included.
A_DAY_SIGNING_IN = 20
A_DAY_IN_A_SIGN_IN = 20
A_DAY_INSIDE = 100
# How long none can be turned on after one was turned off at once while signing in.
NONE_AFTER = timedelta(days=1)
# The wrong ones the person is told of.
WRONG_TOLD = 5

RECOVERY_CODES = 10
_RECOVERY_BYTES = 10


class AppOff(Exception):
    """There is no authenticator app on the account."""


class AppOn(Exception):
    """There is one already."""


class NoneForNow(Exception):
    """One was turned off at the sign-in not a day ago, so another can't be turned on."""


class KeptOn(Exception):
    """A code from the app was typed while its removal was being asked for."""


class CodeNotRight(Exception):
    """Not the code, or one that was used."""

    def __init__(self, recovery: bool) -> None:
        super().__init__()
        # Whether it was no six digits, and so meant as a recovery code.
        self.recovery = recovery


class TriesSpent(Exception):
    """As many codes were tried today as may be. A recovery code still works."""


class SignInExpired(Exception):
    """No sign-in waits under this ticket."""


class SetupExpired(Exception):
    """Not a set-up begun in this sign-in, or begun too long ago."""


Tell = Callable[[str, AccountNews], Awaitable[None]]


@dataclass(frozen=True)
class Setup:
    """An app to be turned on. Nothing is kept of it: `sealed` comes back with its
    first code."""

    secret: str
    uri: str
    sealed: str


class SecondFactor:
    def __init__(
        self,
        apps: MongoSecondFactors,
        ways: AccountWays,
        counts: MailsOfTheDay,
        sealer: Sealer,
        tell: Tell,
    ) -> None:
        self._apps = apps
        self._ways = ways
        self._counts = counts
        self._sealer = sealer
        self._tell = tell

    @property
    def can_be_turned_on(self) -> bool:
        return self._sealer.has_key

    async def is_on(self, user_id: str) -> bool:
        return await self._apps.read(user_id) is not None

    async def of(self, user_id: str) -> AuthenticatorApp | None:
        """The account's app. One whose seven days are over goes here, as somebody
        first asks after it, and so before the account is signed in to without it. Not
        while the account is suspended, where the days don't run.

        The ways in are read first, and one that is due goes as they are: had only that
        one asked for the app to go, the app stays on, though it was due before."""
        app = await self._apps.read(user_id)
        if app is None or app.going is None:
            return app
        app = as_it_stands(app, await self._ways.of(user_id))
        if app.going is None or app.going.at > datetime.now(UTC):
            return app
        if await self._ways.suspended(user_id):
            return app
        if not await self._apps.remove(app, due=app.going):
            # Gone already, or called off just now.
            return await self._apps.read(user_id)
        await self._tell(user_id, "second_factor_off")
        return None

    # -------- signing in --------

    async def ticket_for(self, user_id: str, came_by: datetime) -> str:
        """For somebody past the first step, to come back with and their code."""
        now = datetime.now(UTC)
        ticket = secrets.token_urlsafe(32)
        waiting = WaitingSignIn(_hashed(ticket), user_id, came_by, now, TRIES)
        await self._apps.add_ticket(waiting, now + TICKET_LASTS)
        return ticket

    async def waiting(self, ticket: str) -> WaitingSignIn:
        """The sign-in that waits, with a try spent."""
        waiting = await self._apps.spend_try(_hashed(ticket), datetime.now(UTC))
        if waiting is None:
            raise SignInExpired
        return waiting

    async def finish(self, waiting: WaitingSignIn, typed: str) -> None:
        """Let it in, if this is the code. At once with another, only one is."""
        app = await self.of(waiting.user_id)
        if app is None:
            raise SignInExpired
        signing_in = {"second_factor": (app.user_id, A_DAY_SIGNING_IN)}
        if await self._use(app, typed, signing_in, "second_factor_wrong"):
            await self._tell(app.user_id, "second_factor_stays")
        if not await self._apps.remove_ticket(waiting):
            raise SignInExpired

    # -------- from inside --------

    async def confirm(self, user_id: str, session_id: str, typed: str) -> AuthenticatorApp:
        """That it is them, if this is the code. Answers with the app as that leaves it."""
        app, called_off = await self._from_inside(user_id, session_id, typed)
        if not called_off:
            return app
        await self._tell(user_id, "second_factor_stays")
        return replace(app, going=None)

    async def _from_inside(
        self, user_id: str, session_id: str, typed: str
    ) -> tuple[AuthenticatorApp, bool]:
        app = await self._on(user_id)
        inside = {
            "second_factor_sign_in": (f"{user_id}:{session_id}", A_DAY_IN_A_SIGN_IN),
            "second_factor_inside": (user_id, A_DAY_INSIDE),
        }
        return app, await self._use(app, typed, inside, "second_factor_wrong_inside")

    async def may_be_set_up(self, user_id: str) -> None:
        if await self._apps.none_until(user_id) > datetime.now(UTC):
            raise NoneForNow

    def set_up(self, user_id: str, session_id: str, named: str) -> Setup:
        secret = pyotp.random_base32()
        until = int(time.time() + SETUP_LASTS.total_seconds())
        return Setup(
            secret=secret,
            uri=pyotp.TOTP(secret).provisioning_uri(name=named, issuer_name=APP_NAME),
            sealed=self._sealer.seal(f"{until}:{secret}", _for_setup(user_id, session_id)),
        )

    async def turn_on(
        self,
        user_id: str,
        session_id: str,
        sealed: str,
        typed: str,
        end_sign_ins: Callable[[], Awaitable[None]],
    ) -> tuple[str, ...]:
        """On from here, if this is a code of the app that was set up. Answers with its
        recovery codes, which nobody can read again.

        `end_sign_ins` is called right before it is on, so that it can't be on beside a
        sign-in that was asked for no code, whatever fails here; and right after, for
        one made in between. The person is told by the caller, who has a token to make
        first: a mail takes its time, and a sign-out meanwhile would not end it."""
        try:
            opened = self._sealer.open(sealed, _for_setup(user_id, session_id))
        except Unreadable as e:
            raise SetupExpired from e
        until, secret = opened.split(":", 1)
        if int(until) < time.time():
            raise SetupExpired
        step = _step_of(secret, _plain(typed))
        if step is None:
            raise CodeNotRight(recovery=False)
        codes = _new_recovery_codes()
        kept = self._sealer.seal(secret, _for_app(user_id))
        # `of` first: one that is due to go doesn't stand in the way.
        if await self.of(user_id):
            raise AppOn
        await self.may_be_set_up(user_id)
        await end_sign_ins()
        now = datetime.now(UTC)
        if not await self._apps.add(user_id, kept, step, _hashed_all(codes), now):
            raise AppOn
        await end_sign_ins()
        return codes

    async def new_recovery_codes(
        self, user_id: str, session_id: str, typed: str
    ) -> tuple[str, ...]:
        """Ten new ones, the old gone. For a code and not a recent sign-in, since a
        recovery code turns the app off: a newer passkey would have it off at once."""
        app = await self.confirm(user_id, session_id, typed)
        codes = _new_recovery_codes()
        if not await self._apps.replace_recovery(app, _hashed_all(codes)):
            raise AppOff
        return codes

    # -------- turning it off --------

    async def turn_off(self, user_id: str, session_id: str, typed: str) -> None:
        app, _ = await self._from_inside(user_id, session_id, typed)
        await self._remove(app)

    async def keep(self, user_id: str, session_id: str, typed: str) -> None:
        """Call its removal off with a code. One from the app does that wherever it is
        used, and a recovery code only here: whoever lost the phone may be signing in
        with one while they wait."""
        app = await self.confirm(user_id, session_id, typed)
        if app.going is not None:
            await self._call_off(app)

    async def turn_off_by(
        self,
        user_id: str,
        by: WayIn,
        warn: Callable[[datetime], Awaitable[bool]],
        signing_in: bool = False,
    ) -> datetime | None:
        """Turn it off, signed for with a way in, or have it go in seven days, which is
        then the answer. They begin only once `warn` says the person was told."""
        app = await self._on(user_id)
        now = datetime.now(UTC)
        at = goes_off_at(app, by, now)
        if at <= now:
            if signing_in:
                # First, or another could be on before this is written.
                await self._apps.allow_none_until(user_id, now + NONE_AFTER)
            await self._remove(app)
            return None
        if app.going is None:
            if not await warn(at):
                raise NotTold
            # Read again, since a mail takes its time, and the person may have done as it
            # says while it was still being sent to another address.
            before, app = app, await self._on(user_id)
            if app.last_step != before.last_step:
                raise await self._kept_on(app)
        going = Going(at=at, asked_by=(by.added_at,))
        if app.going is not None:
            if by.added_at in app.going.asked_by:
                return app.going.at
            going = replace(app.going, asked_by=(*app.going.asked_by, by.added_at))
        if not await self._apps.set_going(app, going):
            raise await self._kept_on(app)
        return going.at

    async def _kept_on(self, app: AuthenticatorApp) -> KeptOn:
        """Its removal was told and will not be. Where one waited already, whoever
        called that off told of it."""
        if app.going is None:
            await self._tell(app.user_id, "second_factor_stays")
        return KeptOn()

    async def keep_by(self, user_id: str, by: WayIn) -> bool:
        """The same, signed for with a way in. False where it wasn't to go."""
        app = await self._on(user_id)
        if not may_keep(app, by):
            raise NotForThisOne
        if app.going is None:
            return False
        await self._call_off(app)
        return True

    # -------- what they share --------

    async def _on(self, user_id: str) -> AuthenticatorApp:
        app = await self.of(user_id)
        if app is None:
            raise AppOff
        return app

    async def _remove(self, app: AuthenticatorApp) -> None:
        if not await self._apps.remove(app):
            raise AppOff
        await self._tell(app.user_id, "second_factor_off")

    async def _call_off(
        self, app: AuthenticatorApp, news: AccountNews = "second_factor_stays"
    ) -> None:
        if await self._apps.set_going(app, None):
            await self._tell(app.user_id, news)

    async def _use(
        self,
        app: AuthenticatorApp,
        typed: str,
        counted: dict[str, tuple[str, int]],
        wrong: AccountNews,
    ) -> bool:
        """Use this code up, if it is right, and answer whether that called off the
        app's removal. `wrong` is what the person is told after a few wrong ones, and
        what those are counted as."""
        plain = _plain(typed)
        if not re.fullmatch("[0-9]{6}", plain):
            if not await self._apps.use_recovery(app, _hashed(plain)):
                raise CodeNotRight(recovery=True)
            return False
        now = datetime.now(UTC)
        for kind, (of, most) in counted.items():
            if await self._counts.one_more(kind, of, most, now) is None:
                if app.going is not None and kind == "second_factor":
                    await self._call_off(app, "second_factor_stays_spent")
                raise TriesSpent
        try:
            secret = self._sealer.open(app.secret, _for_app(app.user_id))
        except Unreadable:
            # No key, or another one than it was turned on under.
            logger.error("SECOND_FACTOR_UNREADABLE")
            raise
        step = _step_of(secret, plain)
        if step is None or not await self._apps.use_step(app, step):
            if await self._counts.one_more(wrong, app.user_id, WRONG_TOLD, now) == WRONG_TOLD:
                await self._tell(app.user_id, wrong)
            raise CodeNotRight(recovery=False)
        return app.going is not None


def _step_of(secret: str, code: str) -> int | None:
    try:
        # One step either side, for a clock that is off.
        return pyotp.TOTP(secret).verify_and_get_timecode(code, valid_window=1)
    except OTPVerificationError:
        return None


def _plain(typed: str) -> str:
    """As people type it: in groups or not, in capitals or not."""
    return re.sub(r"[\s-]", "", typed).upper()


def _new_recovery_codes() -> tuple[str, ...]:
    def one() -> str:
        letters = base64.b32encode(secrets.token_bytes(_RECOVERY_BYTES)).decode()
        return "-".join(letters[n : n + 4] for n in range(0, len(letters), 4))

    return tuple(one() for _ in range(RECOVERY_CODES))


def _hashed_all(codes: Sequence[str]) -> list[str]:
    return [_hashed(_plain(code)) for code in codes]


def _hashed(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _for_app(user_id: str) -> str:
    return f"second-factor:{user_id}"


def _for_setup(user_id: str, session_id: str) -> str:
    return f"second-factor-setup:{user_id}:{session_id}"
