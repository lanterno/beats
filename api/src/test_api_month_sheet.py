"""The month to print over HTTP: a day job's agrees with its CSV, and an
organisation's with what an approval stores and the member's own
(docs/work-contracts.md, "The month, printed")."""

import csv
import io

from organisation_helpers import (
    _assign,
    _beat,
    _create_org,
    _decide_sheet,
    _member_of,
    _new_user,
    _org_project,
    _submit,
)

TERMS = [
    {
        "effective_from": "2025-01-01",
        "schedule_type": "part_time",
        "full_time_hours": 42,
        "percentage": 0.8,
    }
]
YEAR = [f"2025-{month:02}" for month in range(1, 13)]


def _ok(resp):
    assert resp.status_code in (200, 201), resp.text
    return resp


def _contract(client, headers, project_id: str, **fields) -> None:
    body = {"terms": TERMS, "opening_balance_hours": 2, **fields}
    _ok(client.put(f"/api/projects/{project_id}/contract", json=body, headers=headers))


def _off(client, headers, project_id: str, day: str, **fields) -> None:
    body = {"date": day, "type": "vacation", **fields}
    _ok(client.post(f"/api/projects/{project_id}/absences", json=body, headers=headers))


def _adjust(client, headers, project_id: str, day: str, kind: str, hours: float) -> None:
    _ok(
        client.post(
            f"/api/projects/{project_id}/adjustments",
            params={"tz": "UTC"},
            json={"date": day, "kind": kind, "hours": hours},
            headers=headers,
        )
    )


def _own(client, headers, project_id: str, month: str) -> dict:
    resp = client.get(
        f"/api/projects/{project_id}/month-sheet", params={"month": month}, headers=headers
    )
    return _ok(resp).json()


def _sheets(client, headers, org_id: str, month: str, of: str = "record") -> list[dict]:
    resp = client.get(
        f"/api/organisations/{org_id}/{of}/sheets", params={"month": month}, headers=headers
    )
    return _ok(resp).json()


def _cell(value: float | None) -> str:
    return "" if value is None else f"{value:.2f}"


class TestADayJobsMonth:
    def test_agrees_with_its_csv(self, client, auth_headers):
        """May 2025 with a holiday, half a day off and an adjustment."""
        project = _ok(
            client.post(
                "/api/projects/", json={"name": "Job", "kind": "day_job"}, headers=auth_headers
            )
        ).json()
        _contract(
            client,
            auth_headers,
            project["id"],
            company_holidays=[{"date": "2025-05-29", "name": "Founders' Day"}],
        )
        _off(client, auth_headers, project["id"], "2025-05-14", half_day=True)
        _adjust(client, auth_headers, project["id"], "2025-05-15", "delta", -3.5)
        _beat(client, auth_headers, project["id"], "2025-05-14T08:00:00", 120)
        _beat(client, auth_headers, project["id"], "2025-05-14T10:30:00", 95)

        sheet = _own(client, auth_headers, project["id"], "2025-05")
        text = _ok(
            client.get(
                f"/api/projects/{project['id']}/timesheet.csv",
                params={"month": "2025-05"},
                headers=auth_headers,
            )
        ).text
        rows = list(csv.DictReader(io.StringIO(text)))

        assert [
            (
                d["date"],
                _cell(d["expected"]),
                _cell(d["worked"]),
                d["holiday"] or "",
                d["absence"] or "",
                d["adjustment"] or "",
                _cell(d["adjusted"]),
                _cell(d["balance"]),
            )
            for d in sheet["days"]
        ] == [
            tuple(
                r[c]
                for c in (
                    "date",
                    "expected",
                    "worked",
                    "holiday",
                    "absence",
                    "adjustment",
                    "adjusted",
                    "balance",
                )
            )
            for r in rows[1:-1]
        ]
        assert _cell(sheet["brought_forward"]) == rows[0]["balance"]
        assert [_cell(sheet[k]) for k in ("expected", "worked", "adjusted", "carried_forward")] == [
            rows[-1][k] for k in ("expected", "worked", "adjusted", "balance")
        ]
        day = next(d for d in sheet["days"] if d["date"] == "2025-05-14")
        assert day["half_day"] is True
        assert day["first_start"].startswith("2025-05-14T08:00:00")
        assert day["last_end"].startswith("2025-05-14T12:05:00")
        [pause] = day["breaks"]
        assert (pause["start"][11:16], pause["end"][11:16]) == ("10:00", "10:30")


