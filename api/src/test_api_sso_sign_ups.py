"""A first sign-in through a provider (docs/account-controls.md § A first sign-in
through a provider): the question, the account that comes of it, and the same identity
linked to an account somebody had. Who a known identity signs in is
`test_api_integrations.py`'s, and what Google's word is worth `beats/test_sso.py`'s.
"""

import logging
from datetime import UTC, datetime, timedelta

import pytest

from api_helpers import arriving_from, signed_in
from beats import platform_controls
from beats.api.mail import get_mail
from beats.auth.github import GITHUB
from beats.auth.oidc import GOOGLE, OIDCRegistry
from beats.auth.signup_networks import key_for
from beats.auth.sso_accounts import SSOAccountService
from beats.settings import settings
from fake_github import CALLBACK, FakeGitHub
from fake_idp import REDIRECT_URI, FakeIdP

# An address Google's word is enough for, and one it is not.
KEPT, OTHER = "ana@gmail.com", "ana@home.test"
ANA = {"sub": "ana", "name": "Ana", "email": OTHER, "email_verified": True}


@pytest.fixture(autouse=True)
def _clean(mongo):
    yield
    mongo.users.delete_many({"email": {"$regex": "(test|invalid|gmail.com)$"}})
    for name in (
        "sso_flows",
        "sso_sign_ups",
        "email_codes",
        "email_code_counts",
        "signup_network_counts",
        "platform_controls",
    ):
        mongo[name].delete_many({})
    platform_controls.clear()


@pytest.fixture
def idp() -> FakeIdP:
    """Google, as far as a scripted provider goes."""
    idp = FakeIdP(provider_id="google", name="Google")
    idp.discovery_issuer = GOOGLE
    return idp


@pytest.fixture(autouse=True)
def google(client, idp, monkeypatch):
    """It, as this deployment has it: it makes accounts."""
    from beats.api.ways_in import get_oidc_registry

    google = idp.provider(issuer=GOOGLE, allow_signup=True)
    registry = OIDCRegistry([google])
    client.app.dependency_overrides[get_oidc_registry] = lambda: registry
    monkeypatch.setattr(settings, "oidc_redirect_uri", REDIRECT_URI)
    yield google
    del client.app.dependency_overrides[get_oidc_registry]


def _arrive(client, idp, **claims):
    started = client.post("/api/auth/sso/google/start").json()
    code = idp.issue_code(started["authorize_url"], **{"iss": GOOGLE, **ANA, **claims})
    finish = {"code": code, "state": started["state"], "can_ask": True}
    return client.post("/api/auth/sso/complete", json=finish)


def _asked(client, idp, **claims) -> dict:
    """The question somebody is asked."""
    done = _arrive(client, idp, **claims)
    assert done.status_code == 200, done.text
    assert done.json()["token"] is None
    return done.json()["first_time"]


def _send_code(client, asked: dict, address: str = OTHER):
    body = {"ticket": asked["ticket"], "address": address}
    return client.post("/api/auth/sso/create/code", json=body)


def _mailed(client, outbox, asked: dict, address: str = OTHER) -> dict:
    """A code sent to it, and what goes back with the answer."""
    sent = _send_code(client, asked, address)
    assert sent.status_code == 200, sent.text
    return {"code_ticket": sent.json()["ticket"], "code": outbox.code}


def _create(client, asked: dict, **confirmed):
    return client.post("/api/auth/sso/create", json={"ticket": asked["ticket"], **confirmed})


def _claim(client, asked: dict, headers: dict):
    body = {"ticket": asked["ticket"]}
    return client.post("/api/account/sso/claim", json=body, headers=headers)


def _me(client, created) -> dict:
    assert created.status_code == 200, created.text
    headers = {"Authorization": f"Bearer {created.json()['token']}"}
    return client.get("/api/account/me", headers=headers).json()


def _account(mongo, *proved: str, **fields) -> str:
    emails = [{"address": a, "proved_at": "2026-12-01T00:00:00Z"} for a in proved]
    doc = {"email": "theirs@home.test", "emails": emails, **fields}
    return str(mongo.users.insert_one(doc).inserted_id)


def _linked(mongo, user_id: str) -> list[str]:
    users = {str(u["_id"]): u for u in mongo.users.find()}
    return [one["subject"] for one in users[user_id].get("identities", [])]


