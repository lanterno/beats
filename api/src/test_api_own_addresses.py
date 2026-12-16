"""The addresses on an account, over HTTP (docs/account-controls.md § Addresses): one
added by its code, made the main one, removed, and who is told by mail. Whose an
address is once it is proved is `test_api_addresses.py`'s.
"""

import asyncio
import os
from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId
from pymongo import AsyncMongoClient

from api_helpers import signed_in
from beats.api import notices
from beats.domain.models import ProvedAddress
from beats.infrastructure.addresses import MongoAddresses
from beats.settings import settings

MAIN = "Ana@home.test"
HOME, WORK = "ana@home.test", "ana@work.test"


@pytest.fixture(autouse=True)
def _clean(mongo):
    yield
    mongo.users.delete_many({"email": {"$regex": "\\.test$"}})
    mongo.email_codes.delete_many({})
    mongo.email_code_counts.delete_many({})


def _account(mongo, *proved: str, email: str = MAIN) -> str:
    days = enumerate(proved, 1)
    emails = [{"address": a, "proved_at": f"2026-12-{n:02d}T00:00:00Z"} for n, a in days]
    doc = {"email": email, "display_name": "Ana", **({"emails": emails} if emails else {})}
    return str(mongo.users.insert_one(doc).inserted_id)


def _ask(client, headers, act: str, **body):
    return client.post(f"/api/account/addresses/{act}", json=body, headers=headers)


