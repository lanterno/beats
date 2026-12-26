"""The balance over a retention purge (docs/organisations.md, decision 38).

The purge takes the rows a balance is summed from, so it leaves the balance
they came to on the assignment, and the organisation counts on from there.
What the purge takes and keeps otherwise is `test_organisations_closing.py`'s.
"""

import asyncio
import os
from datetime import date, datetime, timedelta
from typing import Any

import pytest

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
    _purge,
    _record,
    _submit,
)

# Four years, the default period, before this is the first day kept.
PURGED_ON = date(2026, 6, 15)
CUTOFF = "2022-06-15"
LONG_AGO = [{"effective_from": "2021-01-04", "schedule_type": "full_time", "full_time_hours": 40}]


def _contract(client, member, project_id: str, **contract) -> None:
    resp = client.put(
        f"/api/projects/{project_id}/contract",
        json={"terms": LONG_AGO, "opening_balance_hours": 2, **contract},
        headers=member,
    )
    assert resp.status_code == 200, resp.text


def _own_balance(client, member, project_id: str) -> Any:
    resp = client.get(f"/api/projects/{project_id}/contract/week", headers=member)
    assert resp.status_code == 200, resp.text
    return resp.json()["balance"]


def _day_off(client, member, project_id: str, day: str) -> None:
    resp = client.post(
        f"/api/projects/{project_id}/absences",
        params={"tz": "UTC"},
        json={"date": day, "type": "vacation"},
        headers=member,
    )
    assert resp.status_code in (200, 201), resp.text


def _adjust(client, member, project_id: str, day: str, kind: str, hours: float) -> None:
    resp = client.post(
        f"/api/projects/{project_id}/adjustments",
        params={"tz": "UTC"},
        json={"date": day, "kind": kind, "hours": hours},
        headers=member,
    )
    assert resp.status_code in (200, 201), resp.text


def _long_standing(client, admin, **contract) -> tuple[dict, dict, dict, str]:
    """A member whose contract is older than the rows that expire: the
    organisation, their headers, the project and their id."""
    member = _new_user()
    org, project, member_id = _employed(client, admin, member, managed=False)
    _contract(client, member, project["id"], **contract)
    for start in ("2021-03-01", "2022-06-14", "2022-06-15", "2024-05-06", "2026-03-03"):
        _beat(client, member, project["id"], f"{start}T09:00:00", 300)
    _day_off(client, member, project["id"], "2021-03-02")
    _day_off(client, member, project["id"], "2024-05-07")
    _adjust(client, member, project["id"], "2021-06-01", "delta", 7.5)
    return org, member, project, member_id


def _row(client, admin, org: dict, project: dict) -> dict:
    [row] = _members_of_record(_record(client, admin, org["id"]), project["id"])
    return row


def _figure(client, admin, org: dict, project: dict) -> Any:
    balance = _row(client, admin, org, project)["balance"]
    return balance["balance"] if balance is not None else None


def _carried(project: dict, user_id: str) -> Any:
    [row] = _db().org_assignments.find({"project_id": project["id"], "user_id": user_id})
    return row.get("carried")


