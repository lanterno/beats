"""The balance an approved month stores (docs/organisations.md, decision 23),
against the member's own timesheet of the same month.

Same harness as `test_employment.py`, which it was kept out of at the size
ceiling (CLAUDE.md § Conventions).
"""

import asyncio
import csv
import io
from datetime import UTC, datetime, timedelta
from inspect import isawaitable

import httpx
import pytest
from pymongo.asynchronous.collection import AsyncCollection

from beats.infrastructure.database import Database
from beats.infrastructure.erasure import erase_account
from beats.infrastructure.organisation_records import MongoOrganisationRecords
from beats.infrastructure.organisations import MongoOrganisationStore
from organisation_helpers import (
    _assign,
    _beat,
    _create_org,
    _db,
    _decide_sheet,
    _employed,
    _member_of,
    _members_of_record,
    _new_user,
    _org_project,
    _record,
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

    def test_under_a_term_that_owes_nothing_there_is_no_balance_anywhere(
        self, client, auth_headers
    ):
        """The member's own pages have none there, so neither the approved month
        nor the record may show the one the last term left."""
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
                        "schedule_type": "full_time",
                        "full_time_hours": 40,
                    },
                    {"effective_from": "2025-02-10", "schedule_type": "objective"},
                ]
            },
            headers=member,
        )
        assert contract.status_code == 200, contract.text
        _beat(client, member, project["id"], "2025-03-03T09:00:00", 60)

        frozen = {}
        for month in ("2025-01", "2025-02", "2025-03"):
            sheet = _submit(client, member, org["id"], project["id"], month).json()
            approved = _decide_sheet(client, auth_headers, org["id"], sheet["id"], approve=True)
            assert approved.status_code == 200, approved.text
            frozen[month] = approved.json()["frozen"]
        assert (frozen["2025-01"]["expected"], frozen["2025-01"]["balance_end"]) == (184, -184)
        # Five weekdays of February owed hours, and its last day none.
        assert (frozen["2025-02"]["expected"], frozen["2025-02"]["balance_end"]) == (40, None)
        assert (frozen["2025-03"]["expected"], frozen["2025-03"]["balance_end"]) == (None, None)
        assert frozen["2025-03"]["worked"] == 1.0
        assert _closing_row(client, member, project["id"], "2025-03")["balance"] == ""

        [row] = _members_of_record(_record(client, auth_headers, org["id"]), project["id"])
        assert row["has_contract"] is True
        assert row["balance"] is None
        assert row["balance_withheld"] is False


class TestTheBalanceOfAnAssignmentThatEnded:
    def test_it_stops_on_the_day_the_assignment_did(self, client, auth_headers):
        """It went on charging somebody taken off the project, or gone, eight
        hours a day. The record, the printed month and a sheet handed in before
        and approved after all close on the last day, in the organisation's
        zone."""
        member = _new_user()
        org, project, member_id = _employed(client, auth_headers, member, managed=False)
        kept = client.put(
            f"/api/organisations/{org['id']}",
            json={"name": org["name"], "timezone": "Europe/Zurich"},
            headers=auth_headers,
        )
        assert kept.status_code == 200, kept.text
        terms = [
            {"effective_from": "2026-03-02", "schedule_type": "full_time", "full_time_hours": 40}
        ]
        contract = client.put(
            f"/api/projects/{project['id']}/contract", json={"terms": terms}, headers=member
        )
        assert contract.status_code == 200, contract.text
        _beat(client, member, project["id"], "2026-03-12T09:00:00", 240)
        sheet = _submit(client, member, org["id"], project["id"], "2026-03").json()
        off = client.delete(
            f"/api/organisations/{org['id']}/projects/{project['id']}/members/{member_id}",
            headers=auth_headers,
        )
        assert off.status_code == 204, off.text
        # Half past midnight on Thursday the 12th there: nine weekdays, four hours.
        _db().org_assignments.update_one(
            {"project_id": project["id"], "user_id": member_id},
            {"$set": {"ended_at": "2026-03-11T23:30:00+00:00"}},
        )

        [row] = _members_of_record(_record(client, auth_headers, org["id"]), project["id"])
        assert (row["balance"]["expected_through"], row["balance"]["balance"]) == (72, -68)
        printed = client.get(
            f"/api/organisations/{org['id']}/record/sheets",
            params={"month": "2026-03"},
            headers=auth_headers,
        )
        assert printed.status_code == 200, printed.text
        [month] = printed.json()
        assert (month["expected"], month["carried_forward"]) == (72, -68)
        approved = _decide_sheet(client, auth_headers, org["id"], sheet["id"], approve=True)
        assert approved.status_code == 200, approved.text
        frozen = approved.json()["frozen"]
        assert (frozen["expected"], frozen["balance_end"]) == (72, -68)


