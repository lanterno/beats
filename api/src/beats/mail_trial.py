"""Send one plain mail to each address given, to see whether it arrives and where.

    MAIL_SMTP_URL=… MAIL_FROM=… python -m beats.mail_trial somebody@example.com …

For a new sender, or a new place to send from: whether the port is open to it,
whether the server takes the mail, and, by looking, whether it lands in the
inbox. It reads the two variables itself, and MAIL_REPLY_TO if it is set, and needs
nothing else the API does.
"""

import asyncio
import os
import sys
import time

from beats.brand import APP_NAME
from beats.domain.mails import Mail
from beats.domain.ports import MailFailed
from beats.infrastructure.mail import SMTPMail, SMTPServer

TEXT = f"""This is a test of {APP_NAME}'s mail.

There is nothing to do. If you did not expect it, you can ignore it.
"""


async def run(addresses: list[str]) -> int:
    server = SMTPServer.from_url(os.environ["MAIL_SMTP_URL"])
    mail = SMTPMail(server, os.environ["MAIL_FROM"], APP_NAME, os.environ.get("MAIL_REPLY_TO", ""))
    failed = 0
    # By number: a job's output is kept in a log, where no address belongs.
    for number, address in enumerate(addresses, 1):
        started = time.monotonic()
        try:
            await mail.send(Mail("trial", address, f"A test from {APP_NAME}", TEXT))
            said = "taken"
        except MailFailed as error:
            failed += 1
            said = f"failed: {error}"
        print(f"{number}: {said} after {time.monotonic() - started:.1f} s", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python -m beats.mail_trial ADDRESS …")
    sys.exit(asyncio.run(run(sys.argv[1:])))