class TestTheBalanceOverAPurge:
    def test_a_purge_moves_no_balance(self, client, auth_headers):
        """Also a bug that happened (#409): the rows a purge unstamped read as
        ones the member had kept back, and the balance was gone for good."""
        org, member, project, member_id = _long_standing(client, auth_headers)
        own = _own_balance(client, member, project["id"])
        assert _figure(client, auth_headers, org, project) == own

        dry = _purge(today=PURGED_ON)
        [counted] = [o for o in dry.organisations if o.organisation_id == org["id"]]
        assert counted.counts["balances_carried"] == 1
        assert _carried(project, member_id) is None, "a dry run writes nothing"

        _purge(apply=True, today=PURGED_ON)
        assert _db().timeLogs.count_documents({"organisation_id": org["id"]}) == 3
        assert _carried(project, member_id)["before"] == CUTOFF
        assert _figure(client, auth_headers, org, project) == own
        assert _own_balance(client, member, project["id"]) == own

    def test_again_the_same_day_and_a_year_later(self, client, auth_headers):
        org, member, project, member_id = _long_standing(client, auth_headers)
        own = _own_balance(client, member, project["id"])
        _purge(apply=True, today=PURGED_ON)
        first = _carried(project, member_id)
        _purge(apply=True, today=PURGED_ON)
        assert _carried(project, member_id) == first

        # Two years on, so that the entry and the day off of 2024 go too.
        _purge(apply=True, today=date(2028, 6, 15))
        assert _carried(project, member_id)["before"] == "2024-06-15"
        assert _figure(client, auth_headers, org, project) == own

    def test_a_run_stopped_before_the_rows_went_is_taken_up(self, client, auth_headers):
        org, member, project, member_id = _long_standing(client, auth_headers)
        own = _own_balance(client, member, project["id"])
        db = _db()
        stamped = list(db.timeLogs.find({"organisation_id": org["id"]}, {"_id": 1}))
        _purge(apply=True, today=PURGED_ON)
        kept = _carried(project, member_id)
        # As if only the balance had been written, and one row had gone.
        db.timeLogs.update_many(
            {"_id": {"$in": [r["_id"] for r in stamped]}, "start": {"$gt": datetime(2022, 1, 1)}},
            {"$set": {"organisation_id": org["id"]}},
        )
        assert _figure(client, auth_headers, org, project) == own

        _purge(apply=True, today=PURGED_ON)
        assert _carried(project, member_id) == kept
        assert _figure(client, auth_headers, org, project) == own

    def test_an_approval_and_the_printed_month_count_on(self, client, auth_headers):
        org, member, project, _ = _long_standing(client, auth_headers)
        before = _sheet(client, auth_headers, org, "2026-03")
        _purge(apply=True, today=PURGED_ON)
        after = _sheet(client, auth_headers, org, "2026-03")
        assert after == before
        assert after["carried_forward"] is not None

        approved = _approve(client, auth_headers, member, org, project, "2026-03")
        assert approved["frozen"]["balance_end"] == after["carried_forward"]

    def test_a_month_that_has_expired_whole_has_no_balance(self, client, auth_headers):
        """Reached again by a longer period: not the carried figure, which is
        that of a later day."""
        org, member, project, _ = _long_standing(client, auth_headers)
        _purge(apply=True, today=PURGED_ON)
        _keep_for(client, auth_headers, org, 10)
        _beat(client, member, project["id"], "2022-05-10T09:00:00", 60)  # entered since
        assert _sheet(client, auth_headers, org, "2022-05")["carried_forward"] is None
        approved = _approve(client, auth_headers, member, org, project, "2022-05")
        assert approved["frozen"]["balance_end"] is None

    def test_the_month_the_purge_cut_prints_what_is_left(self, client, auth_headers):
        org, _, _, _ = _long_standing(client, auth_headers)
        whole = _sheet(client, auth_headers, org, "2022-06")
        _purge(apply=True, today=PURGED_ON)
        # The reader's today is later than the purge's, so set the period to
        # one that still reaches the month.
        _keep_for(client, auth_headers, org, 10)
        cut = _sheet(client, auth_headers, org, "2022-06")
        gone = [d for d in cut["days"] if d["date"] < CUTOFF]
        assert {(d["worked"], d["expected"], d["balance"]) for d in gone} == {(0, None, None)}
        assert cut["days"][len(gone) :] == whole["days"][len(gone) :]
        assert cut["carried_forward"] == whole["carried_forward"]

    def test_a_longer_period_afterwards_does_not_withhold_it(self, client, auth_headers):
        """The rows the purge unstamped lie inside the new period, where an
        unstamped row reads as one the member kept back."""
        org, member, project, _ = _long_standing(client, auth_headers)
        own = _own_balance(client, member, project["id"])
        _purge(apply=True, today=PURGED_ON)
        _keep_for(client, auth_headers, org, 10)
        assert _figure(client, auth_headers, org, project) == own

    def test_an_erased_member_keeps_theirs(self, client, auth_headers):
        org, member, project, member_id = _long_standing(client, auth_headers)
        _adjust(client, member, project["id"], "2025-02-03", "cap", 1)
        was = _figure(client, auth_headers, org, project)
        _erase(member_id)
        assert _figure(client, auth_headers, org, project) == was
        _purge(apply=True, today=PURGED_ON)
        assert _db().balance_adjustments.count_documents({"project_id": project["id"]}) == 1
        assert _figure(client, auth_headers, org, project) == was

    def test_a_member_erased_after_a_purge_keeps_theirs(self, client, auth_headers):
        org, _, project, member_id = _long_standing(client, auth_headers)
        was = _figure(client, auth_headers, org, project)
        _purge(apply=True, today=PURGED_ON)
        _keep_for(client, auth_headers, org, 10)
        _erase(member_id)
        assert _figure(client, auth_headers, org, project) == was

    def test_an_erased_members_old_adjustment_is_carried_alone(self, client, auth_headers):
        member = _new_user()
        org, project, member_id = _employed(client, auth_headers, member, managed=False)
        _contract(client, member, project["id"])
        _adjust(client, member, project["id"], "2021-06-01", "delta", 7.5)
        _beat(client, member, project["id"], "2026-03-03T09:00:00", 60)
        _erase(member_id)
        was = _figure(client, auth_headers, org, project)
        _purge(apply=True, today=PURGED_ON)
        assert _db().balance_adjustments.count_documents({"project_id": project["id"]}) == 0
        assert _figure(client, auth_headers, org, project) == was

    def test_a_term_that_owed_nothing_at_the_cutoff_carries_too(self, client, auth_headers):
        """No balance is shown on such a day, but the next term counts on
        from the one before."""
        org, member, project, member_id = _long_standing(
            client,
            auth_headers,
            terms=[
                *LONG_AGO,
                {
                    "effective_from": "2022-01-03",
                    "schedule_type": "objective",
                },
                {**LONG_AGO[0], "effective_from": "2023-01-02"},
            ],
        )
        own = _own_balance(client, member, project["id"])
        assert own is not None
        _purge(apply=True, today=PURGED_ON)
        assert _carried(project, member_id)["balance"] is not None
        assert _figure(client, auth_headers, org, project) == own


