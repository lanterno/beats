"""An employer's contract that counts the hours on all of the organisation's
projects, on the organisation's side (docs/organisations.md, decision 39): the
record agrees with the member's own page whatever became of the projects, an
approved month moves with a mark or not at all, and each refusal has a way out.
What a deletion hands back is in `test_contract_reach_closing.py`.

Dock is the project the contract is on, "Platform" by name.
"""

import json
from datetime import UTC, date, datetime, timedelta

import pytest
from bson import ObjectId

from beats.infrastructure.organisations import MongoOrganisationStore
from organisation_helpers import (
    FULL_TIME,
    UTC_TZ,
    Firm,
    _assign,
    _beat,
    _beat_resp,
    _db,
    _decide_sheet,
    _invite,
    _join,
    _me,
    _members_of_record,
    _purge,
    _record,
    _refused,
    _restore,
    _submit,
    _visible,
)

FROM_THE_16TH = {"terms": [{**FULL_TIME[0], "effective_from": "2026-03-16"}]}


@pytest.fixture
def firm(client, auth_headers):
    return Firm(client, auth_headers)


def _own_project(firm, **fields) -> str:
    body = {"name": "Own", **fields}
    resp = firm.client.post("/api/projects/", json=body, headers=firm.member)
    return resp.json()["id"]


def _connect(firm, project_id: str, share_from: str):
    return firm.client.post(
        f"/api/organisations/{firm.org}/connect",
        params=UTC_TZ,
        json={"project_id": project_id, "share_from": share_from},
        headers=firm.member,
    )


def _enter(firm, project_id: str, start: str, hours: float):
    begun = datetime.fromisoformat(start).replace(tzinfo=UTC)
    body = {"start": begun.isoformat(), "end": (begun + timedelta(hours=hours)).isoformat()}
    path = f"/projects/{project_id}/members/{firm.member_id}/entries"
    return firm.employer("post", path, body=body)


def _merge(firm, source: str, target: str):
    return firm.employer("post", f"/projects/{source}/merge", body={"into": target})


def _approved(firm, month: str, project_id: str | None = None) -> dict:
    """A month handed in and approved over HTTP."""
    sheet = _submit(firm.client, firm.member, firm.org, project_id or firm.dock, month).json()
    resp = _decide_sheet(firm.client, firm.admin, firm.org, sheet["id"], approve=True)
    assert resp.status_code == 200, resp.text
    return resp.json()


