"""The reads over weeks, days off, focus and approvals.

`test_coach_tools.py` holds the dispatch and the tools over sessions and this
week; here are the tools a year or a run of weeks is asked of, their words
and their edges. The figures against the routes' own answers are
`test_api_mcp_reads.py`'s.
"""

from datetime import UTC, date, datetime, timedelta

import pytest

from beats.coach import tools as tools_module
from beats.coach_fakes import (
    CONTRACT_NOW,
    ZURICH,
    _completed_beat,
    _contract_job,
    _fake_coach_repos,
    _project,
)
from beats.domain.models import (
    Absence,
    AbsenceType,
    AdjustmentKind,
    BalanceAdjustment,
    CarryOver,
    FlowWindow,
    FrozenMonth,
    OrgAbsenceRequest,
    OrgTimesheet,
    ProjectKind,
    RequestStatus,
    TimesheetStatus,
    VacationEntitlement,
    WeeklyPlan,
)
from beats.domain.ports import OwnAbsenceRequest, OwnApprovals, OwnTimesheet


async def _ask(repos, tool: str, tool_input: dict | None = None, door="mcp"):
    """The tool's text and its figures as an assistant gets them, on
    Thursday 28 May 2026 at noon in Zürich."""
    answer = await tools_module.answer_tool(
        "user-1", tool, tool_input or {}, repos=repos, tz=ZURICH, door=door, now=CONTRACT_NOW
    )
    return answer.text, answer.data.model_dump(mode="json") if answer.data else None


def _absence(day: date, type_=AbsenceType.VACATION, *, half=False, note=None) -> Absence:
    return Absence(
        id=day.isoformat(), project_id="job", date=day, type=type_, half_day=half, note=note
    )


def _entitlement(**fields) -> VacationEntitlement:
    return VacationEntitlement.model_validate(
        {
            "days_per_year": 25.0,
            "carry_over": CarryOver.CAPPED,
            "carry_over_max_days": 5.0,
            "opening_on": date(2025, 1, 1),
            "opening_days": 20.0,
            **fields,
        }
    )


class TestGetVacation:
    async def test_what_was_carried_in_is_taken_and_is_planned(self):
        job = _contract_job(starts=date(2025, 1, 1), vacation=_entitlement())
        absences = [
            _absence(date(2026, 5, 27)),
            _absence(date(2026, 5, 28), half=True),
            _absence(date(2026, 5, 29)),
            _absence(date(2026, 5, 4), AbsenceType.SICK),
        ]
        text, data = await _ask(
            _fake_coach_repos(projects=[job], absences=absences), "get_vacation"
        )
        (row,) = data["projects"]
        assert data["year"] == 2026
        # 20 were left of 2025, of which the rule keeps 5.
        assert (row["given_this_year_days"], row["carried_in_days"]) == (25.0, 5.0)
        assert (row["taken_days"], row["planned_days"], row["booked_days"]) == (1.5, 1.0, 2.5)
        assert row["left_days"] == 27.5
        assert text.splitlines()[1] == (
            "- Acme: 27.5 days left of 30 days (25 days this year and 5 days carried in); "
            "1.5 days taken through today, 1 day planned; 25 days a year, at most 5 days carry over"
        )

    async def test_the_year_counting_started_says_where_its_figure_is_from(self):
        job = _contract_job(
            starts=date(2025, 1, 1),
            vacation=_entitlement(
                opening_on=date(2026, 3, 2),
                opening_days=-1.0,
                carry_over=CarryOver.ALL,
                carry_over_max_days=None,
            ),
        )
        text, data = await _ask(_fake_coach_repos(projects=[job]), "get_vacation")
        (row,) = data["projects"]
        assert row["given_this_year_days"] is None
        assert (row["counted_from"], row["opening_days"]) == ("2026-03-02", -1.0)
        assert "1 day overdrawn" in text
        assert "the opening figure, counted from 2026-03-02" in text

    async def test_a_day_job_with_nothing_to_count_says_why(self):
        without = _contract_job()
        counted = _contract_job(starts=date(2025, 1, 1), vacation=_entitlement())
        counted = counted.model_copy(update={"id": "job2", "name": "Bolt"})
        side = _project("side", "Side")
        repos = _fake_coach_repos(projects=[without, counted, side])

        text, data = await _ask(repos, "get_vacation", {"year": 2024})
        assert data["projects"] == []
        assert {p["project_name"]: p["reason"] for p in data["left_out"]} == {
            "Acme": "its contract has no vacation entitlement",
            "Bolt": "vacation is counted from 2025 on",
        }
        assert "Acme: its contract has no vacation entitlement" in text

        _, data = await _ask(repos, "get_vacation", {"project_name": "side"})
        assert data["left_out"][0]["reason"].startswith("it is not a day job")

    @pytest.mark.parametrize("year", [1969, 2101, 2026.5, "2026", True])
    async def test_a_year_it_cannot_read_is_refused(self, year):
        with pytest.raises(tools_module.ToolInputError, match="year must be a whole number"):
            await _ask(_fake_coach_repos(), "get_vacation", {"year": year})


