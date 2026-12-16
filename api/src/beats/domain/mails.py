"""What the API writes to people by mail.

Plain text, with no link that signs anybody in, and never a word that somebody
typed: a mail goes to an address its asker may not own, and a name in it would
be theirs to fill. Nor does one address read of another: the mailbox at work is
not told the one at home.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from beats.brand import APP_NAME, CONTACT_EMAIL


@dataclass(frozen=True)
class Mail:
    """One mail to one person. `kind` names its sort in the log; who it is to and
    what it says are in no log, so neither is in its `repr`."""

    kind: str
    to: str = field(repr=False)
    subject: str = field(repr=False)
    text: str = field(repr=False)


def sign_up_code(to: str, digits: str) -> Mail:
    return _code_mail(
        "sign_up",
        to,
        digits,
        before=f"Somebody, hopefully you, is making a {APP_NAME} account with this address. "
        "To go on, type this code where it is asked for:",
        otherwise="If it wasn't you, ignore this. Without the code no account is made.",
    )


def prove_code(to: str, digits: str) -> Mail:
    return _code_mail(
        "prove",
        to,
        digits,
        before=f"Somebody signed in to a {APP_NAME} account, hopefully you, wants to add this "
        "address to it. To confirm that it's yours, type this code where it is asked for:",
        otherwise="If it wasn't you, ignore this. Without the code the address is not added.",
    )


def _code_mail(kind: str, to: str, digits: str, before: str, otherwise: str) -> Mail:
    """The code is in the text and not in the subject, which a locked phone shows
    and a sender may keep."""
    text = f"""{before}

    {digits[:4]} {digits[4:]}

It works for ten minutes, and only in the browser that asked for it.

{otherwise}
Nobody from {APP_NAME} will ever ask you for this code.
"""
    return Mail(kind, to, f"Your {APP_NAME} code", text)


AccountNews = Literal[
    "address_added",
    "address_removed",
    "main_address",
    "passkey_added",
    "sign_in_linked",
    "way_in_removed",
    "way_in_kept",
    "assistant_connected",
    "device_paired",
]

_LOOK = f"""If it wasn't you, somebody else is signed in to your account. Open {APP_NAME},
and in Settings look at your email addresses and the ways into your account, remove
what isn't yours, then sign out everywhere."""

# Signing out could shut the person out: what was removed may have been theirs.
_STAY = f"""If it wasn't you, somebody else can sign in to your account. Where you are still
signed in to {APP_NAME}, don't sign out yet: look at the ways into your account in
Settings, and remove what isn't yours. Sign out everywhere once one that is yours is
left. If none is, or {APP_NAME} won't remove the other, stay signed in and write to
{CONTACT_EMAIL} with your account's id, which Settings shows under Security."""

# What happened, never with a name that somebody typed.
_NEWS: dict[AccountNews, tuple[str, str, str]] = {
    "address_added": (
        "An email address was added",
        f"An email address was added to your {APP_NAME} account.",
        _LOOK,
    ),
    "address_removed": (
        "An email address was removed",
        f"An email address was removed from your {APP_NAME} account.",
        _LOOK,
    ),
    "main_address": (
        "Your main email address changed",
        f"The main email address of your {APP_NAME} account was changed to another address on it.",
        _LOOK,
    ),
    "passkey_added": (
        "A passkey was added",
        f"A passkey was added to your {APP_NAME} account. It signs in to it.",
        _LOOK,
    ),
    "sign_in_linked": (
        "A sign-in was linked",
        f"An account at another service was linked to your {APP_NAME} account, and signs in to it.",
        _LOOK,
    ),
    "way_in_removed": (
        "A way to sign in was removed",
        f"A passkey or a linked sign-in was removed from your {APP_NAME} account.",
        _STAY,
    ),
    "way_in_kept": (
        "A way to sign in stays",
        f"A passkey or a linked sign-in that was to be removed from your {APP_NAME} account\n"
        "stays on it, because somebody called that off.",
        _LOOK,
    ),
    "assistant_connected": (
        "An assistant was connected",
        f"An assistant was connected to your {APP_NAME} account, and can read what you allowed it.",
        f"""If it wasn't you, somebody else is signed in to your account. Open {APP_NAME},
revoke the assistant in Settings, look at the ways into your account and remove what
isn't yours, then sign out everywhere.""",
    ),
    "device_paired": (
        "A device was paired",
        f"A device, such as the daemon or a wall clock, was paired with your {APP_NAME} account.",
        f"""If it wasn't you, somebody else is signed in to your account. Open {APP_NAME},
and in Settings remove the device, which stays paired when you sign out. Look at the
ways into your account and remove what isn't yours, then sign out everywhere.""",
    ),
}


def account_news(to: str, news: AccountNews, last_today: bool) -> Mail:
    """Something on their account changed, told to an address of theirs."""
    subject, happened, otherwise = _NEWS[news]
    return _news_mail(news, to, subject, happened, otherwise, last_today)


def way_in_going(to: str, at: datetime, last_today: bool) -> Mail:
    """A removal that waits, told as it is asked for."""
    at = at.astimezone(UTC)
    # To the minute: by some clocks it is gone before the day UTC has then.
    when = f"{at:%B} {at.day}, {at.year} at {at:%H:%M} UTC"
    return _news_mail(
        "way_in_going",
        to,
        "A way to sign in is to be removed",
        f"A passkey or a linked sign-in is to be removed from your {APP_NAME} account on\n"
        f"{when}. Until then it works as before.",
        f"""If it wasn't you, somebody else is signed in to your account. Open {APP_NAME}
before then and choose to keep it. Then look at the ways into your account in
Settings, remove what isn't yours, and sign out everywhere.""",
        last_today,
    )


def address_taken_off(to: str) -> Mail:
    """To the address itself, which hears no more than `way_in_going` after this, and
    that only as one of the few proved first (`MongoAddresses.former`)."""
    return _news_mail(
        "address_taken_off",
        to,
        "This address was removed from an account",
        f"This address was removed from a {APP_NAME} account. For 30 days it may still be told\n"
        "that a way to sign in to that account is to be removed, and of nothing else.",
        # Theirs may be the main address by now, which goes only once another is.
        f"""If it was your account and it wasn't you, somebody else is signed in to it. Open
{APP_NAME}, look at the ways into your account in Settings and remove what isn't
yours, then sign out everywhere. Sign in again, add this address, make it your main
one, and remove any address that isn't yours.""",
        last_today=False,
    )


def _news_mail(
    kind: str, to: str, subject: str, happened: str, otherwise: str, last_today: bool
) -> Mail:
    enough = (
        "\nA lot has changed on this account today. Anything more that changes today is not\n"
        "written to you: look in Settings.\n"
        if last_today
        else ""
    )
    text = f"""{happened}

If it was you, there is nothing to do.

{otherwise}

If you can't get in, write to {CONTACT_EMAIL}.
{enough}"""
    return Mail(kind, to, f"{APP_NAME}: {subject[0].lower()}{subject[1:]}", text)
