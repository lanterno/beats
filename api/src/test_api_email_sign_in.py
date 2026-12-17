"""Signing in by a code sent by email (docs/account-controls.md § Signing in by email):
what the code comes to, and what somebody answers whose address is on no account. An
address let in from Settings, and what one confirms, are `test_api_own_addresses.py`'s
and `test_api_ways_in.py`'s; the codes themselves `test_email_codes.py`'s.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId

from api_helpers import arriving_from, signed_in
from beats import platform_controls
from beats.auth.signup_networks import key_for
from beats.settings import settings

ANA = "ana@mail.test"


@pytest.fixture(autouse=True)
def _clean(mongo, email_door):
    yield
    mongo.users.delete_many({"email": {"$regex": "\\.test$"}})
    for name in (
        "email_codes",
        "email_code_counts",
        "second_factors",
        "second_factor_tickets",
        "signup_network_counts",
        "platform_controls",
    ):
        mongo[name].delete_many({})
    platform_controls.clear()


def _days_ago(days: float) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).isoformat()


def _account(mongo, *, opens: bool | None = None, email: str = ANA, **fields) -> str:
    """Made with `email`: only typed, or proved, and then whether it opens it."""
    if opens is not None:
        proved = {"address": email.lower(), "proved_at": _days_ago(30)}
        fields["emails"] = [proved | ({"signs_in_since": _days_ago(30)} if opens else {})]
    return str(mongo.users.insert_one({"email": email, **fields}).inserted_id)


def _post(client, path: str, headers=None, **body):
    return client.post(f"/api/{path}", json=body, headers=headers or {})


def _asked(client, outbox, address: str = ANA) -> dict[str, str]:
    """A code asked for, and what the browser then sends back."""
    asked = _post(client, "auth/email/start", address=address)
    assert asked.status_code == 200, asked.text
    return {"ticket": asked.json()["ticket"], "code": outbox.code}


def _verify(client, outbox, address: str = ANA):
    return _post(client, "auth/email/verify", **_asked(client, outbox, address))


def _question(client, outbox, address: str = ANA) -> dict[str, str]:
    """The ticket of somebody who is asked what they want."""
    asked = _asked(client, outbox, address)
    answer = _post(client, "auth/email/verify", **asked)
    assert answer.json()["first_time"] is not None, answer.text
    outbox.sent.clear()
    return {"ticket": asked["ticket"]}


def _refused(response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


def _me(client, token: str) -> dict:
    return client.get("/api/account/me", headers={"Authorization": f"Bearer {token}"}).json()


def _accounts(mongo, address: str = ANA) -> list[dict]:
    return list(mongo.users.find({"emails.address": address}))


class TestAsking:
    def test_the_answer_says_nothing_of_the_address(self, client, mongo, email_door):
        _account(mongo, opens=True, email="opens@mail.test")
        _account(mongo, opens=False, email="proved@mail.test")
        _account(mongo, email="typed@mail.test")
        _account(mongo, opens=True, email="suspended@mail.test", suspended_at=_days_ago(1))
        answers = []
        for who in ("opens", "proved", "typed", "suspended", "nobody"):
            address = f"{who}@mail.test"
            with arriving_from(client, f"198.51.100.{len(answers)}"):
                asked = _post(client, "auth/email/start", address=address)
            mail = email_door.sent[-1]
            assert mail.to == address
            said = mail.text.replace(email_door.code, "")
            answers.append((asked.status_code, set(asked.json()), mail.subject, said))
        assert [answer == answers[0] for answer in answers] == [True] * 5
        # It may be a sign-up, and isn't counted as one before it is.
        assert mongo.signup_network_counts.count_documents({}) == 0

    def test_an_address_is_kept_as_one(self, client, mongo, email_door):
        """As a phone fills it in, with a space after it."""
        _post(client, "auth/email/create", **_question(client, email_door, " Ana@mail.test "))
        assert _accounts(mongo)[0]["email"] == "Ana@mail.test"
        too_long = f"{'a' * 60}@{'b' * 60}.{'c' * 60}.{'d' * 60}.{'e' * 60}.test"
        refused = _post(client, "auth/email/start", address=too_long)
        assert _refused(refused) == (422, "EMAIL_INVALID")

    def test_where_the_door_is_closed_it_says_so(self, client, mongo, email_door, monkeypatch):
        _account(mongo, opens=True)
        asked = _asked(client, email_door)
        assert client.get("/api/auth/email").json() == {"offered": True}
        monkeypatch.setattr(settings, "email_sign_in", False)
        assert client.get("/api/auth/email").json() == {"offered": False}
        closed = (409, "EMAIL_SIGN_IN_OFF")
        assert _refused(_post(client, "auth/email/start", address=ANA)) == closed
        assert _refused(_post(client, "auth/email/verify", **asked)) == closed

    def test_a_removal_is_called_off_where_the_codes_are_spent(
        self, client, mongo, email_door, monkeypatch
    ):
        """Its person would have to sign in to keep it, and anybody can spend them."""
        user_id = _account(mongo, opens=True)
        asker = _accounts(mongo)[0]["emails"][0]["signs_in_since"]
        at = (datetime.now(UTC) + timedelta(days=3)).isoformat()
        going = {"at": at, "asked_by": [asker]}
        mongo.users.update_one({"_id": ObjectId(user_id)}, {"$set": {"emails.0.going": going}})
        monkeypatch.setattr("beats.auth.email_codes.A_DAY_TO_A_MAILBOX", 1)
        _asked(client, email_door)
        email_door.takes = 0.2
        spent = (409, "CODES_SPENT")
        for _ in range(2):
            assert _refused(_post(client, "auth/email/start", address=ANA)) == spent
        # The answer didn't wait for the mail: how long it took would say who was to stop.
        assert len(email_door.sent) == 1
        assert "going" not in _accounts(mongo)[0]["emails"][0]
        assert email_door.kinds(2) == ["sign_in", "way_in_kept_spent"]

    def test_nobody_is_told_where_it_was_to_stay_already(
        self, client, mongo, email_door, monkeypatch
    ):
        """What asked for it to stop is off the account, so it wasn't to stop any more."""
        user_id = _account(mongo, opens=True)
        at = (datetime.now(UTC) + timedelta(days=3)).isoformat()
        going = {"at": at, "asked_by": [_days_ago(2)]}
        mongo.users.update_one({"_id": ObjectId(user_id)}, {"$set": {"emails.0.going": going}})
        monkeypatch.setattr("beats.auth.email_codes.A_DAY_TO_A_MAILBOX", 1)
        _asked(client, email_door)
        assert _refused(_post(client, "auth/email/start", address=ANA)) == (409, "CODES_SPENT")
        assert "going" not in _accounts(mongo)[0]["emails"][0]
        time.sleep(0.2)  # It would go out after the answer.
        assert email_door.kinds(1) == ["sign_in"]

    @pytest.mark.parametrize(("days", "at_once"), [(6, True), (8, False)])
    def test_an_apps_first_week_begins_again_where_the_codes_are_spent(
        self, client, mongo, email_door, monkeypatch, days, at_once
    ):
        """In it the address turns off at once an app that a stranger turned on. One that
        is past it stays so, whoever spends them."""
        user_id = _account(mongo, opens=True)
        app = {"added_at": _days_ago(days), "secret": "sealed", "last_step": 0, "recovery": []}
        mongo.second_factors.insert_one({"user_id": user_id, **app})
        with monkeypatch.context() as spent:
            spent.setattr("beats.auth.email_codes.A_DAY_TO_A_MAILBOX", 1)
            _asked(client, email_door)
            refused = _post(client, "auth/email/start", address=ANA)
            assert _refused(refused) == (409, "CODES_SPENT")
        # Two days later.
        the_app = mongo.second_factors.find_one({"user_id": user_id})
        moments = {name: the_app[name] for name in ("added_at", "new_until") if name in the_app}
        for name, at in moments.items():
            moments[name] = (datetime.fromisoformat(at) - timedelta(days=2)).isoformat()
        mongo.second_factors.update_one({"user_id": user_id}, {"$set": moments})

        step = _verify(client, email_door).json()["second_factor"]
        assert step["goes_now"] is at_once
        off = _post(client, "auth/second-factor/turn-off", ticket=step["ticket"])
        assert off.status_code == 200, off.text
        assert (off.json()["goes_at"] is None) is at_once


