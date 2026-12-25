"""One list of company holidays for everybody on a project
(docs/organisations.md, decision 21): whose contracts it writes, what it
leaves alone, and that a refusal on one contract writes none.

Same harness as test_employment.py; the shared fixtures are
`organisation_helpers.py`'s.
"""

from datetime import UTC, datetime

import pytest

from beats.infrastructure.organisations import MongoOrganisationStore
from organisation_helpers import (
    FULL_TIME,
    _assign,
    _create_org,
    _db,
    _decide_sheet,
    _member_of,
    _new_user,
    _org_project,
    _projects,
    _submit,
)

EVE = {"date": "2026-12-24", "name": "Christmas Eve"}
SILVESTER = {"date": "2026-12-31", "name": "New Year's Eve"}


def _url(org: dict, project: dict) -> str:
    return f"/api/organisations/{org['id']}/projects/{project['id']}/company-holidays"


def _team(client, admin, count: int, **project) -> tuple[dict, dict, list[tuple[dict, str]]]:
    """An organisation with a day job and `count` people on it, each as
    headers and id, without contracts."""
    org = _create_org(client, admin)
    day_job = _org_project(client, admin, org["id"], **{"kind": "day_job", **project})
    people = []
    for _ in range(count):
        headers = _new_user()
        member_id = _member_of(client, admin, org["id"], headers)
        _assign(client, admin, org["id"], day_job["id"], member_id)
        people.append((headers, member_id))
    return org, day_job, people


def _manage(client, admin, org, project, member_id: str, **contract) -> None:
    resp = client.put(
        f"/api/organisations/{org['id']}/projects/{project['id']}/members/{member_id}/contract",
        json={"contract": {"terms": FULL_TIME, **contract}, "managed": True},
        headers=admin,
    )
    assert resp.status_code == 200, resp.text


def _put(client, headers, org, project, *, days=(), remove=(), year=2026):
    return client.put(
        _url(org, project),
        json={"year": year, "days": list(days), "remove": list(remove)},
        headers=headers,
    )


def _changed(client, headers, org, project, **change) -> int:
    resp = _put(client, headers, org, project, **change)
    assert resp.status_code == 200, resp.text
    return resp.json()["changed"]