class TestTheRecordAgreesWithTheMember:
    """The one contract read by both sides: the balance, and how much of it was
    on other projects."""

    def _agreed(self, firm, elsewhere: float, project_id: str | None = None) -> float:
        dock = project_id or firm.dock
        page = firm.get(f"/api/projects/{dock}/contract/week").json()
        for record in (
            _record(firm.client, firm.admin, firm.org),
            _visible(firm.client, firm.member, firm.org),
        ):
            [row] = _members_of_record(record, dock)
            assert row["balance"]["balance"] == pytest.approx(page["balance"], abs=0.01)
            assert row["balance"]["worked_elsewhere"] == elsewhere
        assert page["balance_worked_elsewhere"] == elsewhere
        return page["balance"]

    def test_with_projects_archived_left_and_connected(self, firm):
        quay, crane = firm.project("Quay"), firm.project("Crane")
        firm.log(firm.dock, "2026-03-02T09:00:00", 5)
        firm.log(quay, "2026-03-03T09:00:00", 1.25)
        firm.log(crane, "2026-03-04T09:00:00", 2)
        alone = self._agreed(firm, 0)
        firm.manage(firm.dock, reach={"from_day": None})
        assert self._agreed(firm, 3.25) == pytest.approx(alone + 3.25, abs=0.01)

        shelved = {"name": "Quay", "archived": True}
        archived = firm.employer("put", f"/projects/{quay}", body=shelved)
        assert archived.status_code == 200, archived.text
        assert firm.take_off(crane).status_code == 204
        self._agreed(firm, 3.25)

        own = _own_project(firm)
        firm.log(own, "2026-03-10T09:00:00", 4)  # kept back
        firm.log(own, "2026-03-20T09:00:00", 0.5)
        assert _connect(firm, own, "2026-03-15").status_code == 200
        self._agreed(firm, 3.75)
        # Entered for a day before the one shared from, it is the record's.
        assert _enter(firm, own, "2026-03-11T09:00:00", 1).status_code == 201
        self._agreed(firm, 4.75)

    def test_when_only_another_projects_entries_expired(self, firm):
        quay = firm.project("Quay")
        firm.log(quay, "2026-02-10T09:00:00", 3)
        firm.log(quay, "2026-03-20T09:00:00", 2)
        firm.manage(firm.dock, reach={"from_day": None})
        before = self._agreed(firm, 5)
        [purged] = [
            o
            for o in _purge(apply=True, today=date(2030, 3, 10)).organisations
            if o.organisation_id == firm.org
        ]
        assert (purged.cutoff, purged.counts["beats_unstamped"]) == (date(2026, 3, 10), 1)

        page = firm.week()
        [row] = _members_of_record(_record(firm.client, firm.admin, firm.org), firm.dock)
        assert row["balance"]["balance"] == page["balance"] == before
        # What expired is in the balance the record begins from.
        assert row["balance"]["worked_elsewhere"] == 2

    def test_after_two_of_the_projects_became_one(self, firm):
        quay, crane = firm.project("Quay"), firm.project("Crane")
        firm.log(quay, "2026-03-03T09:00:00", 1)
        firm.log(crane, "2026-03-04T09:00:00", 2)
        firm.manage(firm.dock, reach={"from_day": None})
        before = self._agreed(firm, 3)
        assert _merge(firm, quay, crane).status_code == 200
        assert self._agreed(firm, 3) == before

        # The contract's own project gives way: what it counts goes with it.
        yard = firm.project("Yard", kind="day_job")
        firm.log(yard, "2026-03-05T09:00:00", 4)
        before = self._agreed(firm, 7)
        assert _merge(firm, firm.dock, yard).status_code == 200
        assert self._agreed(firm, 3, yard) == before

    def test_after_somebody_came_back_to_an_older_contract(self, client, firm):
        """Two contracts could count the hour: the one that began to last does."""
        firm.manage(firm.dock, reach={"from_day": None})
        yard, quay = firm.project("Yard", kind="day_job"), firm.project("Quay")
        left = client.post(f"/api/organisations/{firm.org}/leave", headers=firm.member)
        assert left.status_code < 300, left.text  # not refused, unlike being taken off Dock
        invite = _invite(client, firm.admin, firm.org, email=_me(client, firm.member)["email"])
        assert _join(client, firm.member, invite["token"]).status_code == 200
        for project_id in (yard, quay):
            _assign(client, firm.admin, firm.org, project_id, firm.member_id)
        firm.manage(yard, FROM_THE_16TH, reach={"from_day": None})
        firm.log(quay, "2026-03-10T09:00:00", 1)
        firm.log(quay, "2026-03-17T09:00:00", 2)
        self._agreed(firm, 2, yard)

        _assign(client, firm.admin, firm.org, firm.dock, firm.member_id)
        self._agreed(firm, 2, yard)
        self._agreed(firm, 1)
        # Neither can be written now without saying which of them is to count.
        said = _refused(firm.ask_contract(firm.dock), "CONTRACT_REACH_TAKEN")
        assert "The contract on Yard counts" in said
        assert "from Mar 16, 2026" in said
        assert firm.manage(firm.dock, reach=None)["reach"] is None
        self._agreed(firm, 2, yard)
        self._agreed(firm, 0)

    def test_the_month_and_its_paper(self, firm):
        quay = firm.project("Quay")
        firm.log(firm.dock, "2026-03-10T09:00:00", 2)
        firm.log(quay, "2026-03-10T12:00:00", 3)
        firm.log(quay, "2026-03-09T12:00:00", 4)
        firm.manage(firm.dock, reach={"from_day": "2026-03-10"})

        record = _record(firm.client, firm.admin, firm.org)
        [dock], [other] = (_members_of_record(record, p) for p in (firm.dock, quay))
        assert (dock["hours"], dock["month_elsewhere"], len(dock["entries"])) == (2, 3, 1)
        assert (other["hours"], other["month_elsewhere"]) == (7, 0)
        # Named, so that whoever adds up the two can see which hours are in both.
        assert dock["month_elsewhere_on"] == [{"project_id": quay, "name": "Quay", "hours": 3}]
        assert other["month_elsewhere_on"] == []

        mine = firm.get(f"/api/projects/{firm.dock}/month-sheet", month="2026-03").json()
        for side, headers in (("record", firm.admin), ("visible", firm.member)):
            sheets = firm.client.get(
                f"/api/organisations/{firm.org}/{side}/sheets",
                params={"month": "2026-03"},
                headers=headers,
            ).json()
            by_project = {sheet["project_id"]: sheet for sheet in sheets}
            for key in ("worked", "worked_elsewhere", "carried_forward", "days"):
                assert by_project[firm.dock][key] == mine[key], (side, key)
            assert (by_project[firm.dock]["worked"], by_project[quay]["worked"]) == (5, 7)

    def test_the_other_projects_paper_says_whose_sheet_its_hours_are_on_too(self, firm):
        """Or an employer that pays by the sheets pays them twice."""
        quay = firm.project("Quay", kind="day_job")
        firm.log(quay, "2026-03-09T09:00:00", 4)
        firm.log(quay, "2026-03-17T09:00:00", 3)

        def told(month: str = "2026-03") -> list:
            """On the employer's sheet, on the one the member sees of it, and
            on the member's own page of the project."""
            found = []
            for side, headers in (("record", firm.admin), ("visible", firm.member)):
                path = f"/api/organisations/{firm.org}/{side}/sheets"
                sheets = firm.client.get(path, params={"month": month}, headers=headers).json()
                found += [s["counted_by"] for s in sheets if s["project_id"] == quay]
            own = firm.get(f"/api/projects/{quay}/month-sheet", month=month)
            return found + ([own.json()["counted_by"]] if own.status_code == 200 else [])

        assert told() == [[], []]
        dock = {"project_id": firm.dock, "name": "Platform"}
        firm.manage(firm.dock, reach={"from_day": "2026-03-10"})
        assert told() == [[{**dock, "hours": 3}]] * 2
        # A contract of Quay's own through the 12th: the rest is Dock's, and
        # the member's own sheet, which has the contract's days, has none of it.
        firm.manage(quay, {"terms": FULL_TIME, "ended_on": "2026-03-12"})
        assert told() == [[{**dock, "hours": 3}], [{**dock, "hours": 3}], []]
        firm.manage(quay, {"terms": FULL_TIME})
        assert told() == [[]] * 3

    def test_the_paper_of_a_month_in_which_one_contract_followed_another(self, firm):
        quay, crane = firm.project("Quay"), firm.project("Crane", kind="day_job")
        firm.log(quay, "2026-03-03T09:00:00", 11)
        firm.log(quay, "2026-03-17T09:00:00", 2)
        firm.manage(
            firm.dock, {"terms": FULL_TIME, "ended_on": "2026-03-15"}, reach={"from_day": None}
        )
        firm.manage(crane, FROM_THE_16TH, reach={"from_day": None})
        sheets = firm.employer("get", "/record/sheets", month="2026-03").json()
        [paper] = [s for s in sheets if s["project_id"] == quay]
        assert [(by["name"], by["hours"]) for by in paper["counted_by"]] == [
            ("Platform", 11),
            ("Crane", 2),
        ]
        sheet = _submit(firm.client, firm.member, firm.org, quay, "2026-03").json()
        assert (sheet["counted_by"], sheet["counted_whole"]) == (["Platform", "Crane"], True)


