"""What may be an account's email address, and when two are one.

An address is a label until its holder has proved it (`User.emails`). One that
somebody only typed is compared with another account's to keep the two apart,
and two accounts may come to carry the same one, so it never says by itself
whose an account is.
"""

import re
import secrets
import unicodedata
from contextlib import suppress
from datetime import timedelta
from typing import Any

import idna

from beats.domain.models import User
from beats.domain.ports import UserDirectory

# RFC 5321's limit on what can be written to.
MAX_ADDRESS_LENGTH = 254

# Where the address of an account a provider made is invented: reserved by RFC
# 2606, so it can never be anybody's, and no mail can reach it.
INVENTED_DOMAIN = "sso.invalid"

# How long one taken off an account is kept, to be found by the operator and told
# when a way in is to go.
KEPT_AFTER = timedelta(days=30)

_SHAPE = re.compile(r"[^\s@]+@[^\s@.]+(\.[^\s@.]+)+")

# RFC 5321's unquoted local part, and a domain of letters, digits and hyphens.
_ATOM = r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+"
_LABEL = r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"
_MAILABLE = re.compile(rf"(?=[^@]{{1,64}}@){_ATOM}(\.{_ATOM})*@{_LABEL}(\.{_LABEL})+")

# Where a dot in the local part is nothing, by the name each mailbox goes by.
_DOTLESS = {"gmail.com": "gmail.com", "googlemail.com": "gmail.com"}


def normal_form(address: str) -> str:
    """The one way an address is written where it is compared: trimmed, in
    lower case, its domain in ASCII. A dot or a `+tag` before the `@` stays,
    since only the domain's own mail server knows whether it means anything.

    Anything has one, also what is no address. A domain is mapped as browsers map
    it and its letters written in ASCII, and nothing here asks whether the name is
    one a registry would sell: an emoji's is in use though the standard refuses it.
    """
    lowered = unicodedata.normalize("NFC", address.strip().lower())
    local, at, domain = lowered.rpartition("@")
    # A character that no domain can have leaves it as it was typed.
    with suppress(UnicodeError):
        labels = idna.uts46_remap(domain, std3_rules=False, transitional=False).split(".")
        domain = ".".join(
            one if one.isascii() else "xn--" + one.encode("punycode").decode("ascii")
            for one in labels
        )
    return f"{local}{at}{domain}"


def may_be_an_address(address: str) -> bool:
    """Whether a person may give it as theirs: something@a.domain, and not in
    `.invalid`, where nobody has one and some are invented (`invented_address`)."""
    return (
        len(address) <= MAX_ADDRESS_LENGTH
        and _SHAPE.fullmatch(address) is not None
        and not normal_form(address).endswith(".invalid")
    )


def may_be_mailed(address: str) -> bool:
    """Whether a mail can be sent to it, in its normal form: one plain address that
    every mail server reads the same way. Stricter than `may_be_an_address`, which
    asks nothing that a deployment without mail has to know: `a,b@x.example` is two
    people to a mail server, and `a(b)@x.example` is `a@x.example`."""
    plain = normal_form(address)
    return may_be_an_address(plain) and _MAILABLE.fullmatch(plain) is not None


def one_mailbox(address: str) -> str:
    """The name all the spellings of one mailbox share, as far as a stranger can
    tell: without a `+tag`, and at Gmail without dots. For counting what is sent to
    it and nothing else, since at some servers those are two people's."""
    local, _, domain = normal_form(address).rpartition("@")
    local = local.partition("+")[0] or local
    if domain in _DOTLESS:
        local, domain = local.replace(".", ""), _DOTLESS[domain]
    return f"{local}@{domain}"


def invented_address() -> str:
    """An address for an account a provider made, which says nothing of it.

    An organisation the account joins is shown its address, and is not to learn
    which provider opened it: so no provider's name, and nothing made from the
    identity, which an organisation that runs the provider could make again.
    """
    return f"{secrets.token_hex(12)}@{INVENTED_DOMAIN}"


def is_invented(address: str) -> bool:
    return normal_form(address).endswith(f"@{INVENTED_DOMAIN}")


def known_by(user: User, invited: str | None) -> dict[str, Any]:
    """What an organisation writes down of somebody joining it. One it invited is
    known by the address it invited, and never shown another of theirs."""
    email = invited or user.email
    return {
        "name": user.display_name or email,
        "email": email,
        "email_proved": normal_form(email) in {proved.address for proved in user.emails},
    }


async def invited_at(user_id: str, users: UserDirectory, *, proved_only: bool = False) -> set[str]:
    """The addresses, in their normal form, whose invitations are this
    account's: every one it has proved and, without `proved_only`, the one it was
    made with unless another account has proved that one."""
    user = await users.get_by_id(user_id)
    if user is None:
        return set()
    addresses = {proved.address for proved in user.emails}
    typed = normal_form(user.email)
    if proved_only:
        return addresses
    if typed not in addresses and await users.get_by_proved_address(typed) is None:
        addresses.add(typed)
    return addresses