def _refused(response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


def _prove(client, headers, outbox, address: str):
    asked = _ask(client, headers, "code", address=address)
    assert asked.status_code == 200, asked.text
    code = outbox.code
    outbox.sent.clear()
    return _ask(client, headers, "prove", ticket=asked.json()["ticket"], code=code)


def _me(client, headers) -> dict:
    return client.get("/api/account/me", headers=headers).json()


def _proved(mongo, user_id: str) -> list[str]:
    user = mongo.users.find_one({"_id": ObjectId(user_id)})
    return [one["address"] for one in user.get("emails", [])]


def _told(outbox) -> dict[str, str]:
    return {mail.to: mail.kind for mail in outbox.sent}


class TestAdding:
    def test_the_main_one_is_confirmed_and_opens_nothing(self, client, mongo, outbox):
        ana = signed_in(_account(mongo))
        before = _me(client, ana)
        assert before["sends_mail"] is True
        assert [(a["address"], a["main"], a["proved_at"]) for a in before["addresses"]] == [
            (MAIN, True, None)
        ]

        assert _prove(client, ana, outbox, MAIN).json()["address"] == HOME

        after = _me(client, ana)
        [address] = after["addresses"]
        assert (address["address"], address["main"]) == (MAIN, True)
        assert address["proved_at"] is not None
        assert address["signs_in_since"] is None
        assert after["ways_in"] == before["ways_in"] == []
        # It was the first: nobody was there to be told.
        assert outbox.sent == []

    def test_the_addresses_that_were_there_are_told_and_not_which(self, client, mongo, outbox):
        ana = signed_in(_account(mongo, HOME))
        assert _prove(client, ana, outbox, WORK).status_code == 200
        assert _told(outbox) == {HOME: "address_added"}
        assert WORK not in outbox.sent[0].text

    def test_a_second_code_for_it_answers_when_it_was_proved(self, client, mongo, outbox):
        user_id = _account(mongo)
        phone, laptop = signed_in(user_id), signed_in(user_id)
        ticket = _ask(client, laptop, "code", address=WORK).json()["ticket"]
        code = outbox.code
        first = _prove(client, phone, outbox, WORK).json()
        assert _ask(client, laptop, "prove", ticket=ticket, code=code).json() == first
        assert _proved(mongo, user_id) == [WORK]

    def test_an_old_sign_in_does_none_of_it(self, client, mongo, outbox):
        ana = _account(mongo, HOME, WORK)
        stale = signed_in(ana, timedelta(minutes=11))
        for act in ("code", "main", "remove"):
            assert _refused(_ask(client, stale, act, address=WORK)) == (403, "REAUTH_REQUIRED")
        assert _proved(mongo, ana) == [HOME, WORK]
        assert outbox.sent == []

    def test_a_code_is_for_the_sign_in_that_asked(self, client, mongo, outbox):
        user_id = _account(mongo, HOME)
        asked = _ask(client, signed_in(user_id), "code", address=WORK).json()
        other = signed_in(user_id)
        answer = _ask(client, other, "prove", ticket=asked["ticket"], code=outbox.code)
        assert _refused(answer) == (400, "CODE_EXPIRED")
        assert _proved(mongo, user_id) == [HOME]

    def test_a_sign_out_everywhere_ends_the_code(self, client, mongo, outbox):
        user_id = _account(mongo, HOME)
        ana = signed_in(user_id)
        asked = _ask(client, ana, "code", address=WORK).json()
        # Taken by another instance, so that this one's cache doesn't know of it.
        cut = datetime.now(UTC) + timedelta(seconds=5)
        mongo.users.update_one(
            {"_id": ObjectId(user_id)}, {"$set": {"sessions_valid_after": cut.isoformat()}}
        )
        answer = _ask(client, ana, "prove", ticket=asked["ticket"], code=outbox.code)
        assert _refused(answer) == (401, "INVALID_TOKEN")
        assert _proved(mongo, user_id) == [HOME]

    def test_that_another_account_has_it_is_said_to_who_reads_its_mail(self, client, mongo, outbox):
        _account(mongo, WORK, email=WORK)
        user_id = _account(mongo)
        asked = _prove(client, signed_in(user_id), outbox, WORK)
        assert _refused(asked) == (409, "ADDRESS_ON_ACCOUNT")
        assert _proved(mongo, user_id) == []

    def test_what_is_refused_sends_nothing(self, client, mongo, outbox):
        ana = signed_in(_account(mongo, HOME))
        full = signed_in(_account(mongo, *(f"a{n}@many.test" for n in range(9)), "b@many.test"))
        assert _refused(_ask(client, ana, "code", address="Ana@HOME.test")) == (
            409,
            "ADDRESS_YOURS",
        )
        assert _refused(_ask(client, ana, "code", address="a,b@home.test")) == (
            422,
            "EMAIL_INVALID",
        )
        assert _refused(_ask(client, full, "code", address=WORK)) == (409, "TOO_MANY_ADDRESSES")
        assert outbox.sent == []

    def test_without_mail_there_is_no_code_to_ask_for(self, client, mongo):
        ana = signed_in(_account(mongo))
        assert _me(client, ana)["sends_mail"] is False
        assert _refused(_ask(client, ana, "code", address=WORK)) == (409, "MAIL_OFF")

    def test_an_invented_address_is_not_shown_as_theirs(self, client, mongo):
        ana = signed_in(_account(mongo, WORK, email="0a1b2c3d@sso.invalid"))
        assert [(a["address"], a["main"]) for a in _me(client, ana)["addresses"]] == [(WORK, False)]


class TestLettingOneIn:
    """An address opens the account only once the person said so, with a code."""

    def _let_in(self, client, headers, outbox, address: str):
        asked = _ask(client, headers, "code", address=address, to_sign_in=True)
        assert asked.status_code == 200, asked.text
        code = outbox.code
        outbox.sent.clear()
        return _ask(client, headers, "sign-in", ticket=asked.json()["ticket"], code=code)

    def test_it_is_a_way_in_from_then_on_and_every_address_hears_of_it(
        self, client, mongo, email_door
    ):
        ana = signed_in(_account(mongo, HOME, WORK))
        done = self._let_in(client, ana, email_door, WORK)
        assert done.status_code == 200, done.text
        assert _told(email_door) == {HOME: "address_signs_in", WORK: "address_signs_in"}
        assert WORK not in email_door.sent[0].text
        me = _me(client, ana)
        [way] = me["ways_in"]
        assert (way["kind"], way["id"], way["signs_in"]) == ("address", WORK, True)
        # How the web app knows that they are one.
        [at_work] = [a for a in me["addresses"] if a["address"] == WORK]
        assert at_work["signs_in_since"] == way["added_at"] == done.json()["signs_in_since"]

    def test_again_moves_no_day_and_tells_nobody(self, client, mongo, email_door):
        ana = signed_in(_account(mongo, HOME))
        first = self._let_in(client, ana, email_door, HOME).json()
        assert self._let_in(client, ana, email_door, HOME).json() == first
        assert email_door.sent == []

    def test_one_whose_seven_days_are_over_opens_it_from_now(self, client, mongo, email_door):
        """Nobody has read the account since, so it is still there to look at."""
        user_id = _account(mongo, HOME)
        then, over = "2026-12-01T10:00:00+00:00", "2026-12-10T10:00:00+00:00"
        mongo.credentials.insert_one(
            {"user_id": user_id, "credential_id": "p", "created_at": "2026-12-03T10:00:00"}
        )
        going = {"at": over, "asked_by": ["2026-12-03T10:00:00+00:00"]}
        mongo.users.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": {"emails.0.signs_in_since": then, "emails.0.going": going}},
        )
        ana = signed_in(user_id)
        done = self._let_in(client, ana, email_door, HOME)
        ways = {way["id"]: way for way in _me(client, ana)["ways_in"]}
        mongo.credentials.delete_many({"user_id": user_id})
        assert ways[HOME]["added_at"] == done.json()["signs_in_since"] > over
        assert ways[HOME]["goes_at"] is None

    def test_not_in_a_sign_in_ended_elsewhere(self, client, mongo, email_door):
        """This instance may have the account in its cache for half a minute."""
        user_id = _account(mongo, HOME)
        ana = signed_in(user_id)
        asked = _ask(client, ana, "code", address=HOME, to_sign_in=True).json()
        cut = {"sessions_valid_after": datetime.now(UTC) + timedelta(seconds=2)}
        mongo.users.update_one({"_id": ObjectId(user_id)}, {"$set": cut})
        answer = _ask(client, ana, "sign-in", ticket=asked["ticket"], code=email_door.code)
        assert _refused(answer) == (401, "INVALID_TOKEN")

    def test_it_comes_off_the_account_only_once_it_stopped(self, client, mongo, email_door):
        user_id = _account(mongo, HOME, WORK)
        ana = signed_in(user_id)
        self._let_in(client, ana, email_door, WORK)
        assert _refused(_ask(client, ana, "remove", address=WORK)) == (409, "ADDRESS_OPENS_ACCOUNT")
        assert _proved(mongo, user_id) == [HOME, WORK]

    def test_what_is_refused_sends_nothing(self, client, mongo, email_door, monkeypatch):
        user_id = _account(mongo, HOME)
        ana, stale = signed_in(user_id), signed_in(user_id, timedelta(minutes=11))
        wanted = {"address": HOME, "to_sign_in": True}
        assert _refused(_ask(client, stale, "code", **wanted)) == (403, "REAUTH_REQUIRED")
        not_theirs = _ask(client, ana, "code", address=WORK, to_sign_in=True)
        assert _refused(not_theirs) == (404, "ADDRESS_NOT_FOUND")
        monkeypatch.setattr(settings, "email_sign_in", False)
        assert _refused(_ask(client, ana, "code", **wanted)) == (409, "EMAIL_SIGN_IN_OFF")
        assert email_door.sent == []

    def test_a_code_that_adds_one_does_not_let_it_in(self, client, mongo, email_door):
        ana = signed_in(_account(mongo, HOME))
        ticket = _ask(client, ana, "code", address=WORK).json()["ticket"]
        answer = _ask(client, ana, "sign-in", ticket=ticket, code=email_door.code)
        assert _refused(answer) == (400, "CODE_EXPIRED")
        assert _me(client, ana)["ways_in"] == []


