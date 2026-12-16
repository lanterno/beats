"""What the API writes to people by mail.

Plain text, with no link that signs anybody in, and never a word that somebody
typed: a mail goes to an address its asker may not own, and a name in it would
be theirs to fill.
"""

from dataclasses import dataclass, field

from beats.brand import APP_NAME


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