def _made_by_a_provider(mongo) -> int:
    return mongo.users.count_documents({"sso_provisioned": True})


def _refused(response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


def _sign_ups(mongo, *, value=None, network=None) -> None:
    """A sign-up control as `control.set` leaves it, ending in half an hour: inside
    the network key's day, however near midnight."""
    now = datetime.now(UTC)
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    until = now + min(timedelta(minutes=30), (midnight - now) / 2)
    control = {"name": "signups", "until": until.isoformat(), "reason": "test"}
    mongo.platform_controls.insert_one({**control, "value": value, "network": network})
    platform_controls.clear()


class TestTheQuestion:
    def test_makes_no_account_and_gives_no_session(self, client, mongo, idp, outbox):
        asked = _asked(client, idp)
        assert asked.pop("ticket")
        assert asked == {
            "provider_name": "Google",
            "name": "Ana",
            "email": OTHER,
            "email_verified": True,
            "managed": False,
            "address": "code",
            "closed": None,
        }
        assert _asked(client, idp, email=KEPT)["address"] == "kept"
        assert _asked(client, idp, email_verified=False)["email_verified"] is False
        assert _asked(client, idp, hd="work.test")["managed"] is True
        assert _made_by_a_provider(mongo) == 0

    def test_is_kept_under_no_ticket_anybody_could_answer_with(self, client, mongo, idp):
        ticket = _asked(client, idp)["ticket"]
        assert ticket not in str(mongo.sso_sign_ups.find_one())

    def test_says_nothing_of_an_account_with_that_address(self, client, mongo, idp, outbox):
        before = _asked(client, idp)
        _account(mongo, OTHER)
        after = _asked(client, idp)
        assert {**before, "ticket": ""} == {**after, "ticket": ""}

    def test_is_asked_where_no_account_can_be_made(self, client, mongo, idp, google, outbox):
        """Since linking to one they have works all the same. No code is mailed for an
        account that can't be."""
        _sign_ups(mongo)
        asked = _asked(client, idp)
        assert asked["closed"] == "paused"
        for answer in (_send_code, _create):
            assert _refused(answer(client, asked)) == (409, "SIGNUPS_PAUSED")

        google.config = idp.settings(issuer=GOOGLE)
        closed = _asked(client, idp)
        assert closed["closed"] == "provider"
        for answer in (_send_code, _create):
            assert _refused(answer(client, closed)) == (403, "SSO_SIGNUP_CLOSED")
        assert outbox.sent == []
        assert _claim(client, closed, signed_in(_account(mongo))).status_code == 204


class TestThroughGitHub:
    """Which gives no ID token (`beats/auth/github.py`). What it says of somebody is
    `beats/test_github_sign_in.py`'s."""

    @pytest.fixture
    def github(self, client, google) -> FakeGitHub:
        from beats.api.ways_in import get_oidc_registry

        github = FakeGitHub()
        registry = OIDCRegistry([google, github.provider(allow_signup=True)])
        client.app.dependency_overrides[get_oidc_registry] = lambda: registry
        return github

    def _arrive(self, client, github):
        started = client.post("/api/auth/sso/github/start", json={"own_callback": True}).json()
        code = github.issue_code(started["authorize_url"])
        came_back = {"provider": "github", "iss": GITHUB}
        finish = {"code": code, "state": started["state"], "can_ask": True, "came_back": came_back}
        return client.post("/api/auth/sso/complete", json=finish)

    def test_an_account_is_made_and_signs_in_after_a_new_username(
        self, client, mongo, github, outbox
    ):
        asked = self._arrive(client, github).json()["first_time"]
        assert (asked["provider_name"], asked["email"], asked["address"]) == (
            "GitHub",
            OTHER,
            "code",
        )
        assert {one["redirect_uri"] for one in github.asked} == {CALLBACK}
        confirmed = _mailed(client, outbox, asked)
        assert _me(client, _create(client, asked, **confirmed))["email"] == OTHER

        github.user["login"] = "ana-of-old"
        assert self._arrive(client, github).json()["token"]
        assert _made_by_a_provider(mongo) == 1

    def test_comes_back_to_its_own_callback_whatever_is_asked(self, client, github):
        """Where it left out its `iss`, the shared one would let another provider be
        handed its codes."""
        started = client.post("/api/auth/sso/github/start").json()
        code = github.issue_code(started["authorize_url"])
        assert github.asked[-1]["redirect_uri"] == CALLBACK
        finish = {"code": code, "state": started["state"], "can_ask": True}
        refused = client.post("/api/auth/sso/complete", json=finish)
        assert _refused(refused) == (400, "SSO_REJECTED")
        assert code in github.codes  # never sent on

    def test_who_has_not_confirmed_an_address_there_is_told_to(self, client, github):
        github.refuses = "unverified_user_email"
        refused = self._arrive(client, github)
        assert _refused(refused) == (400, "SSO_REJECTED")
        assert "confirmed your email address there" in refused.json()["detail"]


class TestAnAccountOfTheirOwn:
    def test_where_no_mail_is_sent(self, client, mongo, idp):
        asked = _asked(client, idp, email=KEPT)
        assert asked["address"] == "none"
        me = _me(client, _create(client, asked))
        # An organisation is shown it, and reads neither the provider nor them off it.
        assert me["email"].endswith("@sso.invalid")
        assert "ana" not in me["email"]
        assert me["display_name"] == "Ana"
        assert [(i["provider"], i["email"]) for i in me["identities"]] == [("google", KEPT)]

        # And it is theirs from then on.
        again = _arrive(client, idp, email=KEPT).json()
        assert again["token"]
        assert again["first_time"] is None

    def test_has_the_address_google_keeps_with_no_code(self, client, mongo, idp, outbox):
        me = _me(client, _create(client, _asked(client, idp, email=KEPT)))
        assert me["email"] == KEPT
        user = mongo.users.find_one({"email": KEPT})
        assert [one["address"] for one in user["emails"]] == [KEPT]
        # Reading the mailbox opens nothing.
        assert "signs_in_since" not in user["emails"][0]
        assert outbox.sent == []

    def test_needs_a_code_for_any_other(self, client, mongo, idp, outbox):
        asked = _asked(client, idp)
        assert _refused(_create(client, asked)) == (409, "EMAIL_CODE_REQUIRED")
        confirmed = _mailed(client, outbox, asked, "Ana@Home.test")
        wrong = f"{(int(confirmed['code'].replace(' ', '')) + 1) % 10**8:08d}"
        assert _refused(_create(client, asked, **{**confirmed, "code": wrong})) == (
            400,
            "CODE_WRONG",
        )
        assert _made_by_a_provider(mongo) == 0

        assert _me(client, _create(client, asked, **confirmed))["email"] == "Ana@Home.test"
        user = mongo.users.find_one({"email": "Ana@Home.test"})
        assert [one["address"] for one in user["emails"]] == [OTHER]

    def test_is_one_however_often_it_is_asked_for(self, client, mongo, idp, outbox):
        """The second is never signed in to the first's, whose ticket may have been
        left in a browser."""
        asked = _asked(client, idp)
        confirmed = _mailed(client, outbox, asked)
        row = mongo.sso_sign_ups.find_one()
        assert _create(client, asked, **confirmed).status_code == 200
        assert _refused(_create(client, asked, **confirmed)) == (400, "SIGN_UP_OVER")
        mongo.sso_sign_ups.insert_one(row)
        assert _refused(_create(client, asked, **confirmed)) == (400, "SIGN_UP_OVER")
        # Nor once its account let the identity go.
        mongo.users.update_one({"sso_provisioned": True}, {"$set": {"identities": []}})
        assert _refused(_create(client, asked, **confirmed)) == (400, "SIGN_UP_OVER")
        assert _made_by_a_provider(mongo) == 1

    def test_is_one_of_two_begun_at_once(self, client, mongo, idp, outbox, monkeypatch):
        """In two tabs: the index refuses the second, with whichever it meets first."""
        first, second = (_asked(client, idp, email=KEPT) for _ in range(2))
        assert _create(client, first).status_code == 200
        known, looked = SSOAccountService.known, []

        async def not_yet(self, identity):
            looked.append(identity)
            return await known(self, identity) if len(looked) > 1 else None

        monkeypatch.setattr(SSOAccountService, "known", not_yet)
        assert _refused(_create(client, second)) == (400, "SIGN_UP_OVER")
        assert _made_by_a_provider(mongo) == 1

    @pytest.mark.parametrize("address", [" ana@home.test", "ana@home.test\n", "ana@sso.invalid"])
    def test_takes_no_address_a_passkeys_would_not(self, client, idp, outbox, address):
        assert _refused(_send_code(client, _asked(client, idp), address)) == (422, "EMAIL_INVALID")
        assert outbox.sent == []

    def test_is_not_made_with_anothers_address(self, client, mongo, idp, outbox):
        theirs = _account(mongo, OTHER)
        asked = _asked(client, idp)
        confirmed = _mailed(client, outbox, asked)
        assert _refused(_create(client, asked, **confirmed)) == (409, "ADDRESS_ON_ACCOUNT")
        assert _linked(mongo, theirs) == []
        # Nor by Google's word that it is theirs, which costs them no code.
        _account(mongo, KEPT)
        kept = _asked(client, idp, sub="eve", email=KEPT)
        assert _refused(_create(client, kept)) == (409, "ADDRESS_ON_ACCOUNT")
        # The question stands, for another address.
        confirmed = _mailed(client, outbox, asked, "ana@work.test")
        assert _create(client, asked, **confirmed).status_code == 200

    def test_takes_no_code_sent_for_something_else(self, client, idp, outbox):
        first, second = _asked(client, idp), _asked(client, idp, sub="eve")
        confirmed = _mailed(client, outbox, first)
        assert _refused(_create(client, second, **confirmed)) == (400, "CODE_EXPIRED")
        for door in ("code", "options"):
            body = {"ticket": confirmed["code_ticket"], "code": confirmed["code"]}
            refused = client.post(f"/api/auth/register/{door}", json=body)
            assert _refused(refused) == (400, "CODE_EXPIRED")
        # Nor does a passkey's sign-up give one.
        start = {"email": OTHER, "can_confirm": True}
        ticket = client.post("/api/auth/register/start", json=start).json()["ticket"]
        sent = {"code_ticket": ticket, "code": outbox.code}
        assert _refused(_create(client, first, **sent)) == (400, "CODE_EXPIRED")

    def test_is_not_made_with_no_address_after_a_code(self, client, idp, outbox):
        """Mail turned off between the code and the answer."""
        asked = _asked(client, idp)
        confirmed = _mailed(client, outbox, asked)
        sends = client.app.dependency_overrides[get_mail]
        client.app.dependency_overrides[get_mail] = lambda: None
        try:
            assert _refused(_create(client, asked, **confirmed)) == (400, "SIGN_UP_OVER")
        finally:
            client.app.dependency_overrides[get_mail] = sends

    def test_tells_the_google_address_that_another_was_chosen(self, client, idp, outbox):
        """Whoever sits at a browser signed in to her Google account can choose one
        of their own."""
        asked = _asked(client, idp, email=KEPT)
        confirmed = _mailed(client, outbox, asked, "eve@home.test")
        assert _create(client, asked, **confirmed).status_code == 200
        assert (outbox.sent[-1].to, outbox.sent[-1].kind) == (KEPT, "google_account_signs_in")

    def test_counts_against_its_networks_slow_down(self, client, mongo, idp):
        wave, elsewhere = "203.0.113.7", "198.51.100.4"
        _sign_ups(mongo, value=1, network=key_for(wave))
        with arriving_from(client, wave) as visitor:
            # A question counts as nothing.
            first, second = _asked(visitor, idp), _asked(visitor, idp, sub="eve")
            assert _create(visitor, first).status_code == 200
            assert _refused(_create(visitor, second)) == (409, "SIGNUPS_PAUSED")
            # Never a sign-in.
            assert _arrive(visitor, idp).json()["token"]
        with arriving_from(client, elsewhere) as other:
            assert _create(other, _asked(other, idp, sub="bo")).status_code == 200
        row = mongo.signup_network_counts.find_one({"key": key_for(wave)})
        assert (row["started"], row["completed"]) == (1, 1)


class TestHowLongTheQuestionWaits:
    def _age(self, mongo, minutes: int) -> None:
        then = datetime.now(UTC) - timedelta(minutes=minutes)
        mongo.sso_sign_ups.update_one({}, {"$set": {"asked_at": then}})

    def _left(self, mongo) -> timedelta:
        ends = mongo.sso_sign_ups.find_one()["expires_at"].replace(tzinfo=UTC)
        return ends - datetime.now(UTC)

    def test_as_long_as_a_code_works_but_never_past_half_an_hour(self, client, mongo, idp, outbox):
        asked = _asked(client, idp)
        assert _send_code(client, asked).status_code == 200
        assert timedelta(minutes=10) < self._left(mongo) <= timedelta(minutes=11)
        # No code that would outlive it. One sent before still works.
        self._age(mongo, 25)
        sent = outbox.sent[:]
        assert _refused(_send_code(client, asked)) == (400, "SIGN_UP_OVER")
        assert outbox.sent == sent
        assert self._left(mongo) > timedelta(minutes=10)

    def test_then_it_is_over(self, client, mongo, idp, outbox):
        asked = _asked(client, idp)
        mongo.sso_sign_ups.update_one({}, {"$set": {"expires_at": datetime.now(UTC)}})
        headers = signed_in(_account(mongo))
        for answer in (
            _send_code(client, asked),
            _create(client, asked),
            _claim(client, asked, headers),
        ):
            assert _refused(answer) == (400, "SIGN_UP_OVER")


class TestLinkedToTheAccountTheyHave:
    def test_once_they_say_so_there(self, client, mongo, idp, outbox):
        ana = _account(mongo, "ana@work.test")
        asked = _asked(client, idp, email=KEPT)
        assert (
            client.post("/api/account/sso/claim", json={"ticket": asked["ticket"]}).status_code
            == 401
        )
        stale = signed_in(ana, timedelta(minutes=11))
        assert _refused(_claim(client, asked, stale)) == (403, "REAUTH_REQUIRED")
        assert _linked(mongo, ana) == []

        # The same ticket, once they signed in again. And again, should the answer
        # have got lost: one link, told once.
        for _ in range(2):
            done = _claim(client, asked, signed_in(ana))
            assert done.status_code == 204, done.text
            assert _linked(mongo, ana) == ["ana"]
        told = sorted((mail.to, mail.kind) for mail in outbox.sent)
        assert told == [(KEPT, "google_account_signs_in"), ("ana@work.test", "sign_in_linked")]
        assert _arrive(client, idp, email=KEPT).json()["token"]

    def test_and_google_hears_of_it_whatever_else_was_told_that_day(
        self, client, mongo, idp, outbox, monkeypatch
    ):
        """The account is the linker's, who may have used up its mails beforehand. Only
        an address that is the provider's own is written to: they may have typed any
        other there."""
        monkeypatch.setattr("beats.api.notices.A_DAY_ON_AN_ACCOUNT", 1)
        eve = signed_in(_account(mongo, "eve@home.test"))
        client.post("/api/account/mcp-tokens", json={"name": "x"}, headers=eve)
        assert outbox.sent.pop().to == "eve@home.test"
        assert _claim(client, _asked(client, idp, email=KEPT), eve).status_code == 204
        assert [(mail.to, mail.kind) for mail in outbox.sent] == [(KEPT, "google_account_signs_in")]

        outbox.sent.clear()
        bo = signed_in(_account(mongo))
        assert _claim(client, _asked(client, idp, sub="bo"), bo).status_code == 204
        assert outbox.sent == []

    def test_to_one_account_only(self, client, mongo, idp):
        asked = _asked(client, idp)
        ana, eve = _account(mongo), _account(mongo)
        assert _claim(client, asked, signed_in(ana)).status_code == 204
        assert _refused(_claim(client, asked, signed_in(eve))) == (409, "SSO_ALREADY_LINKED")
        assert _refused(_create(client, asked)) == (400, "SIGN_UP_OVER")
        other = _asked(client, idp, sub="anas-other")
        assert _refused(_claim(client, other, signed_in(ana))) == (409, "SSO_PROVIDER_LINKED")


def test_no_line_of_the_question_names_anybody(client, idp, caplog):
    """As for a sign-in (`test_a_sign_in_logs_nothing_that_names_the_account`): nobody
    has agreed to anything yet."""
    with caplog.at_level(logging.INFO, logger="beats"):
        _asked(client, idp, sub="a-subject")
    assert caplog.records
    for record in caplog.records:
        for named in ("a-subject", "Ana", OTHER):
            assert named not in record.getMessage()