class TestAnAddressThatOpensAnAccount:
    def test_signs_in_once(self, client, mongo, email_door):
        _account(mongo, opens=True)
        asked = _asked(client, email_door)
        done = _post(client, "auth/email/verify", **asked)
        assert done.status_code == 200, done.text
        assert _me(client, done.json()["token"])["email"] == ANA
        again = _post(client, "auth/email/verify", **asked)
        assert _refused(again) == (400, "CODE_EXPIRED")

    def test_two_at_once_get_one_session(self, client, mongo, email_door):
        _account(mongo, opens=True)
        asked = _asked(client, email_door)
        with ThreadPoolExecutor(2) as pool:
            answers = list(
                pool.map(lambda _: _post(client, "auth/email/verify", **asked), range(2))
            )
        assert sorted(answer.status_code for answer in answers) == [200, 400]

    def test_with_the_app_on_a_code_from_it_is_left(self, client, mongo, email_door):
        user_id = _account(mongo, opens=True)
        app = {"added_at": _days_ago(9), "secret": "sealed", "last_step": 0, "recovery": []}
        mongo.second_factors.insert_one({"user_id": user_id, **app})
        answer = _verify(client, email_door).json()
        assert answer["token"] is None
        # Older than the app, which is a week old: it doesn't turn it off at once.
        assert answer["second_factor"]["goes_now"] is False

    def test_once_its_seven_days_are_over_it_opens_nothing(self, client, mongo, email_door):
        user_id = _account(mongo, opens=True)
        passkey = {"user_id": user_id, "credential_id": "p", "created_at": "2026-12-01T10:00:00"}
        mongo.credentials.insert_one(passkey)
        going = {"at": _days_ago(0), "asked_by": ["2026-12-01T10:00:00+00:00"]}
        mongo.users.update_one({"_id": ObjectId(user_id)}, {"$set": {"emails.0.going": going}})
        assert _refused(_verify(client, email_door)) == (409, "ADDRESS_NO_SIGN_IN")
        mongo.credentials.delete_many({"user_id": user_id})

    def test_one_only_confirmed_opens_nothing(self, client, mongo, email_door):
        _account(mongo, opens=False)
        assert _refused(_verify(client, email_door)) == (409, "ADDRESS_NO_SIGN_IN")

    def test_whatever_else_opens_that_account(self, client, mongo, email_door):
        user_id = _account(mongo, opens=True, email="opens@mail.test")
        proved = {"address": ANA, "proved_at": _days_ago(30)}
        mongo.users.update_one({"_id": ObjectId(user_id)}, {"$push": {"emails": proved}})
        assert _refused(_verify(client, email_door)) == (409, "ADDRESS_NO_SIGN_IN")

    def test_a_suspended_account_stays_shut(self, client, mongo, email_door):
        _account(mongo, opens=True, suspended_at=_days_ago(1))
        assert _refused(_verify(client, email_door)) == (403, "ACCOUNT_SUSPENDED")

    def test_a_sign_out_everywhere_ends_the_codes_asked_for(self, client, mongo, email_door):
        user_id = _account(mongo, opens=True)
        asked = _asked(client, email_door)
        cut = {"sessions_valid_after": datetime.now(UTC).isoformat()}
        mongo.users.update_one({"_id": ObjectId(user_id)}, {"$set": cut})
        assert _refused(_post(client, "auth/email/verify", **asked)) == (400, "CODE_EXPIRED")


