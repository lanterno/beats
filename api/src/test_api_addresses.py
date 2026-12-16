"""Whose an address is, over HTTP (docs/account-controls.md § Addresses): which
account an invitation to one belongs to, and what the operator is told when it
could mean two. Nothing proves an address yet, so the tests write the proof."""

from datetime import UTC, datetime

import pytest
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from conftest import OPERATOR_ORIGIN
from organisation_helpers import _create_org, _invite, _join, _me, _new_user, _seeded_id


def _prove(mongo, user_id: str, address: str) -> None:
    proof = {"address": address, "proved_at": datetime.now(UTC).isoformat(), "signs_in": False}
    mongo.users.update_one({"_id": ObjectId(user_id)}, {"$push": {"emails": proof}})


class TestInvitations:
    def _waiting(self, client, headers) -> list:
        return client.get("/api/organisations/invitations", headers=headers).json()

    def test_an_address_somebody_proved_is_no_longer_the_one_who_typed_it(
        self, client, auth_headers, mongo
    ):
        org = _create_org(client, auth_headers)
        typed, holder = _new_user(), _new_user()
        address = _me(client, typed)["email"]
        invite = _invite(client, auth_headers, org["id"], email=address)
        assert len(self._waiting(client, typed)) == 1

        _prove(mongo, _seeded_id(holder), address)

        assert self._waiting(client, typed) == []
        assert _join(client, typed, invite["token"]).json()["code"] == "INVITE_NOT_FOUND"
        # The holder's main address is another one.
        assert len(self._waiting(client, holder)) == 1
        assert _join(client, holder, invite["token"]).status_code == 200

    def test_proving_one_address_keeps_the_main_ones_invitations(self, client, auth_headers, mongo):
        org = _create_org(client, auth_headers)
        person = _new_user()
        main = _me(client, person)["email"]
        _prove(mongo, _seeded_id(person), f"second-{main}")
        invite = _invite(client, auth_headers, org["id"], email=main)

        assert len(self._waiting(client, person)) == 1
        assert _join(client, person, invite["token"]).status_code == 200

    def test_a_blank_address_is_a_link_that_keeps_its_approval(self, client, auth_headers):
        """Anybody with the link would else join at once, as an admin here."""
        org = _create_org(client, auth_headers)
        for blank in ("  ", ""):
            invite = _invite(
                client, auth_headers, org["id"], email=blank, role="admin", requires_approval=True
            )
            assert (invite["email"], invite["requires_approval"]) == (None, True)
            assert _join(client, _new_user(), invite["token"]).json()["status"] != "joined"

    def test_one_account_holds_a_proved_address(self, client, mongo):
        first, second = _seeded_id(_new_user()), _seeded_id(_new_user())
        _prove(mongo, first, "one@example.test")
        with pytest.raises(DuplicateKeyError):
            _prove(mongo, second, "one@example.test")


class TestTheOperatorsLookup:
    def _post(self, operator_client, path: str, body: dict):
        resp = operator_client.post(
            f"/api/operator/{path}", json=body, headers={"Origin": OPERATOR_ORIGIN}
        )
        return resp

    def _account(self, mongo, email: str) -> str:
        made = mongo.users.insert_one({"email": email, "created_at": "2026-12-01T00:00:00+00:00"})
        return str(made.inserted_id)

    def test_the_account_that_proved_the_address_is_first_and_says_so(self, operator_client, mongo):
        typed = self._account(mongo, "Ana@example.test")
        holder = self._account(mongo, "work@example.test")
        _prove(mongo, holder, "ana@example.test")

        found = self._post(operator_client, "accounts/lookup", {"email": "ANA@example.test"}).json()
        assert [(m["id"], m["proved"]) for m in found] == [(holder, True), (typed, False)]

        # By id it is the account's own address that counts.
        [own] = self._post(operator_client, "accounts/lookup", {"id": holder}).json()
        assert own["proved"] is False
        page = operator_client.get(f"/api/operator/accounts/{holder}").json()
        assert page["proved_addresses"] == ["ana@example.test"]

    def test_a_mail_names_a_domain_in_ascii_where_the_person_did_not(self, operator_client, mongo):
        typed = self._account(mongo, "eva@bücher.example")
        asked = {"email": "eva@xn--bcher-kva.example"}
        found = self._post(operator_client, "accounts/lookup", asked).json()
        assert [m["id"] for m in found] == [typed]

    def test_an_address_two_accounts_carry_does_not_confirm_an_act_on_one(
        self, operator_client, mongo
    ):
        meant = self._account(mongo, "bo@example.test")
        args = {"user_id": meant, "reason": "asked to"}
        alone = self._post(operator_client, "commands/account.suspend/preview", {"args": args})
        assert alone.json()["confirm_with_id"] is False

        self._account(mongo, "Bo@example.test")
        shared = self._post(operator_client, "commands/account.suspend/preview", {"args": args})
        assert shared.json()["confirmation_required"] is True
        assert shared.json()["confirm_with_id"] is True

        def suspend(typed: str):
            return self._post(
                operator_client, "commands/account.suspend", {"args": args, "confirmation": typed}
            )

        assert suspend("bo@example.test").json()["code"] == "CONFIRMATION_MISMATCH"
        assert suspend(meant).status_code == 200
