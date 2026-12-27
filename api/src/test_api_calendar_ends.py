"""Requests for the calendar's ends, years 1 and 9999, and for timezones in 256
letters: each is answered with the days there are or a 4xx that names what was
refused, never with an overflow. (The heatmap's week, the focus scores' and the
session list's are asked for theirs in the suites of their routes.)
"""

import json

import pytest
from bson import ObjectId

from api_helpers import _create_client
from organisation_helpers import _assign, _create_org, _db, _org_project, _seeded_id

FIRST, LAST = "0001-01-01", "9999-12-31"

# No date in UTC; one there, and none in a timezone behind or ahead of it.
UNDATED = [
    "0001-01-01T00:30:00+05:00",
    "9999-12-31T23:30:00-05:00",
    "0001-01-01T12:00:00Z",
    "9999-12-31T12:00:00",
]


def _project(client, headers, **fields) -> str:
    resp = client.post("/api/projects/", json={"name": "Edge", **fields}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _day_job(client, headers) -> str:
    terms = [
        {"effective_from": "2026-01-05", "schedule_type": "full_time", "full_time_hours": 40},
    ]
    contract = {"terms": terms, "holiday_country": "DE", "holiday_subdivision": "BE"}
    return _project(client, headers, kind="day_job", contract=contract)


def _refused(resp, *paths: str) -> None:
    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert [field["path"] for field in body["fields"]] == [*paths]


class TestDays:
    @pytest.mark.parametrize("day", [FIRST, LAST])
    def test_gaps_on_the_last_day_there_is(self, client, auth_headers, day):
        for tz in ("Pacific/Kiritimati", "Pacific/Pago_Pago"):
            resp = client.get(
                "/api/analytics/gaps", params={"target_date": day, "tz": tz}, headers=auth_headers
            )
            assert (resp.status_code, resp.json()) == (200, [])

    def test_a_digest_needs_the_history_before_its_week(self, client, auth_headers):
        def generate(monday: str):
            return client.post(
                "/api/intelligence/digests/generate",
                params={"week_of": monday},
                headers=auth_headers,
            )

        _refused(generate(FIRST), "week_of")
        for monday in ("0001-02-05", "9999-12-20"):
            assert generate(monday).status_code == 200

    def test_suggestions_for_the_days_a_plan_can_be_made_for(self, client, auth_headers):
        """The first and the last are answered for a day job, whose week is
        read off its contract; the days beside them are refused."""
        _day_job(client, auth_headers)

        def suggest(day: str):
            return client.get(
                "/api/intelligence/suggestions", params={"date": day}, headers=auth_headers
            )

        for day in ("0001-02-27", "9999-12-26"):
            assert suggest(day).status_code == 200
        for day in (FIRST, "0001-02-26", "9999-12-27", LAST):
            _refused(suggest(day), "date")

    def test_a_ledger_from_the_calendars_first_day(self, client, auth_headers):
        """No contract can be written from there any more, but one stored
        before `EARLIEST_CONTRACT` was set can start on any day."""
        job = _day_job(client, auth_headers)
        written = _db().projects.update_one(
            {"_id": ObjectId(job)}, {"$set": {"contract.terms.0.effective_from": FIRST}}
        )
        assert written.modified_count == 1

        resp = client.get(f"/api/projects/{job}/ledger", headers=auth_headers)

        assert resp.status_code == 200, resp.text

    def test_a_month_at_the_end_of_the_calendar_has_not_ended(self, client, auth_headers):
        org = _create_org(client, auth_headers)
        project = _org_project(client, auth_headers, org["id"], kind="day_job")
        _assign(client, auth_headers, org["id"], project["id"], _seeded_id(auth_headers))

        resp = client.post(
            f"/api/organisations/{org['id']}/timesheets",
            json={"project_id": project["id"], "month": LAST},
            headers=auth_headers,
        )

        assert (resp.status_code, resp.json()["code"]) == (409, "MONTH_NOT_ENDED")

    @pytest.mark.parametrize("month", ["0001-01", "9999-12"])
    def test_an_organisations_first_and_last_month(self, client, auth_headers, month):
        """Both are read with days on their other side, where there are any."""
        org = _create_org(client, auth_headers)
        project = _org_project(client, auth_headers, org["id"])
        _assign(client, auth_headers, org["id"], project["id"], _seeded_id(auth_headers))
        for path in ("record", "record.csv", "record/sheets", "visible/sheets", "compliance.csv"):
            resp = client.get(
                f"/api/organisations/{org['id']}/{path}",
                params={"month": month},
                headers=auth_headers,
            )
            assert resp.status_code == 200, (path, resp.text)


class TestInstants:
    @pytest.mark.parametrize("at", UNDATED)
    def test_a_session_has_a_date_in_every_timezone(self, client, auth_headers, at):
        project = _project(client, auth_headers)
        whole = {"project_id": project, "start": "2026-04-01T09:00:00Z"}
        post = client.post("/api/beats/", json={**whole, "start": at}, headers=auth_headers)
        _refused(post, "start")
        post = client.post("/api/beats/", json={**whole, "end": at}, headers=auth_headers)
        _refused(post, "end")
        made = client.post(
            "/api/beats/", json={**whole, "end": "2026-04-01T10:00:00Z"}, headers=auth_headers
        ).json()
        put = client.put(
            "/api/beats/",
            json={**whole, "id": made["id"], "start": at, "end": at},
            headers=auth_headers,
        )
        _refused(put, "start", "end")

    @pytest.mark.parametrize("at", UNDATED)
    def test_a_timer_has_one_too(self, client, auth_headers, at):
        project = _project(client, auth_headers)
        for path in (f"{project}/start", f"{project}/switch", "stop"):
            resp = client.post(f"/api/projects/{path}", json={"time": at}, headers=auth_headers)
            _refused(resp, "time")

    def test_nobody_worked_in_the_year_two(self, client, auth_headers):
        """What a date field gives while the year is still being typed."""
        project = _project(client, auth_headers)
        at = "0002-12-27T09:00:00Z"
        whole = {"project_id": project, "start": at, "end": at}
        _refused(client.post("/api/beats/", json=whole, headers=auth_headers), "start", "end")
        started = client.post(
            f"/api/projects/{project}/start", json={"time": at}, headers=auth_headers
        )
        _refused(started, "time")

    @pytest.mark.parametrize("at", UNDATED)
    def test_a_session_in_a_backup_has_one_too(self, client, auth_headers, at):
        project = _project(client, auth_headers)
        beat = {"project_id": project, "start": "2026-04-01T09:00:00Z"}
        for field in ("start", "end"):
            backup = json.dumps({"beats": [{**beat, field: at}]})
            resp = client.post(
                "/api/export/import",
                files={"file": ("backup.json", backup, "application/json")},
                headers=auth_headers,
            )
            assert (resp.status_code, resp.json()["code"]) == (422, "VALIDATION_ERROR")
            assert resp.json()["fields"][0]["path"].endswith(field)

    @pytest.mark.parametrize("at", UNDATED)
    def test_time_entered_for_a_member_has_one_too(self, client, auth_headers, at):
        """Refused before the organisation is looked up, so none is made."""
        resp = client.post(
            "/api/organisations/o/projects/p/members/m/entries",
            json={"start": at, "end": at},
            headers=auth_headers,
        )
        _refused(resp, "start", "end")

    def test_the_days_beside_them_are_kept_and_read_anywhere(self, client, auth_headers):
        project = _project(client, auth_headers)
        for start in ("1970-01-01T00:00:00Z", "9999-12-30T23:00:00Z"):
            made = client.post(
                "/api/beats/",
                json={"project_id": project, "start": start, "end": start},
                headers=auth_headers,
            )
            assert made.status_code == 201, made.text
        for tz in ("Pacific/Kiritimati", "Pacific/Pago_Pago"):
            resp = client.get(
                f"/api/projects/{project}/total/", params={"tz": tz}, headers=auth_headers
            )
            assert resp.status_code == 200, resp.text

    @pytest.mark.parametrize("at", UNDATED)
    def test_what_the_daemon_sends_has_one_too(self, client, auth_headers, at):
        scores = ("flow", "cadence", "coherence", "category_fit")
        window = {f"{name}_score": 0.5 for name in scores} | {"idle_fraction": 0.1}
        for path in ("flow-windows", "suggest-timer"):
            resp = client.post(
                f"/api/signals/{path}",
                json={**window, "window_start": at, "window_end": at},
                headers=auth_headers,
            )
            _refused(resp, "window_start", "window_end")
        resp = client.post("/api/signals/summaries", json={"hour": at}, headers=auth_headers)
        _refused(resp, "hour")
        resp = client.post(
            "/api/signals/drift",
            json={"started_at": at, "duration_seconds": 60, "bundle_id": "x"},
            headers=auth_headers,
        )
        _refused(resp, "started_at")

    @pytest.mark.parametrize("seconds", [3e11, 1e300])
    def test_a_distraction_ends_inside_the_calendar(self, client, auth_headers, seconds):
        resp = client.post(
            "/api/signals/drift",
            json={
                "started_at": "2026-04-01T09:00:00Z",
                "duration_seconds": seconds,
                "bundle_id": "x",
            },
            headers=auth_headers,
        )
        _refused(resp, "duration_seconds")

    def test_signals_are_read_up_to_the_calendars_ends(self, client, auth_headers):
        """A bound is only read by, so it may be the first instant or the last."""
        ranges = ("flow-windows", "flow-windows.csv", "flow-windows/summary", "summaries")
        for path in ranges:

            def read(start: str, end: str, path: str = path):
                return client.get(
                    f"/api/signals/{path}",
                    params={"start": start, "end": end},
                    headers=auth_headers,
                )

            assert read(f"{FIRST}T00:00:00", f"{LAST}T23:59:59").status_code == 200
            _refused(read(UNDATED[0], UNDATED[1]), "start", "end")
        for path in ("pending-suggestions", "recent-drift"):
            resp = client.get(
                f"/api/signals/{path}", params={"since": UNDATED[0]}, headers=auth_headers
            )
            _refused(resp, "since")


class TestTimezoneNames:
    """A name is looked up as a file, and one of 256 letters is an OSError."""

    def test_an_organisations(self, client, auth_headers):
        resp = client.post(
            "/api/organisations/",
            json={"name": "Acme", "timezone": "x" * 256},
            headers=auth_headers,
        )
        assert (resp.status_code, resp.json()["code"]) == (400, "INVALID_TIMEZONE")

    def test_a_report_links(self, client, auth_headers):
        kite = _create_client(client, auth_headers)
        resp = client.post(
            f"/api/clients/{kite['id']}/links",
            json={
                "first": "2026-04-01",
                "last": "2026-04-30",
                "tz": "x" * 256,
                "show_amounts": False,
                "show_entries": False,
            },
            headers=auth_headers,
        )
        assert (resp.status_code, resp.json()["code"]) == (400, "INVALID_TIMEZONE")


class TestGoalOverrides:
    @pytest.mark.parametrize(
        "override",
        [
            {"week_of": "2026-04-07", "weekly_goal": 10},
            {"effective_from": "2026-04-07", "weekly_goal": 10},
            {"week_of": "2026-04-06", "effective_from": "2026-04-06"},
            {"weekly_goal": 10},
            {"week_of": "2026-04-06", "weekly_goal": 0},
        ],
    )
    def test_one_that_cannot_be_is_named_and_none_is_written(self, client, auth_headers, override):
        project = _project(client, auth_headers)
        url = f"/api/projects/{project}/goal-overrides"
        good = {"week_of": "2026-04-13", "weekly_goal": 5}
        assert client.put(url, json=[good], headers=auth_headers).status_code == 200

        _refused(client.put(url, json=[good, override], headers=auth_headers), "1")

        listed = client.get("/api/projects/", headers=auth_headers).json()
        [stored] = [p for p in listed if p["id"] == project]
        assert [o["week_of"] for o in stored["goal_overrides"]] == ["2026-04-13"]
