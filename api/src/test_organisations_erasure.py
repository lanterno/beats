"""What erasing an account leaves an organisation, and what it takes from it
(docs/organisations.md, decision 3).

Same harness as test_api.py (conftest.py), and every person in a test is minted by
`_new_user`; the shared fixtures are `organisation_helpers.py`'s.
"""

import asyncio
import os
from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId

from organisation_helpers import (
    FULL_TIME,
    MONTH,
    _assign,
    _beat,
    _create_org,
    _db,
    _decide_sheet,
    _employed,
    _invite,
    _me,
    _member_of,
    _members_of_record,
    _new_user,
    _org_project,
    _record,
    _seeded_id,
    _submit,
)


def _erase(user_id: str):
    """Over the API's own database, on a connection of this call's loop."""
    from beats.infrastructure.erasure import erase_account

    async def run():
        from pymongo import AsyncMongoClient

        client_ = AsyncMongoClient(os.environ.get("DB_DSN", "mongodb://localhost:27017"))
        try:
            return await erase_account(client_[os.environ.get("DB_NAME", "beats_test")], user_id)
        finally:
            await client_.close()

    return asyncio.run(run())


class TestErasure:
    """Decision 3: an erased account leaves the organisation its working-time
    rows under a tombstone, with the name it knew the person by, and nothing
    else."""

    def test_the_record_survives_the_account(self, client, auth_headers):
        org = _create_org(client, auth_headers)
        member = _new_user()
        member_id = _member_of(client, auth_headers, org["id"], member)
        project = _org_project(client, auth_headers, org["id"], kind="day_job")
        _assign(client, auth_headers, org["id"], project["id"], member_id)
        client.put(
            f"/api/projects/{project['id']}/contract", json={"terms": FULL_TIME}, headers=member
        )
        _beat(client, member, project["id"], "2026-03-03T09:00:00", 60)
        client.post(
            f"/api/projects/{project['id']}/absences",
            json={"date": "2026-03-06", "type": "sick", "note": "private"},
            headers=member,
        )
        personal = client.post("/api/projects/", json={"name": "Garden"}, headers=member).json()
        _beat(client, member, personal["id"], "2026-03-03T19:00:00", 60)
        db = _db()
        db.timeLogs.update_many({"user_id": member_id}, {"$set": {"tags": ["private-tag"]}})
        before = _record(client, auth_headers, org["id"])

        report = _erase(member_id)
        assert report.organisations == [org["id"]]
        assert report.retained["timeLogs"] == 1
        assert report.retained["absences"] == 1
        assert report.deleted["timeLogs"] == 1
        assert report.deleted["projects"] == 1
        assert report.deleted["users"] == 1

        # Nothing of the person is left under their id, and the account is gone.
        assert db.users.find_one({"_id": ObjectId(member_id)}) is None
        for name in db.list_collection_names():
            assert db[name].count_documents({"user_id": member_id}) == 0, name
        assert client.get("/api/projects/", headers=member).json() == []

        # The organisation's record is as it was, under the name it knew.
        after = _record(client, auth_headers, org["id"])
        [row] = _members_of_record(after, project["id"])
        [was] = _members_of_record(before, project["id"])
        assert row["user_id"].startswith("erased:")
        assert row["name"] == was["name"]
        assert row["entries"] == was["entries"]
        assert row["absences"] == was["absences"]
        assert row["has_contract"] is True
        assert row["active"] is False
        [m] = list(db.org_members.find({"organisation_id": org["id"], "role": "member"}))
        assert (m["left_reason"], m["name"]) == ("erased", was["name"])
        kept = db.timeLogs.find_one({"organisation_id": org["id"]})
        assert "tags" not in kept
        assert kept["user_id"] == row["user_id"]
        assert "note" not in db.absences.find_one({"organisation_id": org["id"]})
        assert db.org_audit.find_one({"event": "account.erased", "subject_user_id": row["user_id"]})

    def test_a_balance_withheld_for_kept_back_history_stays_withheld(self, client, auth_headers):
        """A project connected with history before the share day: the
        organisation never read the member's balance, which would carry the
        hours kept back (rule 4). Erasure deletes those kept-back rows, and
        must not make a balance appear in their place — one that was never
        shown, and wrong, since its expected hours run from the contract's
        start while its worked hours start at the share day — nor keep the
        balance adjustments, before the share day or after it, since no
        balance the organisation read was made of them (PRIVACY.md,
        Deletion)."""
        org = _create_org(client, auth_headers)
        member = _new_user()
        member_id = _member_of(client, auth_headers, org["id"], member)
        project = client.post(
            "/api/projects/",
            json={"name": "Day job", "kind": "day_job", "contract": {"terms": FULL_TIME}},
            headers=member,
        ).json()
        _beat(client, member, project["id"], "2026-03-02T09:00:00", 60)  # before
        _beat(client, member, project["id"], "2026-03-04T09:00:00", 120)  # shared
        for day, hours in (("2026-03-02", 5), ("2026-03-05", -2)):
            made = client.post(
                f"/api/projects/{project['id']}/adjustments",
                params={"tz": "UTC"},
                json={"date": day, "kind": "delta", "hours": hours},
                headers=member,
            )
            assert made.status_code in (200, 201), made.text
        connected = client.post(
            f"/api/organisations/{org['id']}/connect",
            params={"tz": "UTC"},
            json={"project_id": project["id"], "share_from": "2026-03-04"},
            headers=member,
        )
        assert connected.status_code == 200, connected.text
        [was] = _members_of_record(_record(client, auth_headers, org["id"]), project["id"])
        assert was["balance"] is None

        _erase(member_id)

        [row] = _members_of_record(_record(client, auth_headers, org["id"]), project["id"])
        assert row["user_id"].startswith("erased:")
        assert row["balance"] is None
        assert _db().balance_adjustments.count_documents({"project_id": project["id"]}) == 0

    def test_the_invitation_a_person_accepted_goes_with_them(self, client, auth_headers):
        """The membership keeps the address until the purge; the invitation
        kept it past the purge, which never reads invitations."""
        org = _create_org(client, auth_headers)
        member = _new_user()
        email = _me(client, member)["email"]
        member_id = _member_of(client, auth_headers, org["id"], member)
        waiting = _invite(client, auth_headers, org["id"], email="someone-else@example.com")
        db = _db()
        assert db.org_invites.count_documents({"email": email}) == 1

        _erase(member_id)

        assert db.org_invites.count_documents({"email": email}) == 0
        assert db.org_invites.find_one({"_id": ObjectId(waiting["id"])}) is not None

    def test_an_address_of_theirs_is_in_no_invitation_and_no_log(self, client, auth_headers):
        """An invitation never taken named the address for good, from an organisation
        they may never have joined, and so did the audit log's line on each one."""
        joined = _create_org(client, auth_headers)
        never = _create_org(client, auth_headers, name="Never joined")
        member = _new_user()
        email = _me(client, member)["email"]
        member_id = _member_of(client, auth_headers, joined["id"], member)
        gone = f"old-{member_id}@example.com"
        proved = f"work-{member_id}@example.com"
        db = _db()
        db.users.update_one(
            {"_id": ObjectId(member_id)},
            {"$set": {"emails": [{"address": proved, "proved_at": "2026-12-01T00:00:00Z"}]}},
        )
        day = datetime.now(UTC) - timedelta(days=2)
        db.former_addresses.insert_one(
            {"user_id": member_id, "address": gone, "proved_at": day, "removed_at": day}
        )
        for address in (email, proved, gone, "someone-else@example.com"):
            _invite(client, auth_headers, never["id"], email=address)
        link = _invite(client, auth_headers, never["id"])

        report = _erase(member_id)

        assert report.deleted["org_invites"] == 4
        for address in (email, proved, gone):
            assert db.org_invites.count_documents({"email": address}) == 0
            assert db.org_audit.count_documents({"details.email": address}) == 0
        left = {i.get("email") for i in db.org_invites.find({"organisation_id": never["id"]})}
        assert left == {"someone-else@example.com", None}
        assert db.org_invites.find_one({"_id": ObjectId(link["id"])}) is not None
        # That somebody was invited stays in the log, and as what.
        lines = list(db.org_audit.find({"organisation_id": never["id"], "event": "member.invited"}))
        assert len(lines) == 5
        assert all(line["details"]["role"] == "member" for line in lines)
        named = [line["details"]["email"] for line in lines if line["details"].get("email")]
        assert named == ["someone-else@example.com"]

    def test_an_invitation_that_may_be_anothers_stays(self, client, auth_headers):
        """An address two accounts typed says of neither that it is theirs, and one
        that another has proved is not this one's, however it got there."""
        org = _create_org(client, auth_headers)
        member, other, holder = _new_user(), _new_user(), _new_user()
        member_id = _seeded_id(member)
        db = _db()
        typed = _me(client, member)["email"]
        db.users.update_one(
            {"_id": ObjectId(_seeded_id(other))}, {"$set": {"email": typed.upper()}}
        )
        moved = f"moved-{member_id}@example.com"
        day = datetime.now(UTC) - timedelta(days=2)
        db.former_addresses.insert_one(
            {"user_id": member_id, "address": moved, "proved_at": day, "removed_at": day}
        )
        db.users.update_one(
            {"_id": ObjectId(_seeded_id(holder))},
            {"$set": {"emails": [{"address": moved, "proved_at": "2026-12-01T00:00:00Z"}]}},
        )
        for address in (typed, moved):
            _invite(client, auth_headers, org["id"], email=address)

        _erase(member_id)

        for address in (typed, moved):
            assert db.org_invites.count_documents({"email": address}) == 1
            assert db.org_audit.count_documents({"details.email": address}) == 1

    def test_nor_does_it_go_where_the_erased_one_was_a_member(self, client, auth_headers):
        org = _create_org(client, auth_headers)
        member, holder = _new_user(), _new_user()
        member_id = _member_of(client, auth_headers, org["id"], member)
        email = _me(client, member)["email"]
        db = _db()
        db.org_invites.delete_many({"accepted_by": member_id})
        db.users.update_one(
            {"_id": ObjectId(_seeded_id(holder))},
            {"$set": {"emails": [{"address": email, "proved_at": "2026-12-01T00:00:00Z"}]}},
        )
        _invite(client, auth_headers, org["id"], email=email)
        named = db.org_audit.count_documents({"details.email": email})

        _erase(member_id)

        assert db.org_invites.count_documents({"email": email}) == 1
        assert db.org_audit.count_documents({"details.email": email}) == named > 0

    def test_an_address_only_the_organisation_still_had_goes_after_a_crash(
        self, client, auth_headers, monkeypatch
    ):
        """It knew them by the address they joined with, which has left the account. The
        run that finishes the job finds no membership under the account's id."""
        from beats.infrastructure import erasure

        org = _create_org(client, auth_headers)
        member = _new_user()
        email = _me(client, member)["email"]
        member_id = _member_of(client, auth_headers, org["id"], member)
        db = _db()
        db.users.update_one(
            {"_id": ObjectId(member_id)}, {"$set": {"email": f"new-{member_id}@example.com"}}
        )
        db.org_audit.insert_one(
            {
                "organisation_id": org["id"],
                "event": "member.invited",
                "at": "2026-12-01T00:00:00+00:00",
                "details": {"email": email},
            }
        )

        # Asked twice, and nobody took the second.
        _invite(client, auth_headers, org["id"], email=email)

        async def dies(*args, **kwargs):
            raise RuntimeError("the job died")

        with monkeypatch.context() as patch:
            patch.setattr(erasure, "record_org_audit", dies)
            with pytest.raises(RuntimeError, match="the job died"):
                _erase(member_id)
        _erase(member_id)

        assert db.org_members.count_documents({"email": email, "left_reason": "erased"}) == 1
        assert db.org_invites.count_documents({"email": email}) == 0
        assert db.org_audit.count_documents({"details.email": email}) == 0

    def test_who_asked_to_join_and_never_did_is_not_in_the_log(self, client, auth_headers):
        org = _create_org(client, auth_headers)
        person = _new_user()
        person_id = _seeded_id(person)
        link = _invite(client, auth_headers, org["id"], requires_approval=True)
        asked = client.post(
            "/api/organisations/join", headers={**person, "X-Invite-Token": link["token"]}
        )
        assert asked.json()["status"] == "pending", asked.text
        db = _db()
        line = db.org_audit.find_one({"event": "member.requested", "subject_user_id": person_id})
        assert line is not None

        _erase(person_id)

        line = db.org_audit.find_one({"_id": line["_id"]})
        assert (line["actor_user_id"], line["subject_user_id"]) == ("erased", "erased")
        assert db.org_join_requests.count_documents({"organisation_id": org["id"]}) == 0

    def test_a_deciders_erasure_leaves_no_raw_id_anywhere(self, client, auth_headers):
        """The module promises every column in the organisation naming the
        person gets the tombstone. Two were missed (#410): `entered_by` on
        a session a decider logged for a member, and the `by` of each step
        of a timesheet's history."""
        decider = _new_user()
        decider_id = _seeded_id(decider)
        member = _new_user()
        org, project, member_id = _employed(client, auth_headers, member, managed=False)
        _member_of(client, auth_headers, org["id"], decider, role="admin")
        entered = client.post(
            f"/api/organisations/{org['id']}/projects/{project['id']}/members/{member_id}/entries",
            json={"start": "2026-03-04T09:00:00Z", "end": "2026-03-04T10:00:00Z"},
            headers=decider,
        )
        assert entered.status_code == 201, entered.text
        # A balance adjustment they entered names them the same way.
        base = f"/api/organisations/{org['id']}/projects/{project['id']}/members/{member_id}"
        managed = client.put(
            f"{base}/contract",
            json={"contract": {"terms": FULL_TIME}, "managed": True},
            headers=auth_headers,
        )
        assert managed.status_code == 200, managed.text
        payout = client.post(
            f"{base}/adjustments",
            json={"date": "2026-03-02", "kind": "delta", "hours": -8},
            headers=decider,
        )
        assert payout.status_code == 201, payout.text
        sheet = _submit(client, member, org["id"], project["id"], MONTH).json()
        assert (
            _decide_sheet(client, decider, org["id"], sheet["id"], approve=False).status_code == 200
        )
        # A session they entered that the member has since moved to a
        # personal project of their own: no stamp, so no tombstone fits it.
        mine = client.post("/api/projects/", json={"name": "Garden"}, headers=member).json()
        moved = client.post(
            f"/api/organisations/{org['id']}/projects/{project['id']}/members/{member_id}/entries",
            json={"start": "2026-03-05T09:00:00Z", "end": "2026-03-05T10:00:00Z"},
            headers=decider,
        ).json()
        assert (
            client.put(
                "/api/beats/",
                json={
                    "id": moved["id"],
                    "project_id": mine["id"],
                    "start": moved["start"],
                    "end": moved["end"],
                },
                headers=member,
            ).status_code
            == 200
        )

        _erase(decider_id)

        db = _db()
        # Every column in the organisation that names a person. (The
        # membership's name and email are kept by decision 3, and the test
        # fixture happens to build an address out of the id, so this names
        # the id-bearing fields rather than sweeping the raw documents.)
        for name in db.list_collection_names():
            for field in (
                "user_id",
                "entered_by",
                "decided_by",
                "assigned_by",
                "created_by",
                "accepted_by",
                "actor_user_id",
                "subject_user_id",
                "history.by",
                "member_ids",
            ):
                assert db[name].count_documents({field: decider_id}) == 0, f"{name}.{field}"
        stamped = db.timeLogs.find_one({"_id": ObjectId(entered.json()["id"])})
        assert stamped["entered_by"].startswith("erased:")
        assert db.timeLogs.find_one({"_id": ObjectId(moved["id"])})["entered_by"] == "erased"
        adjustment = db.balance_adjustments.find_one({"_id": ObjectId(payout.json()["id"])})
        assert adjustment["entered_by"] == stamped["entered_by"]
        # The submit is the member's and the decision was the decider's;
        # only the latter is tombstoned.
        history = db.org_timesheets.find_one({})["history"]
        assert any(h.get("by", "").startswith("erased:") for h in history)
