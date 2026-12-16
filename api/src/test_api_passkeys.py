"""Passkey ceremonies over HTTP, from the options to the answer, with a passkey
held in software (`soft_passkey.py`): who may finish one, and what it leaves.

The refusals each stand for a way into somebody else's account.
"""

import json
from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId
from httpx import ASGITransport, AsyncClient
from webauthn.helpers import bytes_to_base64url

from api_helpers import signed_in
from beats.auth.storage import MongoCredentialStorage
from beats.soft_passkey import SoftPasskey

IDENTITY = {
    "provider": "idp",
    "issuer": "https://idp.example.test",
    "subject": "ana",
    "linked_at": "2026-12-01T00:00:00Z",
}


@pytest.fixture(autouse=True)
def _clean(mongo):
    yield
    mongo.users.delete_many({"email": {"$regex": "@passkeys.test$"}})
    mongo.credentials.delete_many({})


def _start(client, email: str = "ana@passkeys.test", name: str | None = "Ana"):
    return client.post("/api/auth/register/start", json={"email": email, "display_name": name})


def _finish(client, answer):
    return client.post("/api/auth/register/verify", json={"credential": answer})


def _account(mongo, **fields) -> str:
    doc = {"email": "ana@passkeys.test", "display_name": "Ana", **fields}
    return str(mongo.users.insert_one(doc).inserted_id)


