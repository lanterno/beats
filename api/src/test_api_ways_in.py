"""Confirming it's you and removing a way in, over HTTP, with passkeys that
really sign (`soft_passkey.py`) and a provider that really answers
(`fake_idp.py`). The rule itself is `beats/test_ways_in.py`'s."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId
from pymongo import AsyncMongoClient

from api_helpers import signed_in
from beats.auth import account_access
from beats.domain.accounts import AccountService
from beats.infrastructure.repositories import MongoUserRepository
from beats.infrastructure.ways_in import MongoWaysIn
from beats.settings import settings
from beats.soft_passkey import SoftPasskey
from fake_idp import ISSUER, REDIRECT_URI, FakeIdP


def _days_ago(days: float) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).replace(tzinfo=None).isoformat()


class TestWaysIn:
    @pytest.fixture(autouse=True)
    def _account(self, mongo, monkeypatch):
        from beats.api.ways_in import get_oidc_registry
        from beats.auth.oidc import OIDCRegistry
        from server import app

        self.idp = FakeIdP(provider_id="work", name="Work")
        registry = OIDCRegistry([self.idp.provider()])
        app.dependency_overrides[get_oidc_registry] = lambda: registry
        monkeypatch.setattr(settings, "oidc_redirect_uri", REDIRECT_URI)
        self.mongo = mongo
        self.id = str(mongo.users.insert_one({"email": "ana@ways.test"}).inserted_id)
        self.headers = signed_in(self.id)
        yield
        app.dependency_overrides.pop(get_oidc_registry, None)
        mongo.users.delete_many({"email": {"$regex": "@ways.test$"}})
        mongo.credentials.delete_many({})
        mongo.sso_flows.delete_many({})

    def _passkey(self, days: float) -> SoftPasskey:
        passkey = SoftPasskey()
        self.mongo.credentials.insert_one(passkey.stored_for(self.id, _days_ago(days)))
        return passkey

    def _link(self, days: float, sub: str = "ana") -> None:
        identity = {
            "provider": "work",
            "issuer": ISSUER,
            "subject": sub,
            "email": "ana@work.test",
            "linked_at": _days_ago(days) + "+00:00",
        }
        self.mongo.users.update_one({"_id": ObjectId(self.id)}, {"$push": {"identities": identity}})

    def _act(self, client, act: str, kind: str, id: str, by: SoftPasskey, headers=None):
        headers = headers or self.headers
        options = client.post("/api/account/reauth/options", headers=headers).json()["options"]
        return client.post(
            "/api/account/ways-in",
            json={"act": act, "kind": kind, "id": id, "credential": by.sign(options)},
            headers=headers,
        )

    def _through_provider(self, client, act=None, *, sub="ana", finish_as=None):
        started = client.post(
            "/api/account/reauth/provider/work", json={"act": act}, headers=self.headers
        )
        assert started.status_code == 200, started.text
        code = self.idp.issue_code(started.json()["authorize_url"], sub=sub)
        return client.post(
            "/api/auth/sso/complete",
            json={"code": code, "state": started.json()["state"]},
            headers=self.headers if finish_as is None else finish_as,
        )

    def _ways(self, client) -> dict[str, dict]:
        me = client.get("/api/account/me", headers=self.headers)
        assert me.status_code == 200, me.text
        return {way["id"]: way for way in me.json()["ways_in"]}

    def _signs_in(self, client, passkey: SoftPasskey) -> bool:
        options = client.get("/api/auth/login/options").json()["options"]
        done = client.post("/api/auth/login/verify", json={"credential": passkey.sign(options)})
        assert done.status_code in (200, 401), done.text
        return done.status_code == 200

    def _a_week_later(self) -> None:
        past = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
        self.mongo.credentials.update_many({"going": {"$ne": None}}, {"$set": {"going.at": past}})
        self.mongo.users.update_many(
            {"identities.going": {"$ne": None}}, {"$set": {"identities.$[].going.at": past}}
        )

    # -------- by a passkey --------

    def test_a_strangers_passkey_goes_at_once(self, client):
        mine, strangers = self._passkey(30), self._passkey(1)
        assert self._ways(client)[strangers.id]["goes_now_with"] == [
            {"kind": "passkey", "id": mine.id}
        ]
        done = self._act(client, "remove", "passkey", strangers.id, mine)
        assert done.status_code == 200, done.text
        assert done.json()["goes_at"] is None
        assert list(self._ways(client)) == [mine.id]
        assert not self._signs_in(client, strangers)

    def test_mine_stays_for_a_week_when_the_stranger_asks(self, client):
        mine, strangers = self._passkey(30), self._passkey(1)
        assert self._ways(client)[mine.id]["goes_now_with"] == []
        done = self._act(client, "remove", "passkey", mine.id, strangers)
        assert done.status_code == 200, done.text
        assert self._ways(client)[mine.id]["goes_at"] == done.json()["goes_at"] is not None
        assert self._signs_in(client, mine)

        kept = self._act(client, "keep", "passkey", mine.id, mine)
        assert (kept.status_code, kept.json()["goes_at"]) == (200, None)
        self._a_week_later()
        assert self._signs_in(client, mine)

    def test_and_signs_nobody_in_after_it(self, client):
        mine, newer = self._passkey(30), self._passkey(1)
        self._act(client, "remove", "passkey", mine.id, newer)
        self._a_week_later()
        assert not self._signs_in(client, mine)
        assert list(self._ways(client)) == [newer.id]

    def test_the_last_one_stays(self, client):
        mine = self._passkey(100)
        assert self._ways(client)[mine.id]["only"] is True
        refused = self._act(client, "remove", "passkey", mine.id, mine)
        assert (refused.status_code, refused.json()["code"]) == (409, "ONLY_WAY_IN")
        assert self._signs_in(client, mine)

    def test_another_accounts_passkey_signs_for_nothing(self, client):
        mine, eve = self._passkey(30), SoftPasskey()
        self._passkey(1)
        eve_id = str(self.mongo.users.insert_one({"email": "eve@ways.test"}).inserted_id)
        self.mongo.credentials.insert_one(eve.stored_for(eve_id))
        refused = self._act(client, "remove", "passkey", mine.id, eve)
        assert (refused.status_code, refused.json()["code"]) == (400, "REAUTH_FAILED")
        assert mine.id in self._ways(client)
        # Nor does one reach into another account.
        theirs = self._act(client, "remove", "passkey", eve.id, mine)
        assert (theirs.status_code, theirs.json()["code"]) == (404, "WAY_IN_NOT_FOUND")

    def test_one_answer_signs_for_one_act(self, client):
        mine, second, third = self._passkey(30), self._passkey(2), self._passkey(1)
        options = client.post("/api/account/reauth/options", headers=self.headers).json()
        answer = mine.sign(options["options"])
        sent = [
            client.post(
                "/api/account/ways-in",
                json={"act": "remove", "kind": "passkey", "id": p.id, "credential": answer},
                headers=self.headers,
            ).status_code
            for p in (second, third)
        ]
        assert sent == [200, 400]

    def test_not_in_a_session_ended_elsewhere(self, client):
        """This instance may have the account in its cache for half a minute."""
        mine, other = self._passkey(30), self._passkey(1)
        self._ways(client)
        self.mongo.users.update_one(
            {"_id": ObjectId(self.id)},
            {"$set": {"sessions_valid_after": datetime.now(UTC) + timedelta(seconds=2)}},
        )
        assert self._act(client, "remove", "passkey", other.id, mine).status_code == 401
        assert self.mongo.credentials.count_documents({}) == 2

    def test_nor_does_such_a_session_come_back_by_confirming(self, client):
        """The token it would be given is signed in now, after the cut."""
        mine = self._passkey(30)
        options = client.post("/api/account/reauth/options", headers=self.headers).json()
        self.mongo.users.update_one(
            {"_id": ObjectId(self.id)},
            {"$set": {"sessions_valid_after": datetime.now(UTC) + timedelta(seconds=2)}},
        )
        answer = {"credential": mine.sign(options["options"])}
        ended = client.post("/api/account/reauth/verify", json=answer, headers=self.headers)
        assert (ended.status_code, ended.json()["code"]) == (401, "INVALID_TOKEN")

    def test_a_strangers_session_does_not_use_up_the_persons_attempts(self, client):
        """The person has the week to say no, and must get a word in."""
        mine, strangers = self._passkey(30), self._passkey(1)
        self._act(client, "remove", "passkey", mine.id, strangers)
        answers = [
            client.post("/api/account/reauth/options", headers=self.headers) for _ in range(10)
        ]
        assert answers[-1].status_code == 429
        kept = self._act(client, "keep", "passkey", mine.id, mine, signed_in(self.id))
        assert kept.status_code == 200, kept.text

    def test_a_suspension_holds_the_days_up(self, client):
        """The person, locked out meanwhile, could not say no. Their own try at
        signing in must not carry it out either."""
        mine, strangers = self._passkey(30), self._passkey(1)
        self._act(client, "remove", "passkey", mine.id, strangers)
        self.mongo.users.update_one(
            {"_id": ObjectId(self.id)}, {"$set": {"suspended_at": datetime.now(UTC)}}
        )
        self._a_week_later()
        options = client.get("/api/auth/login/options").json()["options"]
        refused = client.post("/api/auth/login/verify", json={"credential": mine.sign(options)})
        assert (refused.status_code, refused.json()["code"]) == (403, "ACCOUNT_SUSPENDED")

        async def lift():
            db = AsyncMongoClient(settings.db_dsn)
            accounts = MongoUserRepository(db[settings.db_name].users)
            removals = MongoWaysIn(db[settings.db_name], ())
            await AccountService(accounts, removals=removals).unsuspend(self.id)
            await db.close()

        asyncio.run(lift())
        account_access.clear()
        assert self._signs_in(client, mine)
        assert self._ways(client)[mine.id]["goes_at"] is not None

    def test_a_session_alone_removes_nothing(self, client):
        """The routes a web app from before still calls say what to do."""
        self._passkey(30)
        other = self._passkey(1)
        self._link(1)
        for path in (f"credentials/{other.id}", "sso/work"):
            refused = client.delete(f"/api/account/{path}", headers=self.headers)
            assert (refused.status_code, refused.json()["code"]) == (403, "REAUTH_REQUIRED")
            assert "Reload" in refused.json()["detail"]
        assert len(self._ways(client)) == 3

    # -------- through a provider --------

    def test_a_provider_renews_the_sign_in(self, client):
        self._link(30)
        self.headers = stale = signed_in(self.id, timedelta(hours=1))
        start = "/api/account/credentials/start"
        assert client.post(start, headers=stale).status_code == 403
        done = self._through_provider(client)
        assert done.status_code == 200, done.text
        assert (done.json()["intent"], done.json()["created"]) == ("confirm", False)
        renewed = {"Authorization": f"Bearer {done.json()['token']}"}
        assert client.post(start, headers=renewed).status_code == 200
        # As a refresh does, it ends the one it stands in for.
        assert client.get("/api/account/me", headers=stale).status_code == 401

    def test_and_signs_for_a_removal(self, client):
        self._link(30)
        newer = self._passkey(1)
        act = {"act": "remove", "kind": "passkey", "id": newer.id}
        done = self._through_provider(client, act)
        assert done.status_code == 200, done.text
        assert done.json()["done"] == {"act": act, "goes_at": None}
        assert done.json()["token"] is None
        assert list(self._ways(client)) == ["work"]

    def test_the_identity_itself_goes_and_signs_nobody_in(self, client):
        self._link(1)
        mine = self._passkey(30)
        assert self._act(client, "remove", "provider", "work", mine).status_code == 200
        assert list(self._ways(client)) == [mine.id]

    def test_one_whose_week_is_over_opens_the_account_no_more(self, client):
        self._link(30)
        newer = self._passkey(1)
        done = self._act(client, "remove", "provider", "work", newer)
        assert done.json()["goes_at"] is not None
        self._a_week_later()
        started = client.post("/api/auth/sso/work/start").json()
        code = self.idp.issue_code(started["authorize_url"], sub="ana")
        refused = client.post(
            "/api/auth/sso/complete", json={"code": code, "state": started["state"]}
        )
        assert (refused.status_code, refused.json()["code"]) == (403, "SSO_SIGNUP_CLOSED")

    def test_only_an_identity_the_account_has(self, client):
        """The one the browser is signed in to may be somebody else's."""
        self._link(30)
        refused = self._through_provider(client, sub="eve")
        assert (refused.status_code, refused.json()["code"]) == (403, "SSO_NOT_YOURS")

    def test_a_provider_that_does_not_vouch_ends_no_session(self, client):
        """A 401 is the end of one to the app."""
        self._link(30)
        started = client.post(
            "/api/account/reauth/provider/work", json={"act": None}, headers=self.headers
        ).json()
        refused = client.post(
            "/api/auth/sso/complete",
            json={"code": "never-issued", "state": started["state"]},
            headers=self.headers,
        )
        assert (refused.status_code, refused.json()["code"]) == (400, "SSO_REJECTED")

    def test_only_in_the_session_that_asked(self, client):
        self._link(30)
        newer = self._passkey(1)
        act = {"act": "remove", "kind": "passkey", "id": newer.id}
        for other in (signed_in(self.id), {}):
            refused = self._through_provider(client, act, finish_as=other)
            assert (refused.status_code, refused.json()["code"]) == (403, "SSO_SESSION_MISMATCH")
        assert newer.id in self._ways(client)

    def test_a_dropped_provider_confirms_and_counts_for_nothing(self, client):
        mine = self._passkey(1)
        self._link(30)
        self.mongo.users.update_one(
            {"_id": ObjectId(self.id)}, {"$set": {"identities.0.provider": "dropped"}}
        )
        ways = self._ways(client)
        assert (ways["dropped"]["signs_in"], ways["dropped"]["confirms"]) == (False, False)
        assert ways[mine.id]["only"] is True
        assert ways[mine.id]["goes_now_with"] == []