class TestWhatIsSettled:
    """Nothing dated before the first day kept moves the organisation's
    figure any more; what is dated on it or after does."""

    def test_an_older_change_moves_only_the_members_own(self, client, auth_headers):
        org, member, project, _ = _long_standing(client, auth_headers)
        own = _own_balance(client, member, project["id"])
        _purge(apply=True, today=PURGED_ON)

        _contract(client, member, project["id"], opening_balance_hours=50)
        _adjust(client, member, project["id"], "2022-06-14", "delta", 3)
        _beat(client, member, project["id"], "2021-04-05T09:00:00", 60)
        assert _own_balance(client, member, project["id"]) == pytest.approx(own + 52)
        assert _figure(client, auth_headers, org, project) == own

        # A second purge takes the entry made since, and settles nothing anew.
        _purge(apply=True, today=PURGED_ON)
        assert _figure(client, auth_headers, org, project) == own

        _adjust(client, member, project["id"], CUTOFF, "delta", 4)
        assert _figure(client, auth_headers, org, project) == pytest.approx(own + 4)

        # A reset brings the two together again.
        _adjust(client, member, project["id"], "2026-01-05", "reset", 0)
        together = _own_balance(client, member, project["id"])
        assert _figure(client, auth_headers, org, project) == together

    def test_an_entry_from_before_the_shared_window_withholds_nothing(self, client, auth_headers):
        org = _create_org(client, auth_headers)
        member = _new_user()
        _member_of(client, auth_headers, org["id"], member)
        mine = client.post(
            "/api/projects/", json={"name": "Mine", "kind": "day_job"}, headers=member
        ).json()
        _contract(client, member, mine["id"])
        _beat(client, member, mine["id"], "2022-03-01T09:00:00", 60)
        _connect(client, member, org, mine, "2021-03-01")
        _purge(apply=True, today=PURGED_ON)
        was = _figure(client, auth_headers, org, mine)
        assert was is not None
        _beat(client, member, mine["id"], "2021-02-01T09:00:00", 60)
        assert _figure(client, auth_headers, org, mine) == was

    def test_a_contract_change_marks_only_the_approvals_it_moves(self, client, auth_headers):
        """Decision 23: a mark for a change that moves nothing teaches people
        to ignore the mark."""
        org, member, project, _ = _long_standing(client, auth_headers)
        _purge(apply=True, today=PURGED_ON)
        sheet = _approve(client, auth_headers, member, org, project, "2026-03")

        def marked() -> bool:
            [stored] = _db().org_timesheets.find({"organisation_id": org["id"]})
            assert str(stored["_id"]) == sheet["id"]
            return bool(stored.get("superseded_at"))

        _contract(client, member, project["id"], opening_balance_hours=50)
        assert not marked()
        shorter = {**LONG_AGO[0], "effective_from": "2022-01-03", "full_time_hours": 38}
        _contract(
            client, member, project["id"], opening_balance_hours=50, terms=[*LONG_AGO, shorter]
        )
        assert marked(), "the term is an old one, and in force since"

    def test_a_contract_begun_since_counts_from_its_own_opening(self, client, auth_headers):
        member = _new_user()
        org, project, member_id = _employed(client, auth_headers, member, managed=False)
        _contract(client, member, project["id"])
        _beat(client, member, project["id"], "2021-03-01T09:00:00", 60)
        _day_off(client, member, project["id"], "2021-03-02")
        _beat(client, member, project["id"], "2026-03-03T09:00:00", 60)
        _purge(apply=True, today=PURGED_ON)
        assert _carried(project, member_id)["balance"] is not None
        _contract(
            client,
            member,
            project["id"],
            terms=[{**LONG_AGO[0], "effective_from": "2026-01-05"}],
        )
        own = _own_balance(client, member, project["id"])
        assert _figure(client, auth_headers, org, project) == own
        # Nor does a longer period make the rows gone read as kept back.
        _keep_for(client, auth_headers, org, 10)
        assert _figure(client, auth_headers, org, project) == own

    def test_a_contract_set_back_over_rows_that_left_none_has_no_balance(
        self, client, auth_headers
    ):
        """The rows went while there was no contract to count them under, so
        what they came to is not known."""
        member = _new_user()
        org, project, _ = _employed(client, auth_headers, member, managed=False)
        _beat(client, member, project["id"], "2021-03-01T09:00:00", 60)
        _purge(apply=True, today=PURGED_ON)
        _contract(client, member, project["id"])
        row = _row(client, auth_headers, org, project)
        assert (row["balance"], row["balance_withheld"]) == (None, True)

    def test_a_kept_back_history_stays_kept_back(self, client, auth_headers):
        """The purge must not write down a balance the organisation was never
        shown, and a later one must not either."""
        org = _create_org(client, auth_headers)
        member = _new_user()
        member_id = _member_of(client, auth_headers, org["id"], member)
        mine = client.post(
            "/api/projects/", json={"name": "Mine", "kind": "day_job"}, headers=member
        ).json()
        _contract(client, member, mine["id"])
        _beat(client, member, mine["id"], "2021-03-01T09:00:00", 60)
        _beat(client, member, mine["id"], "2022-03-01T09:00:00", 60)
        _connect(client, member, org, mine, "2022-01-01")
        for today in (PURGED_ON, date(2027, 6, 15)):
            _purge(apply=True, today=today)
            assert (_carried(mine, member_id) or {}).get("balance") is None
            assert _row(client, auth_headers, org, mine)["balance"] is None


