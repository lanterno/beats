"""What Pete, an assistant, an API key and the Insights page say of an employer's
contract that counts the hours on all of the organisation's projects
(docs/organisations.md, decision 39).

Somebody with 20 hours on Dock and 20 on Quay under Dock's 40 has met the week,
and nothing may call them behind; and no reader may say that they worked 40
hours on Dock, or 60 in all. The wall round a token or a key that was not given
Quay is `test_api_mcp_reach.py`'s and `test_api_public.py`'s.
"""

import json
from datetime import UTC, date, datetime, timedelta

import pytest

from beats.api.routers import coach as coach_router
from beats.coach.context import build_user_context
from beats.coach.reads.approvals import UNTOLD
from beats.coach.repos import build_repos
from beats.domain.intelligence import health, patterns, scoring
from mcp_helpers import _bearer, _call, _data, _mint, _text
from organisation_helpers import FULL_TIME, Firm, _decide_sheet, _purge, _submit

THURSDAY = datetime(2026, 3, 12, 12, tzinfo=UTC)
FRIDAY = THURSDAY + timedelta(days=1)


@pytest.fixture
def firm(client, auth_headers):
    return Firm(client, auth_headers)


@pytest.fixture
def quay(firm) -> str:
    quay = firm.project("Quay")
    firm.reach()
    return quay


def _this_monday() -> date:
    today = datetime.now(UTC).date()
    return today - timedelta(days=today.weekday())


def _row(rows: list[dict], project_id: str) -> dict:
    return next(row for row in rows if row["project_id"] == project_id)


class TestTheWeekSoFar:
    """20 hours on each project this week, a week that no day of has to be over
    for."""

    @pytest.fixture(autouse=True)
    def _worked(self, firm, quay):
        for project in (firm.dock, quay):
            firm.log(project, f"{_this_monday()}T00:00:00", 20)

    def test_an_assistant_is_told_the_contract_is_met_and_whose_the_hours_are(self, firm, quay):
        assistant = _bearer(_mint(firm.client, firm.member)["token"])
        told = _call(firm.client, assistant, "get_week")
        week = _data(told)
        dock, other = (_row(week["projects"], project) for project in (firm.dock, quay))
        assert (dock["worked_hours"], dock["counted_from_other_projects_hours"]) == (20, 20)
        assert (dock["goal_hours"], dock["left_hours"], dock["goal_met"]) == (40, 0, True)
        assert (other["worked_hours"], other["counted_from_other_projects_hours"]) == (20, 0)
        (contract,) = week["contracts"]
        assert contract["worked_this_week_hours"] == 40
        assert contract["counted_from_other_projects_hours"] == 20
        assert contract["left_this_week_hours"] == 0
        assert (
            "- Platform: 20h, and 20h on the organisation's other projects that its contract "
            "counts, of 40h expected by the contract, met"
        ) in _text(told)
        assert (
            "40.0 h worked (20.0 h of it on the organisation's other projects), week met"
        ) in _text(told)

        ledger = _data(
            _call(firm.client, assistant, "get_ledger", {"project_name": firm.dock, "weeks": 1})
        )
        (row,) = ledger["weeks"]
        assert (row["worked_hours"], row["counted_from_other_projects_hours"]) == (20, 20)
        today = ledger["balance_today"]
        assert (today["worked_hours"], today["counted_from_other_projects_hours"]) == (40, 20)
        assert today["balance"]["hours"] == firm.week()["balance"]

        listed = _data(_call(firm.client, assistant, "get_projects"))["projects"]
        assert _row(listed, firm.dock)["contract_counts_other_projects"] is True
        assert _row(listed, quay)["contract_counts_other_projects"] is False

    def test_so_is_a_key(self, firm, quay):
        body = {"name": "Sheet", "tz": "UTC"}
        key = firm.client.post("/api/account/api-keys", json=body, headers=firm.member).json()
        bearer = {"Authorization": f"Bearer {key['key']}"}

        def read(path: str) -> dict:
            resp = firm.client.get(f"/api/v1/{path}", headers=bearer)
            assert resp.status_code == 200, resp.text
            return resp.json()

        week = read("week")["projects"]
        dock = _row(week, firm.dock)
        assert (dock["worked_hours"], dock["counted_from_other_projects_hours"]) == (20, 20)
        assert (dock["left_hours"], dock["goal_met"]) == (0, True)
        assert sum(row["worked_hours"] for row in week) == 40
        weeks = read(f"projects/{firm.dock}/weeks")
        assert weeks["weeks"][0]["counted_from_other_projects_hours"] == 20
        assert weeks["balance_today"]["counted_from_other_projects_hours"] == 20
        assert weeks["balance_today"]["hours"] == dock["balance_hours"] == firm.week()["balance"]
        projects = {row["id"]: row for row in read("projects")["projects"]}
        assert projects[firm.dock]["contract_counts_other_projects"] is True

    def test_pete_knows_what_the_goal_counts_and_scores_it_met(self, firm):
        async def told() -> str:
            return await build_user_context(firm.member_id, await build_repos(firm.member_id))

        said = firm.client.portal.call(told)
        assert (
            "  Platform: 40h/week (contract, full-time, counting the hours on all of the "
            "organisation's projects)"
        ) in said
        assert "goals=25" in said  # of 25
        # Where the hours were worked is said as before.
        assert "  Platform: 20.0h\n  Quay: 20.0h" in said