class TestAnOrganisationsMonth:
    def _employed(self, client, admin):
        member = _new_user()
        org = _create_org(client, admin)
        member_id = _member_of(client, admin, org["id"], member)
        project = _org_project(client, admin, org["id"], kind="day_job")
        _assign(client, admin, org["id"], project["id"], member_id)
        return org["id"], member, member_id, project["id"]

    def test_a_year_closes_as_approved_and_as_the_members_own(self, client, auth_headers):
        org_id, member, member_id, project_id = self._employed(client, auth_headers)
        _contract(
            client,
            member,
            project_id,
            company_holidays=[{"date": "2025-12-31", "name": "New Year's Eve"}],
        )
        _off(client, member, project_id, "2025-02-28", half_day=True)
        _off(client, member, project_id, "2025-04-30")
        _adjust(client, member, project_id, "2025-07-01", "reset", 0)
        for start in ("2025-03-31T09:00:00", "2025-06-30T09:00:00", "2025-07-01T09:00:00"):
            _beat(client, member, project_id, start, 400)

        printed, stored, own = {}, {}, {}
        for month in YEAR:
            filed = _ok(_submit(client, member, org_id, project_id, month)).json()
            approved = _ok(_decide_sheet(client, auth_headers, org_id, filed["id"], approve=True))
            stored[month] = approved.json()["frozen"]["balance_end"]
            own[month] = _own(client, member, project_id, month)["carried_forward"]
            [sheet] = _sheets(client, auth_headers, org_id, month)
            assert sheet["user_id"] == member_id
            printed[month] = sheet["carried_forward"]
        assert printed == stored == own

    def test_time_on_another_of_its_projects_is_no_break(self, client, auth_headers):
        org_id, member, member_id, project_id = self._employed(client, auth_headers)
        other = _org_project(client, auth_headers, org_id, name="Other")["id"]
        _assign(client, auth_headers, org_id, other, member_id)
        private = _ok(client.post("/api/projects/", json={"name": "Mine"}, headers=member)).json()
        _contract(client, member, project_id)
        _beat(client, member, project_id, "2026-03-10T08:00:00", 120)
        _beat(client, member, other, "2026-03-10T10:00:00", 60)
        _beat(client, member, private["id"], "2026-03-10T11:00:00", 60)
        _beat(client, member, project_id, "2026-03-10T12:00:00", 60)

        own = _own(client, member, project_id, "2026-03")
        [seen] = [
            s
            for s in _sheets(client, member, org_id, "2026-03", "visible")
            if s["project_id"] == project_id
        ]
        for sheet in (own, seen):
            day = sheet["days"][9]
            [pause] = day["breaks"]
            assert (pause["start"][11:16], pause["end"][11:16]) == ("11:00", "12:00")
        assert "Mine" not in str(seen)

    def test_hours_no_contract_covers_are_on_the_sheet(self, client, auth_headers):
        org_id, member, _, project_id = self._employed(client, auth_headers)
        _beat(client, member, project_id, "2026-03-10T08:00:00", 90)

        [sheet] = _sheets(client, auth_headers, org_id, "2026-03")

        assert (sheet["worked"], sheet["expected"], sheet["carried_forward"]) == (1.5, None, None)
        assert len(sheet["days"]) == 31
        assert sheet["days"][9]["worked"] == 1.5

    def test_a_withheld_balance_is_on_no_sheet(self, client, auth_headers):
        """History kept back at the connect: the days' hours owed are shown,
        and neither a balance nor the adjustment that would hint at it."""
        member = _new_user()
        org = _create_org(client, auth_headers)
        _member_of(client, auth_headers, org["id"], member)
        project = _ok(
            client.post("/api/projects/", json={"name": "Job", "kind": "day_job"}, headers=member)
        ).json()
        _contract(client, member, project["id"])
        _adjust(client, member, project["id"], "2026-03-12", "delta", 7.25)
        _beat(client, member, project["id"], "2026-02-10T08:00:00", 90)
        _beat(client, member, project["id"], "2026-03-10T08:00:00", 90)
        _ok(
            client.post(
                f"/api/organisations/{org['id']}/connect",
                params={"tz": "UTC"},
                json={"project_id": project["id"], "share_from": "2026-03-04"},
                headers=member,
            )
        )

        [sheet] = _sheets(client, auth_headers, org["id"], "2026-03")

        assert sheet["worked"] == 1.5
        assert sheet["expected"] is not None
        assert (sheet["brought_forward"], sheet["carried_forward"], sheet["adjusted"]) == (
            None,
            None,
            0,
        )
        assert {(d["balance"], d["adjustment"], d["adjusted"]) for d in sheet["days"]} == {
            (None, None, None)
        }

    def test_a_member_prints_their_own_and_not_the_record(self, client, auth_headers):
        org_id, member, member_id, project_id = self._employed(client, auth_headers)
        colleague = _new_user()
        colleague_id = _member_of(client, auth_headers, org_id, colleague)
        _assign(client, auth_headers, org_id, project_id, colleague_id)
        for person in (member, colleague):
            _beat(client, person, project_id, "2026-03-10T08:00:00", 90)

        whole = _sheets(client, auth_headers, org_id, "2026-03")
        assert {s["user_id"] for s in whole} == {member_id, colleague_id}
        [mine] = _sheets(client, member, org_id, "2026-03", "visible")
        assert mine["user_id"] == member_id
        refused = client.get(
            f"/api/organisations/{org_id}/record/sheets",
            params={"month": "2026-03"},
            headers=member,
        )
        assert refused.status_code == 403
