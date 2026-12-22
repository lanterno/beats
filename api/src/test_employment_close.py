"""The balance an approved month stores (docs/organisations.md, decision 23),
against the member's own timesheet of the same month.

Same harness as `test_employment.py`, which it was kept out of at the size
ceiling (CLAUDE.md § Conventions).
"""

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

# Over whenever this runs. Nine of its months end on a weekday, three on a
# weekend: a close that leaves out its last day is right in those three.
YEAR = [f"2025-{month:02}" for month in range(1, 13)]


def _closing_row(client, member, project_id: str, month: str) -> dict[str, str]:
    """The last day of the member's own sheet."""
    resp = client.get(
        f"/api/projects/{project_id}/timesheet.csv", params={"month": month}, headers=member
    )
    assert resp.status_code == 200, resp.text
    return list(csv.DictReader(io.StringIO(resp.text)))[-2]


class TestApprovedClose:
    def test_a_year_of_months_closes_as_the_members_own_sheets_do(self, client, auth_headers):
        """With what can move a month's last day, or be taken for it: a day
        off on it, half of one, a holiday, and on the 1st of the next month a
        payout and a session."""
        member = _new_user()
        org = _create_org(client, auth_headers)
        member_id = _member_of(client, auth_headers, org["id"], member)
        project = _org_project(client, auth_headers, org["id"], kind="day_job")
        _assign(client, auth_headers, org["id"], project["id"], member_id)
        contract = client.put(
            f"/api/projects/{project['id']}/contract",
            json={
                "terms": [
                    {
                        "effective_from": "2025-01-01",
                        "schedule_type": "part_time",
                        "full_time_hours": 42,
                        "percentage": 0.8,
                    }
                ],
                "opening_balance_hours": 2,
                "company_holidays": [{"date": "2025-12-31", "name": "New Year's Eve"}],
            },
            headers=member,
        )
        assert contract.status_code == 200, contract.text
        for day, half in (("2025-02-28", True), ("2025-04-30", False)):
            off = client.post(
                f"/api/projects/{project['id']}/absences",
                json={"date": day, "type": "vacation", "half_day": half},
                headers=member,
            )
            assert off.status_code in (200, 201), off.text
        payout = client.post(
            f"/api/projects/{project['id']}/adjustments",
            params={"tz": "UTC"},
            json={"date": "2025-07-01", "kind": "reset", "hours": 0},
            headers=member,
        )
        assert payout.status_code in (200, 201), payout.text
        for start in ("2025-03-31T09:00:00", "2025-06-30T09:00:00", "2025-07-01T09:00:00"):
            _beat(client, member, project["id"], start, 400)

        stored, own = {}, {}
        for month in YEAR:
            sheet = _submit(client, member, org["id"], project["id"], month)
            assert sheet.status_code == 201, sheet.text
            approved = _decide_sheet(
                client, auth_headers, org["id"], sheet.json()["id"], approve=True
            )
            assert approved.status_code == 200, approved.text
            stored[month] = approved.json()["frozen"]["balance_end"]
            own[month] = float(_closing_row(client, member, project["id"], month)["balance"])
        assert stored == own
