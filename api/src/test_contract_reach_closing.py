"""What becomes of a contract that counted the hours on all of an organisation's
projects when the organisation is deleted (docs/organisations.md, decisions 29
and 39). Each project comes back as a copy that knows nothing of the others, so
the balance has to come back written down, whatever stopped the deletion half
way, whichever timezone the member is in, and as the record showed it for
somebody who had left.
"""

import asyncio
import os
from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId

from beats.infrastructure.organisations import MongoOrganisationStore
from beats.operator.context import build_command_context
from beats.operator.settings import OperatorIdentity
from organisation_helpers import FULL_TIME, Firm, _db, _members_of_record, _record

TODAY = datetime.now(UTC).date()
YESTERDAY = TODAY - timedelta(days=1)


class Closing(Firm):
    """A firm whose notice has run out, its contract counting Quay's hours."""

    def __init__(self, client, admin):
        super().__init__(client, admin)
        self.quay = self.project("Quay")
        self.manage(self.dock, reach={"from_day": None})
        for day, project_id, hours in (
            ("2026-03-02", self.dock, 5),
            ("2026-03-03", self.quay, 7.25),
            (YESTERDAY, self.quay, 1.5),
            (TODAY, self.dock, 0.25),
            (TODAY, self.quay, 0.5),
        ):
            self.log(project_id, f"{day}T00:00:00", hours)
        _db().organisations.update_one(
            {"_id": ObjectId(self.org)}, {"$set": {"closes_on": YESTERDAY.isoformat()}}
        )

    def delete(self) -> None:
        resp = self.employer("delete", "")
        assert resp.status_code == 204, resp.text

    def copy(self, **params) -> dict:
        """The member's own copy of Dock, and no more than one."""
        resp = self.get("/api/projects/", include="totals,this_week", **params)
        assert resp.status_code == 200, resp.text
        [mine] = [p for p in resp.json() if p["name"] == "Platform"]
        assert mine["organisation"] is None
        return mine

    def adjustments(self) -> list[dict]:
        return [*_db().balance_adjustments.find({"user_id": self.member_id}).sort("date", 1)]


@pytest.fixture
def firm(client, auth_headers):
    return Closing(client, auth_headers)


def _operator_deletes(organisation_id: str) -> None:
    """The deletion the operator's queued job runs, on a loop of its own."""
    from pymongo import AsyncMongoClient

    async def run():
        client = AsyncMongoClient(os.environ.get("DB_DSN", "mongodb://localhost:27017"))
        try:
            db = client[os.environ.get("DB_NAME", "beats_test")]
            who = OperatorIdentity(sub="op", role="operator")
            services = build_command_context(db, who)
            await services.organisations.operator_delete_organisation(organisation_id)
        finally:
            await client.close()

    asyncio.run(run())


def _adjust(firm, day, kind: str, hours: float) -> None:
    resp = firm.employer(
        "post",
        f"/projects/{firm.dock}/members/{firm.member_id}/adjustments",
        body={"date": str(day), "kind": kind, "hours": hours},
    )
    assert resp.status_code < 300, resp.text


def test_the_balance_comes_back_as_it_was(firm):
    before = firm.week()["balance"]
    assert firm.week()["balance_worked_elsewhere"] == 9.25
    firm.delete()
    copy = firm.copy()
    assert copy["balance"] == pytest.approx(before, abs=0.01)
    [reset] = firm.adjustments()
    assert (reset["date"], reset["kind"], reset["entered_by"]) == (str(YESTERDAY), "reset", None)
    assert reset["note"] == "Balance when Acme closed. It includes hours on its other projects."
    # It is the member's from here, to change like any other of theirs.
    gone = firm.ask("delete", f"/api/projects/{copy['id']}/adjustments/{reset['_id']}")
    assert gone.status_code == 204, gone.text


def test_an_hour_worked_on_the_copy_the_same_day_counts(firm):
    before = firm.week()["balance"]
    firm.delete()
    firm.log(firm.copy()["id"], f"{TODAY}T00:00:00", 1)
    assert firm.copy()["balance"] == pytest.approx(before + 1, abs=0.01)


@pytest.mark.parametrize("tz", ["Pacific/Midway", "Pacific/Kiritimati"])
def test_for_a_member_whose_day_is_another(firm, tz):
    """The organisation counts in UTC: 11 hours behind it, its midnight is still
    the day before, and 14 ahead, its noon is the day after."""
    firm.log(firm.dock, f"{YESTERDAY}T12:00:00", 1)
    firm.log(firm.quay, f"{YESTERDAY}T12:00:00", 0.75)
    path = f"/api/projects/{firm.dock}/contract/week"
    before = firm.get(path, tz=tz).json()["balance"]
    firm.delete()
    assert firm.copy(tz=tz)["balance"] == pytest.approx(before, abs=0.01)


