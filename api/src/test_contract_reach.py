"""An employer's contract that counts the hours on all of the organisation's
projects, on the member's own pages (docs/organisations.md, decision 39).

The arithmetic of whose an hour is stands in `src/beats/test_contract_reach.py`.
Here is that every page says one balance, whichever projects the person still
sees; what a reader given only some of them is told; and what the contract
refuses on the other projects. Dock is the project the contract is on.
"""

import csv
import io
from datetime import UTC, date, datetime, timedelta

import pytest
from bson import ObjectId
from pymongo.asynchronous.collection import AsyncCollection

from mcp_helpers import _bearer, _call, _data, _mint, _rpc
from organisation_helpers import (
    FULL_TIME,
    UTC_TZ,
    Firm,
    _beat,
    _beat_resp,
    _db,
    _purge,
    _refused,
    _restore,
)

FROM_THE_16TH = {"terms": [{**FULL_TIME[0], "effective_from": "2026-03-16"}]}


@pytest.fixture
def firm(client, auth_headers):
    return Firm(client, auth_headers)


class TestOneBalance:
    def test_every_page_says_it_with_a_project_archived_and_one_left(self, client, firm):
        sites = [firm.project(name) for name in ("Quay", "Crane", "Tug")]
        firm.log(firm.dock, "2026-03-02T09:00:00", 5)
        for site, hours in zip(sites, (1, 2, 4), strict=True):
            firm.log(site, "2026-03-03T09:00:00", hours)
        alone = firm.week()
        assert (alone["worked_elsewhere"], alone["balance_worked_elsewhere"]) == (0, 0)

        archived = client.put(
            f"/api/organisations/{firm.org}/projects/{sites[1]}",
            json={"name": "Crane", "archived": True},
            headers=firm.admin,
        )
        assert archived.status_code == 200, archived.text
        taken_off = client.delete(
            f"/api/organisations/{firm.org}/projects/{sites[2]}/members/{firm.member_id}",
            headers=firm.admin,
        )
        assert taken_off.status_code in (200, 204), taken_off.text
        firm.reach()

        week, ledger, index = firm.week(), firm.ledger(), firm.listed()
        assert week["balance"] == pytest.approx(alone["balance"] + 7, abs=0.01)
        assert week["balance_worked_elsewhere"] == 7
        assert ledger["totals"]["balance"] == index[firm.dock]["balance"] == week["balance"]
        assert ledger["totals"]["worked_elsewhere"] == 7
        assert ledger["totals"]["worked"] == week["balance_worked"] == 12
        assert {*index} == {firm.dock, sites[0]}
        # What is the project's stays the project's.
        assert index[firm.dock]["total_minutes"] == 300

    def test_a_week_has_the_projects_hours_and_the_contracts(self, firm):
        quay = firm.project("Quay")
        firm.reach()
        today = datetime.now(UTC).date()
        monday = today - timedelta(days=today.weekday() + 7)
        firm.log(firm.dock, f"{monday}T09:00:00", 6)
        firm.log(quay, f"{monday}T16:00:00", 1.5)
        firm.log(quay, f"{monday + timedelta(days=1)}T09:00:00", 8)

        row = firm.ledger()["weeks"][1]
        assert (row["worked"], row["days"][:2]) == (6, [6, 0])
        assert (row["contract_worked"], row["contract_days"][:2]) == (15.5, [7.5, 8])
        week = firm.get(
            f"/api/projects/{firm.dock}/contract/week", week_of=monday.isoformat()
        ).json()
        assert (week["worked"], week["worked_elsewhere"]) == (15.5, 9.5)
        assert [(d["worked"], d["worked_elsewhere"]) for d in week["days"][:2]] == [
            (7.5, 1.5),
            (8, 8),
        ]
        assert week["remaining"] == week["expected"] - 15.5
        other = firm.get(f"/api/projects/{quay}/ledger").json()["weeks"][1]
        assert (other["worked"], other["contract_worked"], other["contract_days"]) == (
            9.5,
            None,
            None,
        )

    def test_a_timer_running_on_another_project_counts(self, firm):
        quay = firm.project("Quay")
        firm.reach()
        begun = datetime.now(UTC) - timedelta(minutes=90)
        _beat(firm.client, firm.member, quay, begun.replace(tzinfo=None).isoformat(), None)
        assert firm.week()["balance_worked_elsewhere"] == pytest.approx(1.5, abs=0.05)
        assert firm.listed()[firm.dock]["balance"] == pytest.approx(firm.week()["balance"], 0.02)

    def test_hours_kept_back_at_a_connect_count_for_nobody(self, client, firm):
        own = client.post("/api/projects/", json={"name": "Own"}, headers=firm.member).json()["id"]
        firm.log(own, "2026-03-10T09:00:00", 3)
        firm.log(own, "2026-03-20T09:00:00", 2)
        connected = client.post(
            f"/api/organisations/{firm.org}/connect",
            params=UTC_TZ,
            json={"project_id": own, "share_from": "2026-03-15"},
            headers=firm.member,
        )
        assert connected.status_code == 200, connected.text
        firm.reach()
        assert firm.week()["balance_worked_elsewhere"] == 2
        # Since when is the contract's day: entries can be the organisation's from
        # before the day shared from, which stands beside it.
        theirs = firm.listed()[own]["organisation"]
        assert theirs["counted_by"]["from_day"] == FULL_TIME[0]["effective_from"]
        assert theirs["private_before_day"] == "2026-03-15"

    def test_the_month_on_paper_and_as_csv(self, firm):
        quay, crane = firm.project("Quay"), firm.project("Crane")
        firm.reach(from_day="2026-03-10")
        firm.log(quay, "2026-03-09T09:00:00", 8)
        firm.log(firm.dock, "2026-03-10T09:00:00", 2)
        firm.log(quay, "2026-03-10T07:00:00", 1)
        firm.log(quay, "2026-03-10T11:00:00", 1)
        firm.log(crane, "2026-03-10T13:00:00", 2)

        resp = firm.get(f"/api/projects/{firm.dock}/timesheet.csv", month="2026-03")
        rows = {row["date"]: row for row in csv.DictReader(io.StringIO(resp.text))}
        assert [*rows["total"]][-1] == "worked_elsewhere"
        told = {day: (rows[day]["worked"], rows[day]["worked_elsewhere"]) for day in rows}
        assert told["2026-03-09"] == ("0.00", "0.00")
        assert told["2026-03-10"] == told["total"] == ("6.00", "4.00")

        sheet = firm.get(f"/api/projects/{firm.dock}/month-sheet", month="2026-03").json()
        [day] = [day for day in sheet["days"] if day["worked"]]
        assert (day["date"], day["worked"], day["worked_elsewhere"]) == ("2026-03-10", 6, 4)
        assert (sheet["worked"], sheet["worked_elsewhere"]) == (6, 4)
        assert (day["first_start"][11:16], day["last_end"][11:16]) == ("07:00", "15:00")
        assert [(b["start"][11:16], b["end"][11:16]) for b in day["breaks"]] == [
            ("08:00", "09:00"),
            ("12:00", "13:00"),
        ]


