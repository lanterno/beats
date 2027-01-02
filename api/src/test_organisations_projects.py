"""An organisation's projects over their life: connecting one already
tracked personally, leaving and removal, erasure, and what a backup carries.
Merging one into another is `test_organisations_merge.py`'s.

Same harness as test_api.py (conftest.py): a TestClient over real Mongo
and one test user per class (`auth_headers`); every other person in a test
is minted by `_new_user`, since an organisation is about more than one.
Split at the size ceiling (CLAUDE.md § Conventions); the shared fixtures are
`organisation_helpers.py`'s.
"""

import asyncio
import csv
import io
import json
import os
from datetime import UTC, date, datetime, timedelta

from bson import ObjectId

from organisation_helpers import (
    FULL_TIME,
    _assign,
    _beat,
    _create_org,
    _db,
    _employed,
    _member_of,
    _members_of_record,
    _new_user,
    _org_project,
    _projects,
    _record,
    _seeded_id,
    _visible,
)


class TestConnectingAProject:
    """Rule 4: a project already tracked personally is connected from a day
    the person chooses, and nothing before that day is shared."""

    def _tracked_day_job(self, client, headers) -> dict:
        project = client.post(
            "/api/projects/",
            json={
                "name": "Day job",
                "kind": "day_job",
                "weekly_goal": 32,
                "autostart_repos": ["/Users/me/work"],
                "contract": {"terms": FULL_TIME, "opening_balance_hours": 12},
            },
            headers=headers,
        ).json()
        _beat(client, headers, project["id"], "2026-03-02T09:00:00", 60)  # Monday, before
        _beat(client, headers, project["id"], "2026-03-03T09:00:00", 60)  # Tuesday, before
        _beat(client, headers, project["id"], "2026-03-04T09:00:00", 120)  # Wednesday, from here
        _beat(client, headers, project["id"], "2026-03-05T09:00:00", 60)  # Thursday
        for day in ("2026-03-03", "2026-03-06"):
            client.post(
                f"/api/projects/{project['id']}/absences",
                json={"date": day, "type": "vacation"},
                headers=headers,
            )
        return project

    def _connect(
        self, client, headers, org_id: str, project_id: str, share_from, tz="Europe/Zurich"
    ):
        return client.post(
            f"/api/organisations/{org_id}/connect",
            params={"tz": tz},
            json={"project_id": project_id, "share_from": share_from},
            headers=headers,
        )

    def test_history_is_shared_from_the_chosen_day_only(self, client, auth_headers):
        org = _create_org(client, auth_headers)
        member = _new_user()
        member_id = _member_of(client, auth_headers, org["id"], member)
        project = self._tracked_day_job(client, member)

        connected = self._connect(client, member, org["id"], project["id"], "2026-03-04")
        assert connected.status_code == 200, connected.text
        assert connected.json()["user_id"] == member_id
        # Local midnight in Zurich, in UTC.
        assert connected.json()["shared_from"] == "2026-03-03T23:00:00Z"
        assert connected.json()["has_contract"] is True
        # The log has the day itself, for a reader in another timezone.
        log = client.get(f"/api/organisations/{org['id']}/audit", headers=auth_headers).json()
        [entry] = [e for e in log if e["event"] == "project.connected"]
        assert entry["details"]["shared_from"] == "2026-03-04"

        # The organisation sees Wednesday on, and Friday's absence, not Tuesday's.
        [row] = _members_of_record(_record(client, auth_headers, org["id"]), project["id"])
        assert [e["day"] for e in row["entries"]] == ["2026-03-04", "2026-03-05"]
        assert row["hours"] == 3.0
        assert [a["date"] for a in row["absences"]] == ["2026-03-06"]
        assert row["totals"]["entries"] == 2
        assert row["has_contract"] is True
        # The balance sums every hour since the contract began, Monday and
        # Tuesday among them, so it is withheld rather than carry what the
        # member kept back (rule 4) — and the member's own figure is theirs.
        assert row["balance"] is None
        mine_week = client.get(
            f"/api/projects/{project['id']}/contract/week", params={"tz": "UTC"}, headers=member
        ).json()
        assert mine_week["balance"] is not None

        # The member keeps everything: all four entries, the goal, the paths,
        # the contract — and the project is now marked as Acme's.
        [mine] = _projects(client, member)
        assert mine["organisation"]["name"] == "Acme"
        assert mine["organisation"]["shared_from"] == "2026-03-03T23:00:00Z"
        assert (mine["weekly_goal"], mine["autostart_repos"]) == (32, ["/Users/me/work"])
        assert mine["contract"]["opening_balance_hours"] == 12
        assert (
            len(client.get(f"/api/beats/?project_id={project['id']}", headers=member).json()) == 4
        )
        ledger = client.get(f"/api/projects/{project['id']}/ledger", headers=member)
        assert ledger.status_code == 200
        # The organisation has one project it did not create, named as it was.
        [theirs] = client.get(
            f"/api/organisations/{org['id']}/projects", headers=auth_headers
        ).json()
        assert (theirs["id"], theirs["name"], theirs["kind"]) == (
            project["id"],
            "Day job",
            "day_job",
        )

    def test_starting_fresh_shares_nothing_before_now(self, client, auth_headers):
        org = _create_org(client, auth_headers)
        member = _new_user()
        _member_of(client, auth_headers, org["id"], member)
        project = self._tracked_day_job(client, member)
        # A day off already booked for a day to come is the record's from here.
        future = (date.today() + timedelta(days=30)).isoformat()
        client.post(
            f"/api/projects/{project['id']}/absences",
            json={"date": future, "type": "vacation"},
            headers=member,
        )
        connected = self._connect(client, member, org["id"], project["id"], None)
        assert connected.status_code == 200, connected.text
        [row] = _members_of_record(_record(client, auth_headers, org["id"]), project["id"])
        assert row["entries"] == []
        assert row["absences"] == []
        assert row["totals"]["entries"] == 0
        assert row["balance"] is None
        this_month = date.today().strftime("%Y-%m")
        future_month = (date.today() + timedelta(days=30)).strftime("%Y-%m")
        if future_month != this_month:
            [later] = _members_of_record(
                _record(client, auth_headers, org["id"], month=future_month), project["id"]
            )
            assert [a["date"] for a in later["absences"]] == [future]
        # From now on, tracking is the organisation's.
        started = client.post(f"/api/projects/{project['id']}/start", json={}, headers=member)
        assert started.json()["organisation_id"] == org["id"]

    def test_what_cannot_be_connected(self, client, auth_headers):
        org = _create_org(client, auth_headers)
        member = _new_user()
        _member_of(client, auth_headers, org["id"], member)
        project = self._tracked_day_job(client, member)

        future = self._connect(client, member, org["id"], project["id"], "2099-01-01")
        assert future.status_code == 409
        assert future.json()["code"] == "SHARE_FROM_IN_FUTURE"
        no_tz = client.post(
            f"/api/organisations/{org['id']}/connect",
            json={"project_id": project["id"], "share_from": None},
            headers=member,
        )
        assert no_tz.status_code == 422

        billed = client.post(
            "/api/projects/", json={"name": "Site", "kind": "freelance"}, headers=member
        ).json()
        kite = client.post(
            "/api/clients/",
            json={
                "name": "Kite",
                "currency": "EUR",
                "rates": [],
                "contact_name": None,
                "contact_email": None,
            },
            headers=member,
        ).json()
        assert (
            client.put(
                f"/api/billing/projects/{billed['id']}",
                params={"tz": "UTC"},
                json={
                    "client_id": kite["id"],
                    "rewrite_past": False,
                    "terms": [{"effective_from": "2026-03-01", "billable": True}],
                },
                headers=member,
            ).status_code
            == 200
        )
        refused = self._connect(client, member, org["id"], billed["id"], None)
        assert refused.status_code == 409
        assert refused.json()["code"] == "PROJECT_HAS_BILLING"

        # Someone else's project is not found; a connected one is the organisation's already.
        stranger = _new_user()
        _member_of(client, auth_headers, org["id"], stranger)
        assert self._connect(client, stranger, org["id"], project["id"], None).status_code == 404
        assert self._connect(client, member, org["id"], project["id"], None).status_code == 200
        twice = self._connect(client, member, org["id"], project["id"], None)
        assert twice.status_code == 409
        assert twice.json()["code"] == "ORGANISATION_PROJECT"
        # And a non-member cannot connect anything to an organisation.
        outsider = _new_user()
        theirs = client.post("/api/projects/", json={"name": "Mine"}, headers=outsider).json()
        assert self._connect(client, outsider, org["id"], theirs["id"], None).status_code == 404

    def test_no_later_write_hands_over_what_the_connect_kept_back(self, client, auth_headers):
        """A bug that happened (#404): every write stamped a row from the
        project alone, so touching a pre-share row handed it to the
        organisation — the plainest possible break of rule 4, since the
        member changed a note and gave away a day."""
        org = _create_org(client, auth_headers)
        member = _new_user()
        _member_of(client, auth_headers, org["id"], member)
        project = self._tracked_day_job(client, member)
        kept = next(
            b
            for b in client.get(f"/api/beats/?project_id={project['id']}", headers=member).json()
            if b["start"].startswith("2026-03-03")
        )
        assert self._connect(client, member, org["id"], project["id"], "2026-03-04").status_code

        # An edit to a pre-share session: the note is the member's, and so
        # is the session it is on.
        edited = client.put(
            "/api/beats/",
            json={
                "id": kept["id"],
                "project_id": project["id"],
                "start": kept["start"],
                "end": kept["end"],
                "note": "the dentist, actually",
            },
            headers=member,
        )
        assert edited.status_code == 200, edited.text
        assert edited.json()["organisation_id"] is None

        # A session back-dated into the kept-back week, by either door.
        assert (
            _beat(client, member, project["id"], "2026-03-02T14:00:00", 30)["organisation_id"]
            is None
        )
        started = client.post(
            f"/api/projects/{project['id']}/start",
            json={"time": "2026-03-02T16:00:00Z"},
            headers=member,
        )
        assert started.status_code == 200, started.text
        assert started.json()["organisation_id"] is None
        client.post("/api/projects/stop", json={"time": "2026-03-02T17:00:00Z"}, headers=member)

        # And a day booked off before the share day. An absence is dated,
        # not timed, so it is the chosen *day* it is judged against.
        booked = client.post(
            f"/api/projects/{project['id']}/absences",
            json={"date": "2026-03-02", "type": "vacation"},
            headers=member,
        )
        assert booked.status_code in (200, 201), booked.text

        # The organisation's record is exactly what it was.
        [row] = _members_of_record(_record(client, auth_headers, org["id"]), project["id"])
        assert [e["day"] for e in row["entries"]] == ["2026-03-04", "2026-03-05"]
        assert [a["date"] for a in row["absences"]] == ["2026-03-06"]
        assert all(e["note"] != "the dentist, actually" for e in row["entries"])
        # And the member's own view of it agrees, since it is the same read.
        [seen] = _members_of_record(_visible(client, member, org["id"]), project["id"])
        assert [e["day"] for e in seen["entries"]] == ["2026-03-04", "2026-03-05"]

    def test_being_reassigned_does_not_reopen_the_history(self, client, auth_headers):
        """`shared_from` moves to the day of a new assignment, so it cannot
        be what a stamp is judged against: what the member kept back at the
        connect stays kept back through an unassign and a reassign."""
        org = _create_org(client, auth_headers)
        member = _new_user()
        member_id = _member_of(client, auth_headers, org["id"], member)
        project = self._tracked_day_job(client, member)
        self._connect(client, member, org["id"], project["id"], "2026-03-04")

        path = f"/api/organisations/{org['id']}/projects/{project['id']}/members/{member_id}"
        assert client.delete(path, headers=auth_headers).status_code == 204
        assert client.put(path, headers=auth_headers).status_code == 200

        assert (
            _beat(client, member, project["id"], "2026-03-02T14:00:00", 30)["organisation_id"]
            is None
        )
        [row] = _members_of_record(_record(client, auth_headers, org["id"]), project["id"])
        assert [e["day"] for e in row["entries"]] == ["2026-03-04", "2026-03-05"]


