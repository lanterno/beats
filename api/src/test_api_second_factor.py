"""The authenticator app over HTTP, with a provider that really answers
(`fake_idp.py`), passkeys that really sign (`soft_passkey.py`) and real codes: what
is asked for at a sign-in, what confirms it's you, and who turns it off
(docs/account-controls.md § The authenticator app)."""

import ast
import asyncio
import base64
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pyotp
import pytest
from bson import ObjectId
from pymongo import AsyncMongoClient

from api_helpers import signed_in
from beats.auth import account_access
from beats.auth.oidc import OIDCRegistry
from beats.auth.second_factor import A_DAY_SIGNING_IN, TRIES, WRONG_TOLD
from beats.domain.accounts import AccountService
from beats.infrastructure.repositories import MongoUserRepository
from beats.infrastructure.ways_in import MongoWaysIn
from beats.settings import settings
from beats.soft_passkey import SoftPasskey
from fake_idp import ISSUER, REDIRECT_URI, FakeIdP

HOME = "ana@home.test"
KEY = base64.b64encode(b"k" * 32).decode()
OTHER_KEY = base64.b64encode(b"o" * 32).decode()


def _days_ago(days: float) -> datetime:
    return datetime.now(UTC) - timedelta(days=days)


class Outbox:
    def __init__(self) -> None:
        self.kinds: list[str] = []
        self.texts: list[str] = []

    # What happens elsewhere while a mail is being sent.
    async def meanwhile(self) -> None:
        pass

    async def send(self, mail, *, within: float | None = None) -> None:
        await self.meanwhile()
        self.kinds.append(mail.kind)
        self.texts.append(mail.text)


class Ana:
    """An account with an identity at a provider for 30 days, and what she does."""

    def __init__(self, client, mongo, idp) -> None:
        self.client, self.mongo, self.idp = client, mongo, idp
        account = {
            "email": HOME,
            "emails": [{"address": HOME, "proved_at": "2026-12-01T00:00:00Z"}],
            "identities": [self._identity("ana", 30)],
        }
        self.id = str(mongo.users.insert_one(account).inserted_id)
        self.headers = signed_in(self.id)
        self.recovery: list[str] = []
        # Codes are taken from the steps after one another, so each is new.
        self.secret = ""

    def _identity(self, sub: str, days: float) -> dict:
        return {
            "provider": "work",
            "issuer": ISSUER,
            "subject": sub,
            "email": "ana@work.test",
            "linked_at": _days_ago(days).isoformat(),
        }

    def passkey(self, days: float) -> SoftPasskey:
        passkey = SoftPasskey()
        added = _days_ago(days).replace(tzinfo=None).isoformat()
        self.mongo.credentials.insert_one(passkey.stored_for(self.id, added))
        return passkey

    def post(self, path: str, body: dict | None = None, headers=None):
        return self.client.post(f"/api/account{path}", json=body, headers=headers or self.headers)

    def first_code(self) -> dict:
        """An app set up, as far as the code that turns it on."""
        setup = self.post("/second-factor/start")
        assert setup.status_code == 200, setup.text
        self.secret = setup.json()["secret"]
        return {"setup": setup.json()["setup"], "code": self.code()}

    def turn_on(self, days: float = 0) -> None:
        on = self.post("/second-factor/turn-on", self.first_code())
        assert on.status_code == 200, on.text
        self.recovery = on.json()["recovery_codes"]
        self.headers = {"Authorization": f"Bearer {on.json()['token']}"}
        # As if it were that long ago, its first code used and the others signed out then.
        then = _days_ago(days).isoformat()
        self.mongo.users.update_one(
            {"_id": ObjectId(self.id)}, {"$set": {"sessions_valid_after": then}}
        )
        account_access.clear()
        self.mongo.second_factors.update_one(
            {"user_id": self.id},
            {"$set": {"added_at": then, "last_step": 0}},
        )

    def code(self) -> str:
        return pyotp.TOTP(self.secret).now()

    def wrong(self) -> str:
        """Wrong now and a step either side."""
        totp = pyotp.TOTP(self.secret)
        now = datetime.now(UTC)
        right = {totp.at(now, counter_offset=n) for n in range(-2, 4)}
        return next(c for c in (f"{n:06d}" for n in range(10)) if c not in right)

    def through_provider(self, *, can: bool | None = True, sub: str = "ana"):
        started = self.client.post("/api/auth/sso/work/start").json()
        code = self.idp.issue_code(started["authorize_url"], sub=sub)
        body = {"code": code, "state": started["state"]}
        if can is not None:
            body["can_second_factor"] = can
        return self.client.post("/api/auth/sso/complete", json=body)

    def ticket(self) -> str:
        step = self.through_provider()
        assert step.status_code == 200, step.text
        assert step.json()["token"] is None
        return step.json()["second_factor"]["ticket"]

    def second_step(self, ticket: str, code: str):
        return self.client.post("/api/auth/second-factor", json={"ticket": ticket, "code": code})

    def confirm_through_provider(self, act: dict | None = None, headers=None):
        headers = headers or self.headers
        started = self.client.post(
            "/api/account/reauth/provider/work", json={"act": act}, headers=headers
        )
        if started.status_code != 200:
            return started
        code = self.idp.issue_code(started.json()["authorize_url"], sub="ana")
        return self.client.post(
            "/api/auth/sso/complete",
            json={"code": code, "state": started.json()["state"]},
            headers=headers,
        )

    def by_passkey(self, passkey: SoftPasskey, act: str, kind="second_factor", id="app"):
        options = self.post("/reauth/options").json()["options"]
        body = {"act": act, "kind": kind, "id": id, "credential": passkey.sign(options)}
        return self.post("/ways-in", body)

    def me(self) -> dict:
        me = self.client.get("/api/account/me", headers=self.headers)
        assert me.status_code == 200, me.text
        return me.json()["second_factor"]

    def a_week_later(self) -> None:
        self.mongo.second_factors.update_one(
            {"user_id": self.id, "going": {"$exists": True}},
            {"$set": {"going.at": _days_ago(0).isoformat()}},
        )


