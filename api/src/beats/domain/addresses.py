"""What may be an account's email address.

Nothing here says that anybody can read mail sent to it. An address somebody
typed is a label, and is compared with another account's only to keep the two
apart.
"""

import re

# RFC 5321's limit on what can be written to.
MAX_ADDRESS_LENGTH = 254

_SHAPE = re.compile(r"[^\s@]+@[^\s@.]+(\.[^\s@.]+)+")


def may_be_an_address(address: str) -> bool:
    """Whether a person may give it as theirs: something@a.domain, and not in
    `.invalid`, where nobody has one and where the accounts a provider makes get
    the address the column needs (`auth/sso_accounts.py`)."""
    return (
        len(address) <= MAX_ADDRESS_LENGTH
        and _SHAPE.fullmatch(address) is not None
        and not address.lower().endswith(".invalid")
    )
