"""Mail over SMTP, with the standard library: one connection a mail, in a thread.

Every provider takes SMTP, and so does a server somebody self-hosting already
has, so moving to another is two settings (`MAIL_SMTP_URL`, `MAIL_FROM`). This
imports no settings: `beats/api/mail.py` builds it from them.
"""

import asyncio
import contextlib
import logging
import smtplib
import ssl
from dataclasses import dataclass, field
from email.errors import MessageError
from email.headerregistry import Address
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import localtime, make_msgid
from urllib.parse import unquote, urlsplit

from beats.domain.mails import Mail
from beats.domain.ports import MailFailed

logger = logging.getLogger(__name__)

# How long one step with the server may take: connecting, or one answer.
STEP_SECONDS = 8

# Each scheme's port, where the URL names none.
_PORTS = {"smtps": 465, "smtp": 587, "smtp+insecure": 25}

# 8-bit text as quoted-printable or base64: a server need not take it raw.
_POLICY = SMTP.clone(cte_type="7bit")


@dataclass(frozen=True)
class SMTPServer:
    scheme: str
    host: str
    port: int
    user: str
    password: str = field(repr=False)

    @classmethod
    def from_url(cls, url: str) -> SMTPServer:
        """`smtps://` is TLS from the first byte. `smtp://` starts in the clear and
        must turn to TLS before it says who it is. `smtp+insecure://` never does,
        for a catcher on this machine. The URL holds a password, so no error
        repeats any of it."""
        shape = "MAIL_SMTP_URL must be smtps://user:password@host:465, or smtp:// for STARTTLS"
        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError:
            raise ValueError(shape) from None
        if parts.scheme not in _PORTS or not parts.hostname or parts.path.strip("/"):
            raise ValueError(shape)
        if parts.query or parts.fragment:
            # An unescaped `?` or `#` in the password ends up here.
            raise ValueError(f"{shape}, with the password percent-encoded")
        return cls(
            scheme=parts.scheme,
            host=parts.hostname,
            port=port or _PORTS[parts.scheme],
            user=unquote(parts.username or ""),
            password=unquote(parts.password or ""),
        )


def _address(text: str, name: str = "") -> Address:
    """The one plain address `text` is, or ValueError, which never repeats it."""
    try:
        address = Address(display_name=name, addr_spec=text)
    except MessageError, ValueError, IndexError:
        # What the parser raises for half an address; IndexError is undocumented.
        address = None
    if address is None or not (text.isascii() and address.username and address.domain):
        raise ValueError("not one plain address")
    return address


class SMTPMail:
    """Sends from one address, under the product's name. Answers go to `reply_to`, where
    nobody reads the one it sends from."""

    def __init__(
        self, server: SMTPServer, sender: str, sender_name: str, reply_to: str = ""
    ) -> None:
        try:
            self._from = _address(sender, sender_name)
            self._reply_to = _address(reply_to) if reply_to else None
        except ValueError:
            raise ValueError("MAIL_FROM and MAIL_REPLY_TO are one plain address each") from None
        self._server = server

    async def send(self, mail: Mail, within: float = 20) -> None:
        """Hand the mail to the server. `MailFailed` if it was not taken, or not
        `within` that many seconds, after which it may still go out.

        The log says what sort of mail failed and how, never the exception's own
        text, which can hold the address."""
        smtp_code: int | None = None
        try:
            async with asyncio.timeout(within):
                await asyncio.to_thread(self._deliver, self._message(mail), mail.to)
            return
        except smtplib.SMTPRecipientsRefused as error:
            smtp_code = next((code for code, _ in error.recipients.values()), None)
            reason = type(error).__name__
        except smtplib.SMTPResponseException as error:
            smtp_code = error.smtp_code
            reason = type(error).__name__
        except (OSError, ValueError) as error:
            # OSError takes in smtplib's other errors, TLS's and the timeouts'.
            reason = type(error).__name__
        logger.error("MAIL_FAILED kind=%s reason=%s smtp=%s", mail.kind, reason, smtp_code)
        raise MailFailed(reason) from None

    def _message(self, mail: Mail) -> EmailMessage:
        message = EmailMessage(policy=_POLICY)
        message["From"] = self._from
        message["To"] = _address(mail.to)
        if self._reply_to:
            message["Reply-To"] = self._reply_to
        message["Subject"] = mail.subject
        message["Date"] = localtime()
        # Its domain is named, here and in `_deliver`: left out, the library asks
        # for this machine's name, which can wait on DNS and would be in the mail.
        message["Message-ID"] = make_msgid(domain=self._from.domain)
        message["Auto-Submitted"] = "auto-generated"
        message.set_content(mail.text)
        return message

    def _deliver(self, message: EmailMessage, to: str) -> None:
        server, us = self._server, self._from.domain
        # Named, since smtplib's own default checks no certificate.
        tls = ssl.create_default_context()
        if server.scheme == "smtps":
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                server.host, server.port, us, timeout=STEP_SECONDS, context=tls
            )
        else:
            client = smtplib.SMTP(server.host, server.port, us, timeout=STEP_SECONDS)
        try:
            if server.scheme == "smtp":
                client.starttls(context=tls)
            if server.user:
                client.login(server.user, server.password)
            # The one recipient, said here and not left to be read off a header.
            client.send_message(message, self._from.addr_spec, [to])
            # Taken. The goodbye is said and not waited for: a server slow to answer
            # it would make a mail that went out look like one that failed.
            with contextlib.suppress(OSError):
                client.putcmd("QUIT")
        finally:
            client.close()
