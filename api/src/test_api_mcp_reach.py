"""An assistant token limited to some of the person's projects (docs/mcp.md).

The wall, in the shape of the organisations' (`test_organisations.py`): a
project outside the token's list is planted with a sentinel in everything the
server could read of it, and then every tool in the registry and every
resource is asked. Nothing that comes back names it, and nothing that comes
back is changed by its being there, so none of its hours are in a total. The
tools are the registry's and not a list of this file's: one added later is
asked too.

The same round what a token may change: no call to a tool that writes moves
anything outside the list, and a token that only reads has no such tool.
"""

import hashlib
import re
from collections.abc import Iterator
from dataclasses import fields
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from bson import ObjectId

from api_helpers import (
    NOWHERE,
    _billing_budgets,
    _create_client,
    _create_project,
    _freelance,
    _put_billing_budget,
)
from beats.coach.reach import (
    build_asked_changes,
    build_billing,
    build_limited_repos,
    build_notes,
    build_timer_service,
)
from beats.coach.reads.base import ASSISTANTS, PARTIAL
from beats.coach.repos import CoachRepos, build_repos
from beats.coach.resources import TEMPLATES
from beats.coach.tools import TOOLS, tools_for
from beats.domain.exceptions import (
    BeatNotFound,
    NoActiveTimer,
    ProjectNotFound,
    TimerAlreadyRunning,
)
from beats.domain.models import (
    SCOPES,
    AbsenceType,
    AssistantNote,
    Beat,
    DaysOffToMark,
    PlanTarget,
    PlanToSet,
    SessionToLog,
)
from beats.domain.ports import BeatSearch
from mcp_helpers import _bearer, _call, _data, _mint, _rpc, _sign_in, _text
from organisation_helpers import (
    Firm,
    _assign,
    _beat,
    _org_project,
    _submit,
)
from reach_helpers import (
    NAME,
    PLACE,
    REPOSITORY,
    Life,
    _billed_to,
    _monday,
    _ok,
    _plant,
    _session,
    a_life,
)

UTC_ZONE = ZoneInfo("UTC")


@pytest.fixture
def life(client, auth_headers, mongo) -> Life:
    return a_life(client, auth_headers, mongo)


def _limited(client, life: Life, ids: list[str] | None = None, **body) -> dict[str, str]:
    return _bearer(_mint(client, life.session, project_ids=ids or life.given, **body)["token"])


# ── Asking everything ────────────────────────────────────────────────

ARGUMENTS = {
    "include_archived": True,
    "start_date": "2026-01-01",
    "end_date": datetime.now(UTC).date().isoformat(),
    "query": "pier",
    "weeks": 26,
    "week": datetime.now(UTC).date().isoformat(),
    "date": datetime.now(UTC).date().isoformat(),
    "year": 2026,
    "month": "2026-03",
    "path": f"{PLACE}/src",
    "repository": f"git@github.com:{REPOSITORY}.git",
    "since": "2026-01-01",
    "limit": 20,
    "session_id": NOWHERE,
    "summary": "the pier is done",
    "status": "done",
    "next_step": "the crane",
    "references": ["abc123"],
    "start": "2026-03-05T09:00",
    "end": "2026-03-05T10:00",
    "type": "vacation",
    "half_day": True,
    "ask_again": True,
}
"""What to send for an argument, by its name, for the widest answer. A new
tool whose argument is not here fails the wall until it is."""


AT_LEAST = {"resolve_project": ["repository"], "leave_note": ["project_name", "summary"]}
"""Of a tool that needs one of its arguments and requires none by itself."""


def _argument(name: str, project: str | None):
    if name == "targets":
        return [{"hours": 5} if project is None else {"project_name": project, "hours": 5}]
    return project if name == "project_name" else ARGUMENTS[name]


def _on(tool, project: str) -> dict | None:
    """The call that names this project and nothing else; None for a tool that
    takes none."""
    for name in ("project_name", "targets"):
        if name in tool.input_schema["properties"]:
            return {name: _argument(name, project)}
    return None


def _askings(tool, project: str | None) -> Iterator[dict]:
    """A tool's arguments: all of them, then only the ones it requires."""
    names = list(tool.input_schema["properties"])
    for wanted in (names, AT_LEAST.get(tool.name, tool.input_schema["required"])):
        yield {
            name: _argument(name, project)
            for name in wanted
            if name != "cursor" and (name != "project_name" or project is not None)
        }