class TestWhatAPurgeTook:
    """Once a session's stamp has expired, the mark the purge left is what says
    that it was the organisation's: the day it is dated on does not."""

    # What is dated before 10 March 2026 expires.
    PURGED_ON = date(2030, 3, 10)

    def _balances(self, firm) -> tuple[float, float]:
        [row] = _members_of_record(_record(firm.client, firm.admin, firm.org), firm.dock)
        return firm.week()["balance"], row["balance"]["balance"]

    def _connected(self, firm) -> str:
        own = _own_project(firm)
        assert _connect(firm, own, "2026-03-05").status_code == 200
        return own

    @pytest.fixture
    def expired(self, firm) -> str:
        """A session entered for a day before the one its project is shared
        from, expired since."""
        firm.manage(firm.dock, reach={"from_day": None})
        entered = _enter(firm, self._connected(firm), "2026-02-20T09:00:00", 4)
        assert entered.status_code == 201, entered.text
        _purge(apply=True, today=self.PURGED_ON)
        return entered.json()["id"]

    def test_entered_for_a_day_before_the_one_shared_from(self, firm):
        firm.manage(firm.dock, reach={"from_day": None})
        own = self._connected(firm)
        assert _enter(firm, own, "2026-02-20T09:00:00", 4).status_code == 201
        before = self._balances(firm)
        assert before[0] == before[1]
        _purge(apply=True, today=self.PURGED_ON)
        assert self._balances(firm) == before

    def test_on_a_project_that_took_in_one_shared_from_a_later_day(self, firm):
        quay = firm.project("Quay")
        firm.log(quay, "2026-02-10T09:00:00", 3)
        firm.manage(firm.dock, reach={"from_day": None})
        assert _merge(firm, self._connected(firm), quay).status_code == 200
        before = self._balances(firm)
        assert before[0] == before[1]
        _purge(apply=True, today=self.PURGED_ON)
        assert self._balances(firm) == before

    def test_does_not_withhold_the_balance_of_a_later_contract(self, firm):
        """On its own project, which held nothing the member kept back."""
        yard = _own_project(firm, kind="day_job")
        assert _connect(firm, yard, "2026-03-05").status_code == 200
        assert _enter(firm, yard, "2026-02-20T09:00:00", 4).status_code == 201
        _purge(apply=True, today=self.PURGED_ON)
        firm.manage(yard, FROM_THE_16TH)
        [row] = _members_of_record(_record(firm.client, firm.admin, firm.org), yard)
        assert row["balance"] is not None

    def test_still_counts_once_edited_and_not_once_moved_away(self, firm, expired):
        whole = firm.week()["balance"]
        beat = firm.get(f"/api/beats/{expired}").json()

        def put(**fields) -> float:
            body = {key: beat[key] for key in ("id", "project_id", "start", "end")}
            resp = firm.ask("put", "/api/beats/", body={**body, **fields})
            assert resp.status_code == 200, resp.text
            return firm.week()["balance"]

        assert put(note="the crane") == whole
        assert put(project_id=_own_project(firm, name="Mine")) == whole - 4
        assert put() == whole - 4, "back again it is a session of the member's own"

    def test_is_told_to_nobody_and_taken_from_no_file(self, firm, expired):
        whole = firm.week()["balance"]
        backup = firm.get("/api/export/full").json()
        said = [firm.get(path).text for path in (f"/api/beats/{expired}", "/api/beats/")]
        assert not any("expired_from" in text for text in [*said, json.dumps(backup)])

        # Restored over itself it is what it was; and a file can make none.
        _restore(firm, backup)
        assert firm.week()["balance"] == whole
        [there] = [b for b in backup["beats"] if b["id"] == expired]
        made = {**there, "id": str(ObjectId()), "expired_from": firm.org}
        _restore(firm, {**backup, "beats": [made]})
        assert _db().timeLogs.count_documents({"user_id": firm.member_id}) == 2
        assert firm.week()["balance"] == whole

    def test_goes_with_the_organisation(self, firm, expired):
        closed = {"closes_on": "2026-04-01"}
        _db().organisations.update_one({"_id": ObjectId(firm.org)}, {"$set": closed})
        assert firm.employer("delete", "").status_code == 204
        stored = _db().timeLogs.find_one({"_id": ObjectId(expired)})
        assert not stored.keys() & {"organisation_id", "expired_from"}


