"""What a person is told by mail as a way into their account comes, goes or stays
(docs/account-controls.md § What is mailed). An address's own changes are
`test_api_own_addresses.py`'s, and who may remove what `test_api_ways_in.py`'s."""

from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId

from api_helpers import signed_in
from beats.auth.oidc import OIDCRegistry
from beats.settings import settings
from beats.soft_passkey import SoftPasskey
from fake_idp import ISSUER, REDIRECT_URI, FakeIdP
from mcp_helpers import _approve, _document, _exchange, _landed, describing

HOME, WORK, TYPED = "ana@home.test", "ana@work.test", "ana@typed.test"
# Written by whoever adds the thing, who may be a stranger.
CHOSEN = "Call 555-0100 now"


@pytest.fixture(autouse=True)
def _clean(mongo):
    yield
    mongo.users.delete_many({"email": {"$regex": "\\.test$"}})
    for name in ("credentials", "sso_flows", "email_code_counts", "mcp_tokens", "oauth_tokens"):
        mongo[name].delete_many({})
    mongo.oauth_codes.delete_many({})
    mongo.former_addresses.delete_many({})
    mongo.device_registrations.delete_many({})


def _account(mongo, *proved: str) -> str:
    emails = [{"address": a, "proved_at": "2026-12-01T00:00:00Z"} for a in proved]
    return str(mongo.users.insert_one({"email": TYPED, "emails": emails}).inserted_id)


@pytest.fixture
def ana(mongo) -> str:
    return _account(mongo, HOME, WORK)


@pytest.fixture
def idp(client, monkeypatch):
    from beats.api.ways_in import get_oidc_registry

    idp = FakeIdP(provider_id="work", name="Work")
    registry = OIDCRegistry([idp.provider()])
    client.app.dependency_overrides[get_oidc_registry] = lambda: registry
    monkeypatch.setattr(settings, "oidc_redirect_uri", REDIRECT_URI)
    yield idp
    del client.app.dependency_overrides[get_oidc_registry]


def _passkey(mongo, user_id: str, days: int) -> SoftPasskey:
    passkey = SoftPasskey()
    added = (datetime.now(UTC) - timedelta(days=days)).replace(tzinfo=None).isoformat()
    mongo.credentials.insert_one(passkey.stored_for(user_id, added))
    return passkey


def _act(client, headers, act: str, passkey: SoftPasskey, by: SoftPasskey):
    options = client.post("/api/account/reauth/options", headers=headers).json()["options"]
    signed = {"act": act, "kind": "passkey", "id": passkey.id, "credential": by.sign(options)}
    return client.post("/api/account/ways-in", json=signed, headers=headers)


def _through(client, idp, headers, start: str, body: dict | None = None):
    started = client.post(start, json=body, headers=headers).json()
    code = idp.issue_code(started["authorize_url"], sub="ana")
    finish = {"code": code, "state": started["state"]}
    return client.post("/api/auth/sso/complete", json=finish, headers=headers)


def _told(outbox) -> list[tuple[str, str]]:
    """Who was told what since it was last asked, having checked that no mail holds a
    name somebody chose."""
    assert not any(CHOSEN in mail.text + mail.subject for mail in outbox.sent)
    told = sorted((mail.to, mail.kind) for mail in outbox.sent)
    outbox.sent.clear()
    return told


def _both(kind: str) -> list[tuple[str, str]]:
    return [(HOME, kind), (WORK, kind)]


