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


def sign_in_code(to: str, digits: str) -> Mail:
    """The same for everybody: it says neither that there is an account nor that there
    is none."""
    return _code_mail(
        "sign_in",
        to,
        digits,
        before=f"Somebody, hopefully you, is signing in to {APP_NAME} with this address, or "
        "making an account with it. To go on, type this code where it is asked for:",
        otherwise="If it wasn't you, ignore this. Without the code nobody gets in.",
    )


def let_in_code(to: str, digits: str) -> Mail:
    return _code_mail(
        "let_in",
        to,
        digits,
        before=f"Somebody signed in to a {APP_NAME} account, hopefully you, wants a code sent to "
        "this address to open it from now on. To let it, type this code where it is asked for:",
        otherwise="If it wasn't you, ignore this. Without the code nothing changes.",
    )


def confirm_code(to: str, digits: str) -> Mail:
    return _code_mail(
        "confirm",
        to,
        digits,
        before=f"Somebody signed in to your {APP_NAME} account, hopefully you, was asked to "
        "confirm that it's them. To do that, type this code where it is asked for:",
        otherwise="If it wasn't you, somebody else is signed in to your account. Give this code "
        "to nobody, look at the ways into your account in Settings, and sign out everywhere.",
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
    "address_signs_in",
    "way_in_removed",
    "way_in_kept",
    "way_in_kept_spent",
    "assistant_connected",
    "api_key_made",
    "device_paired",
    "second_factor_on",
    "second_factor_off",
    "second_factor_stays",
    "second_factor_stays_spent",
    "second_factor_wrong",
    "second_factor_wrong_inside",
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

# Somebody past the first step, who the app stops for as long as it is on.
_FIRST_STEP = f"""If it wasn't you, somebody else can use an account or a mailbox you sign in to
{APP_NAME} with. The app is what keeps them out. Change its password where you have it,
and in {APP_NAME}'s Settings look at the ways into your account."""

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
    "address_signs_in": (
        "An email address signs in now",
        f"An email address on your {APP_NAME} account was let sign in to it: a code sent to it\n"
        "opens the account.",
        _LOOK,
    ),
    "way_in_removed": (
        "A way to sign in was removed",
        f"A passkey, a linked sign-in or an email address no longer signs in to your {APP_NAME}\n"
        "account.",
        _STAY,
    ),
    "way_in_kept": (
        "A way to sign in stays",
        f"A passkey, a linked sign-in or an email address that was to stop signing in to your\n"
        f"{APP_NAME} account still does, because somebody called that off.",
        _LOOK,
    ),
    "way_in_kept_spent": (
        "A way to sign in stays",
        f"An email address that was to stop signing in to your {APP_NAME} account still does: as\n"
        "many codes as a day allows were asked for, so none could be sent to say that it stays.\n"
        "If you want it to stop, ask for that again.",
        _STAY,
    ),
    "assistant_connected": (
        "An assistant was connected",
        f"An assistant was connected to your {APP_NAME} account, and can read what you allowed it.",
        f"""If it wasn't you, somebody else is signed in to your account. Open {APP_NAME},
revoke the assistant in Settings, look at the ways into your account and remove what
isn't yours, then sign out everywhere.""",
    ),
    "api_key_made": (
        "An API key was made",
        f"A key was made for your {APP_NAME} account. A script that has it can read what the key\n"
        "was given.",
        f"""If it wasn't you, somebody else is signed in to your account. Open {APP_NAME},
revoke the key in Settings, look at the ways into your account and remove what isn't
yours, then sign out everywhere.""",
    ),
    "device_paired": (
        "A device was paired",
        f"A device, such as the daemon or a wall clock, was paired with your {APP_NAME} account.",
        f"""If it wasn't you, somebody else is signed in to your account. Open {APP_NAME},
and in Settings remove the device, which stays paired when you sign out. Look at the
ways into your account and remove what isn't yours, then sign out everywhere.""",
    ),
    "second_factor_on": (
        "An authenticator app was turned on",
        f"An authenticator app was turned on for your {APP_NAME} account. Signing in asks for a\n"
        "code from it, and only a passkey is asked for none. Every other sign-in was ended, so\n"
        "you may have to sign in again.",
        # They were signed out, so the screen that asks for the code is where they are.
        """If it wasn't you, somebody else is signed in to your account. Sign in as you did
before, and on the screen that asks for the code, choose that you have none and turn
the app off. For seven days that is at once, for a way to sign in that is older than
the app. With a passkey no code is asked for, and the app is turned off in Settings.
Then look there at the ways into your account, remove what isn't yours, and sign out
everywhere.""",
    ),
    "second_factor_off": (
        "Your authenticator app was turned off",
        f"The authenticator app of your {APP_NAME} account was turned off. Signing in asks for\n"
        "no code any more.",
        _STAY,
    ),
    "second_factor_stays": (
        "Your authenticator app stays on",
        f"The authenticator app of your {APP_NAME} account was to be turned off, and stays on:\n"
        "somebody called that off, or typed a code from it.",
        f"""If it wasn't you, somebody else has that app, or is signed in to your account. Open
{APP_NAME}, look at the ways into your account in Settings and remove what isn't
yours. Turn the app off there, sign out everywhere, and set it up again.""",
    ),
    "second_factor_stays_spent": (
        "Your authenticator app stays on",
        f"The authenticator app of your {APP_NAME} account was to be turned off, and stays on:\n"
        "too many codes were typed today by somebody signing in.",
        _FIRST_STEP,
    ),
    "second_factor_wrong": (
        "Wrong codes were typed",
        f"Somebody signing in to your {APP_NAME} account typed five wrong codes today, where it\n"
        "asks for one from your authenticator app.",
        _FIRST_STEP,
    ),
    "second_factor_wrong_inside": (
        "Wrong codes were typed",
        f"Somebody signed in to your {APP_NAME} account typed five wrong codes today, where it\n"
        "asks for one from your authenticator app in Settings.",
        _LOOK,
    ),
}


