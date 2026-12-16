"""Signing up where mail is sent: a code shows that the address is theirs, and only
then is it said whose it is, or an account made. Where no mail is sent, and what a
passkey ceremony lets through, is `test_api_passkeys.py`'s.
"""

import logging
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId

from api_helpers import arriving_from
from beats import platform_controls
from beats.api.mail import get_mail
from beats.api.routers.auth import limiter
from beats.auth_fakes import Outbox
from beats.soft_passkey import SoftPasskey

ANA = "Ana@codes.test"
PROVED = [{"address": "ana@codes.test", "proved_at": "2026-12-01T00:00:00Z"}]


@pytest.fixture
def outbox(client):
    box = Outbox()
    client.app.dependency_overrides[get_mail] = lambda: box
    yield box
    del client.app.dependency_overrides[get_mail]


@pytest.fixture(autouse=True)
def _clean(mongo):
    yield
    mongo.users.delete_many({"email": {"$regex": "@codes.test$", "$options": "i"}})
    for name in ("credentials", "email_codes", "email_code_counts", "webauthn_challenges"):
        mongo[name].delete_many({})


def _start(client, email: str = ANA, can_confirm: bool = True):
    body = {"email": email, "display_name": "Ana", "can_confirm": can_confirm}
    return client.post("/api/auth/register/start", json=body)


def _ticket(client, email: str = ANA) -> str:
    started = _start(client, email)
    assert started.status_code == 200, started.text
    return started.json()["ticket"]


def _confirm(client, ticket: str, code: str):
    return client.post("/api/auth/register/code", json={"ticket": ticket, "code": code})


def _confirmed(client, outbox):
    """A sign-up whose code was right, and its options."""
    ticket = _ticket(client)
    assert _confirm(client, ticket, outbox.code).json() == {"confirmed": True}
    return _again(client, ticket)


def _again(client, ticket: str):
    return client.post("/api/auth/register/options", json={"ticket": ticket})


def _finish(client, response, passkey: SoftPasskey | None = None):
    assert response.status_code == 200, response.text
    answer = (passkey or SoftPasskey()).create(response.json()["options"])
    return client.post("/api/auth/register/verify", json={"credential": answer})


def _account(mongo, **fields) -> str:
    return str(mongo.users.insert_one({"email": "ana@codes.test", **fields}).inserted_id)


@contextmanager
def _sign_ups_paused(mongo):
    until = datetime.now(UTC) + timedelta(hours=1)
    mongo.platform_controls.insert_one({"name": "signups", "until": until, "reason": "wave"})
    platform_controls.clear()
    try:
        yield
    finally:
        mongo.platform_controls.delete_many({})
        platform_controls.clear()