class TestWhatIsAdded:
    def _add_passkey(self, client, headers):
        started = client.post("/api/account/credentials/start", headers=headers).json()
        answer = SoftPasskey().create(started["options"])
        return client.post(
            "/api/account/credentials/verify",
            json={"credential": answer, "device_name": CHOSEN},
            headers=headers,
        )

    def test_a_passkey(self, client, ana, outbox):
        assert self._add_passkey(client, signed_in(ana)).status_code == 200
        assert _told(outbox) == _both("passkey_added")

    def test_a_linked_sign_in_once(self, client, ana, outbox, idp):
        for told in (_both("sign_in_linked"), []):
            done = _through(client, idp, signed_in(ana), "/api/account/sso/work/link")
            assert done.status_code == 200, done.text
            assert _told(outbox) == told

    def test_an_assistant_given_a_token(self, client, ana, outbox):
        made = client.post("/api/account/mcp-tokens", json={"name": CHOSEN}, headers=signed_in(ana))
        assert made.status_code == 201, made.text
        assert _told(outbox) == _both("assistant_connected")

    def test_an_api_key(self, client, ana, outbox):
        body = {"name": CHOSEN, "tz": "UTC"}
        made = client.post("/api/account/api-keys", json=body, headers=signed_in(ana))
        assert made.status_code == 201, made.text
        assert _told(outbox) == _both("api_key_made")

    def test_an_assistant_that_signs_in_once_it_is_in(self, client, ana, outbox):
        with describing(client, _document(client_name=CHOSEN)):
            allowed = _approve(client, signed_in(ana))
            assert allowed.status_code == 200, allowed.text
            assert _told(outbox) == []
            code = _landed(allowed.json()["redirect_to"])["code"]
            assert _exchange(client, code).status_code == 200
        assert _told(outbox) == _both("assistant_connected")

    def test_a_device(self, client, ana, outbox):
        code = client.post("/api/device/pair/code", headers=signed_in(ana)).json()["code"]
        assert _told(outbox) == []
        paired = client.post(
            "/api/device/pair/exchange", json={"code": code, "device_name": CHOSEN}
        )
        assert paired.status_code == 200, paired.text
        assert _told(outbox) == _both("device_paired")

    def test_nobody_by_an_address_only_typed(self, client, mongo, outbox):
        assert self._add_passkey(client, signed_in(_account(mongo))).status_code == 200
        assert _told(outbox) == []

    def test_is_added_when_no_mail_goes_out(self, client, mongo, ana, outbox):
        outbox.down = True
        assert self._add_passkey(client, signed_in(ana)).status_code == 200
        assert mongo.credentials.count_documents({"user_id": ana}) == 1