def _everything(client, assistant: dict[str, str], projects: list[str]) -> dict[str, str]:
    """Every byte the server gives this token, by what was asked: the lists,
    every tool over all of it and over each of `projects`, every resource
    listed, and every template for each of them."""
    from beats.api.routers.auth import limiter

    said: dict[str, str] = {}

    def ask(method: str, params: dict | None = None) -> dict:
        # The limits are another test's: this asks more than a minute's worth.
        limiter.reset()
        resp = _rpc(client, assistant, method, params)
        assert resp.status_code == 200, resp.text
        said[f"{method} {params}"] = resp.text
        return resp.json()

    for method in ("tools/list", "resources/templates/list", "prompts/list"):
        ask(method)
    for tool in tools_for("mcp"):
        for project in (None, *projects):
            for arguments in _askings(tool, project):
                ask("tools/call", {"name": tool.name, "arguments": arguments})
    for resource in ask("resources/list")["result"]["resources"]:
        assert "result" in ask("resources/read", {"uri": resource["uri"]})
    for template in TEMPLATES:
        for project in projects:
            uri = template.uri.format(project_id=project, month="2026-03")
            ask("resources/read", {"uri": uri})
    return said


def _but_the_time(said: dict[str, str]) -> dict[str, str]:
    """The answers without the time of day each was given at."""
    return {asked: re.sub(r"\d\d:\d\d(:\d\d)?", "", text) for asked, text in said.items()}


class TestTheWall:
    @pytest.mark.parametrize("signs_in", [False, True])
    def test_nothing_of_a_project_outside_is_in_any_byte(
        self, client, auth_headers, mongo, life, signs_in
    ):
        if signs_in:
            signed_in = _sign_in(client, life.session, project_ids=life.given)
            assistant = _bearer(signed_in["access_token"])
        else:
            assistant = _limited(client, life)
        before = _everything(client, assistant, life.given)

        _plant(client, auth_headers, mongo, life)
        after = _everything(client, assistant, life.given)

        for asked, text in after.items():
            for hidden in life.hidden:
                assert hidden not in text, (asked, hidden)
        # Not a count, a total or a "there are others" moved either.
        assert _but_the_time(after) == _but_the_time(before)

        # And an assistant given every project is told each of them, or the
        # search above looked for what nothing prints.
        every = _bearer(_mint(client, life.session)["token"])
        assert life.outside is not None
        told = "".join(_everything(client, every, [life.outside["id"]]).values())
        for hidden in life.hidden:
            assert hidden in told, hidden
        for text in (*after.values(), told):
            assert PLACE not in text
            assert REPOSITORY not in text

    def test_one_asked_for_by_name_or_id_is_one_that_does_not_exist(
        self, client, auth_headers, mongo, life
    ):
        _plant(client, auth_headers, mongo, life)
        assistant = _limited(client, life, scopes=list(SCOPES))
        assert life.outside is not None
        for tool in tools_for("mcp", limited=True, scopes=SCOPES):
            if _on(tool, NAME) is None:
                continue
            for wanted, nothing in ((life.outside["id"], NOWHERE), (NAME, "Nobody's")):
                theirs, nobodys = (
                    _call(client, assistant, tool.name, _on(tool, name))["result"]
                    for name in (wanted, nothing)
                )
                assert theirs["isError"] is True, tool.name
                assert _text({"result": theirs}).replace(wanted, "") == _text(
                    {"result": nobodys}
                ).replace(nothing, "").replace('"', "'")
        for template in TEMPLATES:
            theirs, nobodys = (
                _rpc(
                    client,
                    assistant,
                    "resources/read",
                    {"uri": template.uri.format(project_id=project_id, month="2026-03")},
                ).json()["error"]
                for project_id in (life.outside["id"], NOWHERE)
            )
            assert theirs.pop("data") != nobodys.pop("data")
            assert theirs == nobodys

    def test_a_figure_over_all_the_work_is_not_offered(self, client, life):
        assistant = _limited(client, life)
        listed = _rpc(client, assistant, "tools/list").json()["result"]["tools"]
        names = {tool["name"] for tool in listed}
        withheld = {
            "get_productivity_score",
            "get_patterns",
            "get_nudges",
            "get_focus",
            "get_focus_now",
        }
        assert names == {tool.name for tool in tools_for("mcp")} - withheld
        unknown = _call(client, assistant, "no_such_tool")["error"]
        for name in withheld:
            error = _call(client, assistant, name)["error"]
            assert error["code"] == unknown["code"]
            assert error["message"] == unknown["message"].replace("no_such_tool", name)

    def test_every_answer_says_whether_it_is_partial(self, client, auth_headers, mongo, life):
        """So that the three hours it can see are not reported as the whole
        day, nor a timer it cannot see as none."""
        _plant(client, auth_headers, mongo, life)
        limited, every = _limited(client, life), _bearer(_mint(client, life.session)["token"])
        for tool in tools_for("mcp", limited=True):
            # Any project the two assistants share.
            (*_, arguments) = _askings(tool, life.side["id"])
            part = _call(client, limited, tool.name, arguments)
            whole = _call(client, every, tool.name, arguments)
            assert _data(part)["covers"] == "only the projects this assistant was given"
            assert _data(whole)["covers"] == "every project"
            assert _text(part).startswith(PARTIAL)
            assert PARTIAL not in _text(whole)

        today = _text(_call(client, limited, "get_today"))
        assert "No timer running on the projects this assistant was given." in today
        assert NAME in _text(_call(client, every, "get_today"))
        plan = _data(_call(client, limited, "get_plan"))
        assert plan["planned_hours_in_all"] == 4