@pytest.fixture(autouse=True)
def _clean(mongo, monkeypatch):
    monkeypatch.setattr(settings, "second_factor_key", KEY)
    yield
    for name in (
        "credentials",
        "sso_flows",
        "second_factors",
        "second_factor_tickets",
        "email_code_counts",
    ):
        mongo[name].delete_many({})
    mongo.users.delete_many({"email": {"$regex": "\\.test$"}})


@pytest.fixture
def idp(client, monkeypatch):
    from beats.api.ways_in import get_oidc_registry

    idp = FakeIdP(provider_id="work", name="Work")
    registry = OIDCRegistry([idp.provider()])
    client.app.dependency_overrides[get_oidc_registry] = lambda: registry
    monkeypatch.setattr(settings, "oidc_redirect_uri", REDIRECT_URI)
    yield idp
    del client.app.dependency_overrides[get_oidc_registry]


@pytest.fixture
def outbox(client):
    from beats.api.mail import get_mail

    outbox = Outbox()
    client.app.dependency_overrides[get_mail] = lambda: outbox
    yield outbox
    del client.app.dependency_overrides[get_mail]


@pytest.fixture
def ana(client, mongo, idp) -> Ana:
    return Ana(client, mongo, idp)


@pytest.fixture
def on(ana) -> Ana:
    """With the app on for 30 days."""
    ana.turn_on(days=30)
    return ana


def _code(response) -> str:
    return response.json()["code"]


def _at_once(act, *each) -> list:
    """Run `act` with each of these, started together."""
    gate = threading.Barrier(len(each))

    def one(this):
        gate.wait()
        return act(this)

    with ThreadPoolExecutor(len(each)) as pool:
        return list(pool.map(one, each))