class TestTheKindOfAProjectWithContracts:
    def test_it_stays_a_day_job_for_a_former_members_contract_too(self, client, auth_headers):
        """Made a side project, the member's pages showed no contract while
        the record went on with its balance."""
        member = _new_user()
        org, project, member_id = _employed(client, auth_headers, member)

        def become(project: dict, kind: str, name: str):
            return client.put(
                f"/api/organisations/{org['id']}/projects/{project['id']}",
                json={"name": name, "kind": kind},
                headers=auth_headers,
            )

        for _ in ("on it", "taken off it"):
            refused = become(project, "side_project", "Platform")
            assert (refused.status_code, refused.json()["code"]) == (409, "PROJECT_HAS_CONTRACTS")
            client.delete(
                f"/api/organisations/{org['id']}/projects/{project['id']}/members/{member_id}",
                headers=auth_headers,
            )
        # Its other fields are written as ever, the kind sent along unchanged.
        assert become(project, "day_job", "Renamed").json()["name"] == "Renamed"

        # With nobody's contract on it, a project changes kind freely.
        bare = _org_project(client, auth_headers, org["id"], name="Bare", kind="day_job")
        _assign(client, auth_headers, org["id"], bare["id"], member_id)
        assert become(bare, "freelance", "Bare").json()["kind"] == "freelance"