WRITES = [tool for tool in TOOLS if not tool.reads]


def _stored(mongo, life: Life) -> dict[str, list[str]]:
    """Every stored document that names a project outside, or is a session."""
    return {
        name: sorted(
            repr(doc)
            for doc in mongo[name].find({})
            if name == "timeLogs" or any(hidden in repr(doc) for hidden in life.hidden)
        )
        for name in mongo.list_collection_names()
    }


class TestAContractThatCountsOtherProjects:
    """An employer's contract on Dock counts the hours on Quay too
    (docs/organisations.md, decision 39), so what Dock's week has left and its
    balance would give Quay's hours to whoever takes Dock's own from them."""

    @pytest.fixture
    def firm(self, client, auth_headers) -> Firm:
        firm = Firm(client, auth_headers)
        for start in ("2026-03-03T09:00:00", f"{_monday()}T00:00:00"):
            firm.log(firm.dock, start, 2)
        firm.manage(firm.dock, reach={"from_day": None})
        payout = {"date": "2026-04-01", "kind": "delta", "hours": -1.5}
        path = f"/projects/{firm.dock}/members/{firm.member_id}/adjustments"
        assert firm.employer("post", path, body=payout).status_code == 201
        _ok(_submit(client, firm.member, firm.org, firm.dock, "2026-03"))
        return firm

    def test_no_byte_changes_with_the_hours_on_one_outside(self, client, mongo, firm):
        quay = firm.project("Quay")
        assistant = _bearer(_mint(client, firm.member, project_ids=[firm.dock])["token"])
        beats = [firm.log(quay, f"{day}T00:00:00", 1) for day in ("2026-03-03", _monday())]
        little = _everything(client, assistant, [firm.dock])
        for beat in beats:
            begun = datetime.fromisoformat(beat["start"])
            mongo.timeLogs.update_one(
                {"_id": ObjectId(beat["id"])}, {"$set": {"end": begun + timedelta(hours=7.25)}}
            )
        assert _but_the_time(_everything(client, assistant, [firm.dock])) == _but_the_time(little)
        told = "".join(little.values())
        assert "This contract counts hours on more projects than were given here" in told
        assert "Quay" not in told
        assert quay not in told

        # Every other thing about Dock is told: its own hours, and the terms.
        (dock,) = _data(_call(client, assistant, "get_week"))["projects"]
        assert (dock["worked_hours"], dock["contract_withheld"]) == (2, True)
        untold = ("counted_from_other_projects_hours", "goal_hours", "left_hours", "goal_met")
        assert [dock[figure] for figure in untold] == [None] * 4
        (listed,) = _data(_call(client, assistant, "get_projects"))["projects"]
        assert (listed["weekly_goal_hours"], listed["contract_counts_other_projects"]) == (40, True)

    def test_a_token_given_every_project_it_counts_is_told_everything(self, client, firm):
        quay = firm.project("Quay")
        firm.log(quay, "2026-03-03T12:00:00", 4)
        firm.log(quay, f"{_monday()}T00:00:00", 6)
        both, every = (
            _bearer(_mint(client, firm.member, project_ids=ids)["token"])
            for ids in ([firm.dock, quay], None)
        )

        def read(assistant) -> list:
            told = [
                _data(_call(client, assistant, tool, arguments))
                for tool, arguments in (
                    ("get_week", {}),
                    ("get_ledger", {"project_name": firm.dock, "weeks": 26}),
                    ("get_approvals", {}),
                )
            ]
            for data in told:
                data.pop("covers")
                data.pop("now", None)
            uri = {"uri": f"lifepete://timesheet/{firm.dock}/2026-03"}
            sheet = _rpc(client, assistant, "resources/read", uri).json()["result"]
            return [*told, sheet["contents"][0]["text"]]

        whole = read(every)
        assert read(both) == whole
        assert whole[1]["balance_today"]["counted_from_other_projects_hours"] == 10