class TestWhoIsBehind:
    """Thursday the 12th of March, by the clock of whoever says so."""

    @pytest.fixture(autouse=True)
    def _pinned(self, monkeypatch):
        self.now = THURSDAY
        test = self

        class _At(datetime):
            @classmethod
            def now(cls, tz=None):
                return test.now.astimezone(tz)

        for module in (health, patterns, scoring):
            monkeypatch.setattr(module, "datetime", _At)
        monkeypatch.setattr(coach_router, "nudge_clock", lambda: self.now)

    def _says(self, firm, method: str, path: str, **params):
        resp = firm.ask(method, f"/api/{path}", **params)
        assert resp.status_code == 200, resp.text
        return resp.json()

    def _cards(self, firm, kind: str) -> dict[str, str]:
        found = self._says(firm, "post", "intelligence/patterns/refresh")["insights"]
        return {card["data"]["project_id"]: card["body"] for card in found if card["type"] == kind}

    def test_the_score_has_the_goal_met(self, firm, quay):
        for project in (firm.dock, quay):
            for day in (9, 10):
                firm.log(project, f"2026-03-{day:02}T09:00:00", 10)
        assert self._says(firm, "get", "intelligence/score")["components"]["goals"] == 25
        firm.assignment(firm.dock, reach=None)
        assert self._says(firm, "get", "intelligence/score")["components"]["goals"] == 12

    def test_the_pace_is_the_contracts(self, firm, quay):
        self.now = FRIDAY
        firm.log(firm.dock, "2026-03-09T09:00:00", 5)
        firm.log(quay, "2026-03-10T09:00:00", 7)
        (said,) = self._cards(firm, "goal_pacing").values()
        assert said == (
            "You need 28.0h more this week under your contract on Platform — 3 days left."
        )
        for project in (firm.dock, quay):
            firm.log(project, "2026-03-11T00:00:00", 14)
        assert self._cards(firm, "goal_pacing") == {}

    def test_a_contract_worked_elsewhere_is_not_stale(self, firm, quay):
        firm.log(firm.dock, "2026-02-16T09:00:00", 8)
        assert self._cards(firm, "stale_project") == {
            firm.dock: "You haven't tracked any time that your contract on Platform counts in 24 "
            "days, but it still expects 40.0h this week."
        }
        for day in (3, 10):
            firm.log(quay, f"2026-03-{day:02}T09:00:00", 8)
        assert self._cards(firm, "stale_project") == {}

        rail = _row(self._says(firm, "get", "intelligence/project-health"), firm.dock)
        assert (rail["days_since_last"], rail["alert"]) == (2, None)
        assert rail["weekly_goal_trend"][-1] == 8
        # How long a session on Dock lasts is Dock's own.
        assert rail["avg_session_length_trend"][-1] == 0

    def test_the_days_suggestion_asks_for_what_is_left(self, firm, quay):
        for project in (firm.dock, quay):
            firm.log(project, "2026-03-05T09:00:00", 4)
            firm.log(project, "2026-03-09T00:00:00", 15)

        def why() -> dict[str, str]:
            rows = self._says(firm, "get", "intelligence/suggestions", date="2026-03-12")
            return {row["project_id"]: row["reasoning"] for row in rows}

        assert why()[firm.dock] == "You need 10.0h more this week under your contract"
        firm.log(quay, "2026-03-10T09:00:00", 10)
        assert "You need" not in why()[firm.dock]

    def test_a_nudge_is_about_the_contract_and_not_the_project(self, firm, quay):
        def nudges() -> dict[str, str]:
            return {
                nudge["kind"]: nudge["body"]
                for nudge in self._says(firm, "get", "coach/nudges")
                if nudge["kind"].startswith("goal")
            }

        firm.log(firm.dock, "2026-03-09T00:00:00", 4)
        firm.log(quay, "2026-03-09T09:00:00", 4)
        assert nudges()["goal_slipping"].startswith(
            "I make it 8h under your contract on Platform so far this week."
        )
        firm.log(firm.dock, "2026-03-10T00:00:00", 16)
        firm.log(quay, "2026-03-10T00:00:00", 16)
        (met,) = nudges().values()
        assert met.startswith(
            "40h under your contract on Platform this week, and the goal was 40h."
        )


