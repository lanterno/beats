"""A person with projects a limited token is given and projects it is not, for the
suites that hold the wall between them: `test_api_mcp_reach.py` for the tools
of an assistant, `test_api_public.py` for the routes of an API key. Not
`test_`-prefixed, so pytest does not collect it.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from bson import ObjectId

from api_helpers import (
    VACATION,
    _bill,
    _billable_from,
    _create_client,
    _create_project,
    _freelance,
    _put_billing_budget,
)
from organisation_helpers import (
    FULL_TIME,
    _assign,
    _beat,
    _create_org,
    _decide_sheet,
    _member_of,
    _new_user,
    _org_project,
    _seeded_id,
    _submit,
)

NAME = "Sentinel Works 7b3c"
SENTINELS = (
    NAME,
    "Sentinel Attic",
    "Sentinel Holdings",
    "sentinel-note",
    "sentinel-tag",
    "sentinel-sent-back",
    "sentinel-declined",
    "37.25",  # planned
    "113.75",  # adjusted by
    "Sentinel Agent",
    "sentinel-hand-over",
    "sentinel-next-step",
    "sentinel-reference",
    "Sentinel Client",
    "Sentinel Contract Work",
    "Sentinel Second Job",
    "Sentinel Unbilled",
    "913713",  # a rate
    "1827426",  # two hours at it
    "7712345",  # a budget
    "8812345",  # one on the client of a project given
)
"""What is planted on the projects outside, beside their ids. Each can be read
by an assistant that was given every project, which is checked too: a
sentinel nothing prints would guard nothing."""


PLACE = "/home/me/planted-place"
REPOSITORY = "planted/repository"


@dataclass
class Life:
    """A person with a project in an organisation and one of their own, which
    the assistant is given, and what `plant` adds outside them."""

    session: dict[str, str]
    user_id: str
    job: dict
    side: dict
    outside: dict | None = None
    attic: dict | None = None
    shared: dict | None = None
    """The client the side project is billed to."""
    noted: str = ""
    """The session outside that has an assistant's note on it."""

    @property
    def given(self) -> list[str]:
        return [self.job["id"], self.side["id"]]

    @property
    def hidden(self) -> list[str]:
        assert self.outside is not None
        assert self.attic is not None
        return [*SENTINELS, self.outside["id"], self.attic["id"], self.noted]


def _ok(resp):
    assert resp.status_code < 300, resp.text
    return resp


def _monday() -> date:
    today = datetime.now(UTC).date()
    return today - timedelta(days=today.weekday())


def _session(client, mongo, life: Life, project_id: str, hours: float, minutes: int, **said) -> str:
    """A finished session of `minutes` that began `hours` ago, with its note
    and tags, which an import brings and no route takes."""
    begun = (datetime.now(UTC) - timedelta(hours=hours)).replace(tzinfo=None).isoformat()
    beat = _beat(client, life.session, project_id, begun, minutes)
    if said:
        mongo.timeLogs.update_one({"_id": ObjectId(beat["id"])}, {"$set": said})
    return beat["id"]


def _plan(client, life: Life, **hours: float) -> None:
    budgets = [{"project_id": pid, "planned_hours": planned} for pid, planned in hours.items()]
    body = {"week_of": _monday().isoformat(), "budgets": budgets}
    _ok(client.put("/api/plans/weekly", json=body, headers=life.session))


def _job_in(client, admin, session, organisation: str, project: str) -> tuple[str, dict]:
    """The person in an organisation, on a day job of it whose contract they
    still hold."""
    org = _create_org(client, admin, organisation)
    user_id = _member_of(client, admin, org["id"], session)
    job = _org_project(client, admin, org["id"], project, kind="day_job")
    _assign(client, admin, org["id"], job["id"], user_id)
    contract = {"terms": FULL_TIME, "vacation": VACATION}
    _ok(client.put(f"/api/projects/{job['id']}/contract", json=contract, headers=session))
    return org["id"], job


def a_life(client, auth_headers, mongo) -> Life:
    """The person `life` is in the suites that use this, a fixture in each."""
    session = _new_user()
    org_id, job = _job_in(client, auth_headers, session, "Given Ltd", "Harbour")
    side = _create_project(client, session, name="Side", weekly_goal=10, kind="freelance")
    life = Life(session, _seeded_id(session), job, side)
    rate = [{"effective_from": "2026-01-01", "rate_minor": 8500}]
    life.shared = _create_client(client, session, name="Shared", rates=rate)
    _billed_to(client, life, side["id"], life.shared["id"])
    _beat(client, session, side["id"], "2026-03-03T11:00:00", 60)
    _ok(_put_billing_budget(client, session, "projects", side["id"]))
    _beat(client, session, job["id"], "2026-03-03T09:00:00", 60)
    _session(client, mongo, life, job["id"], 9, 60, note="the pier", tags=["pier"])
    _session(client, mongo, life, side["id"], 7, 30)
    _ok(_submit(client, session, org_id, job["id"], "2026-03"))
    _plan(client, life, **{side["id"]: 4})
    return life