class TestTheWallRoundWrites:
    def test_no_change_reaches_outside_and_none_is_said_to_be_there(
        self, client, auth_headers, mongo, life
    ):
        """With the timer running outside, every tool that writes, over every
        project inside and out: nothing stored moves, and no byte that comes
        back names what is there."""
        _plant(client, auth_headers, mongo, life)
        assert life.outside is not None
        assistant = _limited(client, life, scopes=list(SCOPES))
        before = _stored(mongo, life)
        assert before["timeLogs"]

        said = {}
        for tool in WRITES:
            for project in (None, *life.given, life.outside["id"], NAME):
                for arguments in _askings(tool, project):
                    asked = {"name": tool.name, "arguments": arguments}
                    resp = _rpc(client, assistant, "tools/call", asked)
                    said[(tool.name, project)] = resp.json().get("result")
                    for hidden in life.hidden:
                        assert hidden in repr(arguments) or hidden not in resp.text, asked

        assert _stored(mongo, life) == before
        # Only the notes it left on what it was given.
        made = [*mongo.assistant_changes.find({"user_id": life.user_id})]
        assert [row["action"] for row in made] == ["note.leave"] * len(life.given)
        assert {row["project_id"] for row in made} == {*life.given}
        for name in ("start_timer", "switch_timer"):
            refused = said[(name, life.side["id"])]
            assert refused["isError"] is True
            assert _text({"result": refused}) == (
                "A timer is running on a project this assistant was not given, so nothing was "
                "changed. The person can stop it themselves."
            )
        assert _text({"result": said[("stop_timer", None)]}) == (
            "No timer is running on the projects this assistant was given, so nothing was stopped."
        )

    def test_a_session_outside_is_one_that_does_not_exist(self, client, auth_headers, mongo, life):
        """To a note, which is the one change that names a session: the one
        the timer runs on too, an id of nobody's and one that is no id."""
        _plant(client, auth_headers, mongo, life)
        assistant = _limited(client, life, scopes=list(SCOPES))
        before = _stored(mongo, life)
        running = str(mongo.timeLogs.find_one({"user_id": life.user_id, "end": None})["_id"])
        told = set()
        for session_id in (life.noted, running, NOWHERE, "not-an-id"):
            asked = {"session_id": session_id, "summary": "the pier is done"}
            result = _call(client, assistant, "leave_note", asked)
            assert result["result"]["isError"] is True
            told.add(_text(result).replace(session_id, ""))
        assert len(told) == 1
        assert _stored(mongo, life) == before

    def test_the_service_under_the_tools_refuses_by_itself(self, client, auth_headers, mongo, life):
        """What holds if a tool forgets to ask."""
        _plant(client, auth_headers, mongo, life)
        assert life.outside is not None
        outside = life.outside["id"]

        async def refusals() -> list[Exception]:
            timer = await build_timer_service(life.user_id, life.given)
            notes = await build_notes(life.user_id, life.given)
            asked = await build_asked_changes(life.user_id, life.given)
            begun = datetime(2026, 3, 5, 9, tzinfo=UTC)
            session = SessionToLog(project_id=outside, start=begun, end=begun + timedelta(hours=1))
            day = date(2026, 3, 5)
            off = DaysOffToMark(
                project_id=outside, start=day, end=day, type=AbsenceType.SICK, days=[day]
            )
            plan = PlanToSet(
                week_of=date(2026, 3, 2),
                targets=[
                    PlanTarget(project_id=life.side["id"], hours=5),
                    PlanTarget(project_id=outside, hours=5),
                ],
            )
            on_it = AssistantNote(token_id="t", assistant="x", project_id=outside, summary="x")
            raised: list[Exception] = []
            for attempt in (
                timer.start_timer(outside),
                timer.switch_timer(outside),
                timer.start_timer(life.side["id"]),
                timer.switch_timer(life.side["id"]),
                timer.stop_timer(),
                timer.beat_repo.create(Beat(project_id=outside)),
                notes.leave(on_it),
                notes.leave(on_it.model_copy(update={"beat_id": life.noted})),
                *(asked.write(change, []) for change in (session, off, plan)),
            ):
                try:
                    await attempt
                except Exception as exc:  # noqa: BLE001
                    raised.append(exc)
            return raised

        before = _stored(mongo, life)
        raised = client.portal.call(refusals)
        assert NAME not in repr([str(exc) for exc in raised])
        assert [type(exc) for exc in raised] == [
            ProjectNotFound,
            ProjectNotFound,
            TimerAlreadyRunning,
            TimerAlreadyRunning,
            NoActiveTimer,
            ProjectNotFound,
            ProjectNotFound,
            BeatNotFound,
            *[ProjectNotFound] * 3,
        ]
        assert mongo.weekly_plans.count_documents({"week_of": "2026-03-02"}) == 0
        assert _stored(mongo, life) == before

    def test_inside_the_list_it_writes(self, client, life):
        assistant = _limited(client, life, scopes=list(SCOPES))
        _ok(client.post(f"/api/projects/{life.job['id']}/start", json={}, headers=life.session))
        _data(_call(client, assistant, "switch_timer", {"project_name": "Side"}))
        stopped = _data(_call(client, assistant, "stop_timer"))["stopped_session"]
        assert stopped["project_id"] == life.side["id"]

    @pytest.mark.parametrize("limited", [False, True])
    def test_a_token_that_only_reads_has_no_tool_that_writes(self, client, life, limited):
        """Neither listed nor called, and the refusal is an unknown tool's."""
        ids = life.given if limited else None
        for scopes in (None, [], ["read"]):
            reader = _bearer(_mint(client, life.session, project_ids=ids, scopes=scopes)["token"])
            tools = _rpc(client, reader, "tools/list").json()["result"]["tools"]
            assert not {tool["name"] for tool in tools} & {tool.name for tool in WRITES}
            unknown = _call(client, reader, "no_such_tool")["error"]
            for tool in WRITES:
                error = _call(client, reader, tool.name, {"project_name": "Side"})["error"]
                assert error["code"] == unknown["code"]
                assert error["message"] == unknown["message"].replace("no_such_tool", tool.name)
        assert not client.get("/api/timer/status", headers=life.session).json()["isBeating"]

    def test_no_tool_that_writes_is_petes_and_every_scope_has_one(self):
        assert all(tool.doors == ASSISTANTS for tool in WRITES)
        assert {tool.scope for tool in TOOLS} == set(SCOPES)