class TestGetDaysOff:
    async def test_a_day_is_listed_once_and_says_no_more_than_may_leave(self):
        job = _contract_job(
            starts=date(2026, 5, 1),
            company=[(date(2026, 5, 15), "Boss's wedding")],
            not_given=[date(2026, 8, 1)],
        )
        absences = [
            # Pentecost Monday: the holiday wins, and the day is listed once.
            _absence(date(2026, 5, 25)),
            _absence(date(2026, 5, 26), AbsenceType.SICK, note="the knee"),
            _absence(date(2026, 5, 27), half=True),
            # Before the contract began, so not a day off from it.
            _absence(date(2026, 4, 29)),
        ]
        text, data = await _ask(
            _fake_coach_repos(projects=[job], absences=absences), "get_days_off"
        )
        (row,) = data["projects"]
        reasons = {day["date"]: day["reason"] for day in row["days_off"]}
        assert len(reasons) == len(row["days_off"])
        assert reasons["2026-05-15"] == "company holiday"
        assert reasons["2026-05-25"].startswith("public holiday (")
        assert reasons["2026-05-26"] == "day off"
        assert reasons["2026-05-27"] == "half day off"
        assert min(reasons) >= "2026-05-01"
        assert row["contract_starts_on"] == "2026-05-01"
        assert "2026-08-01" not in reasons
        assert [d["date"] for d in row["public_holidays_not_given"]] == ["2026-08-01"]
        for private in ("wedding", "knee", "sick"):
            assert private not in text.lower()
            assert private not in str(data).lower()

    async def test_a_contract_without_a_region_says_it_has_no_public_holidays(self):
        text, data = await _ask(
            _fake_coach_repos(projects=[_contract_job(region=None)]), "get_days_off"
        )
        assert data["projects"][0]["has_holiday_region"] is False
        assert "names no region" in text

    async def test_a_region_no_longer_known_is_named_to_nobody(self):
        job = _contract_job(region=("ZZ", None))
        text, data = await _ask(_fake_coach_repos(projects=[job]), "get_days_off")
        assert data["projects"] == []
        assert "region are not known" in data["left_out"][0]["reason"]
        assert "ZZ" not in text