class TestTheMainOne:
    def test_changes_to_a_proved_one_and_every_address_is_told(self, client, mongo, outbox):
        user_id = _account(mongo, HOME, WORK)
        ana = signed_in(user_id)
        changed = _ask(client, ana, "main", address=WORK)
        assert changed.status_code == 200, changed.text
        assert changed.json()["email"] == WORK
        assert _told(outbox) == {HOME: "main_address", WORK: "main_address"}
        assert [(a["address"], a["main"]) for a in _me(client, ana)["addresses"]] == [
            (WORK, True),
            (HOME, False),
        ]
        # Again changes nothing, so nobody is told.
        assert _ask(client, ana, "main", address=WORK).status_code == 200
        assert len(outbox.sent) == 2

    def test_is_never_one_that_was_only_typed(self, client, mongo, outbox):
        user_id = _account(mongo, WORK)
        answer = _ask(client, signed_in(user_id), "main", address="ceo@work.test")
        assert _refused(answer) == (404, "ADDRESS_NOT_FOUND")
        assert mongo.users.find_one({"_id": ObjectId(user_id)})["email"] == MAIN


class TestRemoving:
    def test_the_address_and_the_others_are_told(self, client, mongo, outbox):
        user_id = _account(mongo, HOME, WORK)
        assert _ask(client, signed_in(user_id), "remove", address=WORK).status_code == 204
        assert _proved(mongo, user_id) == [HOME]
        assert _told(outbox) == {WORK: "address_taken_off", HOME: "address_removed"}
        assert all(WORK not in mail.text and HOME not in mail.text for mail in outbox.sent)

    def test_one_only_typed_is_not_written_to(self, client, mongo, outbox):
        ana = signed_in(_account(mongo, WORK))
        assert _ask(client, ana, "remove", address=WORK).status_code == 204
        assert _told(outbox) == {WORK: "address_taken_off"}

    def test_the_main_one_and_a_door_stay(self, client, mongo, outbox):
        user_id = _account(mongo, HOME, WORK)
        mongo.users.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": {"emails.1.signs_in_since": "2026-12-05T00:00:00Z"}},
        )
        ana = signed_in(user_id)
        assert _refused(_ask(client, ana, "remove", address=MAIN)) == (409, "MAIN_ADDRESS")
        assert _refused(_ask(client, ana, "remove", address=WORK)) == (
            409,
            "ADDRESS_OPENS_ACCOUNT",
        )
        assert _proved(mongo, user_id) == [HOME, WORK]
        assert outbox.sent == []

    def test_is_done_when_no_mail_goes_out(self, client, mongo, outbox):
        user_id = _account(mongo, HOME, WORK)
        outbox.down = True
        assert _ask(client, signed_in(user_id), "remove", address=WORK).status_code == 204
        assert _proved(mongo, user_id) == [HOME]


