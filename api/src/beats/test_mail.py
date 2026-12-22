"""The sender against a scripted mail server on this machine: what it is handed,
what it refuses, and that neither shows up in a log."""

import asyncio
import contextlib
import logging
import socketserver
import ssl
import threading
from datetime import UTC, datetime, timedelta
from email import message_from_bytes, policy
from typing import cast

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from beats.brand import APP_NAME
from beats.domain.mails import Mail
from beats.domain.ports import MailFailed
from beats.infrastructure.mail import SMTPMail, SMTPServer

CODE = Mail("sign_up", "ana@example.test", "Your code", "Grüße. Your code is 4821 9035.\n")


class _Script(socketserver.StreamRequestHandler):
    """Takes one mail, or answers one command as it was told to, or never."""

    def handle(self) -> None:
        server = cast(_Server, self.server)
        with contextlib.suppress(OSError):
            self._say("220 ready")
            while line := self.rfile.readline().decode().strip():
                server.heard.append(line)
                verb = line.split(":")[0].upper()
                if verb in server.answers:
                    if (answer := server.answers[verb]) is None:
                        server.released.wait()
                        return
                    self._say(answer)
                elif verb == "DATA":
                    self._say("354 go on")
                    server.mail = b"".join(iter(self.rfile.readline, b".\r\n"))
                    self._say("250 taken")
                elif verb == "QUIT":
                    self._say("221 bye")
                    return
                else:
                    self._say("250 ok")

    def _say(self, line: str) -> None:
        self.wfile.write(line.encode() + b"\r\n")


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    # `server_close` would otherwise wait for a client that is still connected.
    block_on_close = False

    def __init__(self, answers: dict[str, str | None]) -> None:
        super().__init__(("127.0.0.1", 0), _Script)
        self.answers = answers
        self.heard: list[str] = []
        self.mail = b""
        self.released = threading.Event()


@contextlib.contextmanager
def _serving(answers: dict[str, str | None] | None = None, tls: ssl.SSLContext | None = None):
    with _Server(answers or {}) as server:
        if tls is not None:
            server.socket = tls.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        try:
            yield server
        finally:
            server.released.set()
            server.shutdown()


def _sender(server: _Server, scheme: str = "smtp+insecure", reply_to: str = "") -> SMTPMail:
    url = f"{scheme}://127.0.0.1:{server.server_address[1]}"
    return SMTPMail(SMTPServer.from_url(url), "hello@mail.example.test", APP_NAME, reply_to)


