"""Whether this deployment sends mail, and the sender if it does.

"Mail is on" is always `MailDep` being there, never a setting read again, so
that a test turns it on in one place.
"""

from typing import Annotated

from fastapi import Depends

from beats.brand import APP_NAME
from beats.domain.ports import MailSender
from beats.infrastructure.mail import SMTPMail, SMTPServer
from beats.settings import settings


def _configured() -> MailSender | None:
    if not settings.mail_smtp_url:
        return None
    server = SMTPServer.from_url(settings.mail_smtp_url)
    return SMTPMail(server, settings.mail_from, APP_NAME, settings.mail_reply_to)


# Built as the module is imported, so a URL or an address nobody could send
# with stops the start, not the first sign-up.
_mail = _configured()


def get_mail() -> MailSender | None:
    return _mail


MailDep = Annotated[MailSender | None, Depends(get_mail)]


def email_signs_in(mail: MailDep) -> bool:
    """Whether a code sent to an address can sign somebody in here."""
    return mail is not None and settings.email_sign_in


EmailDoorDep = Annotated[bool, Depends(email_signs_in)]