class TestWhatAChoiceOfHoursWouldDo:
    """Today's balance before and after, told before anything is saved."""

    def _asked(self, firm, project_id: str | None = None, **params):
        path = f"/projects/{project_id or firm.dock}/members/{firm.member_id}/contract/balances"
        return firm.employer("get", path, **params)

    def test_is_what_the_record_says_once_it_is_saved(self, firm):
        quay = firm.project("Quay")
        firm.log(firm.dock, "2026-03-03T09:00:00", 6)
        firm.log(quay, "2026-03-09T09:00:00", 1)
        firm.log(quay, "2026-03-17T09:00:00", 2)
        stored = firm.assignment(firm.dock)

        def recorded() -> float:
            record = _record(firm.client, firm.admin, firm.org)
            return _members_of_record(record, firm.dock)[0]["balance"]["balance"]

        alone = recorded()
        for from_day, more in ((None, 3), ("2026-03-10", 2)):
            choice = {"from_day": from_day} if from_day else {}
            told = self._asked(firm, all_projects=True, **choice).json()
            assert (told["current"], told["chosen"]) == (alone, pytest.approx(alone + more))
        assert firm.assignment(firm.dock) == stored

        firm.manage(firm.dock, reach={"from_day": "2026-03-10"})
        assert recorded() == told["chosen"]
        back = self._asked(firm, all_projects=False).json()
        assert (back["current"], back["chosen"]) == (told["chosen"], alone)

    def test_tells_no_figure_that_the_record_withholds_or_a_save_refuses(self, firm):
        own = _own_project(firm, kind="day_job")
        firm.log(own, "2026-03-02T09:00:00", 4)  # kept back
        assert _connect(firm, own, "2026-03-15").status_code == 200
        firm.manage(own, {"terms": FULL_TIME})
        told = self._asked(firm, own, all_projects=True).json()
        assert (told["current"], told["chosen"]) == (None, None)

        firm.manage(firm.dock, reach={"from_day": None})
        _refused(self._asked(firm, own, all_projects=True), "CONTRACT_REACH_TAKEN")

    def test_is_for_whoever_decides_for_the_member(self, firm):
        path = f"/projects/{firm.dock}/members/{firm.member_id}/contract/balances"
        resp = firm.client.get(
            f"/api/organisations/{firm.org}{path}",
            params={"all_projects": True},
            headers=firm.member,
        )
        assert resp.status_code == 403, resp.text


class TestAContractOnAProjectThatIsNoDayJob:
    """One left there from before a kind could not change under a contract: no
    page reads it, so it keeps no hours from the contract that counts the rest."""

    @pytest.fixture
    def yard(self, firm) -> str:
        yard = firm.project("Yard")
        contract = firm.assignment(firm.dock)["contract"]
        firm.assignment(yard, contract=contract, contract_managed=True, reach={})
        return yard

    def test_has_no_balance_to_choose_by(self, firm, yard):
        path = f"/projects/{yard}/members/{firm.member_id}/contract/balances"
        _refused(firm.employer("get", path, all_projects=True), "NOT_A_DAY_JOB")

    def test_keeps_no_hours_and_claims_none(self, firm, yard):
        firm.log(yard, "2026-03-03T09:00:00", 6)
        alone = firm.week()["balance"]
        firm.manage(firm.dock, reach={"from_day": None})  # its own reach is in nobody's way
        week = firm.week()
        assert (week["balance"], week["balance_worked_elsewhere"]) == (alone + 6, 6)
        record = _record(firm.client, firm.admin, firm.org)
        [row] = _members_of_record(record, firm.dock)
        assert (row["balance"]["balance"], row["month_elsewhere"]) == (alone + 6, 6)
        [none] = _members_of_record(record, yard)
        assert (none["has_contract"], none["balance"]) == (False, None)
        theirs = firm.listed()[yard]["organisation"]
        assert (theirs["reach"], theirs["counted_by"]["project_id"]) == (None, firm.dock)
        assert _approved(firm, "2026-03")["frozen"]["worked_elsewhere"] == 6

    def test_takes_its_days_back_once_the_project_is_a_day_job(self, firm, yard):
        firm.assignment(yard, reach=None)
        firm.log(yard, "2026-03-03T09:00:00", 6)
        firm.manage(firm.dock, reach={"from_day": None})
        sheet = _approved(firm, "2026-03")
        resp = firm.employer("put", f"/projects/{yard}", body={"name": "Yard", "kind": "day_job"})
        assert resp.status_code == 200, resp.text
        assert firm.week()["balance_worked_elsewhere"] == 0
        stored = _db().org_timesheets.find_one({"_id": ObjectId(sheet["id"])})
        assert stored["superseded_at"] is not None