class TestLeavingAndRemoval:
    def _acme(self, client, admin, member) -> tuple[dict, dict, str]:
        org = _create_org(client, admin)
        member_id = _member_of(client, admin, org["id"], member)
        project = _org_project(client, admin, org["id"])
        _assign(client, admin, org["id"], project["id"], member_id)
        _beat(client, member, project["id"], "2026-03-03T09:00:00", 60)
        _beat(client, member, project["id"], "2026-03-04T09:00:00", 30)
        return org, project, member_id

    def test_leaving_stops_tracking_keeps_the_record_and_leaves_an_archive(
        self, client, auth_headers
    ):
        member = _new_user()
        org, project, _member_id = self._acme(client, auth_headers, member)
        personal = client.post("/api/projects/", json={"name": "Garden"}, headers=member).json()

        left = client.post(f"/api/organisations/{org['id']}/leave", headers=member)
        assert left.status_code == 200, left.text
        assert left.json()["left_reason"] == "left"

        # Tracking stops: the project is gone from the list and not found.
        assert [p["id"] for p in _projects(client, member)] == [personal["id"]]
        assert (
            client.post(f"/api/projects/{project['id']}/start", json={}, headers=member).status_code
            == 404
        )
        assert (
            client.get(f"/api/projects/{project['id']}/ledger", headers=member).status_code == 404
        )
        # The membership is listed as left, and the organisation's routes are closed.
        [mine] = client.get("/api/organisations/", headers=member).json()
        assert mine["left_at"] is not None
        assert client.get(f"/api/organisations/{org['id']}", headers=member).status_code == 404

        # The organisation keeps its record.
        [row] = _members_of_record(_record(client, auth_headers, org["id"]), project["id"])
        assert (row["active"], row["hours"]) == (False, 1.5)
        [m] = client.get(f"/api/organisations/{org['id']}/members", headers=auth_headers).json()
        assert m["user_id"] == _seeded_id(auth_headers)

        # The person keeps a read-only archive of their own hours, and can export it.
        archive = client.get(
            f"/api/organisations/{org['id']}/archive", params={"tz": "UTC"}, headers=member
        )
        assert archive.status_code == 200, archive.text
        body = archive.json()
        assert body["organisation"]["name"] == "Acme"
        assert body["left_at"] is not None
        assert body["hours"] == 1.5
        [archived] = body["projects"]
        assert (archived["name"], archived["hours"], len(archived["entries"])) == (
            "Platform",
            1.5,
            2,
        )
        assert archived["absences"] == []
        sheet = client.get(f"/api/organisations/{org['id']}/archive.csv", headers=member)
        assert sheet.status_code == 200
        assert sheet.headers["content-type"].startswith("text/csv")
        rows = list(csv.reader(io.StringIO(sheet.text)))
        assert rows[0] == ["project", "day", "kind", "start", "end", "hours", "note"]
        assert [(r[2], r[5]) for r in rows[1:]] == [("entry", "1.00"), ("entry", "0.50")]
        # And still sees what the organisation sees of them.
        [visible] = _members_of_record(_visible(client, member, org["id"]), project["id"])
        assert visible["hours"] == 1.5

    def test_removal_is_leaving_done_by_an_admin(self, client, auth_headers):
        member = _new_user()
        org, project, member_id = self._acme(client, auth_headers, member)
        removed = client.delete(
            f"/api/organisations/{org['id']}/members/{member_id}", headers=auth_headers
        )
        assert removed.status_code == 204
        [mine] = client.get("/api/organisations/", headers=member).json()
        assert mine["left_reason"] == "removed"
        assert _projects(client, member) == []
        assert (
            client.get(f"/api/organisations/{org['id']}/archive", headers=member).json()["hours"]
            == 1.5
        )
        # Invited back, the membership reopens and the project must be assigned again.
        _member_of(client, auth_headers, org["id"], member)
        [mine] = client.get("/api/organisations/", headers=member).json()
        assert mine["left_at"] is None
        assert _projects(client, member) == []
        _assign(client, auth_headers, org["id"], project["id"], member_id)
        assert [p["id"] for p in _projects(client, member)] == [project["id"]]