class TestSigningIn:
    def test_a_provider_gives_no_session_without_the_code(self, on):
        ticket = on.ticket()
        done = on.second_step(ticket, on.code())
        assert done.status_code == 200, done.text
        headers = {"Authorization": f"Bearer {done.json()['token']}"}
        assert on.client.get("/api/account/me", headers=headers).status_code == 200

    def test_a_passkey_is_asked_for_none(self, on):
        options = on.client.get("/api/auth/login/options").json()["options"]
        signed = on.passkey(3).sign(options)
        done = on.client.post("/api/auth/login/verify", json={"credential": signed})
        assert done.status_code == 200
        assert done.json()["token"]

    @pytest.mark.parametrize("can", [None, False])
    def test_a_web_app_from_before_is_told_to_reload(self, on, can):
        refused = on.through_provider(can=can)
        assert (refused.status_code, _code(refused)) == (409, "SECOND_FACTOR_REQUIRED")
        assert "token" not in refused.json()

    def test_an_account_without_it_signs_in_as_before(self, ana):
        done = ana.through_provider().json()
        assert done["token"]
        assert done["second_factor"] is None

    def test_nothing_else_gives_a_session(self):
        """Whoever makes one is listed here, so that a new door is thought about: it
        ends in `signed_in`, or it is a passkey's."""
        makes = {"create_session_token", "renewed_session", "refresh_token", "session_after"}
        found = set()
        root = Path(__file__).parent / "beats"
        for file in root.rglob("*.py"):
            if file.name.startswith("test_"):
                continue
            for function in ast.walk(ast.parse(file.read_text())):
                if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
                    continue
                for call in ast.walk(function):
                    if isinstance(call, ast.Call):
                        name = getattr(call.func, "attr", getattr(call.func, "id", ""))
                        if name in makes:
                            found.add(f"{file.stem}.{function.name}")
        assert found == {
            "session.refresh_token",
            "account.refresh_token",
            "account.stay_signed_in",
            # A passkey's, at each door.
            "webauthn.verify_authentication",
            "auth.verify_registration",
            "ways_in.reauth_verify",
            # For a sign-in there is already: a provider's where the app is off, and
            # the app's own.
            "auth.renewed_session",
            "sso.complete",
            "second_factor.reauth_with_code",
            "ways_in.verify_reauth_by_email",
            "second_factor.turn_on",
            # The app's gate, and the step behind it.
            "second_factor.signed_in",
            "second_factor.session_after",
            "second_factor.second_step",
        }

    def test_a_code_works_once(self, on):
        first, second = on.ticket(), on.ticket()
        code = on.code()
        answers = _at_once(lambda ticket: on.second_step(ticket, code), first, second)
        assert sorted(a.status_code for a in answers) == [200, 400]

    def test_the_code_it_was_turned_on_with_signs_nobody_in(self, ana):
        setup = ana.post("/second-factor/start").json()
        ana.secret = setup["secret"]
        code = ana.code()
        ana.post("/second-factor/turn-on", {"setup": setup["setup"], "code": code})
        assert _code(ana.second_step(ana.ticket(), code)) == "CODE_WRONG"

    def test_a_recovery_code_works_once_however_it_is_typed(self, on):
        typed = on.recovery[0].lower().replace("-", " ")
        tickets = on.ticket(), on.ticket()
        answers = _at_once(lambda ticket: on.second_step(ticket, typed), *tickets)
        assert sorted(a.status_code for a in answers) == [200, 400]
        assert on.me()["recovery_codes_left"] == 9

    def test_a_ticket_gives_one_session(self, on):
        ticket = on.ticket()
        answers = _at_once(lambda code: on.second_step(ticket, code), *on.recovery[:2])
        assert sorted(a.status_code for a in answers) == [200, 400]

    def test_a_sign_in_has_five_tries_all_at_once_too(self, on):
        ticket = on.ticket()
        answers = _at_once(lambda n: on.second_step(ticket, f"NOT-A-CODE-{n}"), *range(TRIES + 1))
        codes = sorted(_code(a) for a in answers)
        assert codes == ["CODE_WRONG"] * 4 + ["SECOND_FACTOR_EXPIRED"] * 2
        assert _code(on.second_step(ticket, on.code())) == "SECOND_FACTOR_EXPIRED"

    def test_an_account_has_twenty_a_day_and_its_recovery_codes(self, on, mongo):
        _spend_the_day(on)
        ticket = on.ticket()
        assert _code(on.second_step(ticket, on.code())) == "SECOND_FACTOR_SPENT"
        assert on.second_step(ticket, on.recovery[0]).status_code == 200

    def test_the_fifth_wrong_one_is_told(self, on, outbox):
        for _ in range(WRONG_TOLD + 1):
            on.second_step(on.ticket(), on.wrong())
        assert outbox.kinds == ["second_factor_wrong"]

    def test_and_from_inside_as_something_else(self, on, outbox, client):
        """Where the app keeps nobody out: they are in."""
        for _ in range(WRONG_TOLD + 1):
            on.post("/reauth/code", {"code": on.wrong()})
            client.app.state.limiter.reset()
        assert outbox.kinds == ["second_factor_wrong_inside"]

    def test_a_wrong_recovery_code_is_told_to_wait_for_none(self, on):
        assert "recovery codes" in on.second_step(on.ticket(), "ABCD-EFGH").json()["detail"]
        assert "Wait for the next" in on.second_step(on.ticket(), on.wrong()).json()["detail"]

    def test_or_lasts_ten_minutes(self, on, mongo):
        ticket = on.ticket()
        mongo.second_factor_tickets.update_one({}, {"$set": {"expires_at": _days_ago(0)}})
        assert _code(on.second_step(ticket, on.code())) == "SECOND_FACTOR_EXPIRED"

    def test_the_session_is_as_old_as_the_first_step(self, on, mongo):
        ticket = on.ticket()
        began = datetime.now(UTC) - timedelta(minutes=5)
        mongo.second_factor_tickets.update_one({}, {"$set": {"made_at": began}})
        token = on.second_step(ticket, on.code()).json()["token"]
        assert jwt.decode(token, options={"verify_signature": False})["auth_time"] == int(
            began.timestamp()
        )

    def test_a_ticket_ends_with_a_sign_out_everywhere(self, on):
        ticket = on.ticket()
        assert on.post("/sign-out-everywhere", {}).status_code == 200
        assert _code(on.second_step(ticket, on.code())) == "SECOND_FACTOR_EXPIRED"

    def test_and_with_the_way_in_it_began_with(self, on, mongo):
        ticket = on.ticket()
        mongo.users.update_one({"_id": ObjectId(on.id)}, {"$set": {"identities": []}})
        assert _code(on.second_step(ticket, on.code())) == "SECOND_FACTOR_EXPIRED"
        off = on.client.post("/api/auth/second-factor/turn-off", json={"ticket": ticket})
        assert _code(off) == "SECOND_FACTOR_EXPIRED"

    def test_a_suspended_person_is_told_and_keeps_their_codes(self, on, mongo):
        ticket = on.ticket()
        mongo.users.update_one(
            {"_id": ObjectId(on.id)}, {"$set": {"suspended_at": "2026-12-10T00:00:00Z"}}
        )
        refused = on.second_step(ticket, on.recovery[0])
        assert (refused.status_code, _code(refused)) == (403, "ACCOUNT_SUSPENDED")
        assert len(mongo.second_factors.find_one()["recovery"]) == 10
        # At the first step too, where the account is not named yet.
        first = on.through_provider()
        assert (first.status_code, _code(first)) == (403, "ACCOUNT_SUSPENDED")
        assert on.id not in first.text

    def test_without_the_key_only_a_recovery_code_works(self, on, monkeypatch, caplog):
        monkeypatch.setattr(settings, "second_factor_key", OTHER_KEY)
        ticket = on.ticket()
        assert _code(on.second_step(ticket, on.code())) == "SECOND_FACTOR_UNREADABLE"
        assert "SECOND_FACTOR_UNREADABLE" in caplog.text
        assert on.second_step(ticket, on.recovery[0]).status_code == 200

    def test_a_key_is_replaced_by_putting_one_in_front(self, on, monkeypatch):
        monkeypatch.setattr(settings, "second_factor_key", f"{OTHER_KEY},{KEY}")
        assert on.second_step(on.ticket(), on.code()).status_code == 200

    def test_a_secret_on_another_account_opens_nothing(self, on, client, mongo, idp):
        theirs = mongo.second_factors.find_one()["secret"]
        bob = Ana.__new__(Ana)
        mongo.users.delete_many({"email": HOME})
        bob.__init__(client, mongo, idp)
        bob.turn_on(days=30)
        mongo.second_factors.update_one({"user_id": bob.id}, {"$set": {"secret": theirs}})
        assert _code(bob.second_step(bob.ticket(), on.code())) == "SECOND_FACTOR_UNREADABLE"

    def test_no_log_names_the_account_and_nothing_kept_says_a_code(self, on, mongo, caplog):
        with caplog.at_level(logging.DEBUG, logger="beats"):
            on.second_step(on.ticket(), on.code())
        assert "Second step completed" in caplog.text
        assert on.id not in caplog.text
        on.ticket()
        kept = str([list(mongo[n].find()) for n in ("second_factors", "second_factor_tickets")])
        assert on.secret not in kept
        assert not any(code.replace("-", "") in kept for code in on.recovery)