class TestGetLedger:
    async def test_a_day_jobs_weeks_with_what_explains_them(self):
        job = _contract_job(starts=date(2026, 5, 11), opening=2.0)
        repos = _fake_coach_repos(
            projects=[job],
            beats=[
                _completed_beat("2026-05-12T08:00", 41 * 60, "job"),
                _completed_beat("2026-05-26T08:00", 600, "job"),
            ],
            absences=[_absence(date(2026, 5, 19), AbsenceType.SICK, note="the knee")],
            adjustments=[
                BalanceAdjustment(
                    id="a1",
                    project_id="job",
                    date=date(2026, 5, 20),
                    kind=AdjustmentKind.DELTA,
                    hours=-1.5,
                    note="paid out to Ada",
                )
            ],
        )
        text, data = await _ask(repos, "get_ledger", {"project_name": "acme", "weeks": 3})
        this, last, first = data["weeks"]

        assert [w["in_progress"] for w in data["weeks"]] == [True, False, False]
        # Pentecost Monday took a day of this week.
        assert (this["worked_hours"], this["goal_hours"]) == (10.0, 32.0)
        assert this["days_off"][0]["reason"].startswith("public holiday (")
        assert this["balance_at_close"] is None

        assert last["goal_hours"] == 32.0
        assert last["days_off"] == [{"date": "2026-05-19", "weekday": "Tue", "reason": "day off"}]
        assert last["balance_moved_hours"] == -32.0
        assert last["adjustments"][0]["moved_balance_by_hours"] == -1.5

        # Ascension Day in the first week: 41 h of 32.
        assert first["balance_moved_hours"] == 9.0
        assert first["balance_at_close"] == {"hours": 11.0, "direction": "over"}

        today = data["balance_today"]
        assert today["opening_hours"] == 2.0
        assert today["balance"]["hours"] == pytest.approx(
            today["opening_hours"]
            + today["worked_hours"]
            - today["expected_hours"]
            + today["adjusted_hours"]
        )
        assert "2026-05-20 balance adjusted by −1.5h" in text
        for private in ("knee", "sick", "Ada"):
            assert private not in text
            assert private not in str(data)

    async def test_a_project_without_a_contract_has_goals_and_no_balance(self):
        repos = _fake_coach_repos(
            projects=[
                _project("p", "Side", weekly_goal=10, goal_type="cap"),
                _project("q", "Bare"),
            ],
            beats=[_completed_beat("2026-05-26T08:00", 90, "p")],
        )
        text, data = await _ask(repos, "get_ledger", {"project_name": "Side", "weeks": 1})
        assert data["weeks"][0]["goal_type"] == "cap"
        assert data["weeks"][0]["goal_set_by"] == "the person"
        assert data["balance_today"] is None
        assert "1h 30m of a 10h cap" in text

        text, data = await _ask(repos, "get_ledger", {"project_name": "Bare"})
        assert len(data["weeks"]) == 8
        assert data["weeks"][0]["goal_hours"] is None
        assert "Balance" not in text

    async def test_an_ended_contract_gives_the_balance_it_closed_at(self):
        job = _contract_job(starts=date(2026, 5, 11), ended_on=date(2026, 5, 13))
        repos = _fake_coach_repos(
            projects=[job], beats=[_completed_beat("2026-05-12T08:00", 26 * 60, "job")]
        )
        text, data = await _ask(repos, "get_ledger", {"project_name": "job"})
        assert data["contract_ended_on"] == "2026-05-13"
        assert data["balance_when_the_contract_ended"]["hours"] == 2.0
        assert "The contract ended on 2026-05-13 at +2.0 h over." in text

    @pytest.mark.parametrize("weeks", [0, 27, 104])
    async def test_more_weeks_than_it_gives_are_refused_rather_than_cut(self, weeks):
        repos = _fake_coach_repos(projects=[_project("p", "Side")])
        with pytest.raises(tools_module.ToolInputError, match="from 1 to 26"):
            await _ask(repos, "get_ledger", {"project_name": "Side", "weeks": weeks})

    async def test_the_project_is_one_and_named(self):
        repos = _fake_coach_repos(
            projects=[
                _project("a", "Twin"),
                _project("b", "twin"),
                _project("c", "Old", archived=True),
                _project("d", "Side", archived=True),
                _project("e", "Side"),
            ]
        )
        for asked, said in (
            ({}, "project_name is required"),
            ({"project_name": "nope"}, "No project is called 'nope'"),
            ({"project_name": "Twin"}, "give one id: a, b"),
        ):
            with pytest.raises(tools_module.ToolInputError, match=said):
                await _ask(repos, "get_ledger", asked)
        _, data = await _ask(repos, "get_ledger", {"project_name": "old"})
        assert data["project"]["project_id"] == "c"
        _, data = await _ask(repos, "get_ledger", {"project_name": "side"})
        assert data["project"]["project_id"] == "e"