class TestWhatItCosts:
    @pytest.fixture
    def reads(self, monkeypatch):
        """The collections read while a request is answered, one entry a read."""
        names: list[str] = []
        for method in ("find", "aggregate"):
            original = getattr(AsyncCollection, method)

            def counted(self, *args, _original=original, **kwargs):
                names.append(self.name)
                return _original(self, *args, **kwargs)

            monkeypatch.setattr(AsyncCollection, method, counted)
        return names

    def test_the_index_pays_for_a_reach_once_however_many(self, firm, reads):
        """Nobody without one reads any more than they did."""
        second = firm.project("Second", kind="day_job")
        firm.assignment(second, contract=firm.assignment(firm.dock)["contract"])
        quay = firm.project("Quay")
        firm.log(quay, "2026-03-03T09:00:00", 1)
        firm.listed()  # what is cached between requests is cached now

        def cost() -> list[str]:
            reads.clear()
            firm.listed()
            return sorted(reads)

        without = cost()
        assert (without.count("timeLogs"), without.count("org_assignments")) == (1, 1)
        firm.reach()
        firm.reach(second, "2026-03-04")
        assert cost() == sorted([*without, "timeLogs"])


class TestAReaderGivenSomeProjects:
    """An assistant whose token is for Dock alone, where Quay's hours count."""

    @pytest.fixture
    def quay(self, firm):
        quay = firm.project("Quay")
        firm.log(firm.dock, "2026-03-03T09:00:00", 2)
        firm.reach()
        return quay

    def _token(self, firm, *project_ids: str) -> dict:
        return _bearer(_mint(firm.client, firm.member, project_ids=[*project_ids])["token"])

    def test_is_told_the_balance_only_while_it_was_given_every_hour_of_it(self, firm, quay):
        def balance(token) -> float | None:
            data = _data(_call(firm.client, token, "get_ledger", {"project_name": "Platform"}))
            assert data["balance_today"] or all(
                (w["goal_hours"], w["balance_at_close"], w["balance_moved_hours"])
                == (None, None, None)
                for w in data["weeks"]
            )
            today = data["balance_today"]
            return today and today["balance"]["hours"]

        narrow, both = self._token(firm, firm.dock), self._token(firm, firm.dock, quay)
        # Assigned to Quay, with nothing worked there yet: there is nothing to
        # withhold, and nothing given away.
        assert balance(narrow) == balance(both) == firm.week()["balance"]
        firm.log(quay, "2026-03-03T12:00:00", 3)
        assert balance(narrow) is None
        assert balance(both) == firm.week()["balance"]

    def test_and_its_month_cannot_be_read(self, firm, quay):
        firm.log(quay, "2026-03-03T12:00:00", 3)
        uri = {"uri": f"lifepete://timesheet/{firm.dock}/2026-03"}
        narrow = _rpc(firm.client, self._token(firm, firm.dock), "resources/read", uri).json()
        assert "more projects than were given here" in narrow["error"]["message"]
        whole = _rpc(firm.client, self._token(firm, firm.dock, quay), "resources/read", uri).json()
        assert "worked_elsewhere" in whole["result"]["contents"][0]["text"]


