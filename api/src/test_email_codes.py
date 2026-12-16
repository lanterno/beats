"""Codes sent by mail: what makes one right, what it opens, and how many are sent.

Against real Mongo, since what holds is each step being one write. No route asks
for a code yet (roadmaps/sign-in.md)."""

import asyncio
import os
import re
from datetime import UTC, datetime, timedelta

import pytest
from pymongo import AsyncMongoClient

from beats.auth import email_codes
from beats.auth.email_codes import CodeExpired, CodeFor, CodesSpent, CodeWrong, EmailCodes
from beats.domain.mails import Mail
from beats.domain.ports import MailFailed
from beats.infrastructure.email_codes import MongoEmailCodes

HOME, ELSEWHERE = "203.0.113.7", "198.51.100.7"
SECRET = "a-secret-for-these-tests-alone-1234567890"


class Outbox:
    """A sender that keeps what it is given, or fails."""

    def __init__(self) -> None:
        self.sent: list[Mail] = []
        self.down = False

    async def send(self, mail: Mail, within: float = 20) -> None:
        if self.down:
            raise MailFailed("Down")
        self.sent.append(mail)

    @property
    def code(self) -> str:
        found = re.search(r"\d{4} \d{4}", self.sent[-1].text)
        assert found
        return found[0]


def sign_up(address: str = "Ana@Example.com") -> CodeFor:
    return CodeFor("sign_up", address, "u-new", display_name="Ana")


PROOF = CodeFor("prove", "ana@example.com", "u-ana", "s-1")