async def _by_contract(repos: CoachRepos, life: Life) -> list:
    assert life.outside is not None
    outside = life.outside["id"]
    contracts, utc, first = repos.contracts, UTC_ZONE, date(2026, 3, 1)
    found = []
    for read in (
        contracts.ledger(outside, 52, utc),
        contracts.timesheet(outside, first, utc),
        contracts.holidays(outside, 2026, utc),
        contracts.list_absences(outside, date(2026, 1, 1), date(2100, 1, 1), utc),
        contracts.vacation_standing(outside, 2026, utc),
    ):
        try:
            found.append(await read)
        except ProjectNotFound:
            found.append(None)
    return found


async def _by_beats(repos: CoachRepos, life: Life) -> list:
    return [
        await repos.beat.list_by_ids([life.noted]),
        await repos.beat.list_all_completed(),
        await repos.beat.list_completed_in_range(date(2026, 1, 1), date(2100, 1, 1)),
        await repos.beat.completed_page(BeatSearch(), after=None, limit=1000),
    ]


async def _by_project(repos: CoachRepos, _life: Life) -> list:
    return [*await repos.project.list(), *await repos.project.list(archived=True)]


async def _by_timer(repos: CoachRepos, _life: Life):
    return await repos.timer.get_active()


async def _by_flow(repos: CoachRepos, _life: Life) -> list:
    now = datetime.now(UTC)
    return await repos.flow.list_by_range(now - timedelta(days=30), now)