class TestAnAddressNobodyHas:
    def test_is_asked_and_nothing_is_made(self, client, mongo, email_door):
        asked = _asked(client, email_door)
        for _ in range(2):  # The first answer may have got lost.
            answer = _post(client, "auth/email/verify", **asked).json()
            assert answer["first_time"] == {"closed": None, "unconfirmed": False}
            assert answer["token"] is None
        assert mongo.users.count_documents({"email": ANA}) == 0

    def test_an_account_is_made_that_it_opens(self, client, mongo, email_door):
        made = _post(client, "auth/email/create", **_question(client, email_door, "Ana@mail.test"))
        assert made.status_code == 200, made.text
        me = _me(client, made.json()["token"])
        assert me["email"] == "Ana@mail.test"
        [way], [address] = me["ways_in"], me["addresses"]
        assert (way["kind"], way["id"], way["only"]) == ("address", ANA, True)
        assert address["proved_at"] == address["signs_in_since"] == way["added_at"]
        # Whoever else reads it is told: the code may have been talked out of them.
        assert [(m.to, m.kind) for m in email_door.sent] == [(ANA, "address_opens_account")]
        assert _verify(client, email_door).json()["token"]

    def test_two_at_once_make_one_and_sign_in_once(self, client, mongo, email_door):
        ticket = _question(client, email_door)
        with ThreadPoolExecutor(2) as pool:
            answers = list(
                pool.map(lambda _: _post(client, "auth/email/create", **ticket), range(2))
            )
        assert sorted(a.status_code for a in answers) == [200, 400]
        assert len(_accounts(mongo)) == 1

    def test_the_code_that_found_nobody_never_signs_in(self, client, mongo, email_door):
        """Somebody who talked it out of the person has its ticket too, and waits for
        them to make an account with a code of their own."""
        asked = _asked(client, email_door)
        assert _post(client, "auth/email/verify", **asked).json()["first_time"]
        mine = _question(client, email_door)
        assert _post(client, "auth/email/create", **mine).status_code == 200
        assert _refused(_post(client, "auth/email/verify", **asked)) == (400, "CODE_EXPIRED")
        taken = _post(client, "auth/email/create", ticket=asked["ticket"])
        assert _refused(taken) == (400, "SIGN_UP_OVER")

    @pytest.mark.parametrize("typed", ["Ana@mail.test", "ana@mail.test"])
    def test_one_an_account_was_made_with_is_said_to_its_holder(
        self, client, mongo, email_door, typed
    ):
        """Else they'd make a second, and the first could never confirm its address."""
        _account(mongo, email="Ana@mail.test", last_seen_on="2026-12-14")
        answer = _verify(client, email_door, typed).json()
        assert (answer["first_time"]["unconfirmed"], answer["token"]) == (True, None)

    def test_but_not_a_sign_up_left_undone(self, client, mongo, email_door):
        _account(mongo)
        assert _verify(client, email_door).json()["first_time"]["unconfirmed"] is False

    def test_none_is_made_while_sign_ups_are_paused(self, client, mongo, email_door):
        before = _question(client, email_door)
        until = (datetime.now(UTC) + timedelta(minutes=30)).isoformat()
        pause = {"name": "signups", "value": None, "network": None, "until": until}
        mongo.platform_controls.insert_one(pause | {"reason": "test"})
        platform_controls.clear()
        assert _verify(client, email_door).json()["first_time"]["closed"] == "paused"
        assert _refused(_post(client, "auth/email/create", **before)) == (409, "SIGNUPS_PAUSED")
        assert _accounts(mongo) == []

    def test_nor_one_that_could_never_be_entered(self, client, mongo, email_door, monkeypatch):
        ticket = _question(client, email_door)
        monkeypatch.setattr(settings, "email_sign_in", False)
        assert _refused(_post(client, "auth/email/create", **ticket)) == (409, "EMAIL_SIGN_IN_OFF")
        assert _accounts(mongo) == []

    def test_it_is_counted_as_a_sign_up_of_its_network(self, client, mongo, email_door):
        with arriving_from(client, "203.0.113.9"):
            ticket = _question(client, email_door)
            assert _post(client, "auth/email/create", **ticket).status_code == 200
        [counted] = mongo.signup_network_counts.find({"key": key_for("203.0.113.9")})
        assert (counted["started"], counted["completed"]) == (1, 1)