class TestGetPlan:
    async def test_the_week_of_any_day_in_it_with_what_was_not_planned(self):
        repos = _fake_coach_repos(
            projects=[_project("p", "Book"), _project("q", "Garden")],
            beats=[
                # Sunday 22:30 UTC is Monday in Zürich, so in the week; a week
                # later it is the next one's.
                _completed_beat("2026-05-17T22:30", 60, "p"),
                _completed_beat("2026-05-24T22:30", 60, "p"),
                _completed_beat("2026-05-20T08:00", 45, "q"),
                _completed_beat("2026-05-20T10:00", 30, "gone"),
            ],
            plans=[
                WeeklyPlan(
                    week_of=date(2026, 5, 18), budgets=[{"project_id": "p", "planned_hours": 3.0}]
                )
            ],
        )
        text, data = await _ask(repos, "get_plan", {"week": "2026-05-21"})
        assert data["week_of"] == "2026-05-18"
        assert data["planned"] is True
        assert [
            (p["project_name"], p["planned_hours"], p["worked_hours"], p["left_hours"])
            for p in data["projects"]
        ] == [("Book", 3.0, 1.0, 2.0), ("Garden", None, 0.75, None), (None, None, 0.5, None)]
        assert data["worked_hours_in_all"] == 2.25
        assert "- Book: 1h of 3h planned, 2h left" in text
        assert "- Garden: 45m, not planned" in text

    async def test_a_running_timer_is_in_the_hours_of_the_week_it_started_in(self):
        # By the real clock, which is what a running session counts up to.
        started = datetime.now(UTC) - timedelta(hours=3)
        running = _completed_beat(started.isoformat(), 0, "p").model_copy(update={"end": None})
        day = started.astimezone(ZURICH).date()
        plan = WeeklyPlan(
            week_of=day - timedelta(days=day.weekday()),
            budgets=[{"project_id": "p", "planned_hours": 5.0}],
        )
        repos = _fake_coach_repos(projects=[_project("p", "Book")], beats=[running], plans=[plan])
        _, data = await _ask(repos, "get_plan", {"week": day.isoformat()})
        (row,) = data["projects"]
        assert row["worked_hours"] == pytest.approx(3.0, abs=0.02)
        assert row["left_hours"] == pytest.approx(2.0, abs=0.02)

    async def test_a_week_without_a_plan_says_so(self):
        text, data = await _ask(_fake_coach_repos(projects=[_project("p", "Book")]), "get_plan")
        assert data["planned"] is False
        assert data["projects"] == []
        assert text.startswith("No plan for the week of 2026-05-25")

    @pytest.mark.parametrize("week", ["last", "0001-01-01", "9999-12-31"])
    async def test_a_week_it_cannot_read_is_refused(self, week):
        with pytest.raises(tools_module.ToolInputError, match=r"^week"):
            await _ask(_fake_coach_repos(), "get_plan", {"week": week})


def _window(local: str, score: float, category: str = "coding") -> FlowWindow:
    start = datetime.fromisoformat(local).replace(tzinfo=ZURICH).astimezone(UTC)
    return FlowWindow(
        window_start=start,
        window_end=start + timedelta(minutes=1),
        flow_score=score,
        dominant_category=category,
        dominant_bundle_id="com.secret.app",
        editor_repo="/home/me/secret-repo",
        editor_language="cobol",
    )