class TestManyChanges:
    def test_the_last_mail_of_the_day_says_so(self, client, mongo, outbox, monkeypatch):
        monkeypatch.setattr(notices, "A_DAY_ON_AN_ACCOUNT", 2)
        ana = signed_in(_account(mongo, HOME, WORK))
        for address in (WORK, HOME, WORK):
            assert _ask(client, ana, "main", address=address).status_code == 200
        assert ["Anything more that changes" in mail.text for mail in outbox.sent] == [
            False,
            False,
            True,
            True,
        ]

    def test_an_address_taken_off_is_told_however_much_was(
        self, client, mongo, outbox, monkeypatch
    ):
        monkeypatch.setattr(notices, "A_DAY_ON_AN_ACCOUNT", 1)
        ana = signed_in(_account(mongo, HOME, WORK))
        assert _ask(client, ana, "main", address=WORK).status_code == 200
        outbox.sent.clear()
        assert _ask(client, ana, "remove", address=HOME).status_code == 204
        assert _told(outbox) == {HOME: "address_taken_off"}

    def test_the_days_mails_have_a_ceiling_apart_from_the_codes(
        self, client, mongo, outbox, monkeypatch
    ):
        monkeypatch.setattr(notices, "A_DAY", 3)
        ana = signed_in(_account(mongo, HOME, WORK))
        for address in (WORK, HOME, WORK):
            assert _ask(client, ana, "main", address=address).status_code == 200
        assert len(outbox.sent) == 3
        # None of them used up any of the day's codes ("all").
        kinds = {row["_id"].split(":")[1] for row in mongo.email_code_counts.find()}
        assert kinds == {"account", "notices"}


class TestAtTheSameMoment:
    """Against the store, since what holds is each change being one write."""

    @pytest.fixture(autouse=True)
    async def _store(self, mongo):
        client = AsyncMongoClient(os.environ["DB_DSN"])
        self.addresses = MongoAddresses(client[os.environ["DB_NAME"]])
        yield
        await client.close()

    def _add(self, user_id: str, address: str):
        return self.addresses.add(
            user_id, ProvedAddress(address=address, proved_at=datetime.now(UTC))
        )

    async def test_one_account_gets_an_address(self, mongo):
        users = [_account(mongo, email=f"p{n}@many.test") for n in range(8)]
        came = await asyncio.gather(*(self._add(one, WORK) for one in users))
        assert sorted(came) == ["added", *["another_accounts"] * 7]

    async def test_an_account_has_it_once(self, mongo):
        user_id = _account(mongo)
        came = await asyncio.gather(*(self._add(user_id, WORK) for _ in range(8)))
        assert sorted(came) == ["added", *["there"] * 7]
        assert _proved(mongo, user_id) == [WORK]

    async def test_no_more_than_there_is_room_for(self, mongo):
        user_id = _account(mongo, *(f"a{n}@many.test" for n in range(9)))
        came = await asyncio.gather(*(self._add(user_id, f"b{n}@many.test") for n in range(5)))
        assert sorted(came) == ["added", *["full"] * 4]

    async def test_the_main_one_is_always_there(self, mongo):
        for _ in range(20):
            user_id = _account(mongo, HOME, WORK)
            await asyncio.gather(
                self.addresses.make_main(user_id, WORK), self.addresses.remove(user_id, WORK)
            )
            main = mongo.users.find_one({"_id": ObjectId(user_id)})["email"].lower()
            assert main in _proved(mongo, user_id)
            mongo.users.delete_one({"_id": ObjectId(user_id)})