def _billed_to(client, life: Life, project_id: str, client_id: str, **term) -> None:
    terms = _billable_from("2026-03-01", **term)
    _ok(_bill(client, life.session, project_id, client_id, terms))


def _plant_billing(client, life: Life) -> None:
    """A client of their own, a second project for the client the assistant
    knows, whose budget then covers both, and hours billed to no one."""
    session, rate = life.session, {"rate_minor": 913713}
    assert life.shared is not None
    theirs = _create_client(client, session, name="Sentinel Client")
    limit = {"unit": "money", "period": "total", "limit_hours": None, "starts_on": "2026-03-01"}
    for name, client_id in (
        ("Sentinel Contract Work", theirs["id"]),
        ("Sentinel Second Job", life.shared["id"]),
    ):
        project = _freelance(client, session, name)
        _billed_to(client, life, project["id"], client_id, **rate)
        _beat(client, session, project["id"], "2026-03-05T09:00:00", 120)
        budget = {**limit, "limit_minor": 7712345}
        _ok(_put_billing_budget(client, session, "projects", project["id"], **budget))
    for client_id in (theirs["id"], life.shared["id"]):
        budget = {**limit, "limit_minor": 8812345}
        _ok(_put_billing_budget(client, session, "clients", client_id, **budget))
    unbilled = _freelance(client, session, "Sentinel Unbilled")
    _beat(client, session, unbilled["id"], "2026-03-05T12:00:00", 60)


def _plant(client, admin, mongo, life: Life) -> None:
    """The projects the assistant is not given, with everything on them."""
    org_id, outside = _job_in(client, admin, life.session, "Sentinel Holdings", NAME)
    life.outside, url = outside, f"/api/organisations/{org_id}"
    page = f"/api/projects/{outside['id']}"
    day = _monday() - timedelta(days=4)
    off = {"date": day.isoformat(), "type": "vacation"}
    _ok(client.post(f"{page}/absences", json=off, headers=life.session))
    change = {"date": day.isoformat(), "kind": "delta", "hours": 113.75}
    _ok(client.post(f"{page}/adjustments?tz=UTC", json=change, headers=life.session))
    _beat(client, life.session, outside["id"], "2026-03-04T09:00:00", 433)
    said = {"note": "sentinel-note on the pier", "tags": ["sentinel-tag"]}
    life.noted = _session(client, mongo, life, outside["id"], 5, 73, **said)
    # What another assistant, given every project, wrote there.
    note = {
        "user_id": life.user_id,
        "token_id": "t",
        "assistant": "Sentinel Agent",
        "project_id": outside["id"],
        "summary": "sentinel-hand-over",
        "next_step": "sentinel-next-step",
        "references": ["sentinel-reference"],
        "at": datetime.now(UTC),
    }
    mongo.assistant_notes.insert_many([{**note}, {**note, "beat_id": life.noted}])

    _ok(
        client.put(
            f"{url}/projects/{outside['id']}/members/{life.user_id}/contract",
            json={"contract": {"terms": FULL_TIME, "vacation": VACATION}, "managed": True},
            headers=admin,
        )
    )
    sheet = _ok(_submit(client, life.session, org_id, outside["id"], "2026-03")).json()
    _ok(
        _decide_sheet(
            client, admin, org_id, sheet["id"], approve=False, comment="sentinel-sent-back"
        )
    )
    ask = {"project_id": outside["id"], "date": "2026-04-07", "type": "vacation"}
    asked = _ok(client.post(f"{url}/absence-requests", json=ask, headers=life.session)).json()
    no = {"approve": False, "comment": "sentinel-declined"}
    _ok(
        client.post(f"{url}/absence-requests/{asked['id']}/decision", json=no, headers=admin),
    )

    # Where it is worked on, which nothing prints, not even to the full token.
    places = {"autostart_repos": [PLACE]}
    _ok(client.put("/api/projects/", json={**outside, **places}, headers=life.session))
    mongo.projects.update_one(
        {"_id": ObjectId(outside["id"])}, {"$set": {"github_repo": REPOSITORY}}
    )

    _plant_billing(client, life)
    life.attic = _create_project(client, life.session, name="Sentinel Attic")
    _ok(client.post(f"/api/projects/{life.attic['id']}/archive", headers=life.session))
    _plan(client, life, **{life.side["id"]: 4, outside["id"]: 37.25})
    now = datetime.now(UTC)
    mongo.flow_windows.insert_one(
        {
            "user_id": life.user_id,
            "window_start": (now - timedelta(hours=5)).isoformat(),
            "window_end": (now - timedelta(hours=5) + timedelta(minutes=1)).isoformat(),
            "flow_score": 0.5,
            "active_project_id": outside["id"],
        }
    )
    _ok(client.post(f"{page}/start", json={}, headers=life.session))