class TestAFormerMembersEntriesAreFrozen:
    """Once a member has left, their entries in the organisation's record are
    frozen: neither they nor the organisation can change them. The
    retention purge and an erasure's tombstone are the only writes left."""

    @staticmethod
    def _import(client, headers, backup: dict):
        return client.post(
            "/api/export/import",
            params={"tz": "UTC"},
            files={"file": ("backup.json", json.dumps(backup), "application/json")},
            headers=headers,
        )

    @staticmethod
    def _running(client, member, project_id: str) -> dict:
        started = client.post(
            f"/api/projects/{project_id}/start",
            json={"time": "2026-03-03T09:00:00Z"},
            headers=member,
        )
        assert started.status_code == 200, started.text
        return started.json()

    @staticmethod
    def _ended_at(org_id: str, project_id: str, member_id: str) -> datetime:
        doc = _db().org_assignments.find_one(
            {"organisation_id": org_id, "project_id": project_id, "user_id": member_id}
        )
        return datetime.fromisoformat(doc["ended_at"])

    def _closed_at_the_end(self, client, member, org_id, project, member_id, running) -> None:
        """The entry ends when the assignment did, and the person tracks on."""
        stored = _db().timeLogs.find_one({"_id": ObjectId(running["id"])})
        # BSON keeps milliseconds; the assignment's ISO string keeps micro.
        ended = self._ended_at(org_id, project, member_id)
        assert abs(stored["end"].replace(tzinfo=UTC) - ended) < timedelta(milliseconds=1)
        assert stored["organisation_id"] == org_id
        assert client.get("/api/timer/status", headers=member).json()["isBeating"] is False
        garden = client.post("/api/projects/", json={"name": "Garden"}, headers=member).json()
        again = client.post(f"/api/projects/{garden['id']}/start", json={}, headers=member)
        assert again.status_code == 200, again.text

    def test_a_timer_left_running_stops_when_the_member_leaves(self, client, auth_headers):
        member = _new_user()
        org, project, member_id = _employed(client, auth_headers, member, managed=False)
        running = self._running(client, member, project["id"])

        assert client.post(f"/api/organisations/{org['id']}/leave", headers=member).status_code
        self._closed_at_the_end(client, member, org["id"], project["id"], member_id, running)
        # The organisation's log says so, and so does the member's own read of it.
        [stopped] = [
            e
            for e in client.get(
                f"/api/organisations/{org['id']}/audit", headers=auth_headers
            ).json()
            if e["event"] == "timer.stopped_on_leave"
        ]
        assert (stopped["subject_user_id"], stopped["project_id"]) == (member_id, project["id"])
        [mine] = [
            e
            for e in client.get(f"/api/organisations/{org['id']}/audit/me", headers=member).json()
            if e["event"] == "timer.stopped_on_leave"
        ]
        assert set(mine["details"]) == {"start", "end"}

    def test_a_timer_left_running_stops_when_the_project_is_unassigned(self, client, auth_headers):
        member = _new_user()
        org, project, member_id = _employed(client, auth_headers, member, managed=False)
        running = self._running(client, member, project["id"])

        unassigned = client.delete(
            f"/api/organisations/{org['id']}/projects/{project['id']}/members/{member_id}",
            headers=auth_headers,
        )
        assert unassigned.status_code == 204, unassigned.text
        self._closed_at_the_end(client, member, org["id"], project["id"], member_id, running)

    def test_an_erasure_closes_a_timer_left_running(self, client, auth_headers):
        """Left open under the tombstone, it would never end."""
        from beats.infrastructure.erasure import erase_account

        member = _new_user()
        org, project, member_id = _employed(client, auth_headers, member, managed=False)
        running = self._running(client, member, project["id"])

        async def run():
            from pymongo import AsyncMongoClient

            client_ = AsyncMongoClient(os.environ.get("DB_DSN", "mongodb://localhost:27017"))
            try:
                return await erase_account(
                    client_[os.environ.get("DB_NAME", "beats_test")], member_id
                )
            finally:
                await client_.close()

        asyncio.run(run())
        stored = _db().timeLogs.find_one({"_id": ObjectId(running["id"])})
        assert stored["user_id"].startswith("erased:")
        assert stored["end"] is not None
        [stopped] = _db().org_audit.find(
            {"organisation_id": org["id"], "event": "timer.stopped_on_leave"}
        )
        assert stopped["subject_user_id"] == stored["user_id"]

    def test_nobody_changes_them_once_the_member_has_left(self, client, auth_headers):
        member = _new_user()
        org, project, member_id = _employed(client, auth_headers, member, managed=False)
        personal = client.post("/api/projects/", json={"name": "Garden"}, headers=member).json()
        beat = _beat(client, member, project["id"], "2026-03-03T09:00:00", 60)
        absence = client.post(
            f"/api/projects/{project['id']}/absences",
            json={"date": "2026-03-06", "type": "sick"},
            headers=member,
        )
        assert absence.status_code == 201, absence.text
        backup = client.get("/api/export/full", headers=member).json()
        db = _db()
        stored_beat = db.timeLogs.find_one({"_id": ObjectId(beat["id"])})
        stored_absence = db.absences.find_one({"_id": ObjectId(absence.json()["id"])})
        assert stored_beat["organisation_id"] == org["id"]
        assert stored_absence["organisation_id"] == org["id"]

        assert client.post(f"/api/organisations/{org['id']}/leave", headers=member).status_code
        assert [p["id"] for p in _projects(client, member)] == [personal["id"]]

        # The former member's own routes: the entry in place, moved to a
        # project of their own, deleted; the absence written over or deleted.
        for refused in (
            client.put(
                "/api/beats/",
                json={**beat, "end": "2026-03-03T12:00:00+00:00"},
                headers=member,
            ),
            client.put("/api/beats/", json={**beat, "project_id": personal["id"]}, headers=member),
            client.delete(f"/api/beats/{beat['id']}", headers=member),
            client.post(
                f"/api/projects/{project['id']}/absences",
                json={"date": "2026-03-06", "type": "vacation"},
                headers=member,
            ),
            client.delete(
                f"/api/projects/{project['id']}/absences/{absence.json()['id']}", headers=member
            ),
        ):
            assert refused.status_code == 404, refused.text

        # A backup restore that names the entry under a project of their own,
        # or with the organisation's project left out of the file.
        own = [p for p in backup["projects"] if p["organisation"] is None]
        moved = {**backup, "projects": own, "absences": []}
        moved["beats"] = [{**b, "project_id": personal["id"]} for b in backup["beats"]]
        omitted = {**backup, "projects": own, "absences": []}
        omitted["beats"] = [{**b, "note": "rewritten"} for b in backup["beats"]]
        for file in (moved, omitted):
            restored = self._import(client, member, file)
            assert restored.status_code == 200, restored.text
            assert restored.json()["imported"]["beats"] == 0
            [skip] = restored.json()["skipped"]
            assert (skip["collection"], skip["code"]) == ("beats", "ORGANISATION_PROJECT")

        # The organisation's route for entering time on the member's timeline.
        entered = client.post(
            f"/api/organisations/{org['id']}/projects/{project['id']}/members/{member_id}/entries",
            json={"start": "2026-03-04T09:00:00Z", "end": "2026-03-04T10:00:00Z"},
            headers=auth_headers,
        )
        assert entered.status_code == 404, entered.text
        assert entered.json()["code"] == "NOT_ASSIGNED"

        assert db.timeLogs.find_one({"_id": ObjectId(beat["id"])}) == stored_beat
        assert db.absences.find_one({"_id": stored_absence["_id"]}) == stored_absence
        assert db.timeLogs.count_documents({"user_id": _seeded_id(member)}) == 1

    def test_a_request_pending_when_the_member_left_can_only_be_declined(
        self, client, auth_headers
    ):
        """Approving books the day off through the asker's own repository,
        over whatever absence their record holds on that day."""
        member = _new_user()
        org, project, member_id = _employed(client, auth_headers, member, managed=False)
        sick = client.post(
            f"/api/projects/{project['id']}/absences",
            json={"date": "2026-03-06", "type": "sick"},
            headers=member,
        )
        assert sick.status_code == 201, sick.text
        managed = client.put(
            f"/api/organisations/{org['id']}/projects/{project['id']}/members/{member_id}/contract",
            json={"contract": {"terms": FULL_TIME}, "managed": True},
            headers=auth_headers,
        )
        assert managed.status_code == 200, managed.text
        asked = client.post(
            f"/api/organisations/{org['id']}/absence-requests",
            json={"project_id": project["id"], "date": "2026-03-06", "type": "vacation"},
            headers=member,
        )
        assert asked.status_code == 201, asked.text
        assert client.post(f"/api/organisations/{org['id']}/leave", headers=member).status_code

        decision = f"/api/organisations/{org['id']}/absence-requests/{asked.json()['id']}/decision"
        approved = client.post(decision, json={"approve": True}, headers=auth_headers)
        assert approved.status_code == 404, approved.text
        assert approved.json()["code"] == "NOT_ASSIGNED"
        stored = _db().absences.find_one({"_id": ObjectId(sick.json()["id"])})
        assert stored["type"] == "sick"
        declined = client.post(decision, json={"approve": False}, headers=auth_headers)
        assert declined.status_code == 200, declined.text
        assert declined.json()["status"] == "declined"


