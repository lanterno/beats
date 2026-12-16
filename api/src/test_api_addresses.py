"""Whose an address is, over HTTP (docs/account-controls.md § Addresses): which
account an invitation to one belongs to, and what the operator is told when it
could mean two. The tests write the proof themselves."""

from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from api_helpers import signed_in
from beats.domain.addresses import invented_address
from conftest import OPERATOR_ORIGIN
from organisation_helpers import _create_org, _invite, _join, _me, _new_user, _seeded_id


def _prove(mongo, user_id: str, address: str) -> None:
    proof = {"address": address, "proved_at": datetime.now(UTC).isoformat()}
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


class TestWhatAnOrganisationIsToldOfAnAddress:
    """Where mail is sent, so that a person could have proved it."""

    def _members(self, client, headers, org: dict) -> dict[str, dict]:
        rows = client.get(f"/api/organisations/{org['id']}/members", headers=headers).json()
        return {row["user_id"]: row for row in rows}

    def _waiting(self, client, headers) -> list:
        return client.get("/api/organisations/invitations", headers=headers).json()

    def _confirm(self, client, outbox, headers, address: str) -> None:
        base = "/api/account/addresses"
        asked = client.post(f"{base}/code", json={"address": address}, headers=headers)
        typed = {"ticket": asked.json()["ticket"], "code": outbox.code}
        assert client.post(f"{base}/prove", json=typed, headers=headers).status_code == 200

    def test_an_invitation_is_shown_once_proved_and_taken_without(
        self, client, auth_headers, mongo, outbox
    ):
        org = _create_org(client, auth_headers)
        person = signed_in(str(mongo.users.insert_one({"email": "Ana@org.test"}).inserted_id))
        invite = _invite(client, auth_headers, org["id"], email="ana@org.test")
        assert self._waiting(client, person) == []
        assert _join(client, person, invite["token"]).status_code == 200
        assert (
            self._members(client, auth_headers, org)[_seeded_id(person)]["email_confirmed"] is False
        )

        other = _create_org(client, auth_headers, name="Other")
        _invite(client, auth_headers, other["id"], email="ana@org.test")
        self._confirm(client, outbox, person, "ana@org.test")

        assert len(self._waiting(client, person)) == 1
        assert self._members(client, auth_headers, org)[_seeded_id(person)]["email_confirmed"]

    def test_the_address_it_invited_is_the_one_it_sees(self, client, auth_headers, mongo, outbox):
        org = _create_org(client, auth_headers)
        person = signed_in(str(mongo.users.insert_one({"email": "private@org.test"}).inserted_id))
        self._confirm(client, outbox, person, "work@org.test")
        invite = _invite(client, auth_headers, org["id"], email="work@org.test")
        assert _join(client, person, invite["token"]).status_code == 200

        def seen() -> dict:
            return self._members(client, auth_headers, org)[_seeded_id(person)]

        # With no name of their own, the address is the name too.
        assert (seen()["name"], seen()["email"]) == ("work@org.test", "work@org.test")
        assert seen()["email_confirmed"] is True

        mongo.users.update_one({"email": "private@org.test"}, {"$set": {"emails": []}})
        assert seen()["email_confirmed"] is True

    def test_a_request_says_it_and_hands_it_on(self, client, auth_headers, mongo, outbox):
        org = _create_org(client, auth_headers)
        person = signed_in(str(mongo.users.insert_one({"email": "Bo@org.test"}).inserted_id))
        link = _invite(client, auth_headers, org["id"], requires_approval=True)
        _join(client, person, link["token"])

        def asking() -> dict:
            path = f"/api/organisations/{org['id']}/requests"
            (one,) = client.get(path, headers=auth_headers).json()
            return one

        assert asking()["email_confirmed"] is False
        self._confirm(client, outbox, person, "bo@org.test")
        assert asking()["email_confirmed"] is True

        path = f"/api/organisations/{org['id']}/requests/{asking()['id']}"
        client.post(path, json={"decision": "approved"}, headers=auth_headers)
        assert self._members(client, auth_headers, org)[_seeded_id(person)]["email_confirmed"]

    def test_one_marked_before_they_had_proved_it_is_marked_as_it_is_read(
        self, client, auth_headers, mongo, outbox
    ):
        """As when the two were at the same moment: nothing told the organisation."""
        org = _create_org(client, auth_headers)
        person = signed_in(str(mongo.users.insert_one({"email": "Cy@org.test"}).inserted_id))
        self._confirm(client, outbox, person, "cy@org.test")
        link = _invite(client, auth_headers, org["id"])
        _join(client, person, link["token"])
        member = {"user_id": _seeded_id(person)}
        mongo.org_members.update_one(member, {"$set": {"email_proved": False}})

        assert self._members(client, auth_headers, org)[_seeded_id(person)]["email_confirmed"]
        assert mongo.org_members.find_one(member)["email_proved"] is True

    def test_a_request_left_over_does_not_undo_an_invitation_taken_since(
        self, client, auth_headers, mongo, outbox
    ):
        org = _create_org(client, auth_headers)
        person = signed_in(str(mongo.users.insert_one({"email": "own@org.test"}).inserted_id))
        link = _invite(client, auth_headers, org["id"], requires_approval=True)
        _join(client, person, link["token"])
        self._confirm(client, outbox, person, "job@org.test")
        invite = _invite(client, auth_headers, org["id"], email="job@org.test", role="admin")
        assert _join(client, person, invite["token"]).status_code == 200

        path = f"/api/organisations/{org['id']}/requests"
        for left in client.get(path, headers=auth_headers).json():
            decided = {"decision": "approved"}
            client.post(f"{path}/{left['id']}", json=decided, headers=auth_headers)
        row = self._members(client, auth_headers, org)[_seeded_id(person)]
        assert (row["email"], row["role"]) == ("job@org.test", "admin")
        assert row["email_confirmed"] is True

    def test_nothing_is_said_where_nobody_could_have(self, client, auth_headers, mongo, outbox):
        org = _create_org(client, auth_headers)
        invented = signed_in(str(mongo.users.insert_one({"email": invented_address()}).inserted_id))
        link = _invite(client, auth_headers, org["id"])
        assert _join(client, invented, link["token"]).status_code == 200
        row = self._members(client, auth_headers, org)[_seeded_id(invented)]
        assert row["email_confirmed"] is None

    def test_nothing_is_said_without_mail(self, client, auth_headers):
        org = _create_org(client, auth_headers)
        (row,) = self._members(client, auth_headers, org).values()
        assert row["email_confirmed"] is None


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
        assert [(a["address"], a["proved_at"] is not None) for a in page["addresses"]] == [
            ("ana@example.test", True),
            ("work@example.test", False),
        ]

    def test_one_taken_off_still_finds_the_account_for_30_days(
        self, client, operator_client, mongo
    ):
        owner = self._account(mongo, "Owner@example.test")
        _prove(mongo, owner, "owner@example.test")
        _prove(mongo, owner, "stranger@example.test")
        for act, address in (("main", "stranger@example.test"), ("remove", "owner@example.test")):
            done = client.post(
                f"/api/account/addresses/{act}", json={"address": address}, headers=signed_in(owner)
            )
            assert done.is_success, done.text

        def lookup() -> list[dict]:
            asked = {"email": "Owner@example.test"}
            return self._post(operator_client, "accounts/lookup", asked).json()

        (found,) = lookup()
        assert (found["id"], found["proved"]) == (owner, False)
        assert found["proved_at"]
        assert found["removed_at"]
        page = operator_client.get(f"/api/operator/accounts/{owner}").json()
        assert [(a["address"], a["removed_at"] is not None) for a in page["addresses"]] == [
            ("stranger@example.test", False),
            ("owner@example.test", True),
        ]

        # Its holder may have made an account with it since: that one is first.
        other = self._account(mongo, "owner@example.test")
        assert [m["id"] for m in lookup()] == [other, owner]

        long_ago = {"removed_at": datetime.now(UTC) - timedelta(days=31)}
        mongo.former_addresses.update_many({}, {"$set": long_ago})
        assert [m["id"] for m in lookup()] == [other]

    def test_a_main_one_only_typed_is_kept_when_another_takes_its_place(
        self, client, operator_client, mongo
    ):
        owner = self._account(mongo, "Typed@example.test")
        _prove(mongo, owner, "new@example.test")
        for _ in range(2):  # The second finds nothing to keep.
            main = {"address": "new@example.test"}
            client.post("/api/account/addresses/main", json=main, headers=signed_in(owner))
        (found,) = self._post(
            operator_client, "accounts/lookup", {"email": "typed@example.test"}
        ).json()
        assert (found["id"], found["proved_at"]) == (owner, None)
        assert found["removed_at"]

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