class TestClaiming:
    """The same address, let open an account they had."""

    def test_it_is_proved_and_let_in_by_one_press(self, client, mongo, email_door):
        user_id = _account(mongo, opens=False, email="ana@home.test")
        ana, ticket = signed_in(user_id), _question(client, email_door)
        done = _post(client, "account/addresses/claim", ana, **ticket)
        assert done.status_code == 200, done.text
        assert done.json()["proved_at"] == done.json()["signs_in_since"]
        told = [(mail.to, mail.kind) for mail in email_door.sent]
        assert told == [("ana@home.test", "address_signs_in"), (ANA, "address_opens_account")]
        # The answer may have got lost.
        assert _post(client, "account/addresses/claim", ana, **ticket).json() == done.json()
        assert len(email_door.sent) == 2
        assert _me(client, _verify(client, email_door).json()["token"])["email"] == "ana@home.test"

    def test_one_confirmed_there_meanwhile_is_let_in(self, client, mongo, email_door):
        ticket = _question(client, email_door)
        ana = signed_in(_account(mongo, opens=False))
        done = _post(client, "account/addresses/claim", ana, **ticket).json()
        assert done["proved_at"] < done["signs_in_since"]

    def test_what_is_refused(self, client, mongo, email_door):
        user_id = _account(mongo, opens=False, email="ana@home.test")
        ana, stale = signed_in(user_id), signed_in(user_id, timedelta(minutes=11))
        ticket = _question(client, email_door)
        claim = "account/addresses/claim"
        assert _refused(_post(client, claim, stale, **ticket)) == (403, "REAUTH_REQUIRED")
        assert _refused(_post(client, claim, ana, ticket="x")) == (400, "SIGN_UP_OVER")
        assert _post(client, "auth/email/create", **ticket).status_code == 200
        assert _refused(_post(client, claim, ana, **ticket))[1] in (
            "ADDRESS_ON_ACCOUNT",
            "SIGN_UP_OVER",
        )