def _spend_the_day(ana: Ana) -> None:
    for _ in range(A_DAY_SIGNING_IN // TRIES):
        ticket = ana.ticket()
        for _ in range(TRIES):
            ana.second_step(ticket, ana.wrong())
            ana.client.app.state.limiter.reset()


def _sign_out_elsewhere(mongo, ana: Ana) -> None:
    """By another instance, a second from now: an older moment than that of a token made
    in this second would not end it."""
    cut = (datetime.now(UTC) + timedelta(seconds=1)).isoformat()
    mongo.users.update_one({"_id": ObjectId(ana.id)}, {"$set": {"sessions_valid_after": cut}})


class TestConfirming:
    def test_a_code_renews_the_sign_in(self, on):
        stale = signed_in(on.id, timedelta(hours=1))
        renewed = on.post("/reauth/code", {"code": on.code()}, headers=stale)
        assert renewed.status_code == 200, renewed.text
        fresh = {"Authorization": f"Bearer {renewed.json()['token']}"}
        assert on.post("/second-factor/start", headers=stale).status_code == 401
        assert on.post("/credentials/start", headers=fresh).status_code == 200

    def test_a_browser_that_stays_signed_in_goes_on_staying(self, on):
        stays = on.post("/stay-signed-in", {"stay": True}, headers=signed_in(on.id)).json()
        held = {"Authorization": f"Bearer {stays['token']}"}
        renewed = on.post("/reauth/code", {"code": on.code()}, headers=held).json()["token"]
        payload = jwt.decode(renewed, options={"verify_signature": False})
        assert payload["exp"] - payload["iat"] == 31 * 24 * 3600

    def test_a_provider_doesnt(self, on):
        refused = on.confirm_through_provider()
        assert (refused.status_code, _code(refused)) == (409, "SECOND_FACTOR_REQUIRED")

    def test_nor_one_that_left_before_it_was_turned_on(self, ana):
        started = ana.post("/reauth/provider/work", {}).json()
        # In the same sign-in, which goes on with a new token.
        ana.turn_on(days=30)
        code = ana.idp.issue_code(started["authorize_url"], sub="ana")
        done = ana.client.post(
            "/api/auth/sso/complete",
            json={"code": code, "state": started["state"]},
            headers=ana.headers,
        )
        assert _code(done) == "SECOND_FACTOR_REQUIRED"

    @pytest.mark.parametrize(
        "path",
        [
            "/reauth/code",
            "/second-factor/turn-on",
            "/second-factor/recovery-codes",
            "/second-factor/turn-off",
            "/second-factor/keep",
        ],
    )
    def test_a_session_ended_elsewhere_does_nothing_with_a_code(self, on, mongo, path):
        mine = signed_in(on.id, timedelta(minutes=1))
        # This instance knows the session as good, and is not told.
        assert on.client.get("/api/account/me", headers=mine).status_code == 200
        _sign_out_elsewhere(mongo, on)
        refused = on.post(path, {"code": on.recovery[0], "setup": "x"}, headers=mine)
        assert (refused.status_code, _code(refused)) == (401, "INVALID_TOKEN")
        assert len(mongo.second_factors.find_one()["recovery"]) == 10

    def test_nor_one_that_is_ended_while_a_mail_goes_out(self, on, mongo, outbox):
        on.by_passkey(on.passkey(1), "remove")
        mine = signed_in(on.id, timedelta(minutes=1))

        async def sign_out():
            _sign_out_elsewhere(mongo, on)

        outbox.meanwhile = sign_out
        refused = on.post("/reauth/code", {"code": on.code()}, headers=mine)
        assert outbox.kinds[-1] == "second_factor_stays"
        assert (refused.status_code, _code(refused)) == (401, "INVALID_TOKEN")

    def test_a_day_has_an_end_for_all_sign_ins_together(self, on, monkeypatch):
        monkeypatch.setattr("beats.auth.second_factor.A_DAY_INSIDE", 2)
        for _ in range(2):
            on.post("/reauth/code", {"code": on.wrong()}, headers=signed_in(on.id))
        last = on.post("/reauth/code", {"code": on.code()}, headers=signed_in(on.id))
        assert _code(last) == "SECOND_FACTOR_SPENT"

    def test_a_strangers_tries_are_not_the_persons(self, on, client):
        theirs = signed_in(on.id)
        for _ in range(21):
            last = on.post("/reauth/code", {"code": on.wrong()}, headers=theirs)
            client.app.state.limiter.reset()
        assert _code(last) == "SECOND_FACTOR_SPENT"
        assert on.second_step(on.ticket(), on.code()).status_code == 200
        assert on.post("/reauth/code", {"code": on.recovery[0]}).status_code == 200

    def test_without_an_app_there_is_nothing_to_confirm_with(self, ana):
        assert _code(ana.post("/reauth/code", {"code": "123456"})) == "NO_SECOND_FACTOR"


class TestTurningItOn:
    def test_it_is_offered_where_something_asks_for_it(self, ana, mongo, monkeypatch):
        assert ana.me()["offered"] is True
        monkeypatch.setattr(settings, "second_factor_key", "")
        assert ana.me()["offered"] is False
        assert _code(ana.post("/second-factor/start")) == "SECOND_FACTOR_NOT_OFFERED"
        monkeypatch.setattr(settings, "second_factor_key", KEY)
        ana.passkey(1)
        mongo.users.update_one({"_id": ObjectId(ana.id)}, {"$set": {"identities": []}})
        assert ana.me()["offered"] is False
        assert _code(ana.post("/second-factor/start")) == "SECOND_FACTOR_NOT_OFFERED"

    def test_it_takes_a_recent_sign_in(self, ana):
        refused = ana.post("/second-factor/start", headers=signed_in(ana.id, timedelta(hours=1)))
        assert _code(refused) == "REAUTH_REQUIRED"

    def test_it_is_on_only_once_a_code_came_back(self, ana, outbox):
        setup = ana.post("/second-factor/start").json()
        ana.secret = setup["secret"]
        assert pyotp.parse_uri(setup["uri"]).secret == ana.secret
        wrong = ana.post("/second-factor/turn-on", {"setup": setup["setup"], "code": ana.wrong()})
        assert _code(wrong) == "CODE_WRONG"
        assert ana.me()["on_since"] is None
        on = ana.post("/second-factor/turn-on", {"setup": setup["setup"], "code": ana.code()})
        assert len(set(on.json()["recovery_codes"])) == 10
        assert outbox.kinds == ["second_factor_on"]

    def test_every_other_sign_in_ends_and_no_assistant(self, ana, mongo):
        other = signed_in(ana.id, ago=timedelta(seconds=60))
        on = ana.post("/second-factor/turn-on", ana.first_code())
        assert ana.client.get("/api/account/me", headers=other).status_code == 401
        mine = {"Authorization": f"Bearer {on.json()['token']}"}
        assert ana.client.get("/api/account/me", headers=mine).status_code == 200
        assert mongo.users.find_one({"_id": ObjectId(ana.id)}).get("assistants_valid_after") is None

    def test_it_is_never_on_beside_them(self, ana, mongo, monkeypatch):
        async def down(*_, **__):
            raise ConnectionError

        body = ana.first_code()
        with monkeypatch.context() as patched:
            patched.setattr(AccountService, "sign_out_everywhere", down)
            with pytest.raises(ConnectionError):
                ana.post("/second-factor/turn-on", body)
        assert mongo.second_factors.count_documents({}) == 0

    def test_a_sign_out_while_its_mail_goes_out_ends_it_too(self, ana, mongo, outbox):
        async def sign_out():
            _sign_out_elsewhere(mongo, ana)

        outbox.meanwhile = sign_out
        on = ana.post("/second-factor/turn-on", ana.first_code())
        account_access.clear()
        mine = {"Authorization": f"Bearer {on.json()['token']}"}
        assert ana.client.get("/api/account/me", headers=mine).status_code == 401

    def test_a_set_up_lasts_ten_minutes(self, ana, monkeypatch):
        monkeypatch.setattr("beats.auth.second_factor.SETUP_LASTS", timedelta(seconds=-1))
        assert _code(ana.post("/second-factor/turn-on", ana.first_code())) == "SETUP_EXPIRED"

    def test_a_set_up_is_good_in_its_own_sign_in_alone(self, ana):
        setup = ana.post("/second-factor/start").json()
        ana.secret = setup["secret"]
        body = {"setup": setup["setup"], "code": ana.code()}
        other = ana.post("/second-factor/turn-on", body, headers=signed_in(ana.id))
        assert _code(other) == "SETUP_EXPIRED"

    def test_two_at_once_leave_one(self, ana, mongo):
        def turn_on(setup):
            code = pyotp.TOTP(setup["secret"]).now()
            return ana.post("/second-factor/turn-on", {"setup": setup["setup"], "code": code})

        setups = [ana.post("/second-factor/start").json() for _ in range(2)]
        answers = _at_once(turn_on, *setups)
        assert 200 in {a.status_code for a in answers}
        assert mongo.second_factors.count_documents({}) == 1

    def test_new_recovery_codes_take_a_code_and_not_a_sign_in(self, on):
        refused = on.post("/second-factor/recovery-codes", {"code": on.wrong()})
        assert _code(refused) == "CODE_WRONG"
        new = on.post("/second-factor/recovery-codes", {"code": on.recovery[0]}).json()
        assert _code(on.second_step(on.ticket(), on.recovery[1])) == "CODE_WRONG"
        assert on.second_step(on.ticket(), new["recovery_codes"][0]).status_code == 200


class TestTurningItOff:
    def test_a_code_does_it_at_once(self, on, outbox):
        assert on.post("/second-factor/turn-off", {"code": on.code()}).status_code == 204
        assert outbox.kinds == ["second_factor_off"]
        assert on.through_provider().json()["token"]

    def test_an_older_passkey_does_it_at_once(self, on):
        assert on.by_passkey(on.passkey(31), "remove").json()["goes_at"] is None
        assert on.me()["on_since"] is None

    def test_a_newer_one_in_seven_days(self, on, outbox):
        goes_at = on.by_passkey(on.passkey(1), "remove").json()["goes_at"]
        assert datetime.fromisoformat(goes_at) > _days_ago(-6.9)
        assert outbox.kinds == ["second_factor_going"]
        on.a_week_later()
        assert on.through_provider().json()["token"]
        assert outbox.kinds == ["second_factor_going", "second_factor_off"]

    def test_a_strangers_is_turned_off_at_once_by_whoever_was_there_first(self, ana):
        ana.turn_on(days=1)
        step = ana.through_provider().json()["second_factor"]
        assert step["goes_now"] is True
        ticket = {"ticket": step["ticket"]}
        off = ana.client.post("/api/auth/second-factor/turn-off", json=ticket)
        assert off.json() == {"goes_at": None}
        assert ana.through_provider().json()["token"]

    def test_and_cant_be_put_straight_back(self, ana, mongo):
        """Or the person would meet it at each sign-in, and never have a session to keep
        what is to be removed."""
        ana.turn_on(days=1)
        set_up_before = ana.first_code()
        ticket = {"ticket": ana.ticket()}
        ana.client.post("/api/auth/second-factor/turn-off", json=ticket)
        assert _code(ana.post("/second-factor/turn-on", set_up_before)) == "SECOND_FACTOR_LATER"
        assert _code(ana.post("/second-factor/start")) == "SECOND_FACTOR_LATER"
        tomorrow = _days_ago(0).isoformat()
        mongo.users.update_one(
            {"_id": ObjectId(ana.id)}, {"$set": {"no_second_factor_until": tomorrow}}
        )
        ana.turn_on()

    def test_one_turned_off_from_inside_can(self, on):
        assert on.post("/second-factor/turn-off", {"code": on.code()}).status_code == 204
        on.turn_on()

    def test_after_a_week_a_provider_takes_seven_days(self, on):
        step = on.through_provider().json()["second_factor"]
        assert step["goes_now"] is False
        ticket = {"ticket": step["ticket"]}
        off = on.client.post("/api/auth/second-factor/turn-off", json=ticket)
        assert off.json()["goes_at"]
        assert on.me()["goes_at"]
        # And from inside the same.
        act = {"act": "remove", "kind": "second_factor", "id": "app"}
        assert on.confirm_through_provider(act).json()["done"]["goes_at"] == off.json()["goes_at"]

    def test_signing_in_with_the_code_calls_it_off(self, on, outbox):
        on.by_passkey(on.passkey(1), "remove")
        assert on.second_step(on.ticket(), on.code()).status_code == 200
        assert on.me()["goes_at"] is None
        assert outbox.kinds == ["second_factor_going", "second_factor_stays"]

    def test_so_does_one_typed_while_the_mail_is_still_going_out(self, on, outbox):
        ticket = on.ticket()

        async def type_the_code():
            outbox.meanwhile = Outbox().meanwhile
            signed = await asyncio.to_thread(on.second_step, ticket, on.code())
            assert signed.status_code == 200, signed.text

        outbox.meanwhile = type_the_code
        refused = on.by_passkey(on.passkey(1), "remove")
        assert _code(refused) == "SECOND_FACTOR_KEPT"
        assert on.me()["goes_at"] is None
        assert outbox.kinds == ["second_factor_going", "second_factor_stays"]

    def test_a_recovery_code_only_where_it_is_said(self, on):
        on.by_passkey(on.passkey(1), "remove")
        assert on.second_step(on.ticket(), on.recovery[0]).status_code == 200
        assert on.me()["goes_at"]
        assert on.post("/second-factor/keep", {"code": on.recovery[1]}).status_code == 204
        assert on.me()["goes_at"] is None

    def test_a_stranger_cant_spend_the_days_tries_until_it_goes(self, on):
        on.by_passkey(on.passkey(1), "remove")
        _spend_the_day(on)
        assert on.me()["goes_at"]
        assert _code(on.second_step(on.ticket(), on.code())) == "SECOND_FACTOR_SPENT"
        assert on.me()["goes_at"] is None

    def test_only_an_older_passkey_keeps_it_on(self, on):
        on.by_passkey(on.passkey(5), "remove")
        refused = on.by_passkey(on.passkey(1), "keep")
        assert (refused.status_code, _code(refused)) == (403, "NEWER_WAY_IN")
        assert on.by_passkey(on.passkey(31), "keep").status_code == 200
        assert on.me()["goes_at"] is None

    def test_what_a_removed_way_in_asked_for_goes_with_it(self, on):
        strangers = on.passkey(1)
        on.by_passkey(strangers, "remove")
        on.mongo.credentials.delete_many({})
        assert on.me()["goes_at"] is None
        on.a_week_later()
        assert on.me()["on_since"]

    def test_the_days_dont_begin_where_nobody_could_be_told(self, on, client):
        from beats.api.mail import get_mail
        from beats.domain.ports import MailFailed

        class Down:
            async def send(self, mail, *, within=None):
                raise MailFailed("down")

        client.app.dependency_overrides[get_mail] = Down
        try:
            refused = on.by_passkey(on.passkey(1), "remove")
        finally:
            del client.app.dependency_overrides[get_mail]
        assert _code(refused) == "MAIL_FAILED"
        assert on.me()["goes_at"] is None

    def test_a_stranger_with_an_app_doesnt_stop_the_older_way_in(self, on):
        """Whose identity a newer passkey asked to have removed keeps it, and throws
        the passkey out, from a session as old as it likes."""
        on.headers = signed_in(on.id, timedelta(hours=1))
        strangers = on.passkey(1)
        on.by_passkey(strangers, "remove", "provider", "work")
        kept = on.confirm_through_provider({"act": "keep", "kind": "provider", "id": "work"})
        assert kept.status_code == 200, kept.text
        gone = on.confirm_through_provider({"act": "remove", "kind": "passkey", "id": strangers.id})
        assert gone.json()["done"]["goes_at"] is None

    def test_it_doesnt_go_while_the_account_is_suspended(self, on, mongo):
        on.by_passkey(on.passkey(1), "remove")
        on.a_week_later()
        # By the operator's deployment, which this one hears of some seconds later.
        assert on.client.get("/api/account/credentials", headers=on.headers).status_code == 200
        mongo.users.update_one(
            {"_id": ObjectId(on.id)}, {"$set": {"suspended_at": "2026-12-10T00:00:00Z"}}
        )
        assert on.me()["on_since"]

    def test_a_suspension_gives_the_days_anew(self, on):
        on.by_passkey(on.passkey(1), "remove")
        on.a_week_later()

        async def lift():
            client = AsyncMongoClient(settings.db_dsn)
            try:
                db = client[settings.db_name]
                users = MongoUserRepository(db.users)
                await AccountService(users, removals=MongoWaysIn(db, {"work"})).unsuspend(on.id)
            finally:
                await client.close()

        asyncio.run(lift())
        goes_at = on.me()["goes_at"]
        assert datetime.fromisoformat(goes_at) > _days_ago(-6.9)