@pytest.mark.parametrize(
    ("day", "kind", "hours"),
    [
        (YESTERDAY, "reset", 3),
        (YESTERDAY, "delta", -2),
        (TODAY, "reset", 3),
        (TODAY, "cap", 0),
        (TODAY, "delta", -2),
    ],
)
def test_after_an_adjustment_the_employer_made(firm, day, kind, hours):
    """One a day: one on the reset's day gives way, having counted, and a
    later one takes nothing off what was worked elsewhere since."""
    firm.manage(firm.dock, {"terms": FULL_TIME, "opening_balance_hours": 5000})
    _adjust(firm, day, kind, hours)
    before = firm.week()["balance"]
    firm.delete()
    assert firm.copy()["balance"] == pytest.approx(before, abs=0.01)


def test_a_contract_that_begins_today(firm):
    firm.manage(firm.dock, {"terms": [{**FULL_TIME[0], "effective_from": str(TODAY)}]})
    before = firm.week()["balance"]
    assert before == pytest.approx(0.75)
    firm.delete()
    assert firm.copy()["balance"] == pytest.approx(before, abs=0.01)
    assert [a["date"] for a in firm.adjustments()] == [str(TODAY)]


def test_somebody_who_left_months_ago_gets_what_the_record_showed(firm):
    """Nothing is owed after the day they left, on the copy either."""
    left_on = TODAY - timedelta(days=70)
    firm.log(firm.dock, f"{left_on}T09:00:00", 2)
    firm.log(firm.quay, f"{left_on}T11:00:00", 1)
    for project_id in (firm.dock, firm.quay):
        firm.assignment(project_id, ended_at=f"{left_on}T18:00:00+00:00")
    record = _record(firm.client, firm.admin, firm.org)
    [row] = _members_of_record(record, firm.dock)
    assert row["balance"]["worked_elsewhere"] == 8.25
    firm.delete()
    copy = firm.copy(archived=True)
    assert copy["contract"]["ended_on"] == str(left_on)
    assert copy["balance"] == pytest.approx(row["balance"]["balance"], abs=0.01)


def test_the_operators_deletion_writes_it_too(firm):
    before = firm.week()["balance"]
    _db().org_members.delete_many({"organisation_id": firm.org, "role": "owner"})
    _operator_deletes(firm.org)
    assert firm.copy()["balance"] == pytest.approx(before, abs=0.01)


def test_no_balance_where_the_calendar_forgot_the_region(firm):
    """The page has none then either, and the deletion goes on."""
    contract = {**firm.assignment(firm.dock)["contract"], "holiday_country": "XX"}
    firm.assignment(firm.dock, contract=contract)
    firm.delete()
    assert firm.adjustments() == []
    assert firm.copy()["total_minutes"] == 5.25 * 60


def test_a_contract_that_is_over_keeps_its_last_balance(firm):
    """The final balance the page shows, the close of its last day, and today's,
    which a payout made since has moved."""
    firm.manage(firm.dock, {"terms": FULL_TIME, "ended_on": "2026-03-31"})
    _adjust(firm, "2026-04-15", "delta", 4)
    before = firm.week()["balance"]
    final = firm.get(f"/api/projects/{firm.dock}/ledger").json()["ended_balance"]
    assert final == pytest.approx(before - 4, abs=0.01)
    firm.delete()
    copy = firm.copy()
    assert copy["balance"] == pytest.approx(before, abs=0.01)
    ledger = firm.get(f"/api/projects/{copy['id']}/ledger").json()
    assert ledger["ended_balance"] == pytest.approx(final, abs=0.01)


@pytest.mark.parametrize(
    "stops_at",
    ["clear_reach", "hand_back_project", "repoint_member_rows", "delete_organisation_rows"],
)
def test_stopped_half_way_and_run_again(firm, monkeypatch, stops_at):
    before = firm.week()["balance"]

    async def crash(self, *args, **kwargs):
        raise RuntimeError("stopped here")

    monkeypatch.setattr(MongoOrganisationStore, stops_at, crash)
    with pytest.raises(RuntimeError):
        firm.employer("delete", "")
    monkeypatch.undo()
    written = [(a["_id"], a["date"], a["hours"]) for a in firm.adjustments()]
    firm.delete()
    assert [(a["_id"], a["date"], a["hours"]) for a in firm.adjustments()] == written
    copies = [p for p in firm.listed().values() if p["name"] == "Platform"]
    # The copy whose rows had not moved yet is found again (#414), so what
    # counts is the one that has them.
    assert before == pytest.approx(
        next(p["balance"] for p in copies if p["total_minutes"]), abs=0.01
    )


def test_nothing_is_written_where_nothing_was_counted(client, auth_headers):
    firm = Closing(client, auth_headers)
    _db().timeLogs.delete_many({"project_id": firm.quay})
    firm.delete()
    assert firm.adjustments() == []
