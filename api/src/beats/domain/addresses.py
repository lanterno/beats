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

import idna

from beats.domain.ports import UserDirectory

# RFC 5321's limit on what can be written to.
MAX_ADDRESS_LENGTH = 254

# Where the address of an account a provider made is invented: reserved by RFC
# 2606, so it can never be anybody's, and no mail can reach it.
INVENTED_DOMAIN = "sso.invalid"

_SHAPE = re.compile(r"[^\s@]+@[^\s@.]+(\.[^\s@.]+)+")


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


def invented_address() -> str:
    """An address for an account a provider made, which says nothing of it.

    An organisation the account joins is shown its address, and is not to learn
    which provider opened it: so no provider's name, and nothing made from the
    identity, which an organisation that runs the provider could make again.
    """
    return f"{secrets.token_hex(12)}@{INVENTED_DOMAIN}"


async def invited_at(user_id: str, users: UserDirectory) -> set[str]:
    """The addresses, in their normal form, whose invitations are this
    account's: every one it has proved, and the one it was made with unless
    another account has proved that one."""
    user = await users.get_by_id(user_id)
    if user is None:
        return set()
    addresses = {proved.address for proved in user.emails}
    typed = normal_form(user.email)
    if typed not in addresses and await users.get_by_proved_address(typed) is None:
        addresses.add(typed)
    return addresses