class TestEmailCodes:
    @pytest.fixture(autouse=True)
    async def _codes(self, mongo):
        self.mongo = mongo
        mongo.email_codes.delete_many({})
        mongo.email_code_counts.delete_many({})
        client = AsyncMongoClient(os.environ["DB_DSN"])
        self.outbox = Outbox()
        self.codes = EmailCodes(MongoEmailCodes(client[os.environ["DB_NAME"]]), self.outbox, SECRET)
        yield
        await client.close()

    async def test_a_sign_up_gets_back_what_it_was_asked_with(self):
        ticket = await self.codes.send(sign_up(), HOME)
        assert self.outbox.sent[-1].to == "ana@example.com"
        assert self.outbox.code not in self.outbox.sent[-1].subject
        code = await self.codes.check_sign_up(ticket, self.outbox.code)
        assert (code.address, code.typed) == ("ana@example.com", "Ana@Example.com")
        assert (code.user_id, code.display_name) == ("u-new", "Ana")
        assert code.proved_at is not None
        # The answer may be lost, and the passkey is still to come.
        again = await self.codes.check_sign_up(ticket, self.outbox.code.replace(" ", ""))
        assert (again.user_id, again.proved_at) == ("u-new", code.proved_at)

    async def test_five_wrong_tries_end_it_for_the_right_one_too(self):
        ticket = await self.codes.send(sign_up(), HOME)
        wrong = f"{(int(self.outbox.code.replace(' ', '')) + 1) % 10**8:08d}"
        left = []
        for _ in range(5):
            with pytest.raises(CodeWrong) as error:
                await self.codes.check_sign_up(ticket, wrong)
            left.append(error.value.tries_left)
        assert left == [4, 3, 2, 1, 0]
        with pytest.raises(CodeExpired):
            await self.codes.check_sign_up(ticket, self.outbox.code)

    async def test_tries_at_once_are_five_all_the_same(self):
        ticket = await self.codes.send(sign_up(), HOME)
        tries = (self.codes.check_sign_up(ticket, "x") for _ in range(20))
        said = await asyncio.gather(*tries, return_exceptions=True)
        assert sum(isinstance(one, CodeWrong) for one in said) == 5

    async def test_a_proof_is_good_once(self):
        ticket = await self.codes.send(PROOF, HOME)
        tries = (self.codes.check_proof(ticket, self.outbox.code, "u-ana", "s-1") for _ in range(4))
        said = await asyncio.gather(*tries, return_exceptions=True)
        assert sum(not isinstance(one, Exception) for one in said) == 1
        assert self.mongo.email_codes.count_documents({}) == 0

    async def test_a_code_is_no_use_to_anybody_else(self):
        ticket = await self.codes.send(PROOF, HOME)
        code = self.outbox.code
        for attempt in (
            self.codes.check_proof(ticket, code, "u-ana", "s-2"),
            self.codes.check_proof(ticket, code, "u-eve", "s-1"),
            self.codes.check_proof("another browser's", code, "u-ana", "s-1"),
            self.codes.check_sign_up(ticket, code),
        ):
            with pytest.raises(CodeExpired):
                await attempt
        # And none of them cost the person a try.
        assert (await self.codes.check_proof(ticket, code, "u-ana", "s-1")).tries_left == 4
        theirs = await self.codes.send(sign_up(), HOME)
        with pytest.raises(CodeExpired):
            await self.codes.check_proof(theirs, self.outbox.code, "u-new", "s-1")

    async def test_a_code_that_is_over_is_refused_before_it_is_swept(self):
        ticket = await self.codes.send(sign_up(), HOME)
        self.mongo.email_codes.update_one({}, {"$set": {"expires_at": datetime.now(UTC)}})
        with pytest.raises(CodeExpired):
            await self.codes.check_sign_up(ticket, self.outbox.code)

    async def test_nothing_kept_says_the_code_the_ticket_or_whom_was_counted(self):
        ticket = await self.codes.send(sign_up(), HOME)
        kept, counts = self.mongo.email_codes.find_one(), list(self.mongo.email_code_counts.find())
        assert ticket not in str(kept)
        assert self.outbox.code.replace(" ", "") not in str(kept)
        assert len(counts) == 3
        assert not re.search(r"ana|example|203\.0", str(counts))
        dates = [kept["expires_at"], *(one["expires_at"] for one in counts)]
        assert all(isinstance(one, datetime) for one in dates), "a TTL index removes dates only"

    async def test_a_mailbox_gets_ten_a_day_however_it_is_spelled(self):
        spelled = ["a.na@gmail.com", "ana+x@gmail.com", "ANA@googlemail.com", "ana@gmail.com"]
        for n in range(10):
            await self.codes.send(sign_up(spelled[n % 4]), f"203.0.{n}.7")
        with pytest.raises(CodesSpent):
            await self.codes.send(sign_up("an.a+y@gmail.com"), ELSEWHERE)
        assert len(self.outbox.sent) == 10
        # Elsewhere a dot is a letter of the name, and another person's.
        await self.codes.send(sign_up("ana@example.com"), ELSEWHERE)
        await self.codes.send(sign_up("a.na@example.com"), ELSEWHERE)

    async def test_a_network_at_its_limit_uses_up_nobody_elses(self, monkeypatch):
        monkeypatch.setattr(email_codes, "A_DAY_FROM_A_NETWORK", 2)
        for n in range(2):
            await self.codes.send(sign_up(f"somebody-{n}@example.com"), HOME)
        for _ in range(12):
            with pytest.raises(CodesSpent):
                await self.codes.send(sign_up(), "203.0.113.99")
        await self.codes.send(sign_up(), ELSEWHERE)

    async def test_the_day_has_a_ceiling_and_says_when_it_is_half_spent(self, monkeypatch, caplog):
        monkeypatch.setattr(email_codes, "A_DAY", 4)
        half = []
        for n in range(4):
            await self.codes.send(sign_up(f"somebody-{n}@example.com"), f"203.0.{n}.7")
            half.append(caplog.text.count("MAIL_HALF_SPENT"))
        assert half == [0, 1, 1, 1]
        assert "MAIL_SPENT" not in caplog.text
        with pytest.raises(CodesSpent):
            await self.codes.send(sign_up("one-more@example.com"), ELSEWHERE)
        assert "MAIL_SPENT" in caplog.text
        assert len(self.outbox.sent) == 4

    async def test_asked_for_at_once_no_more_are_sent(self, monkeypatch):
        monkeypatch.setattr(email_codes, "A_DAY_TO_A_MAILBOX", 3)
        asked = (self.codes.send(sign_up(), f"203.0.{n}.7") for n in range(12))
        said = await asyncio.gather(*asked, return_exceptions=True)
        assert sum(isinstance(one, CodesSpent) for one in said) == 9
        assert len(self.outbox.sent) == 3

    async def test_a_mail_that_failed_leaves_no_code_and_is_still_counted(self):
        self.outbox.down = True
        with pytest.raises(MailFailed):
            await self.codes.send(sign_up(), HOME)
        assert self.mongo.email_codes.count_documents({}) == 0
        assert {one["n"] for one in self.mongo.email_code_counts.find()} == {1}

    async def test_another_day_counts_anew(self):
        yesterday = datetime.now(UTC) - timedelta(days=1)
        for _ in range(10):
            await self.codes._count("ana@example.com", HOME, yesterday)
        await self.codes.send(sign_up(), HOME)