async def _by_plans(repos: CoachRepos, _life: Life):
    return await repos.plans.get_by_week(_monday())


async def _by_approvals(repos: CoachRepos, _life: Life):
    return await repos.approvals.recent(100)


async def _by_places(repos: CoachRepos, _life: Life) -> list:
    return [await repos.places.find(PLACE, ""), await repos.places.find("", REPOSITORY)]


async def _by_notes(repos: CoachRepos, life: Life) -> list:
    assert life.outside is not None
    return [
        await repos.notes.page(limit=100),
        await repos.notes.page(project_ids=[life.outside["id"]], limit=100),
        await repos.notes.on_beats([life.noted], 5),
    ]


READS = {
    "project": _by_project,
    "beat": _by_beats,
    "timer": _by_timer,
    "flow": _by_flow,
    "contracts": _by_contract,
    "plans": _by_plans,
    "approvals": _by_approvals,
    "places": _by_places,
    "notes": _by_notes,
}
"""How to read all there is through each of the coach's repositories."""


class TestEveryReader:
    def test_each_answers_for_the_given_projects_only(self, client, auth_headers, mongo, life):
        """Below the tools, where the wall stands: also for a reader that no
        tool offered to a limited token uses yet."""
        assert set(READS) == {field.name for field in fields(CoachRepos)} - {
            "withheld",
            "limited",
        }, "a repository the coach reads has no limited reader tested here"
        _plant(client, auth_headers, mongo, life)

        async def read_all():
            limited = await build_limited_repos(life.user_id, life.given, UTC_ZONE)
            every = await build_repos(life.user_id)
            return {
                name: (await read(limited, life), await read(every, life))
                for name, read in READS.items()
            }

        for name, (limited, every) in client.portal.call(read_all).items():
            assert not [s for s in life.hidden if s in repr(limited)], name
            assert [s for s in life.hidden if s in repr(every)], name

    def test_so_does_the_billing_under_its_tools(self, client, auth_headers, mongo, life):
        """Which is no field of the coach's repositories, so it is not among
        those above."""
        _plant(client, auth_headers, mongo, life)

        async def read(project_ids: list[str] | None) -> str:
            billing = await build_billing(life.user_id, project_ids)
            march = await billing.month(date(2026, 3, 1), UTC_ZONE)
            return repr((march, await billing.billing_budget_statuses(UTC_ZONE)))

        limited, every = (client.portal.call(read, ids) for ids in (life.given, None))
        assert not [s for s in life.hidden if s in limited]
        assert "Shared" in limited
        for planted in ("Sentinel Client", "Sentinel Second Job", "Sentinel Unbilled", "8812345"):
            assert planted in every


