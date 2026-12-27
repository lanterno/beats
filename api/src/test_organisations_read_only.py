"""An organisation whose seats are not paid for (docs/organisations.md, decision
40). Same harness as `test_organisations.py`. Nothing sets the state yet, so the
tests write it where a payment will.
"""

import re

import pytest
from bson import ObjectId

from beats.api.read_only import ALWAYS_OPEN
from beats.infrastructure.organisations import MongoOrganisationStore
from organisation_helpers import (
    _assign,
    _beat,
    _create_org,
    _db,
    _employed,
    _invite,
    _join,
    _member_of,
    _members_of_record,
    _new_user,
    _org_project,
    _seeded_id,
)


def _writes(app) -> set[tuple[str, str]]:
    """Every write the API has under one organisation, off its own document."""
    return {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        if path.startswith("/api/organisations/{organisation_id}")
        for method in operations
        if method not in ("get", "head")
    }


def _unpaid(org_id: str) -> None:
    _db().organisations.update_one(
        {"_id": ObjectId(org_id)}, {"$set": {"read_only_since": "2027-08-29T00:00:00+00:00"}}
    )


@pytest.fixture
def acme(client, auth_headers):
    """An owner, a member with two hours on its project, and an open link."""
    org = _create_org(client, auth_headers)["id"]
    member = _new_user()
    member_id = _member_of(client, auth_headers, org, member)
    project = _org_project(client, auth_headers, org)["id"]
    _assign(client, auth_headers, org, project, member_id)
    _beat(client, member, project, "2026-03-02T09:00:00", 120)
    link = _invite(client, auth_headers, org)["token"]
    _unpaid(org)
    return org, project, member, member_id, link


class TestAnUnpaidOrganisation:
    def test_refuses_every_write_but_those_listed(self, client, auth_headers, acme):
        """By the API's own list, so that a route added later is in it. With an
        empty body, since the refusal comes before what is wrong with one."""
        org, *_ = acme
        writes = _writes(client.app)
        assert writes >= ALWAYS_OPEN
        for method, path in sorted(writes - ALWAYS_OPEN):
            url = re.sub(r"\{\w+\}", str(ObjectId()), path.replace("{organisation_id}", org))
            resp = client.request(method, url, json={}, headers=auth_headers)
            assert (resp.status_code, resp.json()["code"]) == (409, "ORGANISATION_READ_ONLY"), path

    def test_lets_nobody_join_it(self, client, acme):
        """Whose path names no organisation. Who asks is not told why."""
        *_, link = acme
        resp = _join(client, _new_user(), link)
        assert (resp.status_code, resp.json()["code"]) == (409, "ORGANISATION_NOT_JOINABLE")
        assert "paid" not in resp.text

    def test_lets_a_member_take_back_a_day_off_they_asked_for(self, client, auth_headers):
        """Nobody can answer it, and its note is their own."""
        member = _new_user()
        org, project, _member_id = _employed(client, auth_headers, member)
        url = f"/api/organisations/{org['id']}/absence-requests"
        asked = client.post(
            url,
            json={"project_id": project["id"], "date": "2026-03-06", "type": "sick", "note": "x"},
            headers=member,
        )
        assert asked.status_code == 201, asked.text
        _unpaid(org["id"])
        taken = client.delete(f"{url}/{asked.json()['id']}", headers=member)
        assert taken.status_code == 204, taken.text
        assert client.get(url, headers=auth_headers).json() == []

    def test_reads_as_before_and_says_so(self, client, auth_headers, acme):
        org, *_ = acme
        march = {"month": "2026-03"}
        for path in ("record", "record.csv", "compliance.csv", "members", "audit"):
            resp = client.get(
                f"/api/organisations/{org}/{path}", params=march, headers=auth_headers
            )
            assert resp.status_code == 200, (path, resp.text)
        mine = client.get(f"/api/organisations/{org}", headers=auth_headers).json()
        assert mine["organisation"]["read_only_since"]

    def test_leaves_the_members_own_hours_to_them(self, client, acme):
        org, project, member, *_ = acme
        started = client.post(f"/api/projects/{project}/start", json={}, headers=member)
        assert started.status_code == 200, started.text
        assert client.post("/api/projects/stop", json={}, headers=member).status_code == 200
        _beat(client, member, project, "2026-03-03T09:00:00", 60)
        resp = client.get(
            f"/api/organisations/{org}/visible", params={"month": "2026-03"}, headers=member
        )
        [mine] = _members_of_record(resp.json(), project)
        assert mine["hours"] == 3

    def test_can_shrink_change_hands_and_end(self, client, auth_headers, acme):
        org, _project, member, member_id, _link = acme
        path = f"/api/organisations/{org}"
        third = _new_user()
        _db().organisations.update_one({"_id": ObjectId(org)}, {"$unset": {"read_only_since": ""}})
        third_id = _member_of(client, auth_headers, org, third)
        _unpaid(org)

        gone = client.delete(f"{path}/members/{third_id}", headers=auth_headers)
        assert gone.status_code == 204, gone.text
        handed = client.patch(
            f"{path}/members/{member_id}", json={"role": "owner"}, headers=auth_headers
        )
        assert handed.status_code == 200, handed.text
        assert client.post(f"{path}/leave", headers=auth_headers).status_code == 200
        assert client.post(f"{path}/close", json={}, headers=member).status_code == 200
        assert client.delete(f"{path}/close", headers=member).status_code == 200
        # Closing is written with the organisation's settings, which leave this alone.
        assert _db().organisations.find_one({"_id": ObjectId(org)})["read_only_since"]
        # Not closing any more, which is the route's own answer and not the gate's.
        resp = client.delete(path, headers=member)
        assert resp.json()["code"] == "ORGANISATION_NOT_CLOSING"

    def test_is_none_to_a_stranger_or_to_who_has_left(self, client, acme):
        org, _project, member, *_ = acme
        assert client.post(f"/api/organisations/{org}/leave", headers=member).status_code == 200
        for outside in (_new_user(), member):
            resp = client.post(f"/api/organisations/{org}/invites", json={}, headers=outside)
            assert (resp.status_code, resp.json()["code"]) == (404, "ORGANISATION_NOT_FOUND")
        # Whose own list still has it, for their archive.
        [left] = client.get("/api/organisations/", headers=member).json()
        assert left["organisation"]["id"] == org
        assert left["organisation"]["read_only_since"] is None

    def test_is_not_made_so_again_by_settings_read_before_it_paid(
        self, client, auth_headers, acme, monkeypatch
    ):
        org, *_ = acme
        update = MongoOrganisationStore.update_organisation

        async def as_it_pays(self, organisation):
            _db().organisations.update_one(
                {"_id": ObjectId(org)}, {"$unset": {"read_only_since": ""}}
            )
            return await update(self, organisation)

        monkeypatch.setattr(MongoOrganisationStore, "update_organisation", as_it_pays)
        resp = client.post(f"/api/organisations/{org}/close", json={}, headers=auth_headers)
        assert resp.status_code == 200, resp.text
        assert "read_only_since" not in _db().organisations.find_one({"_id": ObjectId(org)})