class TestTheOrganisationsMidnight:
    @staticmethod
    def _zone(client, admin, org: dict, timezone: str, **changes) -> None:
        resp = client.put(
            f"/api/organisations/{org['id']}",
            json={"name": org["name"], "timezone": timezone, **changes},
            headers=admin,
        )
        assert resp.status_code == 200, resp.text

    def test_the_last_evening_belongs_to_its_own_day(self, client, auth_headers):
        """22:00 on the 14th in New York is the 15th in UTC. The row expires
        with its day there, and its hour is in what is carried."""
        org, member, project, _ = _long_standing(client, auth_headers)
        self._zone(client, auth_headers, org, "America/New_York")
        evening = _beat(client, member, project["id"], "2022-06-15T02:00:00", 60)
        was = _figure(client, auth_headers, org, project)
        _purge(apply=True, today=PURGED_ON)
        [row] = [r for r in _db().timeLogs.find() if str(r["_id"]) == evening["id"]]
        assert "organisation_id" not in row
        assert _figure(client, auth_headers, org, project) == was

    @pytest.mark.parametrize(
        ("night", "timezone"),
        [("2022-06-15T02:00:00", "America/New_York"), ("2022-06-14T22:30:00", "Europe/Berlin")],
    )
    def test_a_timezone_changed_since_moves_nothing(self, client, auth_headers, night, timezone):
        """The first is kept and falls on an expired day in the new timezone,
        the second is gone and falls on a kept one."""
        org, member, project, _ = _long_standing(client, auth_headers)
        _beat(client, member, project["id"], night, 60)
        was = _figure(client, auth_headers, org, project)
        _purge(apply=True, today=PURGED_ON)
        self._zone(client, auth_headers, org, timezone, retention_years=10)
        assert _figure(client, auth_headers, org, project) == was

    def test_a_second_run_that_day_loses_no_hour(self, client, auth_headers):
        """In the new timezone the day begins later, so the entry would expire
        without being in the balance the first run left."""
        org, member, project, _ = _long_standing(client, auth_headers)
        _beat(client, member, project["id"], "2022-06-15T02:00:00", 60)
        was = _figure(client, auth_headers, org, project)
        _purge(apply=True, today=PURGED_ON)
        self._zone(client, auth_headers, org, "America/New_York")
        _purge(apply=True, today=PURGED_ON)
        assert _figure(client, auth_headers, org, project) == was
        _purge(apply=True, today=PURGED_ON + timedelta(days=1))
        assert _figure(client, auth_headers, org, project) == was

    def test_the_printed_days_add_up_after_a_change(self, client, auth_headers):
        org, member, project, _ = _long_standing(client, auth_headers)
        _beat(client, member, project["id"], "2022-06-15T02:00:00", 60)
        _purge(apply=True, today=PURGED_ON)
        self._zone(client, auth_headers, org, "America/New_York", retention_years=10)
        sheet = _sheet(client, auth_headers, org, "2022-06")
        assert sheet["worked"] == sum(d["worked"] for d in sheet["days"]) == 6


