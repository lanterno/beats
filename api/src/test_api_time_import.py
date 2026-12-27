"""Bringing another time tracker's hours along (docs/time-import.md): what a preview
says, what an import writes, and that the same file twice leaves everything once. The
reading of a file is `beats/test_time_import.py`'s."""

import json
from datetime import UTC, datetime

import pytest
from bson import ObjectId

from api_helpers import _bill, _billable_from, _create_client, _create_project, _put_client
from beats.domain.billing_service import BillingService
from organisation_helpers import _create_org, _db, _member_of, _new_user

HEAD = (
    "Project,Client,Description,Task,User,Tags,Billable,"
    "Start Date,Start Time,End Date,End Time,Duration (decimal)\n"
)


def _row(project="Site", client="Acme", day="2026-03-02", start="09:00", billable="Yes", who="Ana"):
    end = f"{int(start[:2]) + 1}:00"
    return f"{project},{client},Home page,,{who},web,{billable},{day},{start},{day},{end},1.00\n"


def _send(client, headers, text: str, path="", tz="Europe/Zurich", **form):
    return client.post(
        f"/api/time-import{path}?tz={tz}",
        files={"file": ("export.csv", text.encode(), "text/csv")},
        data={name: json.dumps(value) for name, value in form.items()},
        headers=headers,
    )


def _preview(client, headers, text: str, **reading) -> dict:
    resp = _send(client, headers, text, "/preview", reading=reading)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _import(client, headers, text: str, goes_to: dict, tz="Europe/Zurich", **choices) -> dict:
    keys = {p["name"]: p["key"] for p in _preview(client, headers, text)["projects"]}
    chosen = {keys[name]: to for name, to in goes_to.items()}
    resp = _send(client, headers, text, tz=tz, choices={"projects": chosen, **choices})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _projects(client, headers) -> dict[str, dict]:
    return {p["name"]: p for p in client.get("/api/projects/", headers=headers).json()}


def _sessions(client, headers, project: dict) -> list[dict]:
    return client.get(f"/api/beats/?project_id={project['id']}", headers=headers).json()