def _refused(response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


class TestASignUp:
    def test_makes_the_account_with_the_address_proved(self, client, mongo, outbox):
        confirmed = _confirmed(client, outbox)
        assert outbox.sent[-1].to == "ana@codes.test"
        assert mongo.users.count_documents({"email": ANA}) == 0
        assert mongo.credentials.count_documents({}) == 0

        done = _finish(client, confirmed)
        assert done.status_code == 200, done.text
        user = mongo.users.find_one({"email": ANA})
        assert str(user["_id"]) == confirmed.json()["user_id"]
        assert user["display_name"] == "Ana"
        assert [one["address"] for one in user["emails"]] == ["ana@codes.test"]
        # Reading the mailbox opens nothing.
        assert "signs_in_since" not in user["emails"][0]
        me = client.get(
            "/api/account/me", headers={"Authorization": f"Bearer {done.json()['token']}"}
        )
        assert me.json()["email"] == ANA

    def test_goes_nowhere_without_the_code(self, client, outbox):
        ticket = _ticket(client)
        wrong = f"{(int(outbox.code.replace(' ', '')) + 1) % 10**8:08d}"
        assert _refused(_confirm(client, ticket, wrong)) == (400, "CODE_WRONG")
        assert _refused(_again(client, ticket)) == (400, "CODE_EXPIRED")
        assert _refused(_confirm(client, "no-ticket", outbox.code)) == (400, "CODE_EXPIRED")

    def test_says_the_same_whoever_has_the_address(self, client, mongo, outbox):
        """Who has an account here is for nobody to ask."""
        answers = [_start(client)]
        _account(mongo, emails=PROVED)
        answers.append(_start(client))
        mongo.users.update_one({"emails.address": "ana@codes.test"}, {"$set": {"suspended_at": 1}})
        answers.append(_start(client))
        assert {answer.status_code for answer in answers} == {200}
        assert len({frozenset(answer.json()) for answer in answers}) == 1
        assert [mail.text[:60] for mail in outbox.sent] == [outbox.sent[0].text[:60]] * 3

    def test_beside_an_account_that_never_proved_the_address(self, client, mongo, outbox):
        """Whoever typed it there may have typed somebody else's."""
        old = _account(mongo, last_seen_on="2026-12-14")
        confirmed = _confirmed(client, outbox)
        assert confirmed.json()["user_id"] != old
        assert _finish(client, confirmed).status_code == 200
        assert "emails" not in mongo.users.find_one({"_id": ObjectId(old)})
        assert mongo.credentials.count_documents({"user_id": old}) == 0

    def test_not_for_an_address_somebody_proved(self, client, mongo, outbox):
        _account(mongo, emails=PROVED)
        refused = _confirm(client, _ticket(client), outbox.code)
        assert _refused(refused) == (409, "ADDRESS_ON_ACCOUNT")

    def test_nor_for_one_proved_before_the_passkey_was_made(self, client, mongo, outbox):
        confirmed = _confirmed(client, outbox)
        _account(mongo, emails=PROVED)
        assert _refused(_finish(client, confirmed)) == (409, "ADDRESS_ON_ACCOUNT")
        assert mongo.credentials.count_documents({}) == 0

    def test_once_though_two_passkeys_were_asked_for(self, client, mongo, outbox):
        """Both options name one account, so the device has put the later passkey in
        the place of the first: it has to open the account, whichever came first."""
        ticket = _ticket(client)
        _confirm(client, ticket, outbox.code)
        first, second = _again(client, ticket), _again(client, ticket)
        assert first.json()["user_id"] == second.json()["user_id"]
        assert _finish(client, first).status_code == 200

        kept = SoftPasskey()
        # It makes no account, so a pause on those is nothing to it.
        with _sign_ups_paused(mongo):
            assert _refused(_finish(client, second, kept)) == (409, "SIGN_UP_DONE")
        options = client.get("/api/auth/login/options").json()["options"]
        back = client.post("/api/auth/login/verify", json={"credential": kept.sign(options)})
        assert back.status_code == 200, back.text
        assert mongo.users.count_documents({"email": ANA}) == 1

    def test_hands_out_no_options_once_the_account_is_there(self, client, outbox):
        """A passkey made with them would take the place of the one that opens it."""
        ticket = _ticket(client)
        _confirm(client, ticket, outbox.code)
        assert _finish(client, _again(client, ticket)).status_code == 200
        assert _refused(_again(client, ticket)) == (409, "SIGN_UP_DONE")
        assert _refused(_confirm(client, ticket, outbox.code)) == (409, "SIGN_UP_DONE")

    def test_can_go_on_from_a_try_that_broke_off(self, client, mongo, outbox):
        """Its passkey was kept and its account not made. The device that has it must
        be let make another."""
        ticket = _ticket(client)
        _confirm(client, ticket, outbox.code)
        left = SoftPasskey().stored_for(_again(client, ticket).json()["user_id"])
        mongo.credentials.insert_one(left)
        again = _again(client, ticket)
        assert again.json()["options"]["excludeCredentials"] == []
        assert _finish(client, again).status_code == 200

    def test_by_an_older_web_app_sends_nothing(self, client, mongo, outbox):
        assert _refused(_start(client, can_confirm=False)) == (409, "EMAIL_CODE_REQUIRED")
        assert outbox.sent == []

    @pytest.mark.parametrize(
        "typed", ["a,b@codes.test", " ana@codes.test", " " * 300 + "ana@codes.test"]
    )
    def test_sends_nothing_to_what_is_no_one_address(self, client, outbox, typed):
        assert _refused(_start(client, typed)) == (422, "EMAIL_INVALID")
        assert outbox.sent == []

    def test_sends_nothing_while_sign_ups_are_paused(self, client, mongo, outbox):
        with _sign_ups_paused(mongo):
            assert _refused(_start(client)) == (409, "SIGNUPS_PAUSED")
        assert outbox.sent == []

    def test_says_when_the_mail_did_not_go(self, client, mongo, outbox):
        outbox.down = True
        assert _refused(_start(client)) == (409, "MAIL_FAILED")
        assert mongo.email_codes.count_documents({}) == 0

    def test_says_when_there_are_no_more_today(self, client, mongo, outbox):
        for _ in range(10):
            limiter.reset()
            _ticket(client)
        limiter.reset()
        assert _refused(_start(client)) == (409, "CODES_SPENT")
        assert len(outbox.sent) == 10

    def test_is_one_for_its_network_however_many_codes(self, client, mongo, outbox):
        mongo.signup_network_counts.delete_many({})
        with arriving_from(client, "203.0.113.7"):
            outbox.down = True
            assert _start(client).status_code == 409
            outbox.down = False
            for _ in range(3):
                _ticket(client)
        assert sum(doc["started"] for doc in mongo.signup_network_counts.find()) == 1

    def test_is_in_no_log(self, client, outbox, caplog):
        with caplog.at_level(logging.INFO):
            ticket = _ticket(client)
            _confirm(client, ticket, "1111 1111")
            _confirm(client, ticket, outbox.code)
            assert _finish(client, _again(client, ticket)).status_code == 200
        digits = outbox.code.replace(" ", "")
        for secret in (ANA, ANA.lower(), ticket, digits, outbox.code):
            assert secret not in caplog.text


class TestWithoutMail:
    def test_an_address_somebody_proved_is_taken(self, client, mongo):
        """However it is spelled on their account, or on this sign-up."""
        _account(mongo, email="other@codes.test", emails=PROVED)
        assert _start(client).status_code == 409

    def test_a_long_name_is_cut(self, client, mongo):
        body = {"email": ANA, "display_name": "n" * 101}
        started = client.post("/api/auth/register/start", json=body)
        assert _finish(client, started).status_code == 200
        assert mongo.users.find_one({"email": ANA})["display_name"] == "n" * 100

    def test_a_web_app_that_knows_codes_gets_options(self, client):
        started = _start(client)
        assert "options" in started.json()
        assert _finish(client, started).status_code == 200

    def test_a_sign_up_begun_before_mail_came_on_is_finished(self, client, mongo):
        started = _start(client)
        box = Outbox()
        client.app.dependency_overrides[get_mail] = lambda: box
        try:
            assert _finish(client, started).status_code == 200
        finally:
            del client.app.dependency_overrides[get_mail]
        assert mongo.users.find_one({"email": ANA})["emails"] == []
