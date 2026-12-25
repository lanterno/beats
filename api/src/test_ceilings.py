"""What one account can hold (docs/account-controls.md § What an account can hold).

The ceilings are lowered here: what is tested is which writes ask, not how
much a thousand is."""

import io
import json
from datetime import date

import pytest

from api_helpers import FULL_TIME, _create_project, _day_job
from beats.domain import ceilings
from organisation_helpers import (
    _assign,
    _create_org,
    _employed,
    _member_of,
    _new_user,
    _org_project,
)


def _post(client, headers, **fields):
    return client.post("/api/projects/", json={"name": "One more", **fields}, headers=headers)


def _import(client, headers, projects):
    backup = json.dumps({"version": "1.4", "projects": projects}).encode()
    files = {"file": ("backup.json", io.BytesIO(backup), "application/json")}
    return client.post("/api/export/import", files=files, headers=headers)


def _refused(response, code: str) -> None:
    assert (response.status_code, response.json().get("code")) == (409, code), response.text


@pytest.fixture
def person():
    return _new_user()


class TestProjects:
    @pytest.fixture(autouse=True)
    def two(self, monkeypatch):
        monkeypatch.setattr(ceilings, "MAX_PROJECTS", 2)

    def test_archived_ones_count_and_what_is_there_can_still_be_edited(self, client, person):
        first = _create_project(client, person)
        client.post(f"/api/projects/{first['id']}/archive", headers=person)
        second = _create_project(client, person)
        _refused(_post(client, person), "PROJECT_LIMIT")
        renamed = client.put(
            "/api/projects/", json={"id": second["id"], "name": "Renamed"}, headers=person
        )
        assert renamed.status_code == 200, renamed.text

    def test_a_backup_over_it_writes_nothing_and_the_accounts_own_goes_back(self, client, person):
        mine = [_create_project(client, person), _create_project(client, person)]
        _refused(_import(client, person, [*mine, {"name": "A"}]), "PROJECT_LIMIT")
        assert len(client.get("/api/projects/", headers=person).json()) == 2
        assert _import(client, person, mine).status_code == 200


class TestContracts:
    @pytest.fixture(autouse=True)
    def one(self, monkeypatch):
        monkeypatch.setattr(ceilings, "MAX_CONTRACTS", 1)

    def test_a_second_is_refused_on_every_way_to_one(self, client, person):
        job = _day_job(client, person)
        contract = {"terms": FULL_TIME}
        _refused(_post(client, person, kind="day_job", contract=contract), "CONTRACT_LIMIT")
        bare = _create_project(client, person, kind="day_job")
        path = f"/api/projects/{bare['id']}/contract"
        _refused(client.put(path, json=contract, headers=person), "CONTRACT_LIMIT")
        file = [{**bare, "contract": contract}]
        _refused(_import(client, person, file), "CONTRACT_LIMIT")
        # The one there is can still change.
        path = f"/api/projects/{job['id']}/contract"
        assert client.put(path, json=contract, headers=person).status_code == 200

    def test_a_backup_that_moves_one_is_asked_as_a_whole(self, client, person):
        """In the file the job that takes the contract is before the one that gives it up."""
        job, bare = _day_job(client, person), _create_project(client, person, kind="day_job")
        file = [{**bare, "contract": {"terms": FULL_TIME}}, {**job, "contract": None}]
        moved = _import(client, person, file)
        assert moved.status_code == 200, moved.text

    def test_an_employers_count_in_every_organisation(self, client, auth_headers, person):
        _employed(client, auth_headers, person)
        other = _create_org(client, auth_headers, name="Globex")
        member = _member_of(client, auth_headers, other["id"], person)
        project = _org_project(client, auth_headers, other["id"], kind="day_job")
        _assign(client, auth_headers, other["id"], project["id"], member)
        written = client.put(
            f"/api/organisations/{other['id']}/projects/{project['id']}/members/{member}/contract",
            json={"contract": {"terms": FULL_TIME}, "managed": True},
            headers=auth_headers,
        )
        _refused(written, "CONTRACT_LIMIT")


@pytest.mark.parametrize(
    "terms",
    [
        [{**FULL_TIME[0], "effective_from": "0195-01-02"}],
        [{**FULL_TIME[0], "effective_from": f"{1950 + n}-01-02"} for n in range(101)],
    ],
    ids=["a year typed wrong", "too many terms"],
)
def test_a_contract_out_of_range(client, person, terms):
    _refused(
        _post(client, person, kind="day_job", contract={"terms": terms}), "CONTRACT_OUT_OF_RANGE"
    )


def test_a_backup_with_one_out_of_range_writes_nothing(client, person):
    old = {"terms": [{**FULL_TIME[0], "effective_from": "1949-01-02"}]}
    file = [{"name": "First"}, {"name": "Job", "kind": "day_job", "contract": old}]
    _refused(_import(client, person, file), "CONTRACT_OUT_OF_RANGE")
    assert client.get("/api/projects/", headers=person).json() == []


def test_a_contract_from_before_the_limits_can_be_edited(client, auth_headers, person, monkeypatch):
    """The person's own and the employer's, and a backup of it goes back."""
    org, project, member = _employed(client, auth_headers, person)
    job = _day_job(client, person)
    monkeypatch.setattr(ceilings, "EARLIEST_CONTRACT", date(2050, 1, 1))
    monkeypatch.setattr(ceilings, "MAX_TERMS", 0)

    renamed = client.put("/api/projects/", json={"id": job["id"], "name": "R"}, headers=person)
    assert renamed.status_code == 200, renamed.text
    assert _import(client, person, [job]).status_code == 200

    [term] = job["contract"]["terms"]
    earlier = {"terms": [{**term, "effective_from": "2001-01-01"}]}
    path = f"/api/projects/{job['id']}/contract"
    _refused(client.put(path, json=earlier, headers=person), "CONTRACT_OUT_OF_RANGE")

    path = f"/api/organisations/{org['id']}/projects/{project['id']}/members/{member}/contract"
    managed = client.get(path, headers=auth_headers).json()["contract"]
    write = {"contract": {**managed, "opening_balance": 7}, "managed": True}
    assert client.put(path, json=write, headers=auth_headers).status_code == 200


def test_organisations_and_their_projects(client, person, monkeypatch):
    monkeypatch.setattr(ceilings, "MAX_ORGANISATIONS", 1)
    monkeypatch.setattr(ceilings, "MAX_ORGANISATION_PROJECTS", 1)
    org = _create_org(client, person)
    second = client.post(
        "/api/organisations/", json={"name": "Globex", "timezone": "UTC"}, headers=person
    )
    _refused(second, "ORGANISATION_LIMIT")
    _org_project(client, person, org["id"])
    path = f"/api/organisations/{org['id']}"
    _refused(client.post(f"{path}/projects", json={"name": "B"}, headers=person), "PROJECT_LIMIT")
    mine = _create_project(client, person)
    connect = client.post(f"{path}/connect?tz=UTC", json={"project_id": mine["id"]}, headers=person)
    _refused(connect, "PROJECT_LIMIT")


def test_webhooks(client, person, monkeypatch):
    monkeypatch.setattr("beats.api.routers.webhooks.MAX_WEBHOOKS", 0)
    body = {"url": "https://example.com/hook"}
    _refused(client.post("/api/webhooks/", json=body, headers=person), "WEBHOOK_LIMIT")