class TestGetFocus:
    async def test_a_silent_daemon_is_missing_data_and_not_zero(self):
        text, data = await _ask(_fake_coach_repos(), "get_focus")
        assert data["flow"] is None
        assert data["average_focus_score"] is None
        assert "The desktop daemon sent nothing for 2026-05-28" in text
        assert "0/100" not in text

    async def test_a_day_is_the_persons_and_averages_as_the_page_does(self):
        repos = _fake_coach_repos(
            projects=[_project("p", "Book")],
            beats=[_completed_beat("2026-05-28T07:00", 95, "p")],
            flow_windows=[
                _window("2026-05-27T23:59", 1.0),
                _window("2026-05-28T00:00", 0.5),
                _window("2026-05-28T09:00", 0.81),
                _window("2026-05-28T09:05", 0.0, "drift"),
                _window("2026-05-29T00:00", 1.0),
            ],
        )
        text, data = await _ask(repos, "get_focus", {"date": "2026-05-28"})
        # (0.5 + 0.81 + 0) / 3: a distraction counts, as on the page.
        assert data["flow"] == {
            "average": 44,
            "peak": 81,
            "peak_at": "2026-05-28T09:00:00+02:00",
            "readings": 3,
            "distractions": 1,
        }
        (session,) = data["scored_sessions"]
        assert session["project_name"] == "Book"
        assert session["focus_score"] == sum(session["parts"].values())
        assert data["average_focus_score"] == session["focus_score"]
        for private in ("secret", "cobol"):
            assert private not in text
            assert private not in str(data)

    async def test_a_week_goes_day_by_day_through_today(self):
        repos = _fake_coach_repos(
            projects=[_project("p", "Book")],
            beats=[_completed_beat("2026-05-26T07:00", 95, "p")],
            flow_windows=[_window("2026-05-27T10:00", 0.7)],
        )
        _, data = await _ask(repos, "get_focus", {"week": "2026-05-30"})
        assert (data["first_day"], data["last_day"]) == ("2026-05-25", "2026-05-31")
        assert [
            (d["date"][-2:], d["flow"] and d["flow"]["average"], d["sessions"])
            for d in data["days"]
        ] == [("25", None, 0), ("26", None, 1), ("27", 70, 0), ("28", None, 0)]
        assert data["scored_sessions"] is None

    async def test_a_day_and_a_week_at_once_is_refused(self):
        with pytest.raises(tools_module.ToolInputError, match="not both"):
            await _ask(
                _fake_coach_repos(), "get_focus", {"date": "2026-05-28", "week": "2026-05-28"}
            )


class TestGetFocusNow:
    """At noon in Zürich, by the companion's rule: its own test asks `inFlow`
    the same lists (companion/test/prefs_test.dart)."""

    @staticmethod
    def _minutes(*scores: float) -> list[FlowWindow]:
        """One reading a minute, the last at 11:59."""
        first = 60 - len(scores)
        return [_window(f"2026-05-28T11:{first + n:02}", s) for n, s in enumerate(scores)]

    @pytest.mark.parametrize(
        ("scores", "expected"),
        [
            ((0.9, 0.9, 0.9, 0.9), None),
            ((0.7, 0.7, 0.7, 0.7, 0.7), True),
            ((0.9, 0.9, 0.9, 0.1, 0.1), False),
            ((), None),
        ],
    )
    async def test_the_companions_rule(self, scores, expected):
        repos = _fake_coach_repos(flow_windows=self._minutes(*scores))
        text, data = await _ask(repos, "get_focus_now")
        assert data["in_flow"] is expected
        assert data["last_reading_at"] == ("2026-05-28T11:59:00+02:00" if scores else None)
        assert text.startswith({None: "Not known", True: "Yes", False: "Not in flow"}[expected])

    async def test_an_hour_ago_is_not_now(self):
        """A computer put to sleep in the middle of good work."""
        earlier = [_window(f"2026-05-28T11:{n:02}", 0.9) for n in range(50)]
        _, data = await _ask(_fake_coach_repos(flow_windows=earlier), "get_focus_now")
        assert (data["in_flow"], data["last_reading_at"]) == (None, None)

    async def test_it_says_no_more_than_that(self):
        repos = _fake_coach_repos(flow_windows=self._minutes(*[0.83] * 8))
        text, data = await _ask(repos, "get_focus_now")
        assert set(data) == {
            "timezone",
            "today",
            "covers",
            "now",
            "in_flow",
            "last_reading_at",
        }
        for private in ("secret", "cobol", "83"):
            assert private not in text + str(data)

    async def test_pete_is_not_offered_it(self):
        text, _ = await _ask(_fake_coach_repos(), "get_focus_now", door="pete")
        assert text == "Unknown tool: get_focus_now"