class TestAClientsBudget:
    """What a client's budget has spent is of every project billed to the
    client, so it is told only to an assistant that was given them all."""

    def test_it_is_told_with_every_project_and_left_out_with_some(self, client, life):
        assert life.shared is not None
        second = _freelance(client, life.session, "Second")
        _billed_to(client, life, second["id"], life.shared["id"])
        _beat(client, life.session, second["id"], "2026-03-05T09:00:00", 120)
        limit = {"period": "total", "starts_on": "2026-03-01", "limit_hours": 50}
        _ok(_put_billing_budget(client, life.session, "clients", life.shared["id"], **limit))
        page = _billing_budgets(client, life.session)
        assert [(b["scope"], b["billable_hours"]) for b in page] == [
            ("client", 3.5),
            ("project", page[1]["billable_hours"]),
        ]

        def told(ids: list[str]) -> list[dict]:
            assistant = _limited(client, life, ids)
            return _data(_call(client, assistant, "get_billing_budgets"))["budgets"]

        both = told([life.side["id"], second["id"]])
        assert [{key: row[key] for key in page[0]} for row in both] == page
        assert [row["name"] for row in told([life.side["id"]])] == ["Side"]
        assert told([second["id"]]) == []
        assert told([life.job["id"]]) == []

    def test_the_client_is_told_with_the_given_projects_lines_only(self, client, life):
        assert life.shared is not None
        second = _freelance(client, life.session, "Second")
        _billed_to(client, life, second["id"], life.shared["id"])
        _beat(client, life.session, second["id"], "2026-03-05T09:00:00", 120)
        _create_client(client, life.session, name="Nobody's")
        assistant = _limited(client, life, [second["id"]])
        march = _data(_call(client, assistant, "get_billing", {"month": "2026-03"}))
        [owes] = march["clients"]
        assert (owes["name"], [line["project_name"] for line in owes["lines"]]) == (
            "Shared",
            ["Second"],
        )
        assert [total["amount_minor"] for total in march["totals"]] == [17000]
        assert march["unattached"] == []


class TestGivingProjects:
    def test_the_list_is_kept_and_none_is_every_project(self, client, life):
        made = _mint(client, life.session, project_ids=[life.side["id"]] * 2)
        assert made["project_ids"] == [life.side["id"]]
        assert _mint(client, life.session, project_ids=None)["project_ids"] is None
        assert _mint(client, life.session)["project_ids"] is None
        listed = client.get("/api/account/mcp-tokens", headers=life.session).json()
        assert [t["project_ids"] for t in listed] == [[life.side["id"]], None, None]

    def test_an_api_from_before_the_limit_does_not_find_the_token(self, client, life, mongo):
        """It looks for the bare hash, and would read every project."""
        made = _mint(client, life.session, project_ids=[life.side["id"]])
        bare = hashlib.sha256(made["token"].encode()).hexdigest()
        assert mongo.mcp_tokens.find_one({"token_hash": bare}) is None
        assert _rpc(client, _bearer(made["token"]), "tools/list").status_code == 200

    def test_a_list_of_nothing_is_refused(self, client, life, mongo):
        body = {"name": "x", "project_ids": []}
        resp = client.post("/api/account/mcp-tokens", json=body, headers=life.session)
        assert resp.status_code == 422
        assert resp.json()["code"] == "VALIDATION_ERROR"
        assert mongo.mcp_tokens.count_documents({"user_id": life.user_id}) == 0

    def test_only_a_project_the_person_can_open_is_given(
        self, client, auth_headers, life, other_auth_headers
    ):
        theirs = _create_project(client, other_auth_headers, name="Theirs")["id"]
        refused = []
        for project_id in (theirs, NOWHERE, "not-an-id"):
            body = {"name": "x", "project_ids": [life.side["id"], project_id]}
            resp = client.post("/api/account/mcp-tokens", json=body, headers=life.session)
            assert resp.status_code == 422
            refused.append(resp.json())
        assert refused[0]["code"] == "MCP_TOKEN_PROJECT_NOT_FOUND"
        assert refused[0] == refused[1] == refused[2]

        _ok(client.post(f"/api/projects/{life.side['id']}/archive", headers=life.session))
        assert _mint(client, life.session, project_ids=[life.side["id"]])