def account_news(to: str, news: AccountNews, last_today: bool) -> Mail:
    """Something on their account changed, told to an address of theirs."""
    subject, happened, otherwise = _NEWS[news]
    return _news_mail(news, to, subject, happened, otherwise, last_today)


def way_in_going(to: str, at: datetime, last_today: bool) -> Mail:
    """A removal that waits, told as it is asked for."""
    when = _to_the_minute(at)
    return _news_mail(
        "way_in_going",
        to,
        "A way to sign in is to be removed",
        f"A passkey, a linked sign-in or an email address is to stop signing in to your\n"
        f"{APP_NAME} account on {when}. Until then it works as before.",
        f"""If it wasn't you, somebody else is signed in to your account. Open {APP_NAME}
before then and choose to keep it. Then look at the ways into your account in
Settings, remove what isn't yours, and sign out everywhere.""",
        last_today,
    )


def second_factor_going(to: str, at: datetime, last_today: bool) -> Mail:
    """The same for the authenticator app."""
    return _news_mail(
        "second_factor_going",
        to,
        "Your authenticator app is to be turned off",
        f"The authenticator app of your {APP_NAME} account is to be turned off on\n"
        f"{_to_the_minute(at)}. Until then signing in asks for its code as before.",
        f"""If it wasn't you, somebody else can use an account or a mailbox you sign in to
{APP_NAME} with, or is signed in to yours. Sign in before then with a code from the
app: that keeps it on. With a recovery code or a passkey, choose to keep it in
Settings. Change the password of the account or mailbox you sign in with, or they can
ask again. Then look at the ways into your account in Settings, and remove what isn't
yours.""",
        last_today,
    )


def _to_the_minute(at: datetime) -> str:
    """By some clocks it is gone before the day UTC has then."""
    at = at.astimezone(UTC)
    return f"{at:%B} {at.day}, {at.year} at {at:%H:%M} UTC"


def google_account_signs_in(to: str, last_today: bool) -> Mail:
    """To the address of a Google account that was put on an account which hasn't proved
    that address: whoever sits at a browser signed in to it can do that, and nothing
    else would tell its owner, who'd share an account with them from then on."""
    return _news_mail(
        "google_account_signs_in",
        to,
        "Your Google account signs in here now",
        f"The Google account with this address now signs in to a {APP_NAME} account.",
        f"""If it wasn't you, somebody else used your Google account. Change its password, and
sign out its other devices at Google. Don't go on with the {APP_NAME} account it opens:
they can open it too. Write to us and we'll take your Google account off it.""",
        last_today,
    )


def address_opens_account(to: str, last_today: bool) -> Mail:
    """To the address itself, as an account is made with it or it is let open one. One
    code talked out of somebody is enough for that, and they'd share the account with
    whoever did it from then on."""
    return _news_mail(
        "address_opens_account",
        to,
        "This address signs in here now",
        f"This address now signs in to a {APP_NAME} account: a code sent to it opens it.",
        f"""If it wasn't you, somebody else got hold of a code we sent to this address. Don't go
on with the {APP_NAME} account it opens: they can open it too. Write to us and we'll
take your address off it.""",
        last_today,
    )


def address_taken_off(to: str) -> Mail:
    """To the address itself, which hears no more than `way_in_going` and
    `second_factor_going` after this, and those only as one of the few proved first
    (`MongoAddresses.former`)."""
    return _news_mail(
        "address_taken_off",
        to,
        "This address was removed from an account",
        f"This address was removed from a {APP_NAME} account. For 30 days it may still be told\n"
        "that a way to sign in to that account is to be removed, or its authenticator app\n"
        "turned off, and of nothing else.",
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