class TestOneCodeForOneThing:
    """A ticket of one door at another: each shows that somebody reads the address, and
    what they were told it was for is all that it may do."""

    def test_at_the_doors_of_a_sign_up_and_of_a_sign_in(self, client, email_door):
        signing_up = _post(
            client, "auth/register/start", email=ANA, display_name="Ana", can_confirm=True
        ).json()
        sign_up = {"ticket": signing_up["ticket"], "code": email_door.code}
        assert _refused(_post(client, "auth/email/verify", **sign_up)) == (400, "CODE_EXPIRED")
        confirmed = _post(client, "auth/register/code", **sign_up)
        assert confirmed.status_code == 200, confirmed.text
        as_mine = _post(client, "auth/email/create", ticket=sign_up["ticket"])
        assert _refused(as_mine) == (400, "SIGN_UP_OVER")

        sign_in = _question(client, email_door)
        passkey = _post(client, "auth/register/options", **sign_in)
        assert _refused(passkey) == (400, "CODE_EXPIRED")

    def test_and_behind_a_session(self, client, mongo, email_door):
        ana = signed_in(_account(mongo, opens=True))
        sign_in = _asked(client, email_door)
        confirm = _post(client, "account/reauth/email", ana, address=ANA).json()
        confirm = {"ticket": confirm["ticket"], "code": email_door.code}
        expired = (400, "CODE_EXPIRED")
        assert _refused(_post(client, "auth/email/verify", **confirm)) == expired
        for path in ("reauth/email/verify", "addresses/prove", "addresses/sign-in"):
            assert _refused(_post(client, f"account/{path}", ana, **sign_in)) == expired
        for path in ("addresses/prove", "addresses/sign-in"):
            assert _refused(_post(client, f"account/{path}", ana, **confirm)) == expired
