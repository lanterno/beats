"""Helpers the organisation suites share — no tests of their own.

`test_organisations.py` grew past the size ceiling (CLAUDE.md § Conventions) and
split on the stage seam; both halves mint people, organisations, projects
and assignments the same way. Not `test_`-prefixed, so pytest does not
collect it.
"""

import asyncio
import atexit
import functools
import json
import os
from datetime import UTC, date, datetime, timedelta

from bson import ObjectId

# March 2026 is closed, so the record's figures are exact.
MONTH = "2026-03"
UTC_TZ = {"tz": "UTC"}
FULL_TIME = [{"effective_from": "2026-01-05", "schedule_type": "full_time", "full_time_hours": 40}]


def _me(client, headers) -> dict:
    resp = client.get("/api/account/me", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _user_id(client, headers) -> str:
    """The caller's id, read off a project they own."""
    me = _me(client, headers)
    return me["id"] if "id" in me else _seeded_id(headers)


def _seeded_id(headers) -> str:
    from beats.auth.session import SessionManager
    from beats.settings import settings

    token = headers["Authorization"].removeprefix("Bearer ")
    payload = SessionManager(settings.jwt_secret).validate_session_token(token)
    assert payload is not None
    return payload["sub"]


def _new_user() -> dict[str, str]:
    """Bearer header for a fresh account, minted as conftest mints its second user."""
    from beats.auth.session import SessionManager
    from beats.settings import settings

    user_id = str(ObjectId())
    email = f"person-{user_id}@example.com"
    _db().users.insert_one({"_id": ObjectId(user_id), "email": email, "display_name": None})
    token = SessionManager(settings.jwt_secret).create_session_token(user_id)
    return {"Authorization": f"Bearer {token}"}


def _create_org(client, headers, name: str = "Acme", **fields) -> dict:
    resp = client.post("/api/organisations/", json={"name": name, **fields}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()["organisation"]


def _invite(client, headers, org_id: str, **fields) -> dict:
    resp = client.post(f"/api/organisations/{org_id}/invites", json=fields, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _join(client, headers, token: str):
    return client.post("/api/organisations/join", headers={**headers, "X-Invite-Token": token})


def _member_of(client, admin, org_id: str, headers, role: str = "member") -> str:
    """Make `headers`' user a member through an email invite; their id."""
    email = _me(client, headers)["email"]
    invite = _invite(client, admin, org_id, email=email, role=role)
    resp = _join(client, headers, invite["token"])
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "joined"
    return _seeded_id(headers)


def _org_project(client, headers, org_id: str, name: str = "Platform", **fields) -> dict:
    resp = client.post(
        f"/api/organisations/{org_id}/projects", json={"name": name, **fields}, headers=headers
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _assign(client, headers, org_id: str, project_id: str, user_id: str) -> dict:
    resp = client.put(
        f"/api/organisations/{org_id}/projects/{project_id}/members/{user_id}", headers=headers
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _beat(client, headers, project_id: str, start: str, minutes: int | None, **extra) -> dict:
    begun = datetime.fromisoformat(start).replace(tzinfo=UTC)
    end = None if minutes is None else (begun + timedelta(minutes=minutes)).isoformat()
    resp = client.post(
        "/api/beats/",
        json={"project_id": project_id, "start": begun.isoformat(), "end": end, **extra},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _beat_resp(client, headers, project_id: str, start: str, minutes: int):
    """As `_beat`, returning the response: for a write expected to be refused."""
    begun = datetime.fromisoformat(start).replace(tzinfo=UTC)
    return client.post(
        "/api/beats/",
        json={
            "project_id": project_id,
            "start": begun.isoformat(),
            "end": (begun + timedelta(minutes=minutes)).isoformat(),
        },
        headers=headers,
    )


def _record(client, headers, org_id: str, month: str = MONTH, tz: str = "UTC") -> dict:
    resp = client.get(
        f"/api/organisations/{org_id}/record", params={"month": month, "tz": tz}, headers=headers
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _visible(client, headers, org_id: str, month: str = MONTH, tz: str = "UTC") -> dict:
    resp = client.get(
        f"/api/organisations/{org_id}/visible", params={"month": month, "tz": tz}, headers=headers
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _projects(client, headers, **params) -> list[dict]:
    resp = client.get("/api/projects/", params=params, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _members_of_record(record: dict, project_id: str) -> list[dict]:
    [project] = [p for p in record["projects"] if p["project"]["id"] == project_id]
    return project["members"]


@functools.cache
def _client():
    """One client for every `_db()` call, closed when the run ends. A client per
    call was never closed: about ninety were left open by the end of a run."""
    from pymongo import MongoClient

    client = MongoClient(os.environ.get("DB_DSN", "mongodb://localhost:27017"))
    atexit.register(client.close)
    return client


def _db():
    return _client()[os.environ.get("DB_NAME", "beats_test")]


def _employed(client, admin, member, *, managed: bool = True) -> tuple[dict, dict, str]:
    """Acme with `member` assigned to a day-job project; with `managed`, the
    contract taken under the organisation's hand with FULL_TIME terms."""
    org = _create_org(client, admin)
    member_id = _member_of(client, admin, org["id"], member)
    project = _org_project(client, admin, org["id"], kind="day_job")
    _assign(client, admin, org["id"], project["id"], member_id)
    if managed:
        resp = client.put(
            f"/api/organisations/{org['id']}/projects/{project['id']}/members/{member_id}/contract",
            json={"contract": {"terms": FULL_TIME, "opening_balance_hours": 2}, "managed": True},
            headers=admin,
        )
        assert resp.status_code == 200, resp.text
    return org, project, member_id


def _submit(client, headers, org_id: str, project_id: str, month: str):
    return client.post(
        f"/api/organisations/{org_id}/timesheets",
        json={"project_id": project_id, "month": f"{month}-01"},
        headers=headers,
    )


def _decide_sheet(client, headers, org_id: str, sheet_id: str, *, approve: bool, comment=None):
    return client.post(
        f"/api/organisations/{org_id}/timesheets/{sheet_id}/decision",
        json={"approve": approve, "comment": comment},
        headers=headers,
    )


def _purge(*, apply: bool = False, today: date | None = None):
    """One pass of the operator's retention purge over the test database."""
    from beats.infrastructure.retention import purge_expired_records

    async def run():
        from pymongo import AsyncMongoClient

        client = AsyncMongoClient(os.environ.get("DB_DSN", "mongodb://localhost:27017"))
        try:
            return await purge_expired_records(
                client[os.environ.get("DB_NAME", "beats_test")], today=today, apply=apply
            )
        finally:
            await client.close()

    return asyncio.run(run())


class Firm:
    """One employer and one member with a managed 40 h contract on Dock."""

    def __init__(self, client, admin):
        self.client, self.admin, self.member = client, admin, _new_user()
        org, dock, self.member_id = _employed(client, admin, self.member)
        self.org, self.dock = org["id"], dock["id"]

    def project(self, name: str, **fields) -> str:
        project = _org_project(self.client, self.admin, self.org, name, **fields)
        _assign(self.client, self.admin, self.org, project["id"], self.member_id)
        return project["id"]

    def assignment(self, project_id: str, **fields) -> dict:
        """The stored assignment, with `fields` written into it first."""
        query = {"project_id": project_id, "user_id": self.member_id}
        if fields:
            _db().org_assignments.update_one(query, {"$set": fields})
        return _db().org_assignments.find_one(query)

    def ask_contract(self, project_id: str, contract: dict | None = None, **fields):
        """The employer's write of a contract, `managed` unless said otherwise."""
        path = f"/api/organisations/{self.org}/projects/{project_id}/members/{self.member_id}"
        body = {"managed": True, "contract": contract, **fields}
        return self.client.put(f"{path}/contract", json=body, headers=self.admin)

    def manage(self, project_id: str, contract: dict | None = None, **fields) -> dict:
        resp = self.ask_contract(project_id, contract, **fields)
        assert resp.status_code == 200, resp.text
        return resp.json()

    def employer(self, method: str, path: str, *, body=None, **params):
        kwargs = {} if body is None else {"json": body}
        return self.client.request(
            method.upper(),
            f"/api/organisations/{self.org}{path}",
            params=params,
            headers=self.admin,
            **kwargs,
        )

    def take_off(self, project_id: str):
        return self.employer("delete", f"/projects/{project_id}/members/{self.member_id}")

    def reach(self, project_id: str | None = None, from_day: str | None = None) -> None:
        self.assignment(project_id or self.dock, reach={"from_day": from_day} if from_day else {})

    def approve(self, project_id: str, month: str) -> None:
        _db().org_timesheets.insert_one(
            {
                "organisation_id": self.org,
                "project_id": project_id,
                "user_id": self.member_id,
                "month": f"{month}-01",
                "status": "approved",
                "history": [],
            }
        )

    def log(self, project_id: str, start: str, hours: float) -> dict:
        return _beat(self.client, self.member, project_id, start, round(hours * 60))

    def get(self, path: str, **params):
        return self.ask("get", path, **params)

    def ask(self, method: str, path: str, *, body=None, **params):
        kwargs = {} if body is None else {"json": body}
        return self.client.request(
            method.upper(), path, params={**UTC_TZ, **params}, headers=self.member, **kwargs
        )

    def week(self) -> dict:
        resp = self.get(f"/api/projects/{self.dock}/contract/week")
        assert resp.status_code == 200, resp.text
        return resp.json()

    def ledger(self, **params) -> dict:
        resp = self.get(f"/api/projects/{self.dock}/ledger", **params)
        assert resp.status_code == 200, resp.text
        return resp.json()

    def listed(self) -> dict[str, dict]:
        resp = self.get("/api/projects/", include="totals,this_week")
        assert resp.status_code == 200, resp.text
        return {project["id"]: project for project in resp.json()}


def _refused(resp, code: str) -> str:
    assert (resp.status_code, resp.json()["code"]) == (409, code), resp.text
    return resp.json()["detail"]


def _restore(firm, backup: dict) -> dict:
    resp = firm.client.post(
        "/api/export/import",
        params=UTC_TZ,
        files={"file": ("backup.json", json.dumps(backup), "application/json")},
        headers=firm.member,
    )
    assert resp.status_code == 200, resp.text
    return resp.json()
