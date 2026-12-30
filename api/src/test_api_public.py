"""The public API and the keys that open it (docs/public-api.md).

The wall both ways: a key reaches `/api/v1` and nothing else, and nothing else
reaches it. What a key for some projects reads, with everything planted beside
them, as `test_api_mcp_reach.py` has it for an assistant: the routes are the
router's and not a list of this file's, so one added later is asked too. And
the figures, against the ones the app's own routes give.
"""

import csv
import hashlib
import io
from datetime import UTC, date, datetime, timedelta

import pytest
from bson import ObjectId
from fastapi.routing import APIRoute

from api_helpers import (
    FULL_TIME,
    KITE_RATE,
    NOWHERE,
    _beat,
    _bill,
    _billable_from,
    _billed_march,
    _billing_budgets,
    _create_project,
    _day_job,
    _freelance,
    _log,
    _month,
    _pair_device,
    _put_billing_budget,
    signed_in,
)
from beats.api.routers.auth import limiter
from beats.api.routers.public_api import router
from beats.auth import account_access
from beats.domain.timesheet import TIMESHEET_COLUMNS
from mcp_helpers import _bearer, _mint, _rpc
from organisation_helpers import Firm, _new_user, _seeded_id
from reach_helpers import PLACE, REPOSITORY, SENTINELS, Life, _plant, a_life

KEYS = "/api/account/api-keys"
ROUTES = [route.path for route in router.routes if isinstance(route, APIRoute)]


@pytest.fixture(autouse=True)
def _none_yet(mongo):
    mongo.mcp_tokens.delete_many({})
    limiter.reset()


@pytest.fixture
def auth_headers(auth_info) -> dict[str, str]:
    """Signed in just now, as making a key asks."""
    return signed_in(auth_info["user_id"])


@pytest.fixture
def life(client, auth_headers, mongo) -> Life:
    return a_life(client, auth_headers, mongo)


