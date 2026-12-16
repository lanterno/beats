"""Mail that tells a person something changed on their account.

To the addresses they have proved and no other: one only typed may be a stranger's.
It is sent after the change, and nothing that goes wrong with it undoes the change or
fails the request, since what a person does to throw somebody out must not wait on a
mail server.

An account's are counted apart from the codes (`auth/email_codes.py`), so that
nobody can use up the day's codes by changing their own account back and forth.
"""

import asyncio
import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from pymongo.errors import PyMongoError

from beats.api.mail import MailDep
from beats.auth.email_codes import MailsOfTheDay
from beats.domain.mails import AccountNews, Mail, account_news, address_taken_off
from beats.domain.ports import MailFailed, MailSender
from beats.infrastructure.addresses import MongoAddresses
from beats.infrastructure.database import Database
from beats.infrastructure.email_codes import MongoEmailCodes
from beats.settings import settings

logger = logging.getLogger(__name__)

# Changes told on one account in a UTC day. The last says that it is the last.
A_DAY_ON_AN_ACCOUNT = 20
# Such mails in a UTC day for everybody. With the codes' 300 this stays under the
# 1,000 the sender takes.
A_DAY = 500

# How long the person waits for a mail server that doesn't answer.
WITHIN_SECONDS = 5


class Notices:
    def __init__(self, addresses: MongoAddresses, counts: MailsOfTheDay, mail: MailSender) -> None:
        self._addresses = addresses
        self._counts = counts
        self._mail = mail

    async def tell(
        self, user_id: str, news: AccountNews, *, added: str = "", taken_off: str = ""
    ) -> None:
        """Every proved address but the one just `added`, whose holder typed its code a
        moment ago, and with them one just `taken_off`."""
        try:
            for_each = await self._mails(user_id, news, added, taken_off)
        except PyMongoError:
            logger.exception("NOTICE_NOT_SENT kind=%s", news)
            return
        await asyncio.gather(*(self._send(mail) for mail in for_each))

    async def _mails(
        self, user_id: str, news: AccountNews, added: str, taken_off: str
    ) -> list[Mail]:
        now = datetime.now(UTC)
        user = await self._addresses.of(user_id)
        to = [one.address for one in user.emails if one.address != added] if user else []
        if not to and not taken_off:
            return []
        told = await self._counts.one_more("account", user_id, A_DAY_ON_AN_ACCOUNT, now)
        if told is None:
            return []
        last = told == A_DAY_ON_AN_ACCOUNT
        mails = [account_news(address, news, last) for address in to]
        if taken_off:
            mails.insert(0, address_taken_off(taken_off, last))
        for n in range(len(mails)):
            if await self._counts.one_more("notices", "", A_DAY, now) is None:
                logger.error("NOTICES_SPENT")
                return mails[:n]
        return mails

    async def _send(self, mail: Mail) -> None:
        # The sender has logged what went wrong.
        try:
            await self._mail.send(mail, within=WITHIN_SECONDS)
        except MailFailed:
            return


def get_notices(mail: MailDep) -> Notices | None:
    if mail is None:
        return None
    db = Database.get_db()
    counts = MailsOfTheDay(MongoEmailCodes(db), settings.jwt_secret)
    return Notices(MongoAddresses(db), counts, mail)


# None where no mail is sent.
NoticesDep = Annotated[Notices | None, Depends(get_notices)]