class TestWhenAProjectGoes:
    """A token whose projects are gone reads nothing. Taken for a token with
    no list, it would read everything."""

    def _reads_nothing(self, client, assistant) -> None:
        assert _data(_call(client, assistant, "get_projects"))["projects"] == []
        assert _data(_call(client, assistant, "get_billing"))["clients"] == []
        assert _data(_call(client, assistant, "get_billing_budgets"))["budgets"] == []
        sessions = _data(_call(client, assistant, "get_beats", {"start_date": "2026-01-01"}))
        assert (sessions["sessions_in_all"], sessions["hours_in_all"]) == (0, 0)
        listed = _rpc(client, assistant, "resources/list").json()["result"]["resources"]
        assert [r["name"] for r in listed] == ["week/current"]
        tools = _rpc(client, assistant, "tools/list").json()["result"]["tools"]
        assert "get_nudges" not in {tool["name"] for tool in tools}

    def test_a_project_left_with_its_organisation_is_read_no_more(self, client, life, mongo):
        assistant = _limited(client, life, [life.job["id"]])
        sessions = _data(_call(client, assistant, "get_beats", {"start_date": "2026-01-01"}))
        assert sessions["sessions_in_all"] == 2
        org_id = mongo.org_members.find_one({"user_id": life.user_id})["organisation_id"]
        _ok(client.post(f"/api/organisations/{org_id}/leave", headers=life.session))
        self._reads_nothing(client, assistant)

    def test_an_empty_list_is_not_no_list(self, client, life, mongo):
        assistant = _limited(client, life)
        mongo.mcp_tokens.update_one({"user_id": life.user_id}, {"$set": {"project_ids": []}})
        self._reads_nothing(client, assistant)

    def test_the_copy_a_deleted_organisation_hands_back_is_not_given(
        self, client, auth_headers, life, mongo
    ):
        """A new project, which nobody gave the assistant."""
        assistant = _limited(client, life, [life.job["id"]])
        org_id = mongo.org_members.find_one({"user_id": life.user_id})["organisation_id"]
        _ok(client.post(f"/api/organisations/{org_id}/close", json={}, headers=auth_headers))
        yesterday = datetime.now(UTC).date() - timedelta(days=1)
        mongo.organisations.update_one(
            {"_id": ObjectId(org_id)}, {"$set": {"closes_on": yesterday.isoformat()}}
        )
        _ok(client.delete(f"/api/organisations/{org_id}", headers=auth_headers))
        every = _bearer(_mint(client, life.session)["token"])
        assert "Harbour" in _text(_call(client, every, "get_projects"))
        self._reads_nothing(client, assistant)

    def test_a_merged_project_is_read_as_the_one_it_went_into(
        self, client, auth_headers, life, mongo
    ):
        org_id = mongo.org_members.find_one({"user_id": life.user_id})["organisation_id"]
        into = _org_project(client, auth_headers, org_id, "Platform", kind="day_job")
        _assign(client, auth_headers, org_id, into["id"], life.user_id)
        one, both = (
            _limited(client, life, ids)
            for ids in ([life.job["id"]], [life.job["id"], into["id"], life.side["id"]])
        )
        _ok(
            client.post(
                f"/api/organisations/{org_id}/projects/{life.job['id']}/merge",
                json={"into": into["id"]},
                headers=auth_headers,
            )
        )
        listed = client.get("/api/account/mcp-tokens", headers=life.session).json()
        assert listed[0]["project_ids"] == [into["id"]]
        assert sorted(listed[1]["project_ids"]) == sorted([into["id"], life.side["id"]])
        for assistant in (one, both):
            found = _data(_call(client, assistant, "search_beats", {"query": "pier"}))
            assert found["matches_in_all"] == 1
        # Who uses an assistant is not for the organisation's admins.
        audit = client.get(f"/api/organisations/{org_id}/audit", headers=auth_headers)
        assert "token" not in _ok(audit).text

    def test_a_merge_gives_nothing_back_to_a_token_that_had_stopped_reading(
        self, client, auth_headers, life, mongo
    ):
        """Taken off the one project and still on the other, the person never
        gave the other: an admin's merge does not give it for them."""
        org_id = mongo.org_members.find_one({"user_id": life.user_id})["organisation_id"]
        projects = f"/api/organisations/{org_id}/projects"
        into = _org_project(client, auth_headers, org_id, "Platform", kind="day_job")
        _assign(client, auth_headers, org_id, into["id"], life.user_id)
        _session(client, mongo, life, into["id"], 3, 30)
        assistant = _limited(client, life, [life.job["id"]])
        _ok(
            client.delete(
                f"{projects}/{life.job['id']}/members/{life.user_id}", headers=auth_headers
            )
        )
        self._reads_nothing(client, assistant)
        _ok(
            client.post(
                f"{projects}/{life.job['id']}/merge",
                json={"into": into["id"]},
                headers=auth_headers,
            )
        )
        self._reads_nothing(client, assistant)