def _read(client, headers, org, project, year: int = 2026) -> dict:
    resp = client.get(_url(org, project), params={"year": year}, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _contract(client, member) -> dict:
    [mine] = _projects(client, member)
    return mine["contract"]


def _holiday_audit(org, member_id: str) -> list[dict]:
    return list(
        _db()
        .org_audit.find(
            {
                "organisation_id": org["id"],
                "subject_user_id": member_id,
                "event": "contract.holidays",
            }
        )
        .sort("at", 1)
    )


def _meanwhile(monkeypatch, change) -> None:
    """Run `change` once, after a contract was read and before it is written."""
    write = MongoOrganisationStore.write_assigned_contract
    left = [change]

    async def interrupted(self, *args, **kwargs):
        if left:
            left.pop()()
        return await write(self, *args, **kwargs)

    monkeypatch.setattr(MongoOrganisationStore, "write_assigned_contract", interrupted)


def _assignment(member_id: str) -> dict:
    return _db().org_assignments.find_one({"user_id": member_id})


def _store(member_id: str, fields: dict) -> None:
    _db().org_assignments.update_one({"user_id": member_id}, {"$set": fields})


class TestCompanyHolidaysForAProject:
    def test_managed_contracts_get_the_days_and_nothing_else_moves(self, client, auth_headers):
        org, project, people = _team(client, auth_headers, 4)
        (ana, ana_id), (ben, ben_id), (own, own_id), (_none, none_id) = people
        birthday = {"date": "2026-05-04", "name": "Ana's day"}
        next_year = {"date": "2027-12-24", "name": "Christmas Eve"}
        _manage(
            client,
            auth_headers,
            org,
            project,
            ana_id,
            company_holidays=[birthday, next_year],
            holidays_not_given=["2026-05-01"],
            opening_balance_hours=7,
        )
        _manage(client, auth_headers, org, project, ben_id, company_holidays=[SILVESTER])
        kept = client.put(
            f"/api/projects/{project['id']}/contract", json={"terms": FULL_TIME}, headers=own
        )
        assert kept.status_code == 200, kept.text

        before = _read(client, auth_headers, org, project)
        assert before["people"] == 2
        assert before["days"] == []  # each has days, but none in common
        names = {
            m["user_id"]: m["name"]
            for m in client.get(
                f"/api/organisations/{org['id']}/members", headers=auth_headers
            ).json()
        }
        assert before["left_out"] == [
            {"name": names[own_id], "has_contract": True},
            {"name": names[none_id], "has_contract": False},
        ]

        was = _contract(client, ana)
        assert _changed(client, auth_headers, org, project, days=[EVE, SILVESTER]) == 2
        now = _contract(client, ana)
        assert now.pop("company_holidays") == [birthday, next_year, EVE, SILVESTER]
        assert was.pop("company_holidays") == [birthday, next_year]
        assert now == was
        assert _contract(client, ben)["company_holidays"] == [SILVESTER, EVE]
        assert _contract(client, own)["company_holidays"] == []
        assert _read(client, auth_headers, org, project)["days"] == [EVE, SILVESTER]

        # A name and a removal, on the two dates and no other.
        renamed = {**EVE, "name": "Half the office"}
        assert (
            _changed(client, auth_headers, org, project, days=[renamed], remove=[SILVESTER["date"]])
            == 2
        )
        assert _contract(client, ana)["company_holidays"] == [birthday, next_year, renamed]
        assert _contract(client, ben)["company_holidays"] == [renamed]

        # Who has it already is neither written nor audited.
        assert _changed(client, auth_headers, org, project, days=[renamed]) == 0
        assert len(_holiday_audit(org, ben_id)) == 2
        assert _holiday_audit(org, own_id) == []

        # The member reads what was done to them, figures and all.
        mine = client.get(f"/api/organisations/{org['id']}/audit/me", headers=ben).json()
        assert [e["details"] for e in mine if e["event"] == "contract.holidays"] == [
            {"year": 2026, "added": 0, "renamed": 1, "removed": 1, "superseded_timesheets": 0},
            {"year": 2026, "added": 1, "renamed": 0, "removed": 0, "superseded_timesheets": 0},
        ]

    def test_one_contract_that_refuses_leaves_every_one_unwritten(self, client, auth_headers):
        org, project, [(first, first_id), (full, full_id)] = _team(client, auth_headers, 2)
        _manage(client, auth_headers, org, project, first_id)
        # As many days as a contract holds: one more could not be read back.
        days = [
            {"date": f"{year}-{month:02}-{day:02}", "name": "Off"}
            for year in (2030, 2031)
            for month in range(1, 11)
            for day in range(1, 21)
        ]
        _manage(client, auth_headers, org, project, full_id, company_holidays=days)

        refused = _put(client, auth_headers, org, project, days=[EVE])
        assert refused.status_code == 409, refused.text
        assert refused.json()["code"] == "COMPANY_HOLIDAY_LIMIT"
        assert _contract(client, first)["company_holidays"] == []
        assert len(_contract(client, full)["company_holidays"]) == 400
        assert _holiday_audit(org, first_id) == []

    @pytest.mark.parametrize(
        "fields", [{"ended_at": datetime.now(UTC).isoformat()}, {"contract_managed": False}]
    )
    def test_who_left_or_got_the_contract_back_meanwhile_is_passed_over(
        self, client, auth_headers, monkeypatch, fields
    ):
        """Decisions 32 and 34: the write neither puts them back nor takes it again."""
        org, project, [(_, member_id)] = _team(client, auth_headers, 1)
        _manage(client, auth_headers, org, project, member_id)
        after = {**_assignment(member_id), **fields}
        _meanwhile(monkeypatch, lambda: _store(member_id, fields))

        assert _changed(client, auth_headers, org, project, days=[EVE]) == 0
        assert _assignment(member_id) == after
        assert _holiday_audit(org, member_id) == []

    def test_what_was_saved_meanwhile_is_kept_beside_the_days(
        self, client, auth_headers, monkeypatch
    ):
        org, project, [(member, member_id)] = _team(client, auth_headers, 1)
        _manage(client, auth_headers, org, project, member_id)
        _meanwhile(
            monkeypatch,
            lambda: _store(
                member_id,
                {
                    "weekly_goal": 12,
                    "contract.opening_balance_hours": 7,
                    "contract.company_holidays": [SILVESTER],
                },
            ),
        )

        assert _changed(client, auth_headers, org, project, days=[EVE]) == 1
        contract = _contract(client, member)
        assert contract["opening_balance_hours"] == 7
        assert contract["company_holidays"] == [SILVESTER, EVE]
        assert _assignment(member_id)["weekly_goal"] == 12
        assert len(_holiday_audit(org, member_id)) == 1

    def test_one_persons_contract_write_does_not_put_back_who_was_taken_off(
        self, client, auth_headers, monkeypatch
    ):
        org, project, [(_, member_id)] = _team(client, auth_headers, 1)
        ended = datetime.now(UTC).isoformat()
        _meanwhile(monkeypatch, lambda: _store(member_id, {"ended_at": ended}))
        refused = client.put(
            f"/api/organisations/{org['id']}/projects/{project['id']}/members/{member_id}/contract",
            json={"contract": {"terms": FULL_TIME}, "managed": True},
            headers=auth_headers,
        )
        assert refused.json()["code"] == "NOT_ASSIGNED", refused.text
        assert _assignment(member_id)["ended_at"] == ended

    def test_a_moved_day_marks_the_approved_month_and_a_new_name_does_not(
        self, client, auth_headers
    ):
        org, project, [(member, member_id)] = _team(client, auth_headers, 1)
        founding = {"date": "2026-03-10", "name": "Founding day"}
        _manage(client, auth_headers, org, project, member_id, company_holidays=[founding])
        sheet = _submit(client, member, org["id"], project["id"], "2026-03").json()
        _decide_sheet(client, auth_headers, org["id"], sheet["id"], approve=True)

        def superseded() -> bool:
            [found] = client.get(
                f"/api/organisations/{org['id']}/timesheets", headers=member
            ).json()
            assert found["status"] == "approved"
            return found["superseded_at"] is not None

        _changed(client, auth_headers, org, project, days=[{**founding, "name": "Anniversary"}])
        assert not superseded()
        _changed(client, auth_headers, org, project, remove=[founding["date"]])
        assert superseded()
        marked = [e["details"]["superseded_timesheets"] for e in _holiday_audit(org, member_id)]
        assert marked == [0, 1]

    def test_a_date_not_given_is_a_day_off_while_the_company_day_is_on_it(
        self, client, auth_headers
    ):
        """Decision 12 of docs/work-contracts.md: the company day wins, and the
        mark is kept, so taking the day away restores what the contract said."""
        org, project, [(member, member_id)] = _team(client, auth_headers, 1)
        labour_day = "2026-05-01"
        _manage(
            client,
            auth_headers,
            org,
            project,
            member_id,
            holiday_country="DE",
            holidays_not_given=[labour_day],
        )

        def day_off() -> bool:
            holidays = client.get(
                f"/api/projects/{project['id']}/holidays", params={"year": 2026}, headers=member
            ).json()
            return labour_day in [h["date"] for h in holidays]

        assert not day_off()
        _changed(client, auth_headers, org, project, days=[{"date": labour_day, "name": "Off"}])
        assert day_off()
        assert _contract(client, member)["holidays_not_given"] == [labour_day]
        _changed(client, auth_headers, org, project, remove=[labour_day])
        assert not day_off()

    def test_a_manager_reaches_their_team_and_nobody_else(self, client, auth_headers):
        org, project, people = _team(client, auth_headers, 3)
        [(mine, mine_id), (other, other_id), (_unmanaged, unmanaged_id)] = people
        for member_id in (mine_id, other_id):
            _manage(client, auth_headers, org, project, member_id)
        boss = _new_user()
        boss_id = _member_of(client, auth_headers, org["id"], boss, role="manager")
        team = client.post(
            f"/api/organisations/{org['id']}/teams",
            json={"name": "Mine", "member_ids": [boss_id, mine_id]},
            headers=auth_headers,
        )
        assert team.status_code == 201, team.text

        seen = _read(client, boss, org, project)
        assert seen["people"] == 1
        assert seen["left_out"] == []  # not even the name of somebody outside the team
        assert _changed(client, boss, org, project, days=[EVE]) == 1
        assert _contract(client, mine)["company_holidays"] == [EVE]
        assert _contract(client, other)["company_holidays"] == []

        # Somebody taken off the project is on it for nobody (decision 34).
        client.delete(
            f"/api/organisations/{org['id']}/projects/{project['id']}/members/{unmanaged_id}",
            headers=auth_headers,
        )
        client.delete(
            f"/api/organisations/{org['id']}/projects/{project['id']}/members/{other_id}",
            headers=auth_headers,
        )
        after = _read(client, auth_headers, org, project)
        assert (after["people"], after["left_out"]) == (1, [])

    def test_who_and_what_is_refused(self, client, auth_headers):
        org, project, [(member, _member_id)] = _team(client, auth_headers, 1)
        viewer = _new_user()
        _member_of(client, auth_headers, org["id"], viewer, role="viewer")
        for headers, status in ((member, 403), (viewer, 403), (_new_user(), 404)):
            read = client.get(_url(org, project), params={"year": 2026}, headers=headers)
            assert read.status_code == status, read.text
            assert _put(client, headers, org, project, days=[EVE]).status_code == status

        gig = _org_project(client, auth_headers, org["id"], name="Gig", kind="freelance")
        refused = _put(client, auth_headers, org, gig, days=[EVE])
        assert (refused.status_code, refused.json()["code"]) == (409, "NOT_A_DAY_JOB")

    @pytest.mark.parametrize(
        ("change", "field"),
        [
            ({"days": [{"date": "2027-01-01", "name": "Next year"}]}, "days"),
            ({"remove": ["2025-12-31"]}, "remove"),
            ({"days": [EVE, {**EVE, "name": "Again"}]}, "days"),
            ({"days": [EVE], "remove": [EVE["date"]]}, "remove"),
        ],
    )
    def test_a_change_that_makes_no_sense_is_a_422(self, client, auth_headers, change, field):
        resp = _put(client, auth_headers, {"id": "o"}, {"id": "p"}, **change)
        assert resp.status_code == 422, resp.text
        assert [f["path"] for f in resp.json()["fields"]] == [field]
