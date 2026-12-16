"""Codes sent by mail, for the routes: the service where this deployment sends mail,
and what each refusal says.

No refusal is a 401, 403, 404 or 429. The web app takes the first for a session that
ended, and on a public route a rise in any of them mails the operator
(terraform/alerts.tf); a mistyped code is neither.
"""

import asyncio
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager
from typing import Annotated

from fastapi import Depends, HTTPException, status

from beats.api.mail import MailDep
from beats.api.notices import Notices
from beats.auth.email_codes import CodeExpired, CodesSpent, CodeWrong, EmailCodes
from beats.domain.addresses import normal_form
from beats.domain.ports import MailFailed
from beats.domain.ways_in import Going
from beats.infrastructure.database import Database
from beats.infrastructure.email_codes import MongoEmailCodes
from beats.infrastructure.ways_in import MongoWaysIn
from beats.settings import settings

# When the page offers to send another. A wish, not a rule: the day's ceilings are
# what holds (`auth/email_codes.py`).
RESEND_IN_SECONDS = 60


def get_email_codes(mail: MailDep) -> EmailCodes | None:
    if mail is None:
        return None
    return EmailCodes(MongoEmailCodes(Database.get_db()), mail, settings.jwt_secret)


# Kept here until they are done, or one could be collected while it runs.
_telling: set[asyncio.Task[None]] = set()

# None where no mail is sent.
EmailCodesDep = Annotated[EmailCodes | None, Depends(get_email_codes)]


def code_expired() -> HTTPException:
    return _refusal(
        status.HTTP_400_BAD_REQUEST,
        "CODE_EXPIRED",
        "This code is no longer good. Ask for another.",
    )


def door_closed() -> HTTPException:
    return _refusal(
        status.HTTP_409_CONFLICT, "EMAIL_SIGN_IN_OFF", "Signing in by email is not available here."
    )


@asynccontextmanager
async def kept_where_codes_are_spent(address: str, notices: Notices | None) -> AsyncGenerator[None]:
    """Where no code can be sent to an address today, the days its person has to act in
    don't run out. Anybody can use up a mailbox's codes, and who needs one to say no would
    be shut out for good. An address that is to stop signing in goes on doing so: who
    wants it gone is told, and asks again. And an authenticator app in its first week,
    when the address turns it off at once, begins that week again.

    The mail is sent after the answer, which would otherwise take longer for an address
    that was to stop, and say so to anybody. It may come late or be lost where the
    instance stops first; what it tells of is done by then."""
    try:
        yield
    except CodesSpent:
        ways, address = MongoWaysIn(Database.get_db(), ()), normal_form(address)
        called_off = await ways.call_off(address)
        await ways.stay_new(address)
        if called_off and notices:
            task = asyncio.create_task(_tell_it_stays(ways, notices, *called_off))
            _telling.add(task)
            task.add_done_callback(_telling.discard)
        raise


async def _tell_it_stays(ways: MongoWaysIn, notices: Notices, user_id: str, going: Going) -> None:
    """Unless it was to stay already, as it is once nothing that asked is still there."""
    there = {way.added_at for way in await ways.read(user_id, named=False)}
    if not there.isdisjoint(going.asked_by):
        await notices.tell(user_id, "way_in_kept_spent")


@contextmanager
def code_refusals() -> Generator[None]:
    """What went wrong with a code, as the person is told it."""
    try:
        yield
    except CodeWrong as e:
        if e.tries_left == 0:
            raise code_expired() from e
        tries = "1 try" if e.tries_left == 1 else f"{e.tries_left} tries"
        raise _refusal(
            status.HTTP_400_BAD_REQUEST,
            "CODE_WRONG",
            f"That isn't the code. Check the newest mail: you have {tries} left.",
        ) from e
    except CodeExpired as e:
        raise code_expired() from e
    except CodesSpent as e:
        raise _refusal(
            status.HTTP_409_CONFLICT,
            "CODES_SPENT",
            "No more codes can be sent for now. Try again tomorrow.",
        ) from e
    except MailFailed as e:
        raise _refusal(
            status.HTTP_409_CONFLICT,
            "MAIL_FAILED",
            "The mail couldn't be sent. Check the address, or try again in a few minutes.",
        ) from e


def _refusal(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})