def _make(client, headers, **body) -> dict:
    resp = client.post(KEYS, json={"name": "Spreadsheet", "tz": "UTC", **body}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _key(client, headers, **body) -> dict[str, str]:
    return {"Authorization": f"Bearer {_make(client, headers, **body)['key']}"}


def _get(client, key, path: str, **query):
    return client.get(f"/api/v1/{path}", params=query, headers=key)


def _read(client, key, path: str, **query) -> dict:
    resp = _get(client, key, path, **query)
    assert resp.status_code == 200, resp.text
    return resp.json()


class TestKeys:
    def test_a_key_is_shown_once_and_stored_only_as_its_hash(self, client, auth_headers, mongo):
        made = _make(client, auth_headers, name="  Kitchen display ", tz="Europe/Zurich")
        assert made["key"].startswith("lpk_")
        assert (made["name"], made["tz"]) == ("Kitchen display", "Europe/Zurich")
        (listed,) = client.get(KEYS, headers=auth_headers).json()
        assert "key" not in listed
        assert listed["id"] == made["id"]
        (doc,) = mongo.mcp_tokens.find()
        assert doc["token_hash"] == hashlib.sha256(made["key"].encode()).hexdigest()

    def test_making_one_takes_a_fresh_sign_in(self, client, auth_info):
        stale = signed_in(auth_info["user_id"], timedelta(minutes=11))
        resp = client.post(KEYS, json={"name": "x", "tz": "UTC"}, headers=stale)
        assert (resp.status_code, resp.json()["code"]) == (403, "REAUTH_REQUIRED")

    def test_ones_own_projects_alone(self, client, auth_headers, other_auth_headers):
        theirs = _create_project(client, other_auth_headers, name="Theirs")
        body = {"name": "x", "tz": "UTC", "project_ids": [theirs["id"]]}
        assert client.post(KEYS, json=body, headers=auth_headers).status_code == 422
        resp = client.post(KEYS, json={**body, "project_ids": []}, headers=auth_headers)
        assert resp.status_code == 422

    def test_keys_and_assistants_are_listed_and_counted_apart(
        self, client, auth_headers, auth_info, mongo
    ):
        _mint(client, auth_headers, "Claude")
        _make(client, auth_headers)
        for kind, count in (("key", 9), (None, 9)):
            mongo.mcp_tokens.insert_many(
                {
                    "user_id": auth_info["user_id"],
                    "name": "x",
                    "token_hash": f"{kind}{n}",
                    **({"kind": kind} if kind else {}),
                }
                for n in range(count)
            )
        assistants = client.get("/api/account/mcp-tokens", headers=auth_headers).json()
        keys = client.get(KEYS, headers=auth_headers).json()
        assert [len(assistants), len(keys)] == [10, 10]
        assert not {row["id"] for row in assistants} & {row["id"] for row in keys}
        resp = client.post(KEYS, json={"name": "x", "tz": "UTC"}, headers=auth_headers)
        assert (resp.status_code, resp.json()["code"]) == (409, "API_KEY_LIMIT")

    def test_revoking_stops_it_at_once_and_is_the_owners(
        self, client, auth_headers, other_auth_headers
    ):
        made = _make(client, auth_headers)
        key = {"Authorization": f"Bearer {made['key']}"}
        assert client.delete(f"{KEYS}/{made['id']}", headers=other_auth_headers).status_code == 404
        _read(client, key, "timer")
        assert client.delete(f"{KEYS}/{made['id']}", headers=auth_headers).status_code == 204
        resp = _get(client, key, "timer")
        assert (resp.status_code, resp.json()["code"]) == (401, "INVALID_TOKEN")

    def test_it_ends_with_its_lifetime_unused_or_signed_out_everywhere(self, client, mongo):
        now = datetime.now(UTC)
        idle = (now.date() - timedelta(days=90)).isoformat()
        for ends in ({"expires_at": now - timedelta(seconds=1)}, {"last_used_on": idle}):
            made = _make(client, _new_user())
            mongo.mcp_tokens.update_one({"_id": ObjectId(made["id"])}, {"$set": ends})
            resp = _get(client, {"Authorization": f"Bearer {made['key']}"}, "timer")
            assert (resp.status_code, resp.json()["code"]) == (401, "INVALID_TOKEN")
            assert "API key has expired" in resp.json()["detail"]

        for keep, status in ((True, 200), (False, 401)):
            session = _new_user()
            key = _key(client, session)
            _read(client, key, "timer")
            body = {"keep_assistants": keep}
            resp = client.post("/api/account/sign-out-everywhere", json=body, headers=session)
            assert resp.status_code == 200, resp.text
            assert _get(client, key, "timer").status_code == status

    def test_a_suspended_account_and_an_erased_one(self, client, mongo):
        session = _new_user()
        key, user = _key(client, session), {"_id": ObjectId(_seeded_id(session))}
        mongo.users.update_one(user, {"$set": {"suspended_at": datetime.now(UTC).isoformat()}})
        account_access.clear()
        resp = _get(client, key, "timer")
        assert (resp.status_code, resp.json()["code"]) == (403, "ACCOUNT_SUSPENDED")
        mongo.users.delete_one(user)
        account_access.clear()
        assert _get(client, key, "timer").status_code == 401


class TestTheTwoDoors:
    def test_a_key_opens_nothing_else(self, client, auth_headers):
        key = _key(client, auth_headers)
        for method, path in (
            ("GET", "/api/projects/"),
            ("GET", KEYS),
            ("POST", KEYS),
            ("GET", "/api/v1"),
            ("GET", "/api/v10/projects"),
            ("GET", "/api/billing/month"),
            ("GET", "/api/auth/sso"),
            ("POST", "/api/mcp"),
        ):
            resp = client.request(method, path, headers=key)
            assert (resp.status_code, resp.json()["code"]) == (403, "API_KEY_PATH_FORBIDDEN"), path
        assert _rpc(client, _bearer(key["Authorization"][7:]), "tools/list").status_code == 403

    def test_nothing_else_opens_it(self, client, auth_headers):
        assistant = _bearer(_mint(client, auth_headers)["token"])
        _, device = _pair_device(client, auth_headers)
        for headers, code in (
            (auth_headers, "API_KEY_REQUIRED"),
            (device, "API_KEY_REQUIRED"),
            (assistant, "MCP_PATH_FORBIDDEN"),
        ):
            resp = _get(client, headers, "projects")
            assert (resp.status_code, resp.json()["code"]) == (403, code)
        assert client.get("/api/v1/projects").status_code == 401
        # What looks like a key and is an assistant's hash under another name.
        made = _mint(client, auth_headers)["token"].replace("lpm_", "lpk_")
        assert _get(client, {"Authorization": f"Bearer {made}"}, "projects").status_code == 401

    def test_every_address_under_it_only_reads(self, client):
        paths = client.app.openapi()["paths"]
        under = {path: methods for path, methods in paths.items() if path.startswith("/api/v1")}
        assert under.keys() == set(ROUTES)
        assert {method for methods in under.values() for method in methods} == {"get"}

    def test_what_is_not_there_is_said_by_code_too(self, client, auth_headers):
        key = _key(client, auth_headers)
        nowhere = _get(client, key, "nowhere")
        assert (nowhere.status_code, nowhere.json()["code"]) == (404, "NOT_FOUND")
        written = client.post("/api/v1/projects", json={}, headers=key)
        assert (written.status_code, written.json()["code"]) == (405, "METHOD_NOT_ALLOWED")
        # A HEAD reads too, and whether it is offered is the framework's.
        assert set(written.headers["Allow"].split(", ")) - {"HEAD"} == {"GET"}

    def test_a_key_past_a_minutes_calls_waits(self, client, auth_headers):
        """Counted over all the addresses together."""
        key = _key(client, auth_headers)
        for n in range(60):
            _read(client, key, "timer" if n % 2 else "projects")
        resp = _get(client, key, "plan")
        assert (resp.status_code, resp.json()["code"]) == (429, "RATE_LIMITED")
        assert int(resp.headers["Retry-After"]) >= 1
        # Another key of the same account has its own.
        _read(client, _key(client, auth_headers), "timer")


# ── A key for some projects ──────────────────────────────────────────

QUERY = {
    "include_archived": "true",
    "start_date": "2026-01-01",
    "weeks": "26",
    "year": "2026",
    "month": "2026-03",
}


def _everything(client, key, projects: list[str]) -> dict[str, str]:
    """Every byte a key gets: each route, with every parameter and with none,
    for each of the projects where it takes one."""
    said = {}
    for route in ROUTES:
        for project in projects if "{project_id}" in route else projects[:1]:
            for query in (QUERY, {"month": "2026-03"}):
                limiter.reset()
                path = route.format(project_id=project)
                said[f"{path} {query}"] = client.get(path, params=query, headers=key).text
    return said


class TestSomeProjects:
    def test_nothing_of_a_project_outside_is_in_any_byte(self, client, auth_headers, mongo, life):
        key = _key(client, life.session, project_ids=life.given)
        before = _everything(client, key, life.given)
        _plant(client, auth_headers, mongo, life)
        after = _everything(client, key, life.given)
        for asked, text in after.items():
            for hidden in life.hidden:
                assert hidden not in text, (asked, hidden)

        def timeless(said):
            return {asked: text for asked, text in said.items() if "/timer" not in asked}

        assert timeless(after) == timeless(before)
        assert _read(client, key, "timer")["timer"] is None

        # A key for every project reads them, or the search above looked for nothing.
        every = _key(client, life.session)
        assert life.outside is not None
        assert life.attic is not None
        told = "".join(_everything(client, every, [life.outside["id"]]).values())
        unsaid = {
            "Sentinel Holdings",
            "sentinel-sent-back",
            "sentinel-declined",
            "Sentinel Agent",
            "sentinel-hand-over",
            "sentinel-next-step",
            "sentinel-reference",
        }
        for planted in (*SENTINELS, life.outside["id"], life.attic["id"], life.noted):
            assert (planted in told) is (planted not in unsaid), planted
        assert PLACE not in told
        assert REPOSITORY not in told

    def test_one_outside_is_one_that_does_not_exist(self, client, auth_headers, mongo, life):
        _plant(client, auth_headers, mongo, life)
        key = _key(client, life.session, project_ids=life.given)
        assert life.outside is not None
        paths = [path for path in ROUTES if "{project_id}" in path]
        assert len(paths) == 4
        for path in (*paths, "/api/v1/sessions?project_id={project_id}"):
            theirs, nobodys = (
                client.get(path.format(project_id=pid), params={"month": "2026-03"}, headers=key)
                if "?" not in path
                else client.get(path.format(project_id=pid), headers=key)
                for pid in (life.outside["id"], NOWHERE)
            )
            assert theirs.status_code == 404, path
            assert theirs.json() == nobodys.json()

    def test_a_contracts_figures_are_told_whole_or_not_at_all(self, client, auth_headers, mongo):
        """An employer's contract on Dock counts Quay's hours too
        (docs/organisations.md, decision 39): a key without Quay is told
        nothing they could be worked out from, however many they are."""
        firm = Firm(client, auth_headers)
        quay = firm.project("Quay")
        firm.reach()
        today = datetime.now(UTC).date()
        monday = today - timedelta(days=today.weekday())
        firm.log(firm.dock, f"{monday}T00:00:00", 5)
        beats = [firm.log(quay, f"{day}T00:00:00", 1) for day in ("2026-03-03", monday)]
        member = firm.member
        dock_alone = _key(client, member, project_ids=[firm.dock])

        def told() -> dict[str, str]:
            said = _everything(client, dock_alone, [firm.dock])
            return {asked: text for asked, text in said.items() if "/timer" not in asked}

        little = told()
        for beat in beats:
            begun = datetime.fromisoformat(beat["start"])
            mongo.timeLogs.update_one(
                {"_id": ObjectId(beat["id"])}, {"$set": {"end": begun + timedelta(hours=7.25)}}
            )
        assert told() == little
        assert quay not in "".join(little.values())

        (row,) = _read(client, dock_alone, "week")["projects"]
        assert (row["worked_hours"], row["contract_withheld"]) == (5, True)
        untold = ("goal_hours", "left_hours", "goal_met", "balance_hours")
        assert [row[figure] for figure in untold] == [None] * 4
        month = _get(client, dock_alone, f"projects/{firm.dock}/timesheet.csv", month="2026-03")
        assert (month.status_code, month.json()["code"]) == (409, "CONTRACT_COUNTS_OTHER_PROJECTS")

        both = _key(client, member, project_ids=[firm.dock, quay])
        paths = ("week", f"projects/{firm.dock}/weeks")
        for path in paths:
            some, every = (_read(client, key, path) for key in (both, _key(client, member)))
            assert (some.pop("covers"), every.pop("covers")) == ("given_projects", "every_project")
            assert some == every
        assert every["balance_today"]["counted_from_other_projects_hours"] == 14.5

    def test_it_says_which(self, client, life):
        some = _key(client, life.session, project_ids=[life.side["id"]])
        assert _read(client, some, "projects")["covers"] == "given_projects"
        assert _read(client, _key(client, life.session), "projects")["covers"] == "every_project"


# ── The figures ──────────────────────────────────────────────────────


@pytest.fixture
def session() -> dict[str, str]:
    return _new_user()


class TestFigures:
    def test_a_day_is_the_persons(self, client, session):
        """The key's time zone, unless the call names another."""
        project = _create_project(client, session, name="Night")
        _log(client, session, project["id"], "2026-03-03T23:30:00", 60)
        key = _key(client, session, tz="Asia/Tokyo")
        day = {"start_date": "2026-03-04", "end_date": "2026-03-04"}
        read = _read(client, key, "sessions", **day)
        assert read["timezone"] == "Asia/Tokyo"
        assert [s["start"] for s in read["sessions"]] == ["2026-03-04T08:30:00+09:00"]
        assert _read(client, key, "sessions", tz="UTC", **day)["sessions"] == []
        resp = _get(client, key, "sessions", tz="Mars/Base")
        assert (resp.status_code, resp.json()["code"]) == (400, "INVALID_TIMEZONE")

    def test_sessions_as_they_are_and_page_by_page(self, client, session, mongo):
        project = _create_project(client, session, name="Harbour")
        user_id, note = _seeded_id(session), "Line one\nLine two  " + "x" * 900
        mongo.timeLogs.insert_many(
            {
                "user_id": user_id,
                "project_id": project["id"],
                "start": (at := datetime(2026, 3, 2, tzinfo=UTC) + timedelta(hours=n)),
                "end": at + timedelta(seconds=90),
                "note": note,
                "tags": [f"tag{i}" for i in range(30)],
            }
            for n in range(101)
        )
        key = _key(client, session)
        asked = {"start_date": "2026-03-01", "end_date": "2026-03-10"}
        first = _read(client, key, "sessions", **asked)
        assert (len(first["sessions"]), first["sessions_in_all"]) == (100, 101)
        assert first["hours_in_all"] == round(101 * 90 / 3600, 2)
        one = first["sessions"][0]
        assert (one["note"], len(one["tags"]), one["duration_seconds"]) == (note, 30, 90)
        last = _read(client, key, "sessions", cursor=first["next_cursor"], **asked)
        assert last["next_cursor"] is None
        ids = [s["id"] for s in first["sessions"] + last["sessions"]]
        assert len(set(ids)) == 101

        for wrong in ({"cursor": "nonsense"}, {"cursor": first["next_cursor"]}):
            resp = _get(client, key, "sessions", start_date="2026-03-02", **wrong)
            assert (resp.status_code, resp.json()["code"]) == (422, "INVALID_CURSOR")
        resp = _get(client, key, "sessions", start_date="2026-03-02", end_date="2026-03-01")
        assert (resp.status_code, resp.json()["code"]) == (422, "VALIDATION_ERROR")
        assert resp.json()["fields"][0]["path"] == "end_date"

    def test_what_a_parameter_cannot_be_is_said_of_it(self, client, session):
        project = _create_project(client, session)
        key = _key(client, session)
        for path, query in (
            ("sessions", {"start_date": "yesterday"}),
            ("sessions", {"end_date": "9999-12-31"}),
            ("sessions", {"start_date": "0001-01-01"}),
            ("plan", {"week": "0001-01-01"}),
            ("billing", {"month": "2026-3"}),
            (f"projects/{project['id']}/weeks", {"weeks": 27}),
            (f"projects/{project['id']}/days-off", {"year": 3000}),
        ):
            resp = _get(client, key, path, **query)
            assert (resp.status_code, resp.json()["code"]) == (422, "VALIDATION_ERROR"), path
            assert next(iter(query)) in str(resp.json()["fields"])

    def test_the_timer(self, client, session):
        project = _create_project(client, session, name="Harbour")
        key = _key(client, session)
        assert _read(client, key, "timer")["timer"] is None
        client.post(f"/api/projects/{project['id']}/start", json={}, headers=session)
        timer = _read(client, key, "timer")["timer"]
        assert (timer["project_id"], timer["project_name"]) == (project["id"], "Harbour")
        assert 0 <= timer["seconds_so_far"] < 60

    def test_the_week_has_every_project(self, client, session):
        side = _create_project(client, session, name="Side", weekly_goal=10)
        idle = _create_project(client, session, name="Idle")
        job = _day_job(client, session)
        now = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
        _log(client, session, side["id"], now.isoformat(), 90)
        week = _read(client, _key(client, session), "week")
        rows = {row["project_id"]: row for row in week["projects"]}
        assert rows.keys() == {side["id"], idle["id"], job["id"]}
        assert week["unreadable"] == []
        assert rows[side["id"]] == {
            "project_id": side["id"],
            "project_name": "Side",
            "worked_hours": 1.5,
            "goal_hours": 10.0,
            "goal_type": "target",
            "goal_set_by": "person",
            "left_hours": 8.5,
            "goal_met": False,
            "balance_hours": None,
            "counted_from_other_projects_hours": 0.0,
            "contract_withheld": False,
        }
        assert (rows[idle["id"]]["worked_hours"], rows[idle["id"]]["goal_hours"]) == (0.0, None)
        theirs = client.get(f"/api/projects/{job['id']}/contract/week", headers=session).json()
        assert rows[job["id"]]["balance_hours"] == theirs["balance"]
        assert rows[job["id"]]["goal_set_by"] == "contract"

    def test_a_projects_weeks_are_its_pages(self, client, session):
        job = _day_job(client, session)
        change = {"date": "2026-06-01", "kind": "reset", "hours": 3}
        url = f"/api/projects/{job['id']}"
        made = client.post(f"{url}/adjustments?tz=UTC", json=change, headers=session)
        assert made.status_code < 300, made.text
        _log(client, session, job["id"], "2026-06-02T09:00:00", 420)
        read = _read(client, _key(client, session), f"projects/{job['id']}/weeks", weeks=26)
        page = client.get(f"{url}/ledger?weeks=26", headers=session).json()
        for row, theirs in zip(read["weeks"], page["weeks"], strict=True):
            assert row["week_of"] == theirs["week_of"]
            assert row["worked_hours"] == round(theirs["worked"], 2)
            assert row["balance_at_close_hours"] == theirs["balance_end"]
            assert row["balance_moved_hours"] == theirs["balance_moved"]
            assert len(row["adjustments"]) == len(theirs["adjustments"])
        assert read["balance_today"]["hours"] == page["totals"]["balance"]

    def test_a_week_with_nothing_to_work_and_one_after_the_contract(self, client, session):
        """The goal is 0 and met, not none; and the balance is still there."""
        monday = date.today() - timedelta(days=date.today().weekday())
        off = _day_job(client, session)
        for day in range(5):
            body = {"date": (monday + timedelta(days=day)).isoformat(), "type": "vacation"}
            resp = client.post(f"/api/projects/{off['id']}/absences", json=body, headers=session)
            assert resp.status_code < 300, resp.text
        ended = _day_job(client, session, ended_on=(monday - timedelta(days=20)).isoformat())
        key = _key(client, session)
        rows = {row["project_id"]: row for row in _read(client, key, "week")["projects"]}
        free = rows[off["id"]]
        assert (free["goal_hours"], free["goal_set_by"]) == (0.0, "contract")
        assert (free["left_hours"], free["goal_met"]) == (0.0, True)
        page = client.get(f"/api/projects/{ended['id']}/contract/week", headers=session).json()
        assert rows[ended["id"]]["balance_hours"] == page["balance"]
        weeks = _read(client, key, f"projects/{ended['id']}/weeks", weeks=1)["weeks"]
        assert rows[ended["id"]]["goal_hours"] == weeks[0]["goal_hours"] == 0.0

    def test_a_projects_goal_is_todays(self, client, session):
        """Of a contract that has ended none, and of one that changed since
        Monday the new one, where the project's page goes by the Monday."""
        today, long_ago = date.today(), "2026-01-01"
        ended = (today - timedelta(days=1)).isoformat()
        full = {**FULL_TIME[0], "effective_from": long_ago}
        over = _day_job(client, session, terms=[full], ended_on=ended)
        begun = _day_job(client, session, terms=[{**full, "effective_from": today.isoformat()}])
        side = _create_project(client, session, weekly_goal=7)
        listed = _read(client, _key(client, session), "projects")["projects"]
        goals = {p["id"]: (p["weekly_goal_hours"], p["goal_set_by"]) for p in listed}
        assert goals[over["id"]] == (None, None)
        assert goals[begun["id"]] == (40.0, "contract")
        assert goals[side["id"]] == (7.0, "person")

    def test_a_week_says_which_project_it_could_not_read(self, client, session, mongo):
        side, job = _create_project(client, session), _day_job(client, session)
        region = {"$set": {"contract.holiday_country": "XX"}}
        mongo.projects.update_one({"_id": ObjectId(job["id"])}, region)
        key = _key(client, session)
        week = _read(client, key, "week")
        assert [row["project_id"] for row in week["projects"]] == [side["id"]]
        assert [row["project_id"] for row in week["unreadable"]] == [job["id"]]
        resp = _get(client, key, f"projects/{job['id']}/weeks")
        assert (resp.status_code, resp.json()["code"]) == (400, "UNKNOWN_HOLIDAY_REGION")

    def test_names_are_as_they_were_written(self, client, session):
        """A tool's text cuts one and tidies it, for a model to read."""
        name = "L" * 250 + "  x"
        project = _create_project(client, session, name=name)
        # Named like the other's id, which a tool would take for it.
        _create_project(client, session, name=project["id"])
        key = _key(client, session)
        listed = _read(client, key, "projects")["projects"]
        assert name in {row["name"] for row in listed}
        weeks = _read(client, key, f"projects/{project['id']}/weeks")
        assert weeks["project"] == {"project_id": project["id"], "project_name": name}

    def test_a_timer_on_an_archived_project_runs_on(self, client, session):
        project = _create_project(client, session, name="Harbour")
        client.post(f"/api/projects/{project['id']}/start", json={}, headers=session)
        assert client.post(f"/api/projects/{project['id']}/archive", headers=session).is_success
        timer = _read(client, _key(client, session), "timer")["timer"]
        assert timer["project_name"] == "Harbour"

    def test_the_plan(self, client, session):
        project = _create_project(client, session, name="Harbour")
        body = {
            "week_of": "2026-03-02",
            "budgets": [{"project_id": project["id"], "planned_hours": 4}],
        }
        assert client.put("/api/plans/weekly", json=body, headers=session).status_code < 300
        _log(client, session, project["id"], "2026-03-03T09:00:00", 60)
        plan = _read(client, _key(client, session), "plan", week="2026-03-06")
        assert (plan["week_of"], plan["planned_hours_in_all"]) == ("2026-03-02", 4.0)
        (row,) = plan["projects"]
        assert (row["worked_hours"], row["left_hours"]) == (1.0, 3.0)

    def test_a_day_jobs_year(self, client, session):
        job = _day_job(
            client,
            session,
            holiday_country="DE",
            holiday_subdivision="BE",
            company_holidays=[{"date": "2026-12-28", "name": "Between the years"}],
        )
        url = f"/api/projects/{job['id']}"
        for day, kind, half in (
            ("2026-07-01", "vacation", False),
            ("2026-07-02", "sick", True),
            # On a holiday, which then is what the day is.
            ("2026-12-25", "vacation", False),
        ):
            body = {"date": day, "type": kind, "half_day": half}
            assert client.post(f"{url}/absences", json=body, headers=session).status_code < 300
        key = _key(client, session)
        read = _read(client, key, f"projects/{job['id']}/days-off", year=2026)
        days = {row["date"]: (row["kind"], row["name"]) for row in read["days_off"]}
        assert days["2026-07-01"] == ("day_off", None)
        assert days["2026-07-02"] == ("half_day_off", None)
        assert days["2026-12-25"][0] == "public_holiday"
        assert days["2026-12-28"] == ("company_holiday", "Between the years")
        assert list(days) == sorted(days)
        assert "sick" not in str(read)

        sheet = _get(client, key, f"projects/{job['id']}/timesheet.csv", month="2026-07")
        assert sheet.headers["content-type"].startswith("text/csv")
        assert "sick" not in sheet.text
        rows = list(csv.DictReader(io.StringIO(sheet.text)))
        (half,) = [row for row in rows if row["date"] == "2026-07-02"]
        assert (half["absence"], half["half_day"], half["holiday"]) == ("day off", "yes", "")
        assert (rows[0]["date"], rows[-1]["date"]) == ("brought forward", "total")
        assert rows[-1]["absence"] == "1.5"
        # Promised by name and place (scripts/dump_public_api.py).
        assert sheet.text.splitlines()[0] == ",".join(TIMESHEET_COLUMNS)
        mine = client.get(f"{url}/timesheet.csv?month=2026-07", headers=session).text
        assert len(list(csv.reader(io.StringIO(sheet.text)))) == len(
            list(csv.reader(io.StringIO(mine)))
        )

    def test_vacation(self, client, life):
        key = _key(client, life.session)
        year = date.today().year
        read = _read(client, key, f"projects/{life.job['id']}/vacation", year=year)
        theirs = client.get(
            f"/api/projects/{life.job['id']}/vacation?year={year}", headers=life.session
        ).json()
        assert (read["available_days"], read["left_days"]) == (
            theirs["available"],
            theirs["remaining"],
        )

    def test_what_a_project_has_none_of_is_said_by_code(self, client, session):
        side, job = _create_project(client, session), _day_job(client, session)
        bare = _create_project(client, session, name="Bare", kind="day_job")
        key = _key(client, session)
        for project, path, code in (
            (side, "vacation", "NOT_A_DAY_JOB"),
            (side, "days-off", "NOT_A_DAY_JOB"),
            (side, "timesheet.csv", "NOT_A_DAY_JOB"),
            (bare, "days-off", "NO_CONTRACT"),
            (job, "vacation", "NO_VACATION_ENTITLEMENT"),
            (job, "timesheet.csv", "OUTSIDE_CONTRACT"),
        ):
            resp = _get(client, key, f"projects/{project['id']}/{path}", month="1999-01")
            assert (resp.status_code, resp.json()["code"]) == (409, code)

    def test_billing_is_the_clients_page(self, client, session):
        billed = _billed_march(client, session)
        website = billed["project"]["id"]
        assert _put_billing_budget(client, session, "projects", website).status_code < 300
        key = _key(client, session)
        read, page = _read(client, key, "billing", month="2026-03"), _month(client, session)
        (mine,), (theirs,) = read["clients"], page["clients"]
        assert mine["client_name"] == theirs["name"]
        assert mine["amount_minor"] == theirs["amount_minor"]
        assert [line["amount_minor"] for line in mine["lines"]] == [
            line["amount_minor"] for line in theirs["lines"]
        ]
        resp = _get(client, key, "billing", month="2099-01")
        assert (resp.status_code, resp.json()["code"]) == (409, "MONTH_NOT_STARTED")

        (budget,) = _read(client, key, "billing/budgets")["budgets"]
        (row,) = _billing_budgets(client, session)
        assert (budget["scope"], budget["project_id"]) == ("project", website)
        assert (budget["amount_minor"], budget["state"]) == (row["amount_minor"], row["state"])

    def test_a_billed_session_says_what_it_earns(self, client, session, mongo):
        """An invoicing program goes by these alone, so an hour that isn't
        billable must say so and a rate must be its day's."""
        billed = _billed_march(client, session)
        website, kite = billed["project"]["id"], billed["client"]["id"]
        given_away = _beat(client, session, website, "2026-03-04T09:00:00", 30)
        mark = f"/api/billing/entries/{given_away['id']}"
        assert client.put(mark, json={"billable": False}, headers=session).status_code < 300
        # On a clock two hours ahead this one is April's, at April's rate.
        _beat(client, session, website, "2026-03-31T22:30:00", 60)
        terms = [*_billable_from("2026-03-01"), *_billable_from("2026-04-01", rate_minor=9900)]
        assert _bill(client, session, website, kite, terms, rewrite_past=True).status_code == 200
        _beat(
            client, session, _freelance(client, session, "Garden")["id"], "2026-03-05T09:00:00", 60
        )

        key = _key(client, session)
        asked = {"start_date": "2026-03-01", "end_date": "2026-04-01", "tz": "Europe/Zurich"}
        read = _read(client, key, "billing/sessions", **asked)
        rate = KITE_RATE[0]["rate_minor"]
        assert [
            (s["duration_seconds"], s["billable"], s["rate_minor"]) for s in read["sessions"]
        ] == [
            (7200, True, rate),
            (3600, True, rate),
            (1800, False, None),
            (3600, True, 9900),
        ]
        first = read["sessions"][0]
        assert (first["client_name"], first["project_name"]) == ("Studio Kite", "Website")
        assert read["next_cursor"] is None

        # Page by page it is the same list, with the first page full.
        start = datetime(2026, 3, 10, tzinfo=UTC)
        user = mongo.projects.find_one({"_id": ObjectId(website)})["user_id"]
        mongo.timeLogs.insert_many(
            {
                "user_id": user,
                "project_id": website,
                "start": start + timedelta(minutes=n),
                "end": start + timedelta(minutes=n + 1),
            }
            for n in range(110)
        )
        one = _read(client, key, "billing/sessions", **asked)
        two = _read(client, key, "billing/sessions", **asked, cursor=one["next_cursor"])
        ids = [s["id"] for page in (one, two) for s in page["sessions"]]
        assert (len(one["sessions"]), len(ids), len(set(ids))) == (100, 114, 114)
        assert two["next_cursor"] is None

    def test_no_cache_keeps_an_answer(self, client, session):
        key, job = _key(client, session), _day_job(client, session)
        for path in ("projects", f"projects/{job['id']}/timesheet.csv?month=2026-07"):
            assert "no-store" in client.get(f"/api/v1/{path}", headers=key).headers["Cache-Control"]