class TestDaysOff:
    def test_belong_on_the_project_with_the_contract(self, firm):
        yard = firm.project("Yard", kind="day_job")

        def off(day: str):
            body = {"date": day, "type": "vacation"}
            return firm.ask("post", f"/api/projects/{yard}/absences", body=body)

        there = off("2026-03-12")
        assert there.status_code == 201, there.text
        firm.reach(from_day="2026-03-10")
        assert "the project with the contract" in _refused(off("2026-03-11"), "DAY_OFF_ON_CONTRACT")
        assert off("2026-03-09").status_code == 201
        gone = firm.ask("delete", f"/api/projects/{yard}/absences/{there.json()['id']}")
        assert gone.status_code == 204, gone.text


class TestAnApprovedMonth:
    """Dock's March is approved, and its contract counts Quay's hours from the
    10th."""

    @pytest.fixture
    def quay(self, firm):
        quay = firm.project("Quay")
        firm.reach(from_day="2026-03-10")
        return quay

    def test_closes_every_write_of_a_session_it_counts(self, firm, quay):
        counted = firm.log(quay, "2026-03-11T09:00:00", 1)
        april = firm.log(quay, "2026-04-01T09:00:00", 1)
        before = firm.log(quay, "2026-03-09T09:00:00", 1)
        firm.approve(firm.dock, "2026-03")

        said = _refused(
            _beat_resp(firm.client, firm.member, quay, "2026-03-12T09:00:00", 60),
            "PERIOD_APPROVED",
        )
        assert said == (
            "The timesheet of the contract that counts these hours is approved for March 2026; "
            "ask for it to be reopened."
        )

        def moved(beat: dict, start: str):
            begun = datetime.fromisoformat(start).replace(tzinfo=UTC)
            body = {
                "id": beat["id"],
                "project_id": quay,
                "start": begun.isoformat(),
                "end": (begun + timedelta(hours=1)).isoformat(),
            }
            return firm.ask("put", "/api/beats/", body=body)

        _refused(moved(counted, "2026-04-02T09:00:00"), "PERIOD_APPROVED")
        _refused(moved(april, "2026-03-12T09:00:00"), "PERIOD_APPROVED")
        _refused(firm.ask("delete", f"/api/beats/{counted['id']}"), "PERIOD_APPROVED")
        # A day the contract does not count is open.
        assert moved(before, "2026-03-08T09:00:00").status_code == 200

    def test_closes_the_timer_too(self, firm, quay):
        now = datetime.now(UTC)
        firm.approve(firm.dock, now.strftime("%Y-%m"))
        _refused(
            firm.ask("post", f"/api/projects/{quay}/start", body={"time": now.isoformat()}),
            "PERIOD_APPROVED",
        )

    def test_leaves_what_the_member_kept_back_alone(self, firm, quay):
        kept = firm.log(quay, "2026-03-11T09:00:00", 1)
        _db().timeLogs.update_one({"_id": ObjectId(kept["id"])}, {"$unset": {"organisation_id": 1}})
        firm.approve(firm.dock, "2026-03")
        assert firm.ask("delete", f"/api/beats/{kept['id']}").status_code < 300

    def test_a_backup_puts_no_session_into_it(self, firm, quay):
        firm.assignment(quay, shared_from=datetime(2026, 1, 1, tzinfo=UTC))
        march = firm.log(quay, "2026-03-11T09:00:00", 1)
        april = firm.log(quay, "2026-04-01T09:00:00", 1)
        backup = firm.get("/api/export/full").json()
        _db().timeLogs.delete_many({"_id": {"$in": [ObjectId(b["id"]) for b in (march, april)]}})
        firm.approve(firm.dock, "2026-03")

        done = _restore(firm, backup)
        assert [(s["collection"], s["date"], s["code"]) for s in done["skipped"]] == [
            ("beats", "2026-03-11", "PERIOD_APPROVED")
        ]
        assert done["imported"]["beats"] == 1