class TestBackupsAndOrganisations:
    """What a personal backup does with an organisation's project."""

    @staticmethod
    def _import(client, headers, backup: dict):
        import json

        return client.post(
            "/api/export/import",
            params={"tz": "UTC"},
            files={"file": ("backup.json", json.dumps(backup), "application/json")},
            headers=headers,
        )

    def test_a_backup_carries_it_and_restores_only_the_personal_half(self, client, auth_headers):
        org = _create_org(client, auth_headers)
        member = _new_user()
        member_id = _member_of(client, auth_headers, org["id"], member)
        project = _org_project(client, auth_headers, org["id"], kind="day_job")
        _assign(client, auth_headers, org["id"], project["id"], member_id)
        client.put(
            "/api/projects/",
            json={"id": project["id"], "name": "Platform", "weekly_goal": 30},
            headers=member,
        )
        beat = _beat(client, member, project["id"], "2026-03-03T09:00:00", 60)

        backup = client.get("/api/export/full", headers=member).json()
        [exported] = backup["projects"]
        assert exported["organisation"]["id"] == org["id"]
        assert backup["beats"][0]["organisation_id"] == org["id"]

        # The organisation renames and the member changes their goal; the
        # import puts the goal back and leaves the name to the organisation.
        client.put(
            f"/api/organisations/{org['id']}/projects/{project['id']}",
            json={"name": "Platform Team"},
            headers=auth_headers,
        )
        client.put(
            "/api/projects/",
            json={"id": project["id"], "name": "Platform Team", "weekly_goal": 10},
            headers=member,
        )
        restored = self._import(client, member, backup)
        assert restored.status_code == 200, restored.text
        assert restored.json()["imported"]["projects"] == 1
        assert restored.json()["imported"]["beats"] == 1
        assert restored.json()["skipped"] == []
        [mine] = _projects(client, member)
        assert (mine["name"], mine["weekly_goal"]) == ("Platform Team", 30)
        assert (
            client.get(f"/api/beats/{beat['id']}", headers=member).json()["organisation_id"]
            == org["id"]
        )

        # The stamp is never the file's. One stripped from the file comes
        # back from the project as it stands; one planted on an entry dated
        # before the member shares from is not written.
        tampered = json.loads(json.dumps(backup))
        tampered["beats"][0]["organisation_id"] = None
        early = {
            **tampered["beats"][0],
            "id": str(ObjectId()),
            "start": "2020-01-01T09:00:00Z",
            "end": "2020-01-01T10:00:00Z",
            "organisation_id": org["id"],
        }
        tampered["beats"].append(early)
        assert self._import(client, member, tampered).status_code == 200
        stamps = {
            b["id"]: b["organisation_id"]
            for b in client.get(f"/api/beats/?project_id={project['id']}", headers=member).json()
        }
        assert stamps[beat["id"]] == org["id"]
        assert stamps[early["id"]] is None

        # Into an account that is not assigned to it, the project and what is
        # on it are left out and said so, and the rest imports.
        other = _new_user()
        backup["projects"].append({"id": str(ObjectId()), "name": "Garden"})
        elsewhere = self._import(client, other, backup)
        assert elsewhere.status_code == 200, elsewhere.text
        assert elsewhere.json()["imported"]["projects"] == 1
        assert elsewhere.json()["imported"]["beats"] == 0
        skipped = elsewhere.json()["skipped"]
        assert [(s["collection"], s["code"]) for s in skipped] == [
            ("projects", "ORGANISATION_PROJECT"),
            ("beats", "ORGANISATION_PROJECT"),
        ]
        assert [p["name"] for p in _projects(client, other)] == ["Garden"]

    def test_a_backup_from_before_a_connect_takes_nothing_out_of_the_record(
        self, client, auth_headers
    ):
        """The file has the project as personal; since then it is the
        organisation's, and the sessions on it are its record."""
        org = _create_org(client, auth_headers)
        member = _new_user()
        member_id = _member_of(client, auth_headers, org["id"], member)
        project = client.post("/api/projects/", json={"name": "Platform"}, headers=member).json()
        beat = _beat(client, member, project["id"], "2026-03-03T09:00:00", 60)
        backup = client.get("/api/export/full", headers=member).json()
        connected = client.post(
            f"/api/organisations/{org['id']}/connect",
            params={"tz": "UTC"},
            json={"project_id": project["id"], "share_from": "2026-01-01"},
            headers=member,
        )
        assert connected.status_code == 200, connected.text

        def on_record() -> list[tuple]:
            b = client.get(f"/api/beats/{beat['id']}", headers=member).json()
            return [(p["id"], p["name"]) for p in _projects(client, member)] + [
                (b["project_id"], b["organisation_id"])
            ]

        there = on_record()
        assert there == [(project["id"], "Platform"), (project["id"], org["id"])]
        restored = self._import(client, member, backup)
        assert (restored.status_code, restored.json()["skipped"]) == (200, [])
        assert on_record() == there

        # Once they have left, the project and its sessions are left out.
        client.post(f"/api/organisations/{org['id']}/leave", headers=member)
        restored = self._import(client, member, backup)
        assert restored.status_code == 200, restored.text
        assert [(s["collection"], s["code"]) for s in restored.json()["skipped"]] == [
            ("projects", "ORGANISATION_PROJECT"),
            ("beats", "ORGANISATION_PROJECT"),
        ]
        assert _projects(client, member) == []
        record = client.get(
            f"/api/organisations/{org['id']}/record",
            params={"month": "2026-03"},
            headers=auth_headers,
        )
        assert record.status_code == 200, record.text
        assert "2026-03-03T09:00:00" in record.text
        assert member_id in record.text

    def test_a_backup_from_before_a_connect_does_not_bill_it_again(self, client, auth_headers):
        """Billed when the file was made, and the organisation's since: the
        billing stays out and the rest comes back."""
        org = _create_org(client, auth_headers)
        member = _new_user()
        _member_of(client, auth_headers, org["id"], member)
        site = client.post(
            "/api/projects/", json={"name": "Site", "kind": "freelance"}, headers=member
        ).json()
        _beat(client, member, site["id"], "2026-03-03T09:00:00", 60)
        kite = client.post(
            "/api/clients/",
            json={
                "name": "Kite",
                "currency": "EUR",
                "rates": [{"effective_from": "2026-01-01", "rate_minor": 9000}],
                "contact_name": None,
                "contact_email": None,
            },
            headers=member,
        ).json()
        billed = f"/api/billing/projects/{site['id']}"
        terms = [{"effective_from": "2026-03-01", "billable": True}]
        put = client.put(
            billed,
            params={"tz": "UTC"},
            json={"client_id": kite["id"], "rewrite_past": False, "terms": terms},
            headers=member,
        )
        assert put.status_code == 200, put.text
        budget = client.put(
            f"/api/billing/budgets/projects/{site['id']}",
            json={
                "unit": "hours",
                "period": "monthly",
                "limit_hours": 10,
                "limit_minor": None,
                "starts_on": None,
                "warn_at_percent": 80,
            },
            headers=member,
        )
        assert budget.status_code == 200, budget.text
        backup = client.get("/api/export/full", headers=member).json()
        assert (len(backup["project_billing"]), len(backup["billing_budgets"])) == (1, 1)
        stopped = client.delete(
            billed,
            params={"tz": "UTC", "rewrite_past": True, "remove_billing_budget": True},
            headers=member,
        )
        assert stopped.status_code == 204, stopped.text
        connected = client.post(
            f"/api/organisations/{org['id']}/connect",
            params={"tz": "UTC"},
            json={"project_id": site["id"], "share_from": "2026-01-01"},
            headers=member,
        )
        assert connected.status_code == 200, connected.text

        # With the project in the file, and with only what is billed on it.
        for file in (backup, {**backup, "projects": [], "beats": []}):
            restored = self._import(client, member, file)
            assert restored.status_code == 200, restored.text
            imported = restored.json()["imported"]
            assert (imported["project_billing"], imported["billing_budgets"]) == (0, 0)
            assert imported["clients"] == 1
        assert client.get("/api/billing/projects", headers=member).json() == []
        assert client.delete(f"/api/clients/{kite['id']}", headers=member).status_code == 204

    def test_an_entry_the_file_moves_to_a_personal_project_leaves_the_record(
        self, client, auth_headers
    ):
        """It kept the organisation's stamp there, on a project the
        organisation has no part in, as an edit in the app never leaves it."""
        member = _new_user()
        org, project, member_id = _employed(client, auth_headers, member, managed=False)
        other = _org_project(client, auth_headers, org["id"], name="Other")
        _assign(client, auth_headers, org["id"], other["id"], member_id)
        garden = client.post("/api/projects/", json={"name": "Garden"}, headers=member).json()
        away = _beat(client, member, project["id"], "2026-03-03T09:00:00", 60)
        within = _beat(client, member, project["id"], "2026-03-04T09:00:00", 60)
        backup = client.get("/api/export/full", headers=member).json()
        moved_to = {away["id"]: garden["id"], within["id"]: other["id"]}
        backup["beats"] = [{**b, "project_id": moved_to[b["id"]]} for b in backup["beats"]]

        restored = self._import(client, member, backup)
        assert (restored.status_code, restored.json()["skipped"]) == (200, [])
        now = {
            b["id"]: (b["project_id"], b["organisation_id"])
            for b in client.get("/api/beats/", headers=member).json()
        }
        assert now == {
            away["id"]: (garden["id"], None),
            within["id"]: (other["id"], org["id"]),
        }