class TestMergingAfterAPurge:
    def _merge(self, client, admin, org: dict, source: dict, target: dict) -> None:
        merged = client.post(
            f"/api/organisations/{org['id']}/projects/{source['id']}/merge",
            json={"into": target["id"]},
            headers=admin,
        )
        assert merged.status_code == 200, merged.text

    def _twice(self, client, admin, org: dict, member_id: str) -> dict:
        """A second project for the same work, the member on it, no contract."""
        other = _org_project(client, admin, org["id"], name="Twice", kind="day_job")
        _assign(client, admin, org["id"], other["id"], member_id)
        return other

    @pytest.mark.parametrize("into_the_contract", [True, False])
    def test_the_contracts_side_keeps_its_balance(self, client, auth_headers, into_the_contract):
        org, member, project, member_id = _long_standing(client, auth_headers)
        other = self._twice(client, auth_headers, org, member_id)
        _beat(client, member, other["id"], "2021-02-01T09:00:00", 60)
        _purge(apply=True, today=PURGED_ON)
        was = _figure(client, auth_headers, org, project)
        source, target = (other, project) if into_the_contract else (project, other)
        self._merge(client, auth_headers, org, source, target)
        assert _figure(client, auth_headers, org, target) == was

    def test_rows_gone_later_on_the_other_side_leave_it_unknown(self, client, auth_headers):
        """Every date lies behind the real clock's own cutoff too: a later one
        would be withheld as kept back, whatever the merge did."""
        org, member, target, member_id = _long_standing(client, auth_headers)
        other = self._twice(client, auth_headers, org, member_id)
        # A day on, so that the target has nothing left for the second to take.
        _purge(apply=True, today=PURGED_ON + timedelta(days=1))
        _beat(client, member, other["id"], "2022-07-01T09:00:00", 60)
        _purge(apply=True, today=date(2026, 8, 1))
        self._merge(client, auth_headers, org, other, target)
        row = _row(client, auth_headers, org, target)
        assert (row["balance"], row["balance_withheld"]) == (None, True)

    @pytest.mark.parametrize(("kept_back", "shown"), [(None, True), ("2026-01-20", False)])
    def test_a_project_connected_since_is_merged_in(self, client, auth_headers, kept_back, shown):
        """Its later sharing day must not make the rows the purge unstamped
        read as kept back; an entry really kept back since still withholds."""
        org, member, project, _ = _long_standing(client, auth_headers)
        _purge(apply=True, today=PURGED_ON)
        was = _figure(client, auth_headers, org, project)
        mine = client.post(
            "/api/projects/", json={"name": "Mine", "kind": "day_job"}, headers=member
        ).json()
        _beat(client, member, mine["id"], "2026-02-03T09:00:00", 60)
        if kept_back is not None:
            _beat(client, member, mine["id"], f"{kept_back}T09:00:00", 60)
        _connect(client, member, org, mine, "2026-02-01")
        self._merge(client, auth_headers, org, mine, project)
        assert _figure(client, auth_headers, org, project) == (was + 1 if shown else None)

    def test_a_kept_back_history_merged_in_withholds(self, client, auth_headers):
        """The member's adjustments move with their rows, and one between the
        purge and the day they share from would tell of what they kept back."""
        org, member, project, _ = _long_standing(client, auth_headers)
        _purge(apply=True, today=PURGED_ON)
        mine = client.post(
            "/api/projects/", json={"name": "Mine", "kind": "day_job"}, headers=member
        ).json()
        _contract(client, member, mine["id"])
        _beat(client, member, mine["id"], "2021-05-03T09:00:00", 600)
        _adjust(client, member, mine["id"], "2022-12-01", "delta", -40)
        _connect(client, member, org, mine, "2026-02-01")
        self._merge(client, auth_headers, org, mine, project)
        row = _row(client, auth_headers, org, project)
        assert (row["balance"], row["balance_withheld"]) == (None, True)

    def test_an_erased_members_withheld_balance_stays_so(self, client, auth_headers):
        """No purge in it: the merge dropped the mark an erasure had left."""
        member = _new_user()
        org = _create_org(client, auth_headers)
        member_id = _member_of(client, auth_headers, org["id"], member)
        other = self._twice(client, auth_headers, org, member_id)
        mine = client.post(
            "/api/projects/", json={"name": "Mine", "kind": "day_job"}, headers=member
        ).json()
        _contract(client, member, mine["id"])
        _beat(client, member, mine["id"], "2025-05-03T09:00:00", 60)
        _beat(client, member, mine["id"], "2026-02-03T09:00:00", 60)
        _connect(client, member, org, mine, "2026-02-01")
        _erase(member_id)
        self._merge(client, auth_headers, org, mine, other)
        row = _row(client, auth_headers, org, other)
        assert (row["balance"], row["balance_withheld"]) == (None, True)