class TestApprovals:
    """What an approved month says to whom is settled by what it holds, as it
    was approved, and not by what the contract counts today."""

    FIGURES = (
        "approved_worked_hours",
        "approved_counted_from_other_projects_hours",
        "approved_expected_hours",
    )

    def _approve(self, firm, month: str = "2026-03") -> str:
        sheet = _submit(firm.client, firm.member, firm.org, firm.dock, month).json()
        decided = _decide_sheet(firm.client, firm.admin, firm.org, sheet["id"], approve=True)
        assert decided.status_code == 200, decided.text
        return sheet["id"]

    def _token(self, firm, *project_ids: str) -> dict[str, str]:
        made = _mint(firm.client, firm.member, project_ids=[*project_ids] or None)
        return _bearer(made["token"])

    def _told(self, firm, token: dict[str, str], tz: str | None = None) -> list[float] | None:
        """The latest month's figures, or None where they are withheld."""
        said = _call(firm.client, token, "get_approvals", tz=tz)
        row, text = _data(said)["timesheets"][0], _text(said)
        figures = [row[figure] for figure in self.FIGURES]
        assert (UNTOLD in text) is row["contract_withheld"]
        if not row["contract_withheld"]:
            assert row["approved_balance"] is not None
            return figures
        assert (figures, row["approved_balance"]) == ([None] * 3, None)
        return None

    def test_a_month_says_how_much_of_it_was_elsewhere(self, firm, quay):
        firm.log(firm.dock, "2026-03-03T09:00:00", 5)
        firm.log(quay, "2026-03-04T09:00:00", 3)
        self._approve(firm)
        every, both = self._token(firm), self._token(firm, firm.dock, quay)
        for token in (every, both):
            assert self._told(firm, token) == [8, 3, 176]
            said = _call(firm.client, token, "get_approvals")
            assert quay not in json.dumps(said)
            assert "8h worked (3h of it on the organisation's other projects) of 176h" in _text(
                said
            )
        assert self._told(firm, self._token(firm, firm.dock)) is None

    def test_a_change_of_the_contract_afterwards_changes_nothing_of_it(self, firm, quay):
        firm.log(quay, "2026-03-04T09:00:00", 3)
        self._approve(firm)
        firm.manage(firm.dock, {"terms": FULL_TIME}, reach=None)
        assert self._told(firm, self._token(firm, firm.dock, quay)) == [3, 3, 176]
        assert self._told(firm, self._token(firm, firm.dock)) is None

    def test_the_callers_timezone_opens_nothing(self, firm, quay):
        """Half past midnight on 1 March in Berlin, the first day that counts,
        is still February in UTC."""
        resp = firm.employer("put", "", body={"name": "Acme", "timezone": "Europe/Berlin"})
        assert resp.status_code == 200, resp.text
        firm.reach(from_day="2026-03-01")
        firm.log(quay, "2026-02-28T23:30:00", 3)
        self._approve(firm)
        narrow = self._token(firm, firm.dock)
        for tz in ("UTC", "Europe/Berlin", None):
            assert self._told(firm, narrow, tz) is None
            assert self._told(firm, self._token(firm, firm.dock, quay), tz) == [3, 3, 176]

    def test_nor_does_a_session_moved_away_since(self, firm, quay):
        """February is not approved, so its session can go to a day before the
        contract; March's closing balance still holds it."""
        counted = firm.log(quay, "2026-02-10T09:00:00", 3)
        self._approve(firm)
        narrow = self._token(firm, firm.dock)
        assert self._told(firm, narrow) is None
        moved = {
            "id": counted["id"],
            "project_id": quay,
            "start": "2025-12-02T09:00:00Z",
            "end": "2025-12-02T12:00:00Z",
        }
        resp = firm.ask("put", "/api/beats/", body=moved)
        assert resp.status_code == 200, resp.text
        assert self._told(firm, narrow) is None

    def test_only_a_project_with_an_hour_in_it_withholds_it(self, firm, quay):
        """Quay has none until the month's end, and one the next month."""
        firm.log(quay, "2026-04-01T09:00:00", 3)
        first = self._approve(firm)
        narrow = self._token(firm, firm.dock)
        assert self._told(firm, narrow) == [0, 0, 176]
        # Reopened, it is what it holds when it is approved again.
        reason = {"reason": "an hour was missing"}
        path = f"/timesheets/{first}/reopen"
        assert firm.employer("post", path, body=reason).status_code == 200
        late = firm.log(quay, "2026-03-31T09:00:00", 1)
        self._approve(firm)
        assert self._told(firm, narrow) is None
        assert firm.employer("post", path, body=reason).status_code == 200
        assert firm.ask("delete", f"/api/beats/{late['id']}").status_code < 300
        self._approve(firm)
        assert self._told(firm, narrow) == [0, 0, 176]

    def test_a_merge_takes_the_projects_in_it_along(self, firm, quay):
        firm.log(quay, "2026-03-04T09:00:00", 3)
        self._approve(firm)
        narrow, both = self._token(firm, firm.dock), self._token(firm, firm.dock, quay)
        berth = firm.project("Berth")
        resp = firm.employer("post", f"/projects/{quay}/merge", body={"into": berth})
        assert resp.status_code == 200, resp.text
        assert self._told(firm, narrow) is None
        for token in (both, self._token(firm, firm.dock, berth)):
            assert self._told(firm, token) == [3, 3, 176]

    def test_a_balance_carried_over_a_purge_is_told_to_nobody_limited(self, firm, quay):
        """Whose hours are in it can't be said any more, not even once the
        contract counts its own project alone."""
        firm.log(quay, "2026-02-10T09:00:00", 3)
        _purge(apply=True, today=date(2030, 3, 10))
        for reach in ({"from_day": "2026-03-10"}, None):
            firm.manage(firm.dock, reach=reach)
            sheet = self._approve(firm, "2026-04")
            assert self._told(firm, self._token(firm, firm.dock, quay)) is None
            assert self._told(firm, self._token(firm)) == [0, 0, 176]
            body = {"reason": "again"}
            reopened = firm.employer("post", f"/timesheets/{sheet}/reopen", body=body)
            assert reopened.status_code == 200

    def test_unless_only_the_contracts_own_hours_can_be_in_it(self, firm):
        """The balance a purge carried on a contract that counted its own
        project alone holds nobody else's."""
        firm.log(firm.dock, "2026-02-10T09:00:00", 3)
        _purge(apply=True, today=date(2030, 3, 10))
        self._approve(firm, "2026-04")
        assert self._told(firm, self._token(firm, firm.dock)) == [0, 0, 176]


class TestADayOff:
    def test_is_not_asked_for_on_a_project_whose_hours_another_contract_counts(self, firm, quay):
        yard = firm.project("Yard", kind="day_job")
        assistant = _bearer(_mint(firm.client, firm.member, scopes=["write:time"])["token"])
        asked = {"project_name": yard, "date": "2026-03-11", "type": "vacation"}
        said = _call(firm.client, assistant, "mark_day_off", asked)
        assert "the project with the contract that counts these hours" in _text(said)
        waiting = firm.get("/api/assistant-requests")
        assert waiting.json() == []
