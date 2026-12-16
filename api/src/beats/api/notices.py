"""Mail that tells a person something changed on their account.

To the addresses they have proved, since one only typed may be a stranger's. Two are
told of themselves: a Google account's, that the account signs in here now, and one that
opens an account from now on.
It is sent after the change, and nothing that goes wrong with it undoes the change or
fails the request, since what a person does to throw somebody out must not wait on a
mail server. The one exception is a removal that waits a week, which starts only once
it is told: the week is for the person to hear of it.

An account's are counted apart from the codes (`auth/email_codes.py`), so that
nobody can use up the day's codes by changing their own account back and forth.
"""

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from pymongo.errors import PyMongoError

from beats.api.mail import MailDep
from beats.auth.email_codes import MailsOfTheDay
from beats.auth.oidc import OIDCIdentity
from beats.domain.addresses import normal_form
from beats.domain.mails import (
    AccountNews,
    Mail,
    account_news,
    address_opens_account,
    address_taken_off,
    google_account_signs_in,
    way_in_going,
)
from beats.domain.models import User
from beats.domain.ports import MailFailed, MailSender
from beats.infrastructure.addresses import MongoAddresses
from beats.infrastructure.database import Database
from beats.infrastructure.email_codes import MongoEmailCodes
from beats.settings import settings

logger = logging.getLogger(__name__)

# Changes told on one account in a UTC day. The last says that it is the last.
A_DAY_ON_AN_ACCOUNT = 20
# Such mails in a UTC day for everybody. With the codes' 300 it leaves room under the
# 1,000 the sender takes for those to an address taken off, which are always sent: each
# had to be proved, with a code or by Google.
A_DAY = 400

# How long the person waits for a mail server that doesn't answer, and how long where
# what they asked for depends on it.
WITHIN_SECONDS = 5
WITHIN_SECONDS_TO_BEGIN = 20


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
            to = [one for one in await self._proved(user_id) if one != added]
            mails = await self._counted(user_id, to, lambda to, last: account_news(to, news, last))
        except PyMongoError:
            logger.exception("NOTICE_NOT_SENT kind=%s", news)
            mails = []
        if taken_off:
            # Whatever else was told today: after this it hears of nothing but a way in
            # that is to go, and it may be the owner's, taken off by somebody who first
            # used up the day's mails.
            mails.append(address_taken_off(taken_off))
        await self._send_all(mails)

    async def linked(self, user: User, identity: OIDCIdentity) -> None:
        """That `identity` was put on this account, also to its own address where that
        is the provider's to give and not one the account has proved."""
        user_id = user.id or ""
        await self.tell(user_id, "sign_in_linked")
        await self.tell_its_owner(user, identity)

    async def tell_its_owner(self, user: User, identity: OIDCIdentity) -> None:
        address = normal_form(identity.email or "")
        if not identity.keeps_address or address in {one.address for one in user.emails}:
            return
        await self._tell_one(address, "google_account_signs_in", google_account_signs_in)

    async def opens_an_account(self, address: str) -> None:
        """Told to an address that was let open an account by somebody who had a code sent
        to it, or had an account made with it."""
        await self._tell_one(address, "address_opens_account", address_opens_account)

    async def _tell_one(self, address: str, kind: str, mail: Callable[[str, bool], Mail]) -> None:
        """Counted by the address: whoever puts another's on an account chooses which, and
        could have used up that one's mails of the day first."""
        try:
            mails = await self._counted(address, [address], mail)
        except PyMongoError:
            logger.exception("NOTICE_NOT_SENT kind=%s", kind)
            return
        await self._send_all(mails)

    async def warn_of_removal(
        self,
        user_id: str,
        at: datetime,
        of: Callable[[str, datetime, bool], Mail] = way_in_going,
    ) -> bool:
        """That a way in, or the authenticator app, is to go at `at`. False where the
        address proved longest ago didn't take its mail, or the day's counts have none
        left for somebody. Any other may be the asker's own, and is written to only
        after that one. So are those taken off lately, since it may have been a stranger
        who did; none of them has to take it, since it may be gone and can't be taken
        off again."""
        try:
            proved = await self._proved(user_id)
            to = proved + await self._addresses.former(user_id)
            mails = await self._counted(user_id, to, lambda to, last: of(to, at, last))
        except PyMongoError:
            logger.exception("NOTICE_NOT_SENT kind=removal")
            return False
        if not to:
            return True
        if len(mails) < len(to):
            return False
        if proved and not await self._send(mails.pop(0), WITHIN_SECONDS_TO_BEGIN):
            return False
        await self._send_all(mails)
        return True

    async def _proved(self, user_id: str) -> list[str]:
        """The one proved longest ago first."""
        user = await self._addresses.of(user_id)
        by_age = sorted(user.emails, key=lambda one: one.proved_at) if user else []
        return [one.address for one in by_age]

    async def _counted(
        self, whose: str, to: list[str], mail: Callable[[str, bool], Mail]
    ) -> list[Mail]:
        """A mail to each, as far as the day's counts go: everybody's, and those of the
        account or address it is about."""
        if not to:
            return []
        now = datetime.now(UTC)
        told = await self._counts.one_more("account", whose, A_DAY_ON_AN_ACCOUNT, now)
        if told is None:
            return []
        for n in range(len(to)):
            if await self._counts.one_more("notices", "", A_DAY, now) is None:
                logger.error("NOTICES_SPENT")
                to = to[:n]
                break
        return [mail(address, told == A_DAY_ON_AN_ACCOUNT) for address in to]

    async def _send_all(self, mails: list[Mail]) -> None:
        await asyncio.gather(*(self._send(mail, WITHIN_SECONDS) for mail in mails))

    async def _send(self, mail: Mail, within: float) -> bool:
        # The sender has logged what went wrong.
        try:
            await self._mail.send(mail, within=within)
        except MailFailed:
            return False
        return True


def get_notices(mail: MailDep) -> Notices | None:
    if mail is None:
        return None
    db = Database.get_db()
    counts = MailsOfTheDay(MongoEmailCodes(db), settings.jwt_secret)
    return Notices(MongoAddresses(db), counts, mail)


# None where no mail is sent.
NoticesDep = Annotated[Notices | None, Depends(get_notices)]
