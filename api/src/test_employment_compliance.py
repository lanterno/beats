"""The compliance CSV over HTTP (docs/organisations.md, decision 26): the
country's limits, the breaks and the week, and what is read past a month's
edges. The arithmetic is `src/beats/test_compliance.py`'s; the harness and the
fixtures are `test_employment.py`'s.
"""

import csv
import io

from organisation_helpers import _beat, _employed, _new_user


class TestCompliance:
    def test_compliance_counts_breaks_between_entries(self, client, auth_headers):
        member = _new_user()
        org, project, _member_id = _employed(client, auth_headers, member, managed=False)
        _beat(client, member, project["id"], "2026-03-03T09:00:00", 60)  # 09:00–10:00
        _beat(client, member, project["id"], "2026-03-03T10:30:00", 60)  # 10:30–11:30
        csv_text = client.get(
            f"/api/organisations/{org['id']}/compliance.csv",
            params={"month": "2026-03", "tz": "UTC"},
            headers=auth_headers,
        ).text
        [row] = csv_text.splitlines()[1:]
        # Two lawful hours: the total, the break, the week, and no warning.
        assert row.endswith(
            ",2.00,30,2026-03-03T10:00:00+00:00/2026-03-03T10:30:00+00:00,2026-03-02,2.00,"
        )

    @staticmethod
    def _compliance(client, headers, org_id: str, month: str) -> list[dict]:
        text = client.get(
            f"/api/organisations/{org_id}/compliance.csv",
            params={"month": month},
            headers=headers,
        ).text
        return list(csv.DictReader(io.StringIO(text)))

    def test_compliance_goes_by_the_organisations_country(self, client, auth_headers):
        """#350: an 11-hour day, then a start 8 hours after it ends."""
        member = _new_user()
        org, project, _member_id = _employed(client, auth_headers, member, managed=False)
        _beat(client, member, project["id"], "2026-03-03T08:00:00", 660)  # 08:00–19:00
        _beat(client, member, project["id"], "2026-03-04T03:00:00", 120)  # 8 h after
        rows = self._compliance(client, auth_headers, org["id"], "2026-03")
        assert [r["warnings"] for r in rows] == [
            "",
            "rest under 11 h under Directive 2003/88/EC art. 3 (8.00 h after 2026-03-03)",
        ]
        client.put(
            f"/api/organisations/{org['id']}",
            json={"name": org["name"], "holiday_country": "DE"},
            headers=auth_headers,
        )
        rows = self._compliance(client, auth_headers, org["id"], "2026-03")
        assert [r["warnings"] for r in rows] == [
            "day over 10 h under §3 ArbZG (11.00 h)",
            "rest under 11 h under §5 ArbZG (8.00 h after 2026-03-03)",
        ]

    def test_compliance_reads_past_the_months_edges(self, client, auth_headers):
        """The night into the 1st is judged, and a week the month cuts is whole
        in both months, with no row of the other's days."""
        member = _new_user()
        org, project, _member_id = _employed(client, auth_headers, member, managed=False)
        _beat(client, member, project["id"], "2026-03-31T14:00:00", 480)  # Tuesday, to 22:00
        _beat(client, member, project["id"], "2026-04-01T06:00:00", 120)  # 8 h after
        [march] = self._compliance(client, auth_headers, org["id"], "2026-03")
        [april] = self._compliance(client, auth_headers, org["id"], "2026-04")
        assert (march["day"], april["day"]) == ("2026-03-31", "2026-04-01")
        assert march["week_hours"] == april["week_hours"] == "10.00"
        assert march["warnings"] == ""
        assert "8.00 h after 2026-03-31" in april["warnings"]

    def test_both_files_say_the_time_on_the_wall_and_the_day_as_the_sheet_does(
        self, client, auth_headers
    ):
        member = _new_user()
        org, project, _member_id = _employed(client, auth_headers, member, managed=False)
        client.put(
            f"/api/organisations/{org['id']}",
            json={"name": org["name"], "timezone": "Europe/Zurich"},
            headers=auth_headers,
        )
        # 3 h 43 and 3 h 40 are 7 h 23, 7.38; each rounded first, they would be 7.39.
        _beat(client, member, project["id"], "2026-03-03T07:22:00", 223)
        _beat(client, member, project["id"], "2026-03-03T11:50:00", 220)
        [day] = self._compliance(client, auth_headers, org["id"], "2026-03")
        assert (day["worked_hours"], day["week_hours"]) == ("7.38", "7.38")
        record = client.get(
            f"/api/organisations/{org['id']}/record.csv",
            params={"month": "2026-03"},
            headers=auth_headers,
        ).text
        first = next(csv.DictReader(io.StringIO(record)))
        assert first["start"] == day["first_start"] == "2026-03-03T08:22:00+01:00"
