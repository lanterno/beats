"""Somebody a provider vouched for whom no account knows, while they are asked whether
to make one or link what they came with to theirs (docs/account-controls.md § A first
sign-in through a provider)."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

ASK_LASTS = timedelta(minutes=10)
# A code sent to an address keeps the question for as long as the code works, and a
# minute more to use it in.
WITH_A_CODE_LASTS = timedelta(minutes=11)
# Whatever is sent for: what it stands for is that the provider vouched for them now,
# and they may lose the account there, or leave the browser to somebody else.
AT_MOST = timedelta(minutes=30)


@dataclass(frozen=True)
class ProviderSignUp:
    # Of the ticket the browser holds, and nobody else has.
    ticket_hash: str = field(repr=False)
    # The id the account would have: one sign-up makes one account, however often it
    # is asked.
    user_id: str
    provider: str
    issuer: str
    subject: str = field(repr=False)
    name: str | None = field(repr=False)
    email: str | None = field(repr=False)
    # Whether that address is taken as theirs without a code (`OIDCIdentity`).
    keeps_address: bool
    asked_at: datetime
    expires_at: datetime

    def kept_for_a_code(self, now: datetime) -> datetime | None:
        """Until when it is kept once a code is sent for it at `now`. None where it
        would be gone before the code was: then there is no use in sending one."""
        until = now + WITH_A_CODE_LASTS
        return until if until <= self.asked_at + AT_MOST else None