class TestWhatGoes:
    def test_at_once_and_mail_holds_it_up_for_nobody(self, client, mongo, ana, outbox):
        mine, strangers, another = (_passkey(mongo, ana, days) for days in (30, 2, 1))
        headers = signed_in(ana)
        assert _act(client, headers, "remove", strangers, mine).json()["goes_at"] is None
        assert _told(outbox) == _both("way_in_removed")
        outbox.down = True
        assert _act(client, headers, "remove", another, mine).status_code == 200
        assert [c["credential_id"] for c in mongo.credentials.find()] == [mine.id]

    def test_in_a_week_and_the_day_is_said(self, client, mongo, ana, outbox):
        mine, strangers = _passkey(mongo, ana, 30), _passkey(mongo, ana, 1)
        headers = signed_in(ana)
        going = _act(client, headers, "remove", mine, strangers)
        day = datetime.fromisoformat(going.json()["goes_at"]).astimezone(UTC)
        assert f"{day:%B} {day.day}, {day.year} at {day:%H:%M} UTC" in outbox.sent[0].text
        assert _told(outbox) == _both("way_in_going")
        # Asked again it goes on the same day, which they know.
        assert _act(client, headers, "remove", mine, strangers).status_code == 200
        assert _told(outbox) == []

        assert _act(client, headers, "keep", mine, mine).status_code == 200
        assert _told(outbox) == _both("way_in_kept")
        assert _act(client, headers, "keep", mine, mine).status_code == 200
        assert _told(outbox) == []

    @pytest.mark.parametrize("how", ["no mail goes out", "they were told too much today"])
    def test_its_week_does_not_begin_untold(self, client, mongo, ana, outbox, monkeypatch, how):
        mine, strangers = _passkey(mongo, ana, 30), _passkey(mongo, ana, 1)
        headers = signed_in(ana)
        if how == "no mail goes out":
            outbox.down = True
        else:
            monkeypatch.setattr("beats.api.notices.A_DAY_ON_AN_ACCOUNT", 1)
            _act(client, headers, "remove", _passkey(mongo, ana, 2), mine)
        refused = _act(client, headers, "remove", mine, strangers)
        assert (refused.status_code, refused.json()["code"]) == (409, "MAIL_FAILED")
        me = client.get("/api/account/me", headers=headers).json()
        assert [way["goes_at"] for way in me["ways_in"]] == [None, None]

    def test_the_address_proved_first_is_the_one_that_has_to_take_it(
        self, client, mongo, ana, outbox
    ):
        """Any other may be the stranger's own, proved before they added their passkey."""
        mine, strangers = _passkey(mongo, ana, 30), _passkey(mongo, ana, 1)
        since = {"emails.0.proved_at": "2026-12-02T00:00:00Z"}
        mongo.users.update_one({"_id": ObjectId(ana)}, {"$set": since})
        headers = signed_in(ana)
        outbox.refuses = {WORK}
        refused = _act(client, headers, "remove", mine, strangers)
        assert (refused.status_code, refused.json()["code"]) == (409, "MAIL_FAILED")
        assert _told(outbox) == []

        outbox.refuses = {HOME}
        assert _act(client, headers, "remove", mine, strangers).json()["goes_at"] is not None
        assert _told(outbox) == [(WORK, "way_in_going")]

    def test_an_address_taken_off_lately_is_told_too(self, client, mongo, ana, outbox):
        mine, strangers = _passkey(mongo, ana, 30), _passkey(mongo, ana, 1)
        headers = signed_in(ana)
        off = client.post("/api/account/addresses/remove", json={"address": HOME}, headers=headers)
        assert off.status_code == 204
        outbox.sent.clear()
        assert _act(client, headers, "remove", mine, strangers).json()["goes_at"] is not None
        assert _told(outbox) == _both("way_in_going")

    @pytest.mark.parametrize("taken", [True, False])
    def test_the_only_one_proved_is_told_though_it_was_taken_off(
        self, client, mongo, outbox, taken
    ):
        """It may be gone for good, so its mail is not what the week waits for."""
        user_id = _account(mongo, HOME)
        mine, strangers = _passkey(mongo, user_id, 30), _passkey(mongo, user_id, 1)
        headers = signed_in(user_id)
        client.post("/api/account/addresses/remove", json={"address": HOME}, headers=headers)
        outbox.sent.clear()
        outbox.refuses = set() if taken else {HOME}
        assert _act(client, headers, "remove", mine, strangers).json()["goes_at"] is not None
        assert _told(outbox) == ([(HOME, "way_in_going")] if taken else [])

    def test_one_proved_again_and_taken_off_again_keeps_its_first_day(
        self, client, mongo, ana, outbox
    ):
        headers = signed_in(ana)
        for proved_at in ("2026-12-01T00:00:00Z", "2026-12-16T00:00:00Z"):
            again = {"address": HOME, "proved_at": proved_at}
            mongo.users.update_one({"_id": ObjectId(ana)}, {"$pull": {"emails": {"address": HOME}}})
            mongo.users.update_one({"_id": ObjectId(ana)}, {"$push": {"emails": again}})
            off = {"address": HOME}
            client.post("/api/account/addresses/remove", json=off, headers=headers)
        (kept,) = mongo.former_addresses.find({"user_id": ana})
        assert kept["proved_at"].day == 1

    def test_of_many_taken_off_only_those_proved_first(self, client, mongo, outbox):
        """Any number of a stranger's would use up everybody's mails of the day."""
        user_id = _account(mongo)
        mine, strangers = _passkey(mongo, user_id, 30), _passkey(mongo, user_id, 1)
        now = datetime.now(UTC)
        for n in (4, 1, 3, 2):
            proved = {"proved_at": now - timedelta(days=10 - n), "removed_at": now}
            address = {"user_id": user_id, "address": f"{n}@home.test"}
            mongo.former_addresses.insert_one(address | proved)
        _act(client, signed_in(user_id), "remove", mine, strangers)
        assert _told(outbox) == [(f"{n}@home.test", "way_in_going") for n in (1, 2, 3)]

    def test_its_week_begins_where_nobody_can_be_told(self, client, mongo, outbox):
        user_id = _account(mongo)
        mine, strangers = _passkey(mongo, user_id, 30), _passkey(mongo, user_id, 1)
        going = _act(client, signed_in(user_id), "remove", mine, strangers)
        assert going.json()["goes_at"] is not None
        assert _told(outbox) == []

    def test_through_a_provider_too(self, client, mongo, ana, outbox, idp):
        passkey = _passkey(mongo, ana, 1)
        identity = {
            "provider": "work",
            "issuer": ISSUER,
            "subject": "ana",
            "linked_at": "2026-12-01T00:00:00Z",
        }
        mongo.users.update_one({"_id": ObjectId(ana)}, {"$set": {"identities": [identity]}})
        done = _through(
            client,
            idp,
            signed_in(ana),
            "/api/account/reauth/provider/work",
            {"act": {"act": "remove", "kind": "passkey", "id": passkey.id}},
        )
        assert done.status_code == 200, done.text
        assert _told(outbox) == _both("way_in_removed")