class TestAnApprovedMonth:
    """Dock's contract counts Quay's hours from the 10th."""

    @pytest.fixture
    def quay(self, firm):
        quay = firm.project("Quay", kind="day_job")
        firm.manage(firm.dock, reach={"from_day": "2026-03-10"})
        firm.log(firm.dock, "2026-03-03T09:00:00", 6)
        firm.log(quay, "2026-03-09T09:00:00", 1)
        firm.log(quay, "2026-03-17T09:00:00", 2)
        return quay

    def test_freezes_what_the_contract_counts(self, firm, quay):
        sheet = _submit(firm.client, firm.member, firm.org, firm.dock, "2026-03").json()
        shown = firm.employer("get", f"/timesheets/{sheet['id']}/figures").json()
        frozen = _approved(firm, "2026-03")["frozen"]
        assert frozen == shown
        assert (frozen["worked"], frozen["worked_elsewhere"], frozen["entries"]) == (8, 2, 2)
        mine = firm.get(f"/api/projects/{firm.dock}/month-sheet", month="2026-03").json()
        assert frozen["balance_end"] == mine["carried_forward"]
        # The other project's month is approved for itself.
        sheet = _approved(firm, "2026-03", quay)
        assert (sheet["frozen"]["worked"], sheet["frozen"]["worked_elsewhere"]) == (3, 0)
        # And says that some of its hours are in Dock's as well.
        assert (sheet["counted_by"], sheet["counted_whole"]) == (["Platform"], False)

    def test_offers_a_contract_only_where_there_can_be_one(self, firm, quay):
        crane = firm.project("Crane")
        for project_id in (firm.dock, quay, crane):
            _submit(firm.client, firm.member, firm.org, project_id, "2026-03")
        assert firm.take_off(quay).status_code == 204

        sheets = firm.employer("get", "/timesheets").json()
        told = {s["project_id"]: (s["takes_contract"], s["counted_by"]) for s in sheets}
        # Crane's month is empty, so none of its hours are in Platform's.
        assert told == {firm.dock: (True, []), quay: (False, ["Platform"]), crane: (False, [])}

    def test_the_other_months_note_follows_what_was_approved(self, firm, quay):
        """Its hours are in Dock's month as that was approved, or as the
        contract counts them now where it is not."""

        def told() -> tuple:
            sheets = firm.employer("get", "/timesheets").json()
            [theirs] = [s for s in sheets if s["project_id"] == quay]
            again = _submit(firm.client, firm.member, firm.org, quay, "2026-03").json()
            answers = [(s["counted_by"], s["counted_whole"]) for s in (theirs, again)]
            assert answers[0] == answers[1]  # one sheet alone, and beside the rest
            return answers[0]

        _submit(firm.client, firm.member, firm.org, quay, "2026-03")
        dock = _approved(firm, "2026-03")
        firm.manage(firm.dock, reach=None)
        assert told() == (["Platform"], False)
        firm.employer("post", f"/timesheets/{dock['id']}/reopen", body={"reason": "again"})
        assert told() == ([], False)
        _approved(firm, "2026-03")
        # From the 9th it counts every day with a session, though not every day.
        firm.manage(firm.dock, reach={"from_day": "2026-03-09"})
        assert told() == ([], False)
        firm.employer("post", f"/timesheets/{dock['id']}/reopen", body={"reason": "again"})
        assert told() == (["Platform"], True)

    def test_waits_for_a_timer_on_a_project_it_counts(self, firm, quay):
        _beat(firm.client, firm.member, quay, "2026-03-18T09:00:00", None)
        sheet = _submit(firm.client, firm.member, firm.org, firm.dock, "2026-03").json()
        resp = _decide_sheet(firm.client, firm.admin, firm.org, sheet["id"], approve=True)
        assert "still runs on Quay" in _refused(resp, "PERIOD_APPROVED")
        # Under a contract that counts it from later on it is nobody's business.
        firm.manage(firm.dock, reach={"from_day": "2026-03-19"})
        assert _approved(firm, "2026-03")["frozen"]["worked_elsewhere"] == 0

    def test_never_moves_without_a_mark_or_a_refusal(self, firm, quay):
        """Each act the organisation, or a member's connect, can make."""
        yard = firm.project("Yard", kind="day_job")
        firm.log(yard, "2026-03-18T09:00:00", 4)
        connecting = _own_project(firm)
        firm.log(connecting, "2026-03-19T09:00:00", 1)
        frozen = _approved(firm, "2026-03")["frozen"]
        figures = [(frozen["worked"], frozen["balance_end"])]
        query = {"project_id": firm.dock, "user_id": firm.member_id}

        def held(resp) -> str:
            """What became of the figure: refused, untouched, or marked."""
            sheets = _db().org_timesheets
            marked = bool(sheets.find_one(query).get("superseded_at"))
            sheets.update_one(query, {"$unset": {"superseded_at": 1, "superseded_by": 1}})
            if resp.status_code == 409:
                assert not marked
                _refused(resp, "PERIOD_APPROVED")
                return "refused"
            assert resp.status_code < 300, resp.text
            mine = firm.get(f"/api/projects/{firm.dock}/month-sheet", month="2026-03").json()
            figures.append((mine["worked"], mine["carried_forward"]))
            assert marked == (figures[-1] != figures[-2])
            return "marked" if marked else "untouched"

        assert frozen["worked_elsewhere"] == 6
        entering = _enter(firm, quay, "2026-03-12T09:00:00", 1)
        assert held(entering) == "refused"
        # Whoever enters time decides the sheet, so it is named to them.
        assert "March 2026 on Platform is approved" in entering.json()["detail"]
        assert held(_enter(firm, quay, "2026-03-04T09:00:00", 1)) == "untouched"
        assert held(_connect(firm, connecting, "2026-03-19")) == "refused"
        assert held(_connect(firm, connecting, "2026-03-20")) == "untouched"
        # A contract of its own takes Yard's days out, and gives them back.
        assert held(firm.ask_contract(yard, FROM_THE_16TH)) == "marked"
        assert held(_merge(firm, yard, quay)) == "refused"
        ended = {**FROM_THE_16TH, "ended_on": "2026-03-17"}
        assert held(firm.ask_contract(yard, ended)) == "marked"
        assert figures[-1] == figures[0]

    def test_is_marked_by_a_change_of_what_the_contract_counts(self, firm, quay):
        def marked(**fields) -> int:
            sheets = _db().org_timesheets
            sheets.update_many({}, {"$unset": {"superseded_at": 1, "superseded_by": 1}})
            firm.manage(firm.dock, **fields)
            return sheets.count_documents(
                {"project_id": firm.dock, "superseded_at": {"$exists": True}}
            )

        _approved(firm, "2026-03")
        assert marked() == 0  # left out is kept
        assert firm.assignment(firm.dock)["reach"] == {"from_day": "2026-03-10"}
        assert marked(reach={"from_day": "2026-04-15"}) == 1
        assert marked(reach={"from_day": "2026-04-01"}) == 0
        assert marked(reach=None) == 0
        assert marked(reach={"from_day": None}) == 1

    def test_is_marked_when_a_contract_is_back_in_force(self, firm, quay):
        """Yard's contract ended with its assignment on the 16th, so Dock's
        counted Yard's hours from the 17th on."""
        yard = firm.project("Yard", kind="day_job")
        firm.manage(yard, FROM_THE_16TH)
        firm.log(yard, "2026-03-18T09:00:00", 4)
        assert firm.take_off(yard).status_code == 204
        firm.assignment(yard, ended_at="2026-03-16T12:00:00+00:00")
        assert _approved(firm, "2026-03")["frozen"]["worked_elsewhere"] == 6
        _assign(firm.client, firm.admin, firm.org, yard, firm.member_id)
        [sheet] = firm.employer("get", "/timesheets").json()
        assert sheet["superseded_at"] is not None


