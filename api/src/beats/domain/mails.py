"""What the API writes to people by mail.

Plain text, with no link that signs anybody in, and never a word that somebody
typed: a mail goes to an address its asker may not own, and a name in it would
be theirs to fill.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Mail:
    """One mail to one person. `kind` names its sort in the log; who it is to and
    what it says are in no log, so neither is in its `repr`."""

    kind: str
    to: str = field(repr=False)
    subject: str = field(repr=False)
    text: str = field(repr=False)
