"""A member's own audit entries (`GET /api/organisations/{id}/audit/me`):
the organisation's log narrowed to the entries about the caller, with only
the details a member may read (`MEMBER_AUDIT_DETAILS`).

Same harness as test_employment.py (conftest.py), carved beside it at the
size ceiling; the shared fixtures are `organisation_helpers.py`'s.
"""

from organisation_helpers import (
    _assign,
    _create_org,
    _db,
    _employed,
    _member_of,
    _new_user,
    _seeded_id,
)

SENTINEL = "sentinel-3f1c9a"


def _mine(client, headers, org_id: str, **params):
    return client.get(f"/api/organisations/{org_id}/audit/me", params=params, headers=headers)


class TestMyAuditLog:
    def test_a_member_reads_the_entries_about_them_and_no_one_elses(self, client, auth_headers):
        member, other = _new_user(), _new_user()
        org, project, member_id = _employed(client, auth_headers, member)
        other_id = _member_of(client, auth_headers, org["id"], other)
        _assign(client, auth_headers, org["id"], project["id"], other_id)

        resp = _mine(client, member, org["id"])
        assert resp.status_code == 200, resp.text
        events = resp.json()
        assert [e["event"] for e in events] == [
            "contract.managed",
            "project.assigned",
            "member.joined",
        ]
        managed, _assigned, joined = events
        # The admin acted: named as they joined, never by id.
        assert managed["actor_kind"] == "member"
        assert managed["by_you"] is False
        assert managed["actor_name"]
        assert managed["project_id"] == project["id"]
        assert managed["project_name"] == project["name"]
        assert managed["details"] == {"terms": 1, "reach": "own", "superseded_timesheets": 0}
        # Joining was the member's own act.
        assert joined["by_you"] is True
        assert joined["actor_name"] is None
        assert joined["details"] == {"role": "member"}
        # Nobody's id is in the body — not the other member's, not the
        # admin's, not even the caller's own.
        for user_id in (other_id, _seeded_id(auth_headers), member_id):
            assert user_id not in resp.text

        # The other member reads their own, and none of the first's.
        theirs = _mine(client, other, org["id"]).json()
        assert [e["event"] for e in theirs] == ["project.assigned", "member.joined"]

    def test_details_outside_the_allowlist_never_reach_the_member(self, client, auth_headers):
        member = _new_user()
        org, project, member_id = _employed(client, auth_headers, member)
        _db().org_audit.insert_many(
            [
                {
                    "organisation_id": org["id"],
                    "at": "2026-12-01T09:00:00Z",
                    "actor_user_id": _seeded_id(auth_headers),
                    "event": "time.entered",
                    "subject_user_id": member_id,
                    "project_id": project["id"],
                    "details": {
                        "start": "2026-11-30T09:00:00+00:00",
                        "end": "2026-11-30T11:00:00+00:00",
                        "email": f"{SENTINEL}@example.com",
                    },
                },
                {
                    # An event nobody has decided a member may read the
                    # details of yet shows none of them.
                    "organisation_id": org["id"],
                    "at": "2026-12-01T08:00:00Z",
                    "actor_user_id": _seeded_id(auth_headers),
                    "event": "something.new",
                    "subject_user_id": member_id,
                    "details": {"teammate": SENTINEL},
                },
            ]
        )
        resp = _mine(client, member, org["id"])
        assert resp.status_code == 200, resp.text
        assert SENTINEL not in resp.text
        by_event = {e["event"]: e for e in resp.json()}
        assert by_event["time.entered"]["details"] == {
            "start": "2026-11-30T09:00:00+00:00",
            "end": "2026-11-30T11:00:00+00:00",
        }
        assert by_event["something.new"]["details"] == {}

    def test_an_operator_act_names_no_one(self, client, auth_headers):
        member = _new_user()
        org = _create_org(client, auth_headers)
        member_id = _member_of(client, auth_headers, org["id"], member)
        _db().org_audit.insert_one(
            {
                "organisation_id": org["id"],
                "at": "2026-12-01T09:00:00Z",
                "actor_user_id": None,
                "actor_kind": "operator",
                "event": "member.role_changed",
                "subject_user_id": member_id,
                "details": {"role": "owner", "was": "member"},
            }
        )
        [changed] = [
            e for e in _mine(client, member, org["id"]).json() if e["event"] != "member.joined"
        ]
        assert changed["actor_kind"] == "operator"
        assert changed["actor_name"] is None
        assert changed["by_you"] is False
        assert changed["details"] == {"role": "owner", "was": "member"}

    def test_who_may_ask(self, client, auth_headers):
        member, stranger = _new_user(), _new_user()
        org = _create_org(client, auth_headers)
        _member_of(client, auth_headers, org["id"], member)
        # Every role: the owner reads the entries about themselves.
        assert _mine(client, auth_headers, org["id"]).status_code == 200
        # A stranger and an unknown organisation read the same 404.
        assert _mine(client, stranger, org["id"]).status_code == 404
        assert _mine(client, member, "0" * 24).status_code == 404
        # A former member keeps the read, as they keep `/visible`.
        left = client.post(f"/api/organisations/{org['id']}/leave", headers=member)
        assert left.status_code == 200, left.text
        after = _mine(client, member, org["id"])
        assert after.status_code == 200
        assert [e["event"] for e in after.json()][:2] == ["member.left", "member.joined"]

    def test_pages_newest_first_by_instant(self, client, auth_headers):
        member = _new_user()
        org, _project, member_id = _employed(client, auth_headers, member)
        _db().org_audit.insert_many(
            [
                {
                    "organisation_id": org["id"],
                    "at": f"2026-01-{day:02d}T09:00:00Z",
                    "actor_user_id": _seeded_id(auth_headers),
                    "event": "absence.approved",
                    "subject_user_id": member_id,
                    "details": {"date": f"2026-01-{day:02d}"},
                }
                for day in range(1, 6)
            ]
        )
        everything = _mine(client, member, org["id"]).json()
        assert len(everything) == 8

        paged: list[dict] = []
        before = None
        while True:
            params = {"limit": 3, **({"before": before} if before else {})}
            page = _mine(client, member, org["id"], **params).json()
            paged += page
            if len(page) < 3:
                break
            before = page[-1]["at"]
        assert paged == everything
        assert [e["at"] for e in paged] == sorted((e["at"] for e in paged), reverse=True)
        assert [e["details"]["date"] for e in paged[-5:]] == [
            "2026-01-05",
            "2026-01-04",
            "2026-01-03",
            "2026-01-02",
            "2026-01-01",
        ]
