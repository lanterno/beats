"""What the API writes to people by mail.

Plain text, with no link that signs anybody in, and never a word that somebody
typed: a mail goes to an address its asker may not own, and a name in it would
be theirs to fill. Nor does one address read of another: the mailbox at work is
not told the one at home.
"""

from dataclasses import dataclass, field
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


AccountNews = Literal["address_added", "address_removed", "main_address"]

_NEWS: dict[AccountNews, tuple[str, str]] = {
    "address_added": (
        "An email address was added",
        f"An email address was added to your {APP_NAME} account.",
    ),
    "address_removed": (
        "An email address was removed",
        f"An email address was removed from your {APP_NAME} account.",
    ),
    "main_address": (
        "Your main email address changed",
        f"The main email address of your {APP_NAME} account was changed to another address on it.",
    ),
}


def account_news(to: str, news: AccountNews, last_today: bool) -> Mail:
    """Something on their account changed, told to an address of theirs."""
    subject, happened = _NEWS[news]
    return _news_mail(
        news,
        to,
        subject,
        happened,
        f"""If it wasn't you, somebody else is signed in to your account. Open {APP_NAME},
and in Settings look at your email addresses and the ways into your account, remove
what isn't yours, then sign out everywhere.""",
        last_today,
    )


def address_taken_off(to: str, last_today: bool) -> Mail:
    """To the address itself, which hears nothing more after this."""
    return _news_mail(
        "address_taken_off",
        to,
        "This address was removed from an account",
        f"This address was removed from a {APP_NAME} account, which no longer writes to it.",
        # Theirs may be the main address by now, which goes only once another is.
        f"""If it was your account and it wasn't you, somebody else is signed in to it. Open
{APP_NAME}, look at the ways into your account in Settings and remove what isn't
yours, then sign out everywhere. Sign in again, add this address, make it your main
one, and remove any address that isn't yours.""",
        last_today,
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