def _subject(client, token: str) -> str:
    me = client.get("/api/account/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    return me.json()["email"]


class TestSigningUp:
    def test_the_account_is_made_when_the_passkey_is(self, client, mongo):
        options = _start(client).json()["options"]
        assert mongo.users.count_documents({"email": "ana@passkeys.test"}) == 0

        passkey = SoftPasskey()
        done = _finish(client, passkey.create(options))
        assert done.status_code == 200, done.text
        assert _subject(client, done.json()["token"]) == "ana@passkeys.test"
        user = mongo.users.find_one({"email": "ana@passkeys.test"})
        assert user["display_name"] == "Ana"
        assert mongo.credentials.find_one({"credential_id": passkey.id})["user_id"] == str(
            user["_id"]
        )

        options = client.get("/api/auth/login/options").json()["options"]
        back = client.post("/api/auth/login/verify", json={"credential": passkey.sign(options)})
        assert back.status_code == 200, back.text
        assert _subject(client, back.json()["token"]) == "ana@passkeys.test"

    @pytest.mark.parametrize(
        "typed",
        [
            "ana",
            "ana@gmail",
            "ana@passkeys.test, ben@passkeys.test",
            "Ana <ana@passkeys.test>",
            "ana@passkeys..test",
            "idp-0f3a@sso.INVALID",
            "a" * 250 + "@passkeys.test",
        ],
    )
    def test_takes_an_address(self, client, typed):
        refused = _start(client, typed)
        assert (refused.status_code, refused.json()["code"]) == (422, "EMAIL_INVALID")

    def test_an_account_a_provider_made_is_not_handed_over(self, client, mongo):
        """It has no passkey, which is not the same as no owner."""
        _account(mongo, identities=[IDENTITY])
        assert _start(client).status_code == 409
        assert mongo.credentials.count_documents({}) == 0

    def test_nor_one_with_a_proved_address(self, client, mongo):
        """Which may be what opens it."""
        proved = {"address": "ana@other.test", "proved_at": "2026-12-14T10:00:00Z"}
        _account(mongo, emails=[proved])
        assert _start(client).status_code == 409

    def test_nor_one_linked_while_the_sign_up_was_open(self, client, mongo):
        user_id = _account(mongo)
        options = _start(client).json()["options"]
        mongo.users.update_one({"_id": ObjectId(user_id)}, {"$set": {"identities": [IDENTITY]}})
        assert _finish(client, SoftPasskey().create(options)).status_code == 409
        assert mongo.credentials.count_documents({}) == 0

    def test_nor_one_that_lost_its_every_way_in(self, client, mongo):
        """Somebody was signed in to it once, so it is theirs, with no way
        back or not. Only a row nobody ever used is a sign-up left undone."""
        _account(mongo, last_seen_on="2026-12-14")
        assert _start(client).status_code == 409

    def test_a_sign_up_left_undone_keeps_its_address_from_nobody(self, client, mongo):
        """Until 2026-12-15 a start left a row, and those are still there. The
        account is made beside it, and is another: a session somebody got for
        the row must not open it."""
        old = _account(mongo)
        done = _finish(client, SoftPasskey().create(_start(client).json()["options"]))
        assert done.status_code == 200, done.text
        assert _subject(client, done.json()["token"]) == "ana@passkeys.test"
        made = {str(user["_id"]) for user in mongo.users.find({"email": "ana@passkeys.test"})}
        assert made - {old} == {kept["user_id"] for kept in mongo.credentials.find()}
        assert old in made
        # The address is somebody's now, whichever of the two is read first.
        assert _start(client).status_code == 409

    def test_an_older_apis_index_costs_the_sign_up_and_leaves_nothing(self, client, mongo):
        """One that starts beside this API builds its unique index again."""
        _account(mongo)
        options = _start(client).json()["options"]
        mongo.users.create_index("email", name="email_1", unique=True)
        try:
            assert _finish(client, SoftPasskey().create(options)).status_code == 409
        finally:
            mongo.users.drop_index("email_1")
        assert mongo.credentials.count_documents({}) == 0

    def test_nor_one_with_an_id_no_route_could_name(self, client, mongo):
        """The longest the standard allows is let in, and no longer one: it
        could never be removed."""
        for length, status in ((1024, 400), (1023, 200)):
            done = _finish(client, SoftPasskey(length).create(_start(client).json()["options"]))
            assert done.status_code == status, done.text

    def test_a_passkey_somebody_has_makes_no_account(self, client, mongo):
        passkey = SoftPasskey()
        _finish(client, passkey.create(_start(client).json()["options"]))
        options = _start(client, "ben@passkeys.test").json()["options"]
        assert _finish(client, passkey.create(options)).status_code == 400
        assert mongo.users.count_documents({"email": "ben@passkeys.test"}) == 0

    def test_two_sign_ups_for_one_address_make_one_account(self, client, mongo):
        first, second = (_start(client).json()["options"] for _ in range(2))
        winner = SoftPasskey()
        assert _finish(client, winner.create(second)).status_code == 200
        late = _finish(client, SoftPasskey().create(first))
        assert late.status_code == 409, late.text
        assert [c["credential_id"] for c in mongo.credentials.find()] == [winner.id]

    def test_two_that_finish_together_share_the_address_alone(self, client, mongo, monkeypatch):
        """Each gets an account of its own, and neither passkey ever opens the
        other's: not in between, when one is kept and its account isn't there."""
        ours, theirs = (_start(client).json()["options"] for _ in range(2))
        first, second = SoftPasskey(), SoftPasskey()
        sign_in = client.get("/api/auth/login/options").json()["options"]
        between = []
        keep = MongoCredentialStorage.save_credential

        async def keep_and_let_the_other_finish(self, *args, **kwargs):
            kept = await keep(self, *args, **kwargs)
            monkeypatch.setattr(MongoCredentialStorage, "save_credential", keep)
            answer = {"credential": second.sign(sign_in)}
            async with AsyncClient(
                transport=ASGITransport(app=client.app), base_url="http://testserver"
            ) as other:
                between.append(await other.post("/api/auth/login/verify", json=answer))
                answer = {"credential": first.create(ours)}
                between.append(await other.post("/api/auth/register/verify", json=answer))
            return kept

        monkeypatch.setattr(
            MongoCredentialStorage, "save_credential", keep_and_let_the_other_finish
        )
        assert _finish(client, second.create(theirs)).status_code == 200
        assert [response.status_code for response in between] == [401, 200]
        accounts = {str(user["_id"]) for user in mongo.users.find({"email": "ana@passkeys.test"})}
        owners = {kept["credential_id"]: kept["user_id"] for kept in mongo.credentials.find()}
        assert set(owners) == {first.id, second.id}
        assert len(accounts) == 2
        assert set(owners.values()) == accounts

    def test_two_people_at_once_do_not_break_each_other(self, client, mongo):
        ana = _start(client).json()["options"]
        ben = _start(client, "ben@passkeys.test", "Ben").json()["options"]
        for options, email in ((ana, "ana@passkeys.test"), (ben, "ben@passkeys.test")):
            done = _finish(client, SoftPasskey().create(options))
            assert done.status_code == 200, done.text
            assert _subject(client, done.json()["token"]) == email

    def test_a_start_is_finished_once(self, client):
        options = _start(client).json()["options"]
        assert _finish(client, SoftPasskey().create(options)).status_code == 200
        assert _finish(client, SoftPasskey().create(options)).status_code == 400

    def test_and_not_after_five_minutes(self, client, mongo):
        options = _start(client).json()["options"]
        mongo.webauthn_challenges.update_many(
            {}, {"$set": {"expires_at": datetime.now(UTC) - timedelta(seconds=1)}}
        )
        assert _finish(client, SoftPasskey().create(options)).status_code == 400
        assert mongo.users.count_documents({"email": "ana@passkeys.test"}) == 0

    @pytest.mark.parametrize(
        "data",
        [b"[" * 100_000, json.dumps({"challenge": "a" * 17_000_000}).encode()],
        ids=["nested", "long"],
    )
    def test_an_answer_no_browser_gives_is_refused(self, client, data):
        answer = {"id": "x", "response": {"clientDataJSON": bytes_to_base64url(data)}}
        assert _finish(client, answer).status_code == 400

    def test_a_passkey_that_does_not_check_out_leaves_no_account(self, client, mongo):
        answer = SoftPasskey().create(_start(client).json()["options"])
        answer["response"]["attestationObject"] = "AAAA"
        refused = _finish(client, answer)
        assert refused.status_code == 400, refused.text
        assert "verification failed" in refused.json()["detail"]
        assert mongo.users.count_documents({"email": "ana@passkeys.test"}) == 0


class TestAddingOne:
    """`/credentials/start` takes a recent sign-in. What it hands out has to be
    good for that sign-in alone, or an old session finishes another's."""

    def _add(self, client, headers, answer):
        return client.post(
            "/api/account/credentials/verify", json={"credential": answer}, headers=headers
        )

    def _options(self, client, headers):
        started = client.post("/api/account/credentials/start", headers=headers)
        assert started.status_code == 200, started.text
        return started.json()["options"]

    def test_by_the_sign_in_that_asked(self, client, mongo):
        """As many as it likes: one alone would lock the account out with it."""
        user_id = _account(mongo)
        ana = signed_in(user_id)
        first, second = SoftPasskey(), SoftPasskey()
        for passkey, held in ((first, []), (second, [first.id])):
            options = self._options(client, ana)
            assert [c["id"] for c in options["excludeCredentials"]] == held
            # No token: the caller holds a session already.
            assert self._add(client, ana, passkey.create(options)).json() == {"verified": True}
        assert mongo.credentials.count_documents({"user_id": user_id}) == 2

    def test_not_by_an_old_session_with_a_strangers_fresh_start(self, client, mongo):
        ana = _account(mongo)
        stranger = signed_in(_account(mongo, email="eve@passkeys.test"))
        stale = signed_in(ana, timedelta(hours=1))
        answer = SoftPasskey().create(self._options(client, stranger))
        assert self._add(client, stale, answer).status_code == 400
        assert mongo.credentials.count_documents({"user_id": ana}) == 0

    def test_nor_by_another_sign_in_to_the_same_account(self, client, mongo):
        ana = _account(mongo)
        answer = SoftPasskey().create(self._options(client, signed_in(ana)))
        stale = signed_in(ana, timedelta(hours=1))
        assert self._add(client, stale, answer).status_code == 400
        assert mongo.credentials.count_documents({}) == 0

    def test_nor_once_that_sign_in_was_ended_elsewhere(self, client, mongo):
        """This instance still has the account in its cache, as another one
        does for half a minute after a sign-out everywhere."""
        user_id = _account(mongo)
        ana = signed_in(user_id)
        answer = SoftPasskey().create(self._options(client, ana))
        mongo.users.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": {"sessions_valid_after": datetime.now(UTC) + timedelta(seconds=2)}},
        )
        assert self._add(client, ana, answer).status_code == 401
        assert mongo.credentials.count_documents({}) == 0

    def test_nor_with_what_a_sign_up_handed_out(self, client, mongo):
        ana = _account(mongo, identities=[IDENTITY])
        options = _start(client, "eve@passkeys.test").json()["options"]
        stale = signed_in(ana, timedelta(hours=1))
        assert self._add(client, stale, SoftPasskey().create(options)).status_code == 400
        assert mongo.credentials.count_documents({}) == 0


class TestSigningIn:
    def test_one_signature_signs_in_once(self, client, mongo):
        passkey = SoftPasskey()
        _finish(client, passkey.create(_start(client).json()["options"]))
        options = client.get("/api/auth/login/options").json()["options"]
        answer = {"credential": passkey.sign(options)}
        assert client.post("/api/auth/login/verify", json=answer).status_code == 200
        assert client.post("/api/auth/login/verify", json=answer).status_code == 401

    def test_a_passkey_whose_account_is_gone_signs_nobody_in(self, client, mongo):
        passkey = SoftPasskey()
        _finish(client, passkey.create(_start(client).json()["options"]))
        mongo.users.delete_many({"email": "ana@passkeys.test"})
        options = client.get("/api/auth/login/options").json()["options"]
        answer = {"credential": passkey.sign(options)}
        assert client.post("/api/auth/login/verify", json=answer).status_code == 401