class TestTimeImport:
    def test_a_preview_says_what_is_there_and_writes_nothing(self, client, auth_headers):
        there = _create_project(client, auth_headers, name="site")["id"]
        text = (
            HEAD + _row() + _row(start="11:00") + _row(project="Talk", client="", day="2026-03-05")
        )
        said = _preview(client, auth_headers, text)
        assert (said["sessions"], said["hours"], said["already"], said["left_out"]) == (
            3,
            3.0,
            0,
            0,
        )
        assert (said["first_day"], said["last_day"]) == ("2026-03-02", "2026-03-05")
        assert [(p["name"], p["client"], p["sessions"]) for p in said["projects"]] == [
            ("Site", "Acme", 2),
            ("Talk", None, 1),
        ]
        assert said["projects"][0]["existing"]["id"] == there
        assert said["projects"][1]["existing"] is None
        assert list(_projects(client, auth_headers)) == ["site"]

    def test_it_writes_each_session_where_its_project_was_sent_and_once(self, client, auth_headers):
        text = HEAD + _row() + _row(project="Talk", client="") + _row(project="Old", client="")
        goes_to = {"Site": "existing", "Talk": "day_job", "Old": "leave_out"}
        done = _import(client, auth_headers, text, goes_to)
        assert done == {"sessions": 2, "already": 0, "projects": 1, "clients": 0}
        projects = _projects(client, auth_headers)
        assert set(projects) == {"site", "Talk"}
        assert projects["Talk"]["kind"] == "day_job"
        (session,) = _sessions(client, auth_headers, projects["site"])
        # Nine in Zurich, in March.
        assert session["start"].startswith("2026-03-02T08:00:00")
        assert (session["note"], session["tags"]) == ("Home page", ["web"])

        # A longer file over the same days, once the name was changed here.
        client.put(
            "/api/projects/",
            json={**projects["Talk"], "name": "Talks"},
            headers=auth_headers,
        )
        longer = text + _row(project="Talk", client="", day="2026-03-09")
        done = _import(client, auth_headers, longer, goes_to)
        assert done == {"sessions": 1, "already": 2, "projects": 0, "clients": 0}
        assert set(_projects(client, auth_headers)) == {"site", "Talks"}

    def test_a_new_freelance_project_is_billed_from_this_month_on(self, client, auth_headers):
        now = datetime.now(UTC)
        first = now.date().replace(day=1)
        if now < datetime(first.year, first.month, 1, 0, 1, tzinfo=UTC):
            pytest.skip("nothing of this month is over yet")
        text = (
            HEAD
            + _row(project="Shop", client="Kite", day="2026-03-02")
            + f"Shop,Kite,,,Ana,,No,{first},00:00,{first},00:01,0.02\n"
        )
        done = _import(client, auth_headers, text, {"Shop": "freelance"}, tz="UTC", currency="CHF")
        assert (done["projects"], done["clients"]) == (1, 1)
        shop = _projects(client, auth_headers)["Shop"]
        (kite,) = client.get("/api/clients", headers=auth_headers).json()
        assert (kite["name"], kite["currency"]) == ("Kite", "CHF")
        (billed,) = client.get("/api/billing/projects", headers=auth_headers).json()
        assert (billed["project_id"], billed["client_id"]) == (shop["id"], kite["id"])
        assert [t["effective_from"] for t in billed["terms"]] == [first.isoformat()]
        (mark,) = client.get("/api/billing/entries", headers=auth_headers).json()
        assert mark["billable"] is False

    def test_two_clients_projects_of_one_name_are_told_apart(self, client, auth_headers):
        text = HEAD + _row(project="Logo", client="A") + _row(project="Logo", client="B")
        keys = [p["key"] for p in _preview(client, auth_headers, text)["projects"]]
        chosen = dict.fromkeys(keys, "side_project")
        assert _send(client, auth_headers, text, choices={"projects": chosen}).status_code == 200
        assert {"A: Logo", "B: Logo"} <= set(_projects(client, auth_headers))

    def test_a_teams_file_asks_whose_and_what_is_no_report_is_refused(self, client, auth_headers):
        text = HEAD + _row() + _row(who="Bo")
        asked = _preview(client, auth_headers, text)
        assert [p["name"] for p in asked["people"]] == ["Ana", "Bo"]
        assert (asked["person"], asked["projects"]) == (None, [])
        assert _preview(client, auth_headers, text, person="Bo")["sessions"] == 1

        refused = _send(client, auth_headers, "a,b\n1,2\n", "/preview")
        assert (refused.status_code, refused.json()["code"]) == (422, "NOT_A_TIME_EXPORT")
        malformed = _send(client, auth_headers, text, choices={"projects": {"x": "nowhere"}})
        assert malformed.status_code == 422

    def test_a_project_an_organisation_has_by_now_is_not_written_over(self, client, auth_headers):
        """Its document is found under the id an import gives, and a restore would write
        a bare project over the terms and the balance the organisation reads."""
        text = HEAD + _row(project="Platform")
        member = _new_user()
        _import(client, member, text, {"Platform": "day_job"})
        org = _create_org(client, auth_headers)["id"]
        _member_of(client, auth_headers, org, member)
        project = _projects(client, member)["Platform"]
        connected = client.post(
            f"/api/organisations/{org}/connect?tz=UTC",
            json={"project_id": project["id"], "share_from": "2026-03-01"},
            headers=member,
        )
        assert connected.status_code == 200, connected.text
        theirs = _db().projects.find_one({"_id": ObjectId(project["id"])})
        [assigned] = _db().org_assignments.find({"organisation_id": org})

        longer = text + _row(project="Platform", day="2026-03-09")
        (shown,) = _preview(client, member, longer)["projects"]
        assert (shown["existing"], shown["already"]) == (None, 1)
        done = _import(client, member, longer, {"Platform": "side_project"})
        assert (done["sessions"], done["already"], done["projects"]) == (1, 1, 1)
        assert _db().projects.find_one({"_id": ObjectId(project["id"])}) == theirs
        assert list(_db().org_assignments.find({"organisation_id": org})) == [assigned]

        # And the same once they have left, when it is on no list of theirs.
        assert client.post(f"/api/organisations/{org}/leave", headers=member).status_code == 200
        again = _import(client, member, longer, {"Platform": "side_project"})
        assert (again["sessions"], again["already"], again["projects"]) == (0, 2, 0)
        assert _db().projects.find_one({"_id": ObjectId(project["id"])}) == theirs

    def test_a_try_that_broke_off_is_finished_by_the_next(self, client, auth_headers, monkeypatch):
        """The project was made and its client not: the next try bills it all the same."""
        first = datetime.now(UTC).date().replace(day=1)
        text = HEAD + _row(project="Late", client="Moth", day=str(first), start="00:00")
        if datetime.now(UTC) < datetime(first.year, first.month, 1, 1, tzinfo=UTC):
            pytest.skip("nothing of this month is over yet")
        with monkeypatch.context() as broken:

            async def fails(*_args, **_kwargs):
                raise RuntimeError("away")

            broken.setattr(BillingService, "restore_client", fails)
            with pytest.raises(RuntimeError):
                _import(client, auth_headers, text, {"Late": "freelance"}, "UTC", currency="CHF")
        late = _projects(client, auth_headers)["Late"]
        (shown,) = _preview(client, auth_headers, text)["projects"]
        assert (shown["existing"]["imported"], shown["existing"]["unbilled"]) == (True, True)
        done = _import(client, auth_headers, text, {"Late": "freelance"}, "UTC", currency="CHF")
        assert done == {"sessions": 1, "already": 0, "projects": 0, "clients": 1}
        billed = client.get("/api/billing/projects", headers=auth_headers).json()
        assert late["id"] in {b["project_id"] for b in billed}

    def test_a_project_billed_to_somebody_else_is_not_offered(self, client, auth_headers):
        """Two clients can each have a "Blog", also where the second one's comes later."""
        _import(
            client,
            auth_headers,
            HEAD + _row(project="Blog", client="Wren"),
            {"Blog": "freelance"},
            currency="CHF",
        )
        # Also when their client goes by another name here by now.
        (wren,) = [
            c
            for c in client.get("/api/clients", headers=auth_headers).json()
            if c["name"] == "Wren"
        ]
        renamed = _put_client(client, auth_headers, wren["id"], name="Wren AG", currency="CHF")
        assert renamed.is_success, renamed.text
        text = HEAD + _row(project="Blog", client="Finch") + _row(project="Shop", client="Wren")
        shown = {p["name"]: p for p in _preview(client, auth_headers, text)["projects"]}
        assert shown["Blog"]["existing"] is None
        goes_to = {"Blog": "freelance", "Shop": "freelance"}
        done = _import(client, auth_headers, text, goes_to, currency="CHF")
        assert (done["projects"], done["clients"]) == (2, 1)
        assert "Finch: Blog" in _projects(client, auth_headers)

    def test_what_is_all_here_makes_no_project(self, client, auth_headers):
        """Its sessions went to a project that has another name by now."""
        project = _create_project(client, auth_headers, name="Barn")
        text = HEAD + _row(project="Barn")
        _import(client, auth_headers, text, {"Barn": "existing"})
        client.put("/api/projects/", json={**project, "name": "Barn yard"}, headers=auth_headers)
        text += _row(project="Mill")
        goes_to = {"Barn": "freelance", "Mill": "side_project"}
        done = _import(client, auth_headers, text, goes_to, currency="CHF")
        assert done == {"sessions": 1, "already": 1, "projects": 1, "clients": 0}
        assert "Barn" not in _projects(client, auth_headers)

    def test_a_later_file_keeps_what_is_billed_right(self, client, auth_headers):
        """Into a project that is billed already: a row that isn't billable is marked, one
        from before the billing too, which may start earlier yet, and an archived client is
        used again."""
        moth = _create_client(client, auth_headers, name="Owl", currency="EUR")
        assert client.post(f"/api/clients/{moth['id']}/archive", headers=auth_headers).is_success
        site = _create_project(client, auth_headers, name="Nest", kind="freelance")
        assert _bill(client, auth_headers, site["id"], moth["id"], _billable_from("2026-03-01"))
        before = len(client.get("/api/billing/entries", headers=auth_headers).json())
        text = (
            HEAD
            + _row(project="Nest", client="Owl", billable="No")
            + _row(project="Nest", client="Owl", day="2026-02-02", billable="No")
            + _row(project="Tree", client="Owl")
        )
        goes_to = {"Nest": "existing", "Tree": "freelance"}
        done = _import(client, auth_headers, text, goes_to, currency="CHF")
        assert (done["sessions"], done["projects"], done["clients"]) == (3, 1, 0)
        marks = client.get("/api/billing/entries", headers=auth_headers).json()
        assert len(marks) == before + 2
        (owl,) = [
            c for c in client.get("/api/clients", headers=auth_headers).json() if c["name"] == "Owl"
        ]
        assert (owl["archived"], owl["currency"]) == (False, "EUR")

    def test_a_no_stands_when_the_billing_comes_later(self, client, auth_headers):
        """Imported without a currency, and billed by hand afterwards."""
        text = HEAD + _row(project="Reed") + _row(project="Reed", start="11:00", billable="No")
        _import(client, auth_headers, text, {"Reed": "freelance"})
        heron = _create_client(client, auth_headers, name="Heron", currency="EUR")
        reed = _projects(client, auth_headers)["Reed"]
        assert _bill(client, auth_headers, reed["id"], heron["id"], _billable_from("2026-03-01"))
        month = client.get("/api/billing/month?month=2026-03&tz=UTC", headers=auth_headers).json()
        (its,) = [c for c in month["clients"] if c["client_id"] == heron["id"]]
        assert its["billable_hours"] == 1.0

    def test_the_same_file_again_bills_what_it_made(self, client, auth_headers):
        """With every session here, and so nothing left to import."""
        text = (
            HEAD
            + _row(project="Moss", client="Lynx")
            + _row(project="Fern", client="Lynx", billable="No")
        )
        goes_to = {"Moss": "freelance", "Fern": "freelance"}
        _import(client, auth_headers, text, goes_to)
        done = _import(client, auth_headers, text, goes_to, currency="CHF")
        assert done == {"sessions": 0, "already": 2, "projects": 0, "clients": 1}
        mine = _projects(client, auth_headers)
        billed = {
            b["project_id"]: b["terms"][0]["billable"]
            for b in client.get("/api/billing/projects", headers=auth_headers).json()
        }
        # What was never billable over there isn't here either.
        assert (billed[mine["Moss"]["id"]], billed[mine["Fern"]["id"]]) == (True, False)

    def test_a_file_that_never_says_billable_bills_everything(self, client, auth_headers):
        text = HEAD + _row(project="Dune", client="Gull", billable="No")
        _import(client, auth_headers, text, {"Dune": "freelance"}, currency="CHF")
        dune = _projects(client, auth_headers)["Dune"]
        billed = {
            b["project_id"]: b["terms"][0]["billable"]
            for b in client.get("/api/billing/projects", headers=auth_headers).json()
        }
        assert billed[dune["id"]] is True

    def test_a_name_two_clients_share_is_nobodys(self, client, auth_headers):
        _create_project(client, auth_headers, name="Website")
        text = HEAD + _row(project="Website", client="A") + _row(project="Website", client="B")
        shown = _preview(client, auth_headers, text)["projects"]
        assert [p["existing"] for p in shown] == [None, None]

    def test_backups_and_these_share_the_hours_imports(self, client, auth_headers, mongo):
        from beats import platform_controls

        mongo.platform_controls.insert_one(
            {"name": "imports_per_hour", "network": None, "until": None, "value": 1}
        )
        platform_controls.clear()
        try:
            backup = client.post(
                "/api/export/import",
                files={"file": ("backup.json", b'{"version": "1.0"}', "application/json")},
                headers=auth_headers,
            )
            assert backup.status_code == 200, backup.text
            text = HEAD + _row()
            refused = _send(client, auth_headers, text, choices={"projects": {}})
            assert refused.status_code == 429, refused.text
            assert _send(client, auth_headers, text, "/preview").status_code == 200
        finally:
            mongo.platform_controls.delete_many({})
            platform_controls.clear()