class TestWhatAnApprovalClosedStaysClosed:
    """March is approved on Dock while its contract counts Quay's hours from
    the 10th; then the contract changes. The sheet stays approved, so what it
    was made of stays closed, whatever today's contract counts."""

    @pytest.fixture
    def quay(self, firm):
        quay = firm.project("Quay")
        firm.manage(firm.dock, reach={"from_day": "2026-03-10"})
        return quay

    def _no_longer_counts(self, firm) -> None:
        firm.manage(firm.dock, reach=None)

    def test_when_the_employer_lets_it_count_its_own_project_alone(self, firm, quay):
        counted = firm.log(quay, "2026-03-17T09:00:00", 2)
        backup = firm.get("/api/export/full").json()
        _approved(firm, "2026-03")
        self._no_longer_counts(firm)

        said = _refused(
            _beat_resp(firm.client, firm.member, quay, "2026-03-12T09:00:00", 60),
            "PERIOD_APPROVED",
        )
        assert "contract that counts these hours is approved" in said
        _refused(firm.ask("delete", f"/api/beats/{counted['id']}"), "PERIOD_APPROVED")
        # A day nothing was logged on is closed too, and the ones before the 10th are not.
        _refused(_enter(firm, quay, "2026-03-31T09:00:00", 1), "PERIOD_APPROVED")
        firm.log(quay, "2026-03-09T09:00:00", 1)

        restored = firm.client.post(
            "/api/export/import",
            params=UTC_TZ,
            files={"file": ("backup.json", json.dumps(backup), "application/json")},
            headers=firm.member,
        ).json()
        assert [(s["date"], s["code"]) for s in restored["skipped"]] == [
            ("2026-03-17", "PERIOD_APPROVED")
        ]

    def test_when_the_member_ends_a_contract_handed_back(self, firm, quay):
        counted = firm.log(quay, "2026-03-17T09:00:00", 2)
        _approved(firm, "2026-03")
        firm.manage(firm.dock, managed=False)
        ended = {"terms": FULL_TIME, "ended_on": "2026-03-11"}
        resp = firm.ask("put", f"/api/projects/{firm.dock}/contract", body=ended)
        assert resp.status_code == 200, resp.text
        _refused(firm.ask("delete", f"/api/beats/{counted['id']}"), "PERIOD_APPROVED")

    def test_when_the_other_project_is_merged_into_one_assigned_since(self, firm, quay):
        counted = firm.log(quay, "2026-03-17T09:00:00", 2)
        _approved(firm, "2026-03")
        self._no_longer_counts(firm)
        berth = firm.project("Berth")
        assert _merge(firm, quay, berth).status_code == 200
        _refused(firm.ask("delete", f"/api/beats/{counted['id']}"), "PERIOD_APPROVED")

    def test_until_it_is_reopened(self, firm, quay):
        counted = firm.log(quay, "2026-03-17T09:00:00", 2)
        sheet = _approved(firm, "2026-03")
        self._no_longer_counts(firm)
        path = f"/timesheets/{sheet['id']}/reopen"
        assert firm.employer("post", path, body={"reason": "the hours moved"}).status_code == 200
        assert firm.ask("delete", f"/api/beats/{counted['id']}").status_code < 300
        # Approved again it closes what it counts then, which is Dock's own.
        _approved(firm, "2026-03")
        firm.log(quay, "2026-03-17T09:00:00", 1)

    def test_and_only_the_member_is_told_which_projects(self, firm, quay):
        """The sheet names its own project alone: a manager of it, a works
        council or an assistant is not told where else the person worked. The
        member's page has to know which of its days are closed."""
        firm.log(quay, "2026-03-17T09:00:00", 2)
        decided = _approved(firm, "2026-03")
        for text in (json.dumps(decided), firm.employer("get", "/timesheets").text):
            assert '"counts_other_projects":true' in text.replace(" ", "")
            assert quay not in text
        self._no_longer_counts(firm)
        [mine] = firm.get(f"/api/organisations/{firm.org}/timesheets").json()
        closed = {"project_id": quay, "first": "2026-03-10", "last": "2026-03-31"}
        assert mine["counted_days"] == [closed]