def _connect(client, member, org: dict, project: dict, share_from: str) -> None:
    resp = client.post(
        f"/api/organisations/{org['id']}/connect",
        params={"tz": "UTC"},
        json={"project_id": project["id"], "share_from": share_from},
        headers=member,
    )
    assert resp.status_code == 200, resp.text


def _approve(client, admin, member, org: dict, project: dict, month: str) -> dict:
    submitted = _submit(client, member, org["id"], project["id"], month)
    assert submitted.status_code == 201, submitted.text
    decided = _decide_sheet(client, admin, org["id"], submitted.json()["id"], approve=True)
    assert decided.status_code == 200, decided.text
    return decided.json()


def _keep_for(client, admin, org: dict, years: int) -> None:
    resp = client.put(
        f"/api/organisations/{org['id']}",
        json={"name": org["name"], "retention_years": years},
        headers=admin,
    )
    assert resp.status_code == 200, resp.text


def _sheet(client, admin, org: dict, month: str) -> dict:
    resp = client.get(
        f"/api/organisations/{org['id']}/record/sheets", params={"month": month}, headers=admin
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    [sheet] = body["sheets"] if isinstance(body, dict) else body
    return sheet


def _erase(user_id: str) -> None:
    from beats.infrastructure.erasure import erase_account

    async def run():
        from pymongo import AsyncMongoClient

        db = AsyncMongoClient(os.environ.get("DB_DSN", "mongodb://localhost:27017"))
        try:
            await erase_account(db[os.environ.get("DB_NAME", "beats_test")], user_id)
        finally:
            await db.close()

    asyncio.run(run())
