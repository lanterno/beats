"""The three links of the month sheet, the page beside the app that needs no account
(PRIVACY.md, *The month sheet*). Which of them are pressed says what to build next.
"""

from enum import StrEnum


class Link(StrEnum):
    ACCOUNT = "account"
    GERMAN = "german"
    PHONE = "phone"


class SheetLanguage(StrEnum):
    """The language the sheet was read in."""

    EN = "en"
    DE = "de"