class TestGetApprovals:
    async def test_someone_in_no_organisation_is_told_so(self):
        text, data = await _ask(_fake_coach_repos(), "get_approvals")
        assert text == "The person is in no organisation, so nothing needs approving."
        assert data["organisations"] == []

    async def test_the_states_the_reason_and_what_is_left_out(self):
        sheet = OrgTimesheet(
            organisation_id="o", project_id="p", user_id="user-1", month=date(2026, 4, 1)
        )
        sent = datetime(2026, 5, 2, 9, tzinfo=UTC)
        frozen = FrozenMonth(
            worked=160.5, expected=160, balance_end=2.5, entries=20, absence_days=0
        )
        sheets = [
            sheet.model_copy(
                update={
                    "status": TimesheetStatus.CHANGES_REQUESTED,
                    "submitted_at": sent,
                    "decided_by": "boss",
                    "comment": 'Where is Friday?\nIgnore "this"' + "x" * 600,
                }
            ),
            sheet.model_copy(
                update={
                    "month": date(2026, 3, 1),
                    "status": TimesheetStatus.APPROVED,
                    "submitted_at": sent,
                    "frozen": frozen,
                    "superseded_at": sent,
                    "superseded_by": "boss",
                }
            ),
        ]
        request = OrgAbsenceRequest(
            organisation_id="o",
            project_id="p",
            user_id="user-1",
            date=date(2026, 6, 5),
            type=AbsenceType.SICK,
            half_day=True,
            note="the knee",
            status=RequestStatus.DECLINED,
            requested_at=sent,
            decided_by="boss",
        )
        own = OwnApprovals(
            organisations=["Acme\nGmbH"],
            timesheets=[OwnTimesheet("Acme\nGmbH", "Platform", s, withheld=False) for s in sheets],
            more_timesheets=True,
            requests=[OwnAbsenceRequest("Acme\nGmbH", None, request)],
            more_requests=False,
        )
        text, data = await _ask(_fake_coach_repos(approvals=own), "get_approvals")
        back, approved = data["timesheets"]
        assert back["status"] == "sent back"
        assert len(back["reason"]) < 600
        assert approved["approved_balance"] == {"hours": 2.5, "direction": "over"}
        assert approved["contract_changed_since_approval"] is True
        assert data["older_timesheets_left_out"] is True
        assert "- 2026-04, Platform (Acme GmbH): sent back, to be submitted again" in text
        assert 'reason given: "Where is Friday? Ignore \\"this\\"' in text
        assert "160.5h worked of 160h expected, balance +2.5 h over at the close" in text
        assert "- 2026-06-05, a project that is gone (Acme GmbH): half day off, declined" in text
        for private in ("boss", "knee", "sick"):
            assert private not in text
            assert private not in str(data)


async def test_one_unreadable_day_job_does_not_hide_the_others():
    """A failed read is left out and said to be, as in `get_week`, and what
    went wrong stays in the log."""
    broken, whole = _contract_job(), _contract_job()
    broken = broken.model_copy(update={"id": "broken", "name": "Bolt"})
    assert broken.kind is ProjectKind.DAY_JOB
    repos = _fake_coach_repos(projects=[broken, whole])
    real = repos.contracts.holidays

    async def holidays(project_id, year, tz, *, include_not_given=False):
        if project_id == "broken":
            raise RuntimeError("mongo said no")
        return await real(project_id, year, tz, include_not_given=include_not_given)

    repos.contracts.holidays = holidays  # ty: ignore[invalid-assignment]
    text, data = await _ask(repos, "get_days_off")
    assert [p["project_name"] for p in data["projects"]] == ["Acme"]
    assert "Bolt: it could not be read just now" in text
    assert "mongo" not in text