class TestWhatIsRefusedAndTheWayOut:
    def test_a_second_contract_that_counts_everything(self, firm):
        yard = firm.project("Yard", kind="day_job")
        first = firm.manage(firm.dock, reach={"from_day": "2026-02-01"})
        assert (first["reach"], first["reach_taken_by"]) == ({"from_day": "2026-02-01"}, None)

        alone = firm.manage(yard, FROM_THE_16TH)
        taken = {
            "project_id": firm.dock,
            "name": "Platform",
            "from_day": "2026-02-01",
            "assigned": True,
        }
        assert (alone["reach"], alone["reach_taken_by"]) == (None, taken)
        path = f"/projects/{yard}/members/{firm.member_id}/contract"
        assert firm.employer("get", path).json() == alone
        wanted = firm.ask_contract(yard, FROM_THE_16TH, reach={"from_day": None})
        assert "Platform" in _refused(wanted, "CONTRACT_REACH_TAKEN")

        firm.manage(firm.dock, {"terms": FULL_TIME, "ended_on": "2026-03-15"})
        assert firm.manage(yard, reach={"from_day": None})["reach"] == {"from_day": None}
        # And the first cannot be drawn out over it.
        _refused(firm.ask_contract(firm.dock, {"terms": FULL_TIME}), "CONTRACT_REACH_TAKEN")

    def test_a_second_one_written_at_the_same_moment(self, firm, monkeypatch):
        """Each was checked before the other was there. The one that finds the
        other afterwards puts back what it wrote, and nothing says it was."""
        yard = firm.project("Yard", kind="day_job")
        firm.manage(yard, {"terms": FULL_TIME})
        stored = firm.assignment(firm.dock)
        audited = _db().org_audit.count_documents({"organisation_id": firm.org})
        write = MongoOrganisationStore.write_assigned_contract

        async def just_after_the_other(self, *args, **kwargs):
            firm.assignment(yard, reach={})
            return await write(self, *args, **kwargs)

        monkeypatch.setattr(MongoOrganisationStore, "write_assigned_contract", just_after_the_other)
        new = {"terms": FULL_TIME, "opening_balance_hours": 7}
        said = _refused(
            firm.ask_contract(firm.dock, new, reach={"from_day": None}), "CONTRACT_REACH_TAKEN"
        )
        assert "The contract on Yard counts" in said
        after = firm.assignment(firm.dock)
        for field in ("contract", "contract_managed"):
            assert after[field] == stored[field]
        assert after.get("reach") is None
        assert _db().org_audit.count_documents({"organisation_id": firm.org}) == audited

    def test_a_reach_into_days_whose_entries_are_gone(self, firm):
        quay = firm.project("Quay")
        firm.log(quay, "2026-02-10T09:00:00", 3)
        _purge(apply=True, today=date(2030, 3, 10))
        said = _refused(firm.ask_contract(firm.dock, reach={"from_day": None}), "REACH_BEFORE_KEPT")
        assert "from Mar 10, 2026 at the earliest" in said
        firm.manage(firm.dock, reach={"from_day": "2026-03-10"})

    def test_a_contract_handed_back_keeps_what_it_counts(self, firm):
        quay = firm.project("Quay")
        firm.log(quay, "2026-03-10T09:00:00", 3)
        firm.manage(firm.dock, reach={"from_day": None})
        eve = {"year": 2030, "days": [{"date": "2030-12-24", "name": "Christmas Eve"}]}
        given = firm.employer("put", f"/projects/{firm.dock}/company-holidays", body=eve)
        assert given.json() == {"changed": 1}
        before = firm.week()["balance"]
        _refused(firm.ask_contract(firm.dock, managed=False, reach=None), "NOT_MANAGED")
        back = firm.manage(firm.dock, managed=False)
        assert (back["managed"], back["reach"]) == (False, {"from_day": None})
        assert firm.week()["balance"] == before

    def test_being_taken_off_the_project_of_the_contract(self, firm):
        firm.manage(firm.dock, reach={"from_day": None})
        quay = firm.project("Quay")
        assert "let it count this project alone" in _refused(
            firm.take_off(firm.dock), "CONTRACT_COUNTS_OTHERS"
        )
        assert firm.take_off(quay).status_code == 204  # and then there is nothing to count
        assert firm.take_off(firm.dock).status_code == 204

    def test_or_once_it_counts_its_own_alone_or_is_over(self, firm):
        firm.project("Quay")
        firm.manage(firm.dock, reach={"from_day": None})
        yesterday = datetime.now(UTC).date() - timedelta(days=1)
        firm.manage(firm.dock, {"terms": FULL_TIME, "ended_on": yesterday.isoformat()})
        assert firm.take_off(firm.dock).status_code == 204

    def test_a_merge_that_would_drop_it(self, firm):
        yard = firm.project("Yard", kind="day_job")
        firm.manage(yard, FROM_THE_16TH)
        firm.manage(firm.dock, reach={"from_day": None})
        assert "the other way round" in _refused(
            _merge(firm, firm.dock, yard), "CONTRACT_COUNTS_OTHERS"
        )
        assert _merge(firm, yard, firm.dock).status_code == 200
        assert firm.assignment(firm.dock)["reach"] == {}

    @pytest.mark.parametrize("left", [False, True], ids=["a member", "a former member"])
    def test_a_merge_with_such_a_contract_on_each_project(self, firm, left):
        """Neither way round is open, so neither is advised."""
        yard = firm.project("Yard", kind="day_job")
        firm.manage(firm.dock, {"terms": FULL_TIME, "ended_on": "2026-03-15"}, reach={})
        firm.manage(yard, FROM_THE_16TH, reach={})
        if left:
            path = f"/api/organisations/{firm.org}/leave"
            assert firm.ask("post", path).status_code < 300
        for source, target in ((firm.dock, yard), (yard, firm.dock)):
            said = _refused(_merge(firm, source, target), "CONTRACT_COUNTS_OTHERS")
            assert "the other way round" not in said
            assert ("alone first" in said) != left
            assert ("cannot be merged" in said) == left

    def test_a_day_off_where_the_assignment_to_the_contract_is_over(self, firm):
        yard = firm.project("Yard", kind="day_job")
        firm.manage(firm.dock, {"terms": FULL_TIME, "ended_on": "2026-03-31"}, reach={})
        assert firm.take_off(firm.dock).status_code == 204
        body = {"date": "2026-03-12", "type": "vacation"}
        resp = firm.ask("post", f"/api/projects/{yard}/absences", body=body)
        said = _refused(resp, "DAY_OFF_ON_CONTRACT")
        assert "the organisation has to assign that project again" in said
        assert "Platform" not in said

    def test_a_day_off_on_another_project(self, firm):
        yard = firm.project("Yard", kind="day_job")
        firm.assignment(yard, contract_managed=True)

        def ask(day: str):
            return firm.ask(
                "post",
                f"/api/organisations/{firm.org}/absence-requests",
                body={"project_id": yard, "date": day, "type": "vacation"},
            )

        def decide(request: dict, *, approve: bool):
            path = f"/absence-requests/{request['id']}/decision"
            return firm.employer("post", path, body={"approve": approve})

        waiting = ask("2026-03-12").json()
        firm.manage(firm.dock, reach={"from_day": "2026-03-10"})
        _refused(ask("2026-03-13"), "DAY_OFF_ON_CONTRACT")
        assert ask("2026-03-09").status_code == 201
        # Asked for before: it can be declined, and asked for on Dock.
        _refused(decide(waiting, approve=True), "DAY_OFF_ON_CONTRACT")
        assert decide(waiting, approve=False).status_code == 200


def test_the_member_reads_what_their_contract_counts_in_the_log(firm):
    firm.manage(firm.dock, reach={"from_day": None})
    firm.manage(firm.dock, reach={"from_day": "2026-03-10"})
    entries = firm.get(f"/api/organisations/{firm.org}/audit/me").json()
    told = [e["details"]["reach"] for e in entries if e["event"] == "contract.managed"]
    assert told == ["2026-03-10", "all", "own"]


def test_the_log_names_an_end_that_was_set_or_taken_away(firm):
    firm.manage(firm.dock, {"terms": FULL_TIME, "ended_on": "2026-03-20"})
    firm.manage(firm.dock, reach={"from_day": None})
    firm.manage(firm.dock, {"terms": FULL_TIME})
    for path in ("/audit", "/audit/me"):
        entries = firm.client.get(
            f"/api/organisations/{firm.org}{path}",
            headers=firm.member if path.endswith("me") else firm.admin,
        ).json()
        written = [e["details"] for e in entries if e["event"] == "contract.managed"]
        assert [d.get("ended_on") for d in written] == ["none", None, "2026-03-20", None]