class TestTheTimesSomebodyWasIn:
    """What a past period had for seats (docs/pricing.md, *What a seat is*)."""

    @staticmethod
    def _membership(org: str, user_id: str) -> dict:
        return _db().org_members.find_one({"organisation_id": org, "user_id": user_id})

    def test_are_kept_when_they_come_back(self, client, auth_headers):
        """By an invitation, and by a request approved, under a name that
        Mongo would read as a field."""
        org = _create_org(client, auth_headers)["id"]
        member = _new_user()
        member_id = _member_of(client, auth_headers, org, member)
        assert self._membership(org, member_id)["earlier"] == []
        stays = []
        for back_by_request in (False, True):
            assert client.post(f"/api/organisations/{org}/leave", headers=member).status_code == 200
            left = self._membership(org, member_id)
            stays.append({"joined_at": left["joined_at"], "left_at": left["left_at"]})
            _db().users.update_one(
                {"_id": ObjectId(member_id)}, {"$set": {"display_name": "$role"}}
            )
            if back_by_request:
                link = _invite(client, auth_headers, org, requires_approval=True)["token"]
                assert _join(client, member, link).json()["status"] == "pending"
                [asked] = client.get(
                    f"/api/organisations/{org}/requests", headers=auth_headers
                ).json()
                resp = client.post(
                    f"/api/organisations/{org}/requests/{asked['id']}",
                    json={"decision": "approved"},
                    headers=auth_headers,
                )
                assert resp.status_code == 200, resp.text
            else:
                _member_of(client, auth_headers, org, member)
            back = self._membership(org, member_id)
            assert (back["earlier"], back["left_at"], back["name"]) == (stays, None, "$role")

    def test_hold_no_leaving_that_was_undone(self, client, auth_headers, monkeypatch):
        """Of two owners leaving at once, one is let in again by the refusal."""
        org = _create_org(client, auth_headers)["id"]
        me = _seeded_id(auth_headers)
        before = self._membership(org, me)
        counts = [2, 0]

        async def counted(self, organisation_id):
            return counts.pop(0)

        monkeypatch.setattr(MongoOrganisationStore, "count_owners", counted)
        resp = client.post(f"/api/organisations/{org}/leave", headers=auth_headers)
        assert resp.json()["code"] == "LAST_OWNER"
        after = self._membership(org, me)
        assert after["left_at"] is None
        assert (after["earlier"], after["joined_at"]) == ([], before["joined_at"])