class TestAnApprovalAsTheMonthIsWritten:
    """What lands after the figures were worked out and before the lock is on,
    or while they are worked out again."""

    @pytest.fixture
    def month(self, client, auth_headers):
        return self._handed_in(client, auth_headers)

    @staticmethod
    def _handed_in(client, admin, *, managed: bool = True):
        """An organisation, a member's March with 6 hours in it, handed in."""
        member = _new_user()
        org, project, member_id = _employed(client, admin, member, managed=managed)
        _beat(client, member, project["id"], "2026-03-03T09:00:00", 360)
        sheet = _submit(client, member, org["id"], project["id"], "2026-03").json()
        return org["id"], project["id"], (member_id, member), sheet

    @staticmethod
    def _before(monkeypatch, method: str, *acts) -> None:
        """Do each act once, just before the store's next call of `method`."""
        call, waiting = getattr(MongoOrganisationStore, method), list(acts)

        async def after_the_act(self, *args, **kwargs):
            if waiting and isawaitable(done := waiting.pop(0)()):
                await done
            return await call(self, *args, **kwargs)

        monkeypatch.setattr(MongoOrganisationStore, method, after_the_act)

    @staticmethod
    def _fails(patch, collection: str, method: str) -> None:
        """No connection for that one call, as in a crash."""
        call = getattr(AsyncCollection, method)

        async def refused(self, *args, **kwargs):
            if self.name == collection:
                raise ConnectionError(collection)
            return await call(self, *args, **kwargs)

        patch.setattr(AsyncCollection, method, refused)

    @staticmethod
    async def _beside(client, admin, org: str, path: str, body: dict) -> int:
        """The status of an admin's post while another request is answered."""
        app = httpx.ASGITransport(app=client.app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=app, base_url="http://test") as http:
            resp = await http.post(
                f"/api/organisations/{org}{path}", json=body, headers=dict(admin)
            )
        return resp.status_code

    @staticmethod
    def _session(project_id: str, start: str = "2026-03-04T09:00:00", hours: int | None = 2):
        """A session as the app stamps it, or a timer; to be called later."""

        def written() -> None:
            beat = _db().timeLogs.find_one({"project_id": project_id})
            beat.pop("_id")
            begun = datetime.fromisoformat(start).replace(tzinfo=UTC)
            beat["start"] = begun
            beat["end"] = begun + timedelta(hours=hours) if hours else None
            _db().timeLogs.insert_one(beat)

        return written

    @staticmethod
    def _sheet(org: str) -> dict:
        return _db().org_timesheets.find_one({"organisation_id": org})

    @pytest.mark.parametrize("managed", [True, False])
    def test_freezes_a_session_that_lands_before_the_lock(
        self, client, auth_headers, monkeypatch, managed
    ):
        """Without a contract too, whose month has no balance to store."""
        org, project, (_, member), sheet = self._handed_in(client, auth_headers, managed=managed)
        self._before(monkeypatch, "set_timesheet_state", self._session(project))
        resp = _decide_sheet(client, auth_headers, org, sheet["id"], approve=True)
        assert resp.status_code == 200, resp.text
        frozen = resp.json()["frozen"]
        assert (frozen["worked"], frozen["entries"]) == (8, 2)
        if managed:
            closing = _closing_row(client, member, project, "2026-03")
            assert frozen["balance_end"] == float(closing["balance"])
        [stored] = client.get(f"/api/organisations/{org}/timesheets", headers=member).json()
        assert (stored["status"], stored["frozen"]) == ("approved", frozen)
        assert [h["action"] for h in stored["history"]] == ["submitted", "approved"]

    def test_is_taken_back_for_a_timer_started_in_the_month(
        self, client, auth_headers, month, monkeypatch
    ):
        """Locked, nobody could stop it. Another decider's request for changes,
        made in the same moment, is still there afterwards."""
        org, project, (_, member), sheet = month
        sent_back = []

        def by_another():
            _db().org_timesheets.update_one(
                {"organisation_id": org},
                {
                    "$set": {
                        "status": "changes_requested",
                        "decided_at": "2026-04-02T09:00:00+00:00",
                        "decided_by": "another",
                        "comment": "$the 3rd",
                    },
                    "$push": {
                        "history": {
                            "at": "2026-04-02T09:00:00+00:00",
                            "by": "another",
                            "action": "changes_requested",
                            "comment": "$the 3rd",
                        }
                    },
                },
            )
            sent_back.append(self._sheet(org))

        timer = self._session(project, "2026-03-31T09:00:00", None)
        # The first lock finds the sheet decided, and the second one holds.
        self._before(monkeypatch, "set_timesheet_state", by_another, timer)
        resp = _decide_sheet(client, auth_headers, org, sheet["id"], approve=True)
        assert (resp.status_code, resp.json()["code"]) == (409, "PERIOD_APPROVED")
        assert [self._sheet(org)] == sent_back
        stopped = client.post("/api/projects/stop", json={}, headers=member)
        assert stopped.status_code == 200, stopped.text
        again = _decide_sheet(client, auth_headers, org, sheet["id"], approve=True)
        assert again.status_code == 200, again.text

    def test_leaves_a_sheet_never_decided_as_it_was(self, client, auth_headers, month, monkeypatch):
        org, project, _member, sheet = month
        before = self._sheet(org)
        timer = self._session(project, "2026-03-31T09:00:00", None)
        self._before(monkeypatch, "set_timesheet_state", timer)
        resp = _decide_sheet(client, auth_headers, org, sheet["id"], approve=True)
        assert resp.status_code == 409, resp.text
        assert self._sheet(org) == before

    def test_leaves_the_mark_of_a_contract_written_meanwhile(
        self, client, auth_headers, month, monkeypatch
    ):
        """New figures would lose the mark, which tells the decider to look again."""
        org, project, (member_id, _), sheet = month
        self._before(monkeypatch, "set_timesheet_state", self._session(project))

        def marked():
            _db().org_timesheets.update_one(
                {"organisation_id": org, "user_id": member_id},
                {
                    "$set": {"superseded_at": "2026-04-02T09:00:00+00:00"},
                    "$push": {
                        "history": {
                            "at": "2026-04-02T09:00:00+00:00",
                            "by": "another",
                            "action": "terms_changed",
                        }
                    },
                },
            )

        self._before(monkeypatch, "correct_approval", marked)
        resp = _decide_sheet(client, auth_headers, org, sheet["id"], approve=True)
        assert resp.status_code == 200, resp.text
        assert resp.json()["superseded_at"]
        stored = self._sheet(org)
        assert (stored["status"], stored["frozen"]["worked"]) == ("approved", 6)

    def test_keeps_its_figures_while_an_erasure_moves_the_rows(
        self, client, auth_headers, month, monkeypatch
    ):
        """One stopped before the sheet was the tombstone's: read again then,
        the month has no session."""
        org, _project, (member_id, _), sheet = month

        async def erased():
            await erase_account(Database.get_db(), member_id)

        async def stopped():
            with monkeypatch.context() as patch:
                self._fails(patch, "balance_adjustments", "update_many")
                with pytest.raises(ConnectionError):
                    await erased()

        # The first reading is the approval's own, the second under the lock.
        self._before(monkeypatch, "counting_assignments", lambda: None, stopped)
        resp = _decide_sheet(client, auth_headers, org, sheet["id"], approve=True)
        assert resp.status_code == 200, resp.text
        assert (self._sheet(org)["status"], self._sheet(org)["frozen"]["worked"]) == ("approved", 6)

        client.portal.call(erased)
        kept = self._sheet(org)
        assert (kept["frozen"]["worked"], kept["moving"]) == (6, False)
        assert member_id not in str(kept)

    def test_keeps_its_figures_while_a_merge_moves_the_rows(
        self, client, auth_headers, month, monkeypatch
    ):
        """One that had looked for approved months before this one was."""
        org, project, _member, sheet = month
        target = _org_project(client, auth_headers, org, name="Quay", kind="day_job")

        async def merged():
            with monkeypatch.context() as patch:
                self._fails(patch, "org_assignments", "delete_many")
                path = f"/projects/{project}/merge"
                status = await self._beside(client, auth_headers, org, path, {"into": target["id"]})
            assert status == 500

        self._before(monkeypatch, "set_timesheet_state", merged)
        resp = _decide_sheet(client, auth_headers, org, sheet["id"], approve=True)
        assert resp.status_code == 200, resp.text
        assert _db().timeLogs.count_documents({"project_id": project}) == 0
        assert self._sheet(org)["frozen"]["worked"] == 6

    @pytest.mark.parametrize(
        ("method", "status", "left"),
        [("mark_moving", 409, 2), ("drop_days_on_both", 200, 1), ("mark_moved", 200, 1)],
    )
    def test_a_merge_leaves_no_figures_that_seem_to_hold(
        self, client, auth_headers, month, monkeypatch, method, status, left
    ):
        """Both months are approved after the merge looked for such. It looks
        again before it writes. Later it says at the target's month that it
        moved, and the source's goes, as it would have a moment before."""
        org, source, (member_id, member), sheet = month
        target = _org_project(client, auth_headers, org, name="Quay", kind="day_job")["id"]
        _assign(client, auth_headers, org, target, member_id)
        _beat(client, member, target, "2026-03-05T09:00:00", 60)
        other = _submit(client, member, org, target, "2026-03").json()

        async def approved():
            for one in (sheet, other):
                path = f"/timesheets/{one['id']}/decision"
                assert await self._beside(client, auth_headers, org, path, {"approve": True}) == 200

        self._before(monkeypatch, method, approved)
        merge = f"/api/organisations/{org}/projects/{source}/merge"
        resp = client.post(merge, json={"into": target}, headers=auth_headers)
        assert resp.status_code == status, resp.text
        kept = {s["project_id"]: s for s in _db().org_timesheets.find({"organisation_id": org})}
        assert len(kept) == left
        assert kept[target]["moving"] is False
        if status == 409:
            assert (kept[source]["frozen"]["worked"], kept[target]["frozen"]["worked"]) == (6, 1)
            assert not any(s.get("superseded_at") for s in kept.values())
        else:
            assert kept[target]["superseded_at"]
            assert kept[target]["history"][-1]["action"] == "terms_changed"

    @pytest.mark.parametrize("fails", [False, True])
    def test_a_merge_marks_the_month_of_a_contract_that_counts_its_hours(
        self, client, auth_headers, month, monkeypatch, fails
    ):
        """On a third project. What it counts is read before the merge and its
        sessions after they moved, so the two hours are in neither. So does one
        that failed then and is made again. Those approved long before still
        hold, and so does one of somebody who was on the target alone."""
        org, dock, (member_id, member), sheet = month
        _db().org_assignments.update_one(
            {"project_id": dock, "user_id": member_id}, {"$set": {"reach": {}}}
        )
        source, target = (
            _org_project(client, auth_headers, org, name=name)["id"] for name in ("Yard", "Quay")
        )
        _assign(client, auth_headers, org, source, member_id)
        _beat(client, member, source, "2026-03-05T09:00:00", 120)
        for held in ("2026-02", "2026-04"):
            before = _submit(client, member, org, dock, held).json()
            _decide_sheet(client, auth_headers, org, before["id"], approve=True)
        another = _new_user()
        _assign(client, auth_headers, org, target, _member_of(client, auth_headers, org, another))
        _beat(client, another, target, "2026-01-05T09:00:00", 60)
        beside = _submit(client, another, org, target, "2026-01").json()

        merging: list[asyncio.Task[int]] = []
        moved, approved = asyncio.Event(), asyncio.Event()
        running_in = MongoOrganisationRecords.running_in

        async def as_the_rows_move(self, *args):
            if not merging:
                merge = TestAnApprovalAsTheMonthIsWritten._beside(
                    client, auth_headers, org, f"/projects/{source}/merge", {"into": target}
                )
                merging.append(asyncio.create_task(merge))
                await asyncio.wait_for(moved.wait(), 10)
            return await running_in(self, *args)

        async def hold():
            moved.set()
            await asyncio.wait_for(approved.wait(), 10)
            if fails:
                raise ConnectionError

        async def finish():
            approved.set()
            return await merging[0]

        monkeypatch.setattr(MongoOrganisationRecords, "running_in", as_the_rows_move)
        self._before(monkeypatch, "mark_moved", hold)
        resp = _decide_sheet(client, auth_headers, org, sheet["id"], approve=True)
        assert (resp.status_code, resp.json()["frozen"]["worked"]) == (200, 6)
        if not fails:
            _decide_sheet(client, auth_headers, org, beside["id"], approve=True)
        assert client.portal.call(finish) == (500 if fails else 200)
        if fails:
            merge = f"/api/organisations/{org}/projects/{source}/merge"
            assert client.post(merge, json={"into": target}, headers=auth_headers).is_success
        sheets = _db().org_timesheets.find({"organisation_id": org})
        assert {s["month"]: bool(s.get("superseded_at")) for s in sheets} == {
            "2026-01-01": False,
            "2026-02-01": False,
            "2026-03-01": True,
            "2026-04-01": False,
        }

    def test_a_merge_made_again_leaves_approvals_their_second_reading(
        self, client, auth_headers, month, monkeypatch
    ):
        """One that failed after it had taken everybody off the source."""
        org, source, (member_id, member), _sheet = month
        target = _org_project(client, auth_headers, org, name="Quay", kind="day_job")["id"]
        _assign(client, auth_headers, org, target, member_id)
        _beat(client, member, target, "2026-03-05T09:00:00", 60)
        sheet = _submit(client, member, org, target, "2026-03").json()

        def crash():
            raise ConnectionError

        self._before(monkeypatch, "mark_moved", crash)
        merge = f"/api/organisations/{org}/projects/{source}/merge"
        with pytest.raises(ConnectionError):
            client.post(merge, json={"into": target}, headers=auth_headers)
        resp = client.post(merge, json={"into": target}, headers=auth_headers)
        assert resp.status_code == 200, resp.text

        self._before(monkeypatch, "set_timesheet_state", self._session(target))
        resp = _decide_sheet(client, auth_headers, org, sheet["id"], approve=True)
        assert (resp.status_code, resp.json()["frozen"]["worked"]) == (200, 9)

    def test_gives_back_the_decider_of_a_sheet_handed_in_again(
        self, client, auth_headers, month, monkeypatch
    ):
        """Whose step is not the last one of its history."""
        org, project, (_, member), sheet = month
        _decide_sheet(client, auth_headers, org, sheet["id"], approve=False, comment="Look again")
        decided = {
            field: self._sheet(org)[field] for field in ("decided_at", "decided_by", "comment")
        }
        _submit(client, member, org, project, "2026-03")
        # As sheets were kept that had been handed in again before #413.
        _db().org_timesheets.update_one({"organisation_id": org}, {"$set": decided})
        before = self._sheet(org)
        timer = self._session(project, "2026-03-31T09:00:00", None)
        self._before(monkeypatch, "set_timesheet_state", timer)
        resp = _decide_sheet(client, auth_headers, org, sheet["id"], approve=True)
        assert resp.status_code == 409, resp.text
        assert self._sheet(org) == before

    def test_says_that_a_sheet_is_gone(self, client, auth_headers, month, monkeypatch):
        """A merge drops the sheets of its source, and none of them is approved."""
        org, _project, _member, sheet = month
        self._before(
            monkeypatch,
            "set_timesheet_state",
            lambda: _db().org_timesheets.delete_one({"organisation_id": org}),
        )
        resp = _decide_sheet(client, auth_headers, org, sheet["id"], approve=True)
        assert (resp.status_code, resp.json()["code"]) == (404, "TIMESHEET_NOT_FOUND")

    def test_brings_back_nobody_erased_meanwhile(self, client, auth_headers, month, monkeypatch):
        """The rows and the sheet are a tombstone's by then, and the figures
        are read again off those."""
        org, project, (member_id, _), sheet = month
        self._before(monkeypatch, "set_timesheet_state", self._session(project))

        def erased():
            theirs = {"user_id": member_id}
            stone = {"$set": {"user_id": "erased:x"}}
            for rows in (_db().timeLogs, _db().org_timesheets, _db().org_assignments):
                rows.update_many(theirs, stone)
            _db().org_timesheets.update_one(
                {"organisation_id": org}, {"$set": {"history.0.by": "erased:x"}}
            )

        self._before(monkeypatch, "correct_approval", erased)
        resp = _decide_sheet(client, auth_headers, org, sheet["id"], approve=True)
        assert resp.status_code == 200, resp.text
        stored = self._sheet(org)
        assert (stored["user_id"], stored["history"][0]["by"]) == ("erased:x", "erased:x")
        assert stored["frozen"]["worked"] == 8
