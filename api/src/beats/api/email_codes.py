"""Codes sent by mail, for the routes: the service where this deployment sends mail,
and what each refusal says.

No refusal is a 401, 403, 404 or 429. The web app takes the first for a session that
ended, and on a public route a rise in any of them mails the operator
(terraform/alerts.tf); a mistyped code is neither.
"""

from collections.abc import Generator
from contextlib import contextmanager
from typing import Annotated

from fastapi import Depends, HTTPException, status

from beats.api.mail import MailDep
from beats.auth.email_codes import CodeExpired, CodesSpent, CodeWrong, EmailCodes
from beats.domain.ports import MailFailed
from beats.infrastructure.database import Database
from beats.infrastructure.email_codes import MongoEmailCodes
from beats.settings import settings

# When the page offers to send another. A wish, not a rule: the day's ceilings are
# what holds (`auth/email_codes.py`).
RESEND_IN_SECONDS = 60


def get_email_codes(mail: MailDep) -> EmailCodes | None:
    if mail is None:
        return None
    return EmailCodes(MongoEmailCodes(Database.get_db()), mail, settings.jwt_secret)


# None where no mail is sent.
EmailCodesDep = Annotated[EmailCodes | None, Depends(get_email_codes)]


def code_expired() -> HTTPException:
    return _refusal(
        status.HTTP_400_BAD_REQUEST,
        "CODE_EXPIRED",
        "This code is no longer good. Ask for another.",
    )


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