def _self_signed(tmp_path) -> ssl.SSLContext:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    pem = tmp_path / "self-signed.pem"
    pem.write_bytes(
        cert.public_bytes(serialization.Encoding.PEM)
        + key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(pem)
    return context


class TestSending:
    async def test_the_mail_goes_to_one_person_and_says_what_it_was_given(self):
        with _serving() as server:
            await _sender(server).send(CODE)
        told = [line for line in server.heard if line.startswith(("mail", "rcpt", "ehlo"))]
        assert [line.split(" ")[0] for line in told] == ["ehlo", "mail", "rcpt"]
        assert told[0] == "ehlo mail.example.test"
        assert "<ana@example.test>" in told[2]
        message = message_from_bytes(server.mail, policy=policy.default)
        assert message["To"] == "ana@example.test"
        assert message["From"] == f"{APP_NAME} <hello@mail.example.test>"
        assert message.get_content().replace("\r\n", "\n") == CODE.text
        assert message["Reply-To"] is None
        assert server.mail.isascii()

    async def test_an_answer_goes_to_the_address_somebody_reads(self):
        with _serving() as server:
            await _sender(server, reply_to="people@example.test").send(CODE)
        message = message_from_bytes(server.mail, policy=policy.default)
        assert message["Reply-To"] == "people@example.test"
        # And the mail itself still to one person, from the address it comes from.
        (to,) = [line for line in server.heard if line.startswith("rcpt")]
        assert "<ana@example.test>" in to
        assert message["From"] == f"{APP_NAME} <hello@mail.example.test>"

    @pytest.mark.parametrize(
        "to",
        [
            "ana@example.test, eve@example.test",
            "<ana@example.test>",
            "ana@example.test\r\nBcc: eve@example.test",
            "ana@exämple.test",
            "ana",
            "",
        ],
    )
    async def test_what_is_not_one_plain_address_reaches_no_server(self, to):
        with _serving() as server, pytest.raises(MailFailed):
            await _sender(server).send(Mail("sign_up", to, "Your code", "4821 9035"))
        assert server.heard == []

    @pytest.mark.parametrize(
        ("answers", "code"),
        [
            ({"RCPT TO": "550 ana@example.test is unknown"}, 550),
            ({"DATA": "554 ana@example.test was refused"}, 554),
        ],
    )
    async def test_a_refusal_is_logged_without_the_address_or_the_text(self, answers, code, caplog):
        caplog.set_level(logging.DEBUG)
        with _serving(answers) as server, pytest.raises(MailFailed) as failed:
            await _sender(server).send(CODE)
        assert f"MAIL_FAILED kind=sign_up reason={failed.value} smtp={code}" in caplog.text
        said = caplog.text + repr(CODE)
        assert "ana@example.test" not in said
        assert "4821" not in said

    async def test_a_goodbye_is_not_waited_for(self):
        """The mail is taken by then: saying it failed would have it sent twice."""
        with _serving({"QUIT": None}) as server:
            await _sender(server).send(CODE, within=2)
        assert server.mail

    async def test_a_server_that_hangs_is_given_up_on(self):
        with _serving() as server:
            server.shutdown()
            started = asyncio.get_running_loop().time()
            with pytest.raises(MailFailed):
                await _sender(server).send(CODE, within=0.2)
            assert asyncio.get_running_loop().time() - started < 2


class TestTLS:
    async def test_a_server_without_starttls_is_sent_nothing(self):
        with _serving() as server, pytest.raises(MailFailed):
            await _sender(server, "smtp").send(CODE)
        assert not server.mail
        assert not any(line.startswith("mail") for line in server.heard)

    async def test_a_certificate_nobody_vouches_for_is_refused(self, tmp_path):
        """smtplib's own default takes any certificate."""
        unknown = pytest.raises(MailFailed, match="SSLCertVerificationError")
        with _serving(tls=_self_signed(tmp_path)) as server, unknown:
            await _sender(server, "smtps").send(CODE)
        assert server.heard == []


class TestServerURL:
    def test_a_percent_encoded_password_is_read(self):
        server = SMTPServer.from_url("smtps://api_token:a%2Fb%40c%23@smtp.example.test")
        assert (server.host, server.port) == ("smtp.example.test", 465)
        assert (server.user, server.password) == ("api_token", "a/b@c#")

    @pytest.mark.parametrize(
        "url",
        [
            "https://u:hunter2@smtp.example.test",
            "smtps://u:hunter2#x@smtp.example.test",
            "smtps://u:hunter2/x@smtp.example.test",
            "smtps://u:hunter2@",
            "smtps://smtp.example.test:hunter2",
            "hunter2",
        ],
    )
    def test_a_url_that_cannot_be_right_is_refused_without_repeating_it(self, url):
        with pytest.raises(ValueError, match="MAIL_SMTP_URL") as refused:
            SMTPServer.from_url(url)
        assert "hunter2" not in str(refused.value)


def test_one_mail_setting_alone_stops_the_start(monkeypatch):
    from pydantic import ValidationError

    from beats.settings import Settings

    monkeypatch.setenv("MAIL_SMTP_URL", "smtps://u:hunter2@smtp.example.test")
    with pytest.raises(ValidationError, match="set together") as refused:
        Settings()
    assert "hunter2" not in str(refused.value)