class TestTheMembersOwnContractBesideIt:
    """A contract of the member's own on another project takes its days out of
    the one that counts the rest."""

    @pytest.fixture
    def yard(self, firm):
        yard = firm.project("Yard", kind="day_job")
        firm.log(yard, "2026-03-17T09:00:00", 4)
        firm.reach()
        return yard

    def test_is_the_organisations_to_write_where_it_manages_the_other(self, firm, yard):
        resp = firm.ask("put", f"/api/projects/{yard}/contract", body=FROM_THE_16TH)
        # Not as if the contract on Yard were the organisation's.
        assert _refused(resp, "CONTRACT_MANAGED") == (
            "These days count towards a contract the organisation manages; ask it to change them."
        )
        assert firm.week()["balance_worked_elsewhere"] == 4

    def test_a_backup_from_before_restores_the_rest(self, client, firm, yard):
        firm.assignment(yard, contract={**FROM_THE_16TH, "opening_balance_hours": 0})
        client.post("/api/projects/", json={"name": "Own"}, headers=firm.member)
        backup = firm.get("/api/export/full").json()
        firm.assignment(yard, contract=None)

        done = _restore(firm, backup)
        assert [(s["collection"], s["project_id"], s["code"]) for s in done["skipped"]] == [
            ("projects", yard, "CONTRACT_MANAGED")
        ]
        assert done["imported"]["projects"] == 2  # Dock, and their own

    def test_moves_the_figures_of_one_the_member_keeps_and_marks_its_months(self, firm, yard):
        firm.assignment(firm.dock, contract_managed=False)
        for month in ("2026-02", "2026-03"):
            firm.approve(firm.dock, month)
        resp = firm.ask("put", f"/api/projects/{yard}/contract", body=FROM_THE_16TH)
        assert resp.status_code == 200, resp.text
        assert firm.week()["balance_worked_elsewhere"] == 0
        marked = _db().org_timesheets.find(
            {"project_id": firm.dock, "superseded_at": {"$exists": True}}
        )
        assert [sheet["month"] for sheet in marked] == ["2026-03-01"]

    def test_both_projects_say_which_contract_counts(self, firm, yard):
        firm.reach(from_day="2026-03-10")
        index = firm.listed()
        assert index[firm.dock]["organisation"]["reach"] == {"from_day": "2026-03-10"}
        assert index[firm.dock]["organisation"]["counted_by"] is None
        assert index[yard]["organisation"]["counted_by"] == {
            "project_id": firm.dock,
            "name": "Platform",
            "from_day": "2026-03-10",
            "assigned": True,
        }
        # Taken off it, they have no page of it to be sent to.
        firm.assignment(firm.dock, ended_at=datetime.now(UTC).isoformat())
        assert firm.listed()[yard]["organisation"]["counted_by"]["assigned"] is False

    def test_one_with_a_reach_cannot_begin_before_the_entries_still_kept(self, firm, yard):
        """As the employer's cannot: it would owe the days without the hours."""
        april = {"terms": [{**FULL_TIME[0], "effective_from": "2026-04-01"}]}
        firm.manage(firm.dock, april)
        _purge(apply=True, today=date(2030, 3, 20))
        firm.manage(firm.dock, managed=False)

        def begins(day: str):
            body = {"terms": [{**FULL_TIME[0], "effective_from": day}]}
            return firm.ask("put", f"/api/projects/{firm.dock}/contract", body=body)

        said = _refused(begins("2026-03-19"), "REACH_BEFORE_KEPT")
        assert "from Mar 20, 2026 at the earliest" in said
        assert begins("2026-03-20").status_code == 200

    def test_one_the_member_takes_away_leaves_no_reach_behind(self, client, firm, yard):
        """Or the next contract would count every project unasked."""
        firm.assignment(firm.dock, contract_managed=False)
        resp = client.put(
            "/api/projects/",
            json={"id": firm.dock, "name": "Platform", "contract": None},
            headers=firm.member,
        )
        assert resp.status_code == 200, resp.text
        stored = firm.assignment(firm.dock)
        assert (stored["contract"], stored.get("reach")) == (None, None)
        assert firm.listed()[yard]["organisation"]["counted_by"] is None
