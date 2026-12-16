"""The authenticator app on an account: what is kept of it, and what it takes to
turn it off without its code (docs/account-controls.md § The authenticator app).

The app is on where there is a row of it, and a row is made only once a code from
the app has been typed.

It is no way in: nobody signs in with it alone, so it counts as none where the last
way in is kept. Who may take it off goes by the rule for those all the same, the
older wins, with two differences. A provider that is older takes it off at once in
its first week only: after that, whoever has the provider's account is who the app
is there to stop. And nothing that asked for it to go holds once it is off the
account itself.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from beats.domain.ways_in import WAIT, Going, WayIn, goes_at

# A stranger who got in once can turn on an app of their own, and shut the owner out
# with it. So for a week anything older than it turns it off at once.
NEW_FOR = timedelta(days=7)


@dataclass(frozen=True)
class AuthenticatorApp:
    # New each time it is turned on, so what is asked of one is never done to the next.
    id: str
    user_id: str
    # When it was turned on.
    added_at: datetime
    # Encrypted (`beats/auth/sealed.py`).
    secret: str = field(repr=False)
    # The step of the last code that was used. None at or before it works again.
    last_step: int
    # The recovery codes not used yet, hashed.
    recovery: tuple[str, ...] = field(repr=False)
    going: Going | None = None
    # Until when it is in its first week, where that was made longer (`MongoWaysIn.
    # stay_new`). `added_at` stays, since it says what is older.
    new_until: datetime | None = None


@dataclass(frozen=True)
class WaitingSignIn:
    """A sign-in past its first step, which waits for the app's code."""

    ticket_hash: str = field(repr=False)
    user_id: str
    # When the way in that passed the first step was added. Which one it was is what
    # this comes nearest to saying, and it goes with the ticket, in ten minutes.
    came_by: datetime
    made_at: datetime
    tries_left: int


def as_it_stands(app: AuthenticatorApp, ways: Sequence[WayIn]) -> AuthenticatorApp:
    """With its removal only where something that asked for it is still on the account."""
    if app.going and {way.added_at for way in ways}.isdisjoint(app.going.asked_by):
        return replace(app, going=None)
    return app


def goes_off_at(app: AuthenticatorApp, by: WayIn, now: datetime) -> datetime:
    """When it is off, if `by` asks for that: now, or in seven days."""
    if by.kind == "passkey":
        return goes_at(app, by, now)
    new = now < (app.new_until or app.added_at + NEW_FOR)
    return now if new and by.added_at < app.added_at else now + WAIT
