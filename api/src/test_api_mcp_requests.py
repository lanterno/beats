"""What an assistant asks the person to approve, over HTTP (docs/mcp.md).

Nothing is written by the call: it is written by the approval, which only the
person's session can give, through the services the app's own routes call. So
each kind of change is read back through the app's own routes after it. The
wall round a token limited to some projects is `test_api_mcp_reach.py`'s for
these tools too, and that no organisation and no operator reads a request is
in their own walls.
"""

import asyncio
from datetime import UTC, date, datetime, timedelta
from typing import NamedTuple

import pytest
from bson import ObjectId

from api_helpers import EASTER_MONDAY, NOWHERE, _create_project, _day_job, _pair_device
from beats.domain.assistant_requests import REQUESTS_WAITING
from beats.infrastructure.contract_repositories import MongoAbsenceRepository
from beats.infrastructure.database import Database
from beats.infrastructure.erasure import erase_account
from beats.settings import settings
from mcp_helpers import _bearer, _call, _data, _mint, _rpc, _text
from organisation_helpers import (
    _beat,
    _decide_sheet,
    _employed,
    _new_user,
    _seeded_id,
    _submit,
)

BERLIN = "Europe/Berlin"
ASKED = "/api/assistant-requests"
SESSION = {"project_name": "Harbour", "start": "2026-03-03T09:00", "end": "2026-03-03T10:30"}
TOOLS = {"log_session", "mark_day_off", "set_plan_targets"}


class Desk(NamedTuple):
    """A person with a project of their own and a day job, whose contract
    gives England's holidays, and an assistant that may ask for changes."""

    session: dict[str, str]
    user_id: str
    harbour: dict
    job: dict
    assistant: dict[str, str]
    token_id: str


@pytest.fixture
def desk(client) -> Desk:
    session = _new_user()
    harbour = _create_project(client, session, name="Harbour")
    job = _day_job(client, session, holiday_country="GB", holiday_subdivision="ENG")
    made = _mint(client, session, scopes=["write:time"])
    return Desk(session, _seeded_id(session), harbour, job, _bearer(made["token"]), made["id"])


def _ask(client, assistant, tool: str, tz: str = BERLIN, **arguments) -> dict:
    result = _call(client, assistant, tool, arguments, tz)
    assert not result["result"].get("isError"), _text(result)
    return _data(result)


def _refused(client, assistant, tool: str, tz: str = BERLIN, **arguments) -> str:
    result = _call(client, assistant, tool, arguments, tz)
    assert result["result"]["isError"] is True, _text(result)
    return _text(result)


def _decide(client, session, request_id: str, how: str = "approve"):
    return client.post(f"{ASKED}/{request_id}/{how}", headers=session)


def _approved(client, session, request_id: str) -> dict:
    resp = _decide(client, session, request_id)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _waiting(client, session) -> list[dict]:
    resp = client.get(ASKED, headers=session)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _one(client, session, request_id: str) -> dict:
    resp = client.get(f"{ASKED}/{request_id}", headers=session)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _changes(client, session) -> list[dict]:
    return client.get("/api/account/assistant-changes", headers=session).json()


def _sessions(client, session) -> list[dict]:
    return client.get("/api/beats/", headers=session).json()


def _absences(client, session, project_id: str) -> list[dict]:
    span = {"start": "2026-01-01", "end": "2026-12-31"}
    return client.get(f"/api/projects/{project_id}/absences", params=span, headers=session).json()


def _plan(client, session, week_of: str) -> dict[str, float]:
    plan = client.get("/api/plans/weekly", params={"week_of": week_of}, headers=session).json()
    return {b["project_id"]: b["planned_hours"] for b in plan["budgets"]}


def _put_plan(client, session, week_of: str, **hours: float) -> None:
    budgets = [{"project_id": pid, "planned_hours": h} for pid, h in hours.items()]
    body = {"week_of": week_of, "budgets": budgets}
    assert client.put("/api/plans/weekly", json=body, headers=session).status_code == 200


class TestAsking:
    def test_the_scope_is_its_own(self, client, desk):
        for scopes, offered in ((["write:timer", "write:notes"], set()), (["write:time"], TOOLS)):
            token = _mint(client, desk.session, scopes=scopes)["token"]
            listed = _rpc(client, _bearer(token), "tools/list").json()["result"]["tools"]
            assert {tool["name"] for tool in listed} & TOOLS == offered
            for tool in listed:
                if tool["name"] in TOOLS:
                    hints = {k: v for k, v in tool["annotations"].items() if k != "title"}
                    assert hints == {
                        "readOnlyHint": False,
                        "destructiveHint": False,
                        "idempotentHint": True,
                        "openWorldHint": False,
                    }

    def test_it_writes_nothing_and_says_where_to_approve_it(self, client, desk):
        result = _call(client, desk.assistant, "log_session", SESSION, BERLIN)
        data = _data(result)
        link = f"{settings.webauthn_origin}/assistant-requests/{data['request_id']}"
        assert data["state"] == "pending"
        assert data["written"] is False
        assert data["approval_link"] == link
        assert data["start"] == "2026-03-03T09:00:00+01:00"
        assert data["duration_minutes"] == 90
        assert data["session_id"] is None
        text = _text(result)
        assert text.startswith("Nothing has been written yet.")
        assert '"Harbour", 2026-03-03 09:00 to 10:30 (1h 30m)' in text
        assert link in text
        assert _sessions(client, desk.session) == []
        assert _changes(client, desk.session) == []

    def test_the_same_call_again_is_the_same_request(self, client, desk, mongo):
        first = _ask(client, desk.assistant, "log_session", **SESSION)["request_id"]
        # The same instant, written with its offset, by the same token.
        offset = {**SESSION, "start": "2026-03-03T08:00:00Z"}
        again = _ask(client, desk.assistant, "log_session", **offset)
        assert again["request_id"] == first
        # Another assistant's is its own, and so is another change.
        other = _bearer(_mint(client, desk.session, scopes=["write:time"])["token"])
        assert _ask(client, other, "log_session", **SESSION)["request_id"] != first
        later = {**SESSION, "end": "2026-03-03T10:45"}
        assert _ask(client, desk.assistant, "log_session", **later)["request_id"] != first
        assert len(_waiting(client, desk.session)) == 3

    @pytest.mark.parametrize("again", [False, True])
    def test_sent_twice_at_once_it_is_one(self, client, desk, mongo, again):
        from beats.coach.reach import build_requests
        from beats.domain.models import SessionToLog

        start = datetime(2026, 3, 3, 8, tzinfo=UTC)
        change = SessionToLog(
            project_id=desk.harbour["id"], start=start, end=start + timedelta(hours=1)
        )

        async def both():
            ask: dict = {"token_id": desk.token_id, "assistant": "Claude Code"}
            if again:
                first = await build_requests(desk.user_id).ask(change, **ask)
                await build_requests(desk.user_id).decline(first.request.id or "")
            return await asyncio.gather(
                *(build_requests(desk.user_id).ask(change, again=again, **ask) for _ in range(4))
            )

        asked = client.portal.call(both)
        assert len({one.request.id for one in asked}) == 1
        assert sum(one.made for one in asked) == 1
        assert len(_waiting(client, desk.session)) == 1

    def test_the_outcome_is_told_until_they_want_it_asked_again(self, client, desk, mongo):
        """However late: approved in the morning and asked about at noon, the
        same call must not have the session approved a second time."""
        for how, end, state, said in (
            ("decline", "11:00", "declined", "The person said no to a session"),
            ("approve", "12:00", "approved", "Done: the person approved a session"),
        ):
            sent: dict = {**SESSION, "end": f"2026-03-03T{end}"}
            first = _ask(client, desk.assistant, "log_session", **sent)["request_id"]
            assert _decide(client, desk.session, first, how).status_code == 200
            long_ago = datetime.now(UTC) - timedelta(hours=40)
            mongo.assistant_requests.update_one(
                {"_id": ObjectId(first)},
                {"$set": {"at": long_ago, "decided_at": long_ago, "expires_at": long_ago}},
            )
            result = _call(client, desk.assistant, "log_session", sent, BERLIN)
            assert _data(result)["request_id"] == first
            assert _data(result)["state"] == state
            assert _text(result).startswith(said)
            assert _waiting(client, desk.session) == []

            # The person wants it asked again: once, however often that is sent.
            again: dict = {**sent, "ask_again": True}
            second = _ask(client, desk.assistant, "log_session", **again)
            assert second["state"] == "pending"
            assert second["request_id"] != first
            for call in (again, sent):
                told = _ask(client, desk.assistant, "log_session", **call)
                assert told["request_id"] == second["request_id"]
            _decide(client, desk.session, second["request_id"], "decline")
            told = _ask(client, desk.assistant, "log_session", **sent)
            assert (told["request_id"], told["state"]) == (second["request_id"], "declined")

    def test_an_account_has_so_many_waiting(self, client, desk, mongo):
        now = datetime.now(UTC)
        row = {
            "user_id": desk.user_id,
            "token_id": desk.token_id,
            "assistant": "Claude Code",
            "change": {
                "kind": "session.log",
                "project_id": desk.harbour["id"],
                "start": "2026-02-03T09:00:00Z",
                "end": "2026-02-03T10:00:00Z",
            },
            "state": "pending",
            "at": now,
            "expires_at": now + timedelta(hours=1),
        }
        mongo.assistant_requests.insert_many([{**row} for _ in range(REQUESTS_WAITING)])
        said = _refused(client, desk.assistant, "log_session", **SESSION)
        assert said.startswith(f"{REQUESTS_WAITING} requests are waiting for the person already")
        assert said.endswith("Nothing was asked for or written.")
        # Those of an assistant that was revoked do not hold up the next one.
        assert client.delete(
            f"/api/account/mcp-tokens/{desk.token_id}", headers=desk.session
        ).status_code in (200, 204)
        other = _bearer(_mint(client, desk.session, scopes=["write:time"])["token"])
        assert _ask(client, other, "log_session", **SESSION)["state"] == "pending"


class TestASession:
    @pytest.mark.parametrize(
        ("sent", "said"),
        [
            ({"end": "2026-03-03T09:00"}, "end must be after start"),
            ({"end": "2026-03-04T09:01"}, "24h at most"),
            ({"end": "2199-03-04T09:01"}, "too far from today"),
            ({"start": "2026-03-03"}, "must be a date and a time"),
            ({"start": "this morning"}, "must be a date and a time"),
            ({"start": None}, "start is required"),
            ({"start": "2026-03-29T02:30", "end": "2026-03-29T05:00"}, "skipped when its clocks"),
            (
                {"start": "2025-10-26T02:30", "end": "2025-10-26T05:00"},
                "send 2025-10-26T02:30:00+02:00 for the first or 2025-10-26T02:30:00+01:00",
            ),
        ],
    )
    def test_times_it_cannot_take(self, client, desk, sent, said):
        assert said in _refused(client, desk.assistant, "log_session", **{**SESSION, **sent})
        assert _waiting(client, desk.session) == []

    def test_one_that_is_not_over_is_refused(self, client, desk):
        now = datetime.now(UTC)
        soon = {"start": now - timedelta(hours=1), "end": now + timedelta(minutes=5)}
        sent = {key: at.isoformat() for key, at in soon.items()}
        said = _refused(client, desk.assistant, "log_session", **{**SESSION, **sent})
        assert said.startswith("end has not come yet")

    def test_an_hour_the_clock_had_twice_is_taken_with_its_offset(self, client, desk):
        times = {"start": "2025-10-26T02:30:00+01:00", "end": "2025-10-26T05:00"}
        data = _ask(client, desk.assistant, "log_session", **{**SESSION, **times})
        assert data["start"] == "2025-10-26T02:30:00+01:00"
        assert data["duration_minutes"] == 150

    def test_approved_it_is_a_session_like_any_other(self, client, desk, mongo):
        mongo.flow_windows.insert_one(
            {
                "user_id": desk.user_id,
                "window_start": "2026-03-03T08:10:00+00:00",
                "window_end": "2026-03-03T08:11:00+00:00",
                "flow_score": 0.5,
                "editor_language": "python",
            }
        )
        asked = _ask(client, desk.assistant, "log_session", **SESSION)["request_id"]
        answer = _approved(client, desk.session, asked)
        (session,) = _sessions(client, desk.session)
        assert answer["state"] == "approved"
        assert answer["written"] == [session["id"]]
        assert answer["session"]["overlaps"] == []
        assert session["project_id"] == desk.harbour["id"]
        assert session["start"].startswith("2026-03-03T08:00:00")
        assert session["end"].startswith("2026-03-03T09:30:00")
        assert session["tags"] == ["python"]
        (change,) = _changes(client, desk.session)
        assert change["action"] == "session.log"
        assert change["assistant"] == "Claude Code"
        assert (change["project_id"], change["beat_id"]) == (desk.harbour["id"], session["id"])
        told = _ask(client, desk.assistant, "log_session", **SESSION)
        assert told["written"] is True
        assert told["session_id"] == session["id"]

    def test_the_person_sees_what_it_overlaps(self, client, desk):
        """On any project, also of one the assistant was not given; and one that
        only touches it is not over it."""
        job, harbour = desk.job["id"], desk.harbour["id"]
        over = _beat(client, desk.session, job, "2026-03-03T07:30:00", 45)
        _beat(client, desk.session, job, "2026-03-03T07:00:00", 60)
        _beat(client, desk.session, harbour, "2026-03-03T09:30:00", 30)
        limited = _mint(client, desk.session, scopes=["write:time"], project_ids=[harbour])
        result = _call(client, _bearer(limited["token"]), "log_session", SESSION, BERLIN)
        assert job not in str(result)
        shown = _one(client, desk.session, _data(result)["request_id"])["session"]
        assert shown["start"] == "2026-03-03T08:00:00Z"
        assert [(o["id"], o["project_id"]) for o in shown["overlaps"]] == [(over["id"], job)]
        # Not looked for, which is not the same as none.
        assert _waiting(client, desk.session)[0]["session"]["overlaps"] is None


class TestDaysOff:
    def test_a_range_is_its_weekdays_without_the_contracts_holidays(self, client, desk):
        """Over an Easter: Good Friday and Easter Monday are England's."""
        job = desk.job["id"]
        sent = {"project_name": job, "date": "2026-04-01", "end_date": "2026-04-08"}
        data = _ask(client, desk.assistant, "mark_day_off", **sent, type="vacation")
        days = ["2026-04-01", "2026-04-02", "2026-04-07", "2026-04-08"]
        assert EASTER_MONDAY not in days
        assert data["days"] == days
        assert _absences(client, desk.session, job) == []

        shown = _one(client, desk.session, data["request_id"])
        assert shown["kind"] == "day_off.mark"
        assert shown["days_off"] == {
            "project_id": job,
            "start": "2026-04-01",
            "end": "2026-04-08",
            "days": days,
            "type": "vacation",
            "half_day": False,
        }
        answer = _approved(client, desk.session, data["request_id"])
        absences = _absences(client, desk.session, job)
        assert [(a["date"], a["type"], a["half_day"]) for a in absences] == [
            (day, "vacation", False) for day in days
        ]
        assert answer["written"] == [a["id"] for a in absences]
        (change,) = _changes(client, desk.session)
        assert (change["action"], change["project_id"]) == ("day_off.mark", job)

    def test_what_it_refuses(self, client, desk):
        job, session = desk.job["id"], desk.session
        off = {"date": "2026-03-05", "type": "sick", "half_day": True}
        resp = client.post(f"/api/projects/{job}/absences", json=off, headers=session)
        assert resp.status_code == 201, resp.text
        for sent, said in (
            ({"date": "2026-03-04", "end_date": "2026-03-06"}, "2026-03-05 is marked as a day off"),
            ({"date": "2026-01-02"}, "2026-01-02 is outside the contract's dates"),
            ({"date": "2026-03-07", "end_date": "2026-03-08"}, "is a weekend or a holiday"),
            ({"date": EASTER_MONDAY}, "is a weekend or a holiday"),
            ({"date": "2026-03-05", "end_date": "2026-03-04"}, "must not be before"),
            ({"date": "2026-03-05", "end_date": "2027-03-06"}, "366 days at most"),
            ({"date": "2026-03-04", "type": "holiday"}, "type must be one of"),
            ({"date": "2026-03-04", "project_name": "Harbour"}, "day-job"),
        ):
            arguments = {"project_name": job, "type": "vacation", **sent}
            assert said in _refused(client, desk.assistant, "mark_day_off", **arguments)
        assert _waiting(client, session) == []

    def test_a_day_marked_meanwhile_keeps_what_the_person_wrote(self, client, desk):
        """The whole range waits on: none of it is written over one of its days."""
        job = desk.job["id"]
        sent = {"project_name": job, "date": "2026-03-04", "end_date": "2026-03-06"}
        asked = _ask(client, desk.assistant, "mark_day_off", **sent, type="vacation")["request_id"]
        off = {"date": "2026-03-06", "type": "sick", "note": "the dentist"}
        client.post(f"/api/projects/{job}/absences", json=off, headers=desk.session)
        resp = _decide(client, desk.session, asked)
        assert resp.status_code == 409
        assert resp.json()["code"] == "DAY_OFF_ALREADY_MARKED"
        (absence,) = _absences(client, desk.session, job)
        assert absence["note"] == "the dentist"
        assert _one(client, desk.session, asked)["state"] == "pending"
        assert _changes(client, desk.session) == []

    def test_one_that_fails_between_two_days_says_which_were_marked(
        self, client, desk, monkeypatch
    ):
        job = desk.job["id"]
        sent = {"project_name": job, "date": "2026-03-04", "end_date": "2026-03-06"}
        asked = _ask(client, desk.assistant, "mark_day_off", **sent, type="vacation")["request_id"]
        upsert = MongoAbsenceRepository.upsert

        async def fails_on_the_last(self, absence):
            if absence.date == date(2026, 3, 6):
                raise ConnectionError("the database went away")
            return await upsert(self, absence)

        monkeypatch.setattr(MongoAbsenceRepository, "upsert", fails_on_the_last)
        resp = _decide(client, desk.session, asked)
        assert resp.status_code == 409
        assert resp.json()["code"] == "ASSISTANT_REQUEST_PARTLY_WRITTEN"
        assert resp.json()["detail"].startswith(
            "2 of the 3 days off were marked (2026-03-04, 2026-03-05) and the rest were not"
        )
        shown = _one(client, desk.session, asked)
        assert shown["state"] == "approved"
        assert shown["written"] == [a["id"] for a in _absences(client, desk.session, job)]
        assert len(_changes(client, desk.session)) == 1
        told = _call(client, desk.assistant, "mark_day_off", {**sent, "type": "vacation"}, BERLIN)
        assert _data(told)["written"] is False
        assert _data(told)["days_marked"] == ["2026-03-04", "2026-03-05"]
        assert "only 2 of the 3 days were marked" in _text(told)

    def test_the_employers_contract_is_asked_of_the_employer(self, client, auth_headers):
        member = _new_user()
        _employed(client, auth_headers, member)
        token = _mint(client, member, scopes=["write:time"])["token"]
        sent = {"project_name": "Platform", "date": "2026-03-04", "type": "vacation"}
        said = _refused(client, _bearer(token), "mark_day_off", **sent)
        assert said.startswith("Their employer manages this contract")
        assert _waiting(client, member) == []


class TestAPlan:
    def test_the_named_targets_are_set_and_the_rest_stay(self, client, desk):
        job, harbour = desk.job["id"], desk.harbour["id"]
        other = _create_project(client, desk.session, name="Side")["id"]
        _put_plan(client, desk.session, "2026-03-02", **{job: 30, harbour: 4})
        targets = [{"project_name": "Harbour", "hours": 6.5}, {"project_name": "side", "hours": 2}]
        # A Thursday: the plan is its week's.
        result = _call(
            client, desk.assistant, "set_plan_targets", {"week": "2026-03-05", "targets": targets}
        )
        data = _data(result)
        assert data["week_of"] == "2026-03-02"
        assert [(t["hours"], t["hours_now"]) for t in data["targets"]] == [(6.5, 4), (2, None)]
        assert '"Harbour" 6.5h (the plan says 4h), "Side" 2h' in _text(result)
        # What the plan says is read again when the person looks.
        _put_plan(client, desk.session, "2026-03-02", **{job: 32, harbour: 5})
        assert _one(client, desk.session, data["request_id"])["plan"] == {
            "week_of": "2026-03-02",
            "targets": [
                {"project_id": harbour, "hours": 6.5, "hours_now": 5},
                {"project_id": other, "hours": 2, "hours_now": None},
            ],
        }
        _approved(client, desk.session, data["request_id"])
        assert _plan(client, desk.session, "2026-03-02") == {job: 32, harbour: 6.5, other: 2}
        # One row for each project, so that each names the one it is about.
        rows = [(c["action"], c["project_id"]) for c in _changes(client, desk.session)]
        assert sorted(rows) == sorted([("plan.set", harbour), ("plan.set", other)])

    def test_a_week_with_no_plan_gets_one(self, client, desk):
        targets = [{"project_name": "Harbour", "hours": 8}]
        data = _ask(client, desk.assistant, "set_plan_targets", targets=targets)
        today = datetime.now(UTC).date()
        assert date.fromisoformat(data["week_of"]).weekday() == 0
        assert abs((date.fromisoformat(data["week_of"]) - today).days) <= 7
        _approved(client, desk.session, data["request_id"])
        assert _plan(client, desk.session, data["week_of"]) == {desk.harbour["id"]: 8}

    @pytest.mark.parametrize(
        ("targets", "said"),
        [
            ([], "from 1 to 20 entries"),
            ("Harbour", "must be a list"),
            ([{"project_name": "Harbour", "hours": 0}], "removed by the person"),
            ([{"project_name": "Harbour", "hours": 80.5}], "from 0.5 to 80"),
            ([{"project_name": "Harbour", "hours": True}], "from 0.5 to 80"),
            ([{"project_name": "Harbour", "hours": 7.25}], "in steps of 0.5"),
            ([{"project_name": "Harbour", "hours": 4}] * 2, "twice"),
            ([{"project_name": "Nobody's", "hours": 4}], "No project is called"),
        ],
    )
    def test_targets_it_cannot_take(self, client, desk, targets, said):
        assert said in _refused(client, desk.assistant, "set_plan_targets", targets=targets)

    def test_a_limited_assistant_learns_nothing_of_the_other_targets(self, client, desk):
        job, harbour = desk.job["id"], desk.harbour["id"]
        _put_plan(client, desk.session, "2026-03-02", **{job: 37.25, harbour: 4})
        limited = _bearer(
            _mint(client, desk.session, scopes=["write:time"], project_ids=[harbour])["token"]
        )
        sent = {"week": "2026-03-02", "targets": [{"project_name": "Harbour", "hours": 9}]}
        asked = _call(client, limited, "set_plan_targets", sent)
        _approved(client, desk.session, _data(asked)["request_id"])
        done = _call(client, limited, "set_plan_targets", sent)
        assert _data(done)["state"] == "approved"
        for result in (asked, done):
            assert job not in str(result)
            assert "37.25" not in str(result)
        assert _plan(client, desk.session, "2026-03-02") == {job: 37.25, harbour: 9}


class TestDeciding:
    def test_only_the_persons_session_reaches_one(self, client, desk):
        asked = _ask(client, desk.assistant, "log_session", **SESSION)["request_id"]
        _, device = _pair_device(client, desk.session)
        for headers, status in (
            (_new_user(), 404),
            (desk.assistant, 403),
            (device, 403),
            ({}, 401),
        ):
            for resp in (
                client.get(f"{ASKED}/{asked}", headers=headers),
                _decide(client, headers, asked),
                _decide(client, headers, asked, "decline"),
            ):
                assert resp.status_code == status, resp.text
                assert "Harbour" not in resp.text
        assert _waiting(client, _new_user()) == []
        assert _sessions(client, desk.session) == []
        for nothing in (NOWHERE, "not-an-id"):
            resp = _decide(client, desk.session, nothing)
            assert resp.status_code == 404
            assert resp.json()["code"] == "ASSISTANT_REQUEST_NOT_FOUND"

    def test_approved_by_two_tabs_at_once_it_is_written_once(self, client, desk):
        from beats.coach.reach import build_requests
        from beats.domain.exceptions import AssistantRequestDecided

        asked = _ask(client, desk.assistant, "log_session", **SESSION)["request_id"]

        async def both():
            tabs = [build_requests(desk.user_id).approve(asked) for _ in range(3)]
            return await asyncio.gather(*tabs, return_exceptions=True)

        outcomes = client.portal.call(both)
        assert sorted(type(one).__name__ for one in outcomes) == sorted(
            ["AssistantRequest", *["AssistantRequestDecided"] * 2]
        )
        assert AssistantRequestDecided.code == _decide(client, desk.session, asked).json()["code"]
        assert len(_sessions(client, desk.session)) == 1
        assert len(_changes(client, desk.session)) == 1

    def test_declined_it_leaves_no_trace_in_the_record(self, client, desk):
        asked = _ask(client, desk.assistant, "log_session", **SESSION)["request_id"]
        resp = _decide(client, desk.session, asked, "decline")
        assert resp.json()["state"] == "declined"
        assert _waiting(client, desk.session) == []
        assert _one(client, desk.session, asked)["state"] == "declined"
        resp = _decide(client, desk.session, asked)
        assert resp.status_code == 409
        assert resp.json()["code"] == "ASSISTANT_REQUEST_DECIDED"
        assert _sessions(client, desk.session) == []
        assert _changes(client, desk.session) == []

    def test_one_left_too_long_is_not_approved(self, client, desk, mongo):
        asked = _ask(client, desk.assistant, "log_session", **SESSION)["request_id"]
        row = mongo.assistant_requests.find_one({"_id": ObjectId(asked)})
        # A BSON date, or the TTL index would keep it for ever.
        assert row["expires_at"] - row["at"] == timedelta(hours=24)
        mongo.assistant_requests.update_one(
            {"_id": ObjectId(asked)}, {"$set": {"expires_at": datetime.now(UTC)}}
        )
        assert _waiting(client, desk.session) == []
        assert _one(client, desk.session, asked)["state"] == "expired"
        for how in ("approve", "decline"):
            resp = _decide(client, desk.session, asked, how)
            assert resp.status_code == 409
            assert resp.json()["code"] == "ASSISTANT_REQUEST_EXPIRED"
        assert _sessions(client, desk.session) == []

    @pytest.mark.parametrize("ending", ["revoked", "lapsed", "signed out"])
    def test_one_goes_with_its_assistants_token(self, client, desk, mongo, ending):
        asked = _ask(client, desk.assistant, "log_session", **SESSION)["request_id"]
        assert len(_waiting(client, desk.session)) == 1
        now = datetime.now(UTC)
        if ending == "revoked":
            url = f"/api/account/mcp-tokens/{desk.token_id}"
            assert client.delete(url, headers=desk.session).status_code in (200, 204)
        elif ending == "lapsed":
            mongo.mcp_tokens.update_one(
                {"_id": ObjectId(desk.token_id)}, {"$set": {"expires_at": now}}
            )
        else:
            mongo.users.update_one(
                {"_id": ObjectId(desk.user_id)},
                {"$set": {"assistants_valid_after": now.isoformat()}},
            )
        assert _waiting(client, desk.session) == []
        assert client.get(f"{ASKED}/{asked}", headers=desk.session).status_code == 404
        assert _decide(client, desk.session, asked).status_code == 404
        assert _sessions(client, desk.session) == []

    def test_a_month_approved_meanwhile_is_refused_and_can_be_reopened(self, client, auth_headers):
        """In both directions: asked for in an approved month, it is refused
        when it is asked; approved after it was asked for, when the person
        approves it, and the request waits."""
        member = _new_user()
        org, project, _ = _employed(client, auth_headers, member, managed=False)
        assistant = _bearer(_mint(client, member, scopes=["write:time"])["token"])
        sent = {**SESSION, "project_name": "Platform"}
        asked = _ask(client, assistant, "log_session", **sent)["request_id"]
        sheet = _submit(client, member, org["id"], project["id"], "2026-03").json()
        resp = _decide_sheet(client, auth_headers, org["id"], sheet["id"], approve=True)
        assert resp.status_code == 200, resp.text

        resp = _decide(client, member, asked)
        assert resp.status_code == 409
        assert resp.json()["code"] == "PERIOD_APPROVED"
        assert _one(client, member, asked)["state"] == "pending"
        later = {**sent, "end": "2026-03-03T11:00"}
        assert "The timesheet for March 2026 is approved" in _refused(
            client, assistant, "log_session", **later
        )

        url = f"/api/organisations/{org['id']}/timesheets/{sheet['id']}/reopen"
        resp = client.post(url, json={"reason": "an hour was missing"}, headers=auth_headers)
        assert resp.status_code == 200, resp.text
        assert _approved(client, member, asked)["state"] == "approved"
        (session,) = _sessions(client, member)
        assert session["organisation_id"] == org["id"]

    def test_a_project_that_left_its_reach_is_refused(self, client, desk, mongo, auth_headers):
        """Off the token's list, and off the person's own with the organisation
        they left."""
        harbour = desk.harbour["id"]
        made = _mint(client, desk.session, scopes=["write:time"], project_ids=[harbour])
        asked = _ask(client, _bearer(made["token"]), "log_session", **SESSION)["request_id"]
        mongo.mcp_tokens.update_one({"_id": ObjectId(made["id"])}, {"$set": {"project_ids": []}})
        assert _decide(client, desk.session, asked).status_code == 404
        assert _one(client, desk.session, asked)["state"] == "pending"

        member = _new_user()
        org, *_ = _employed(client, auth_headers, member, managed=False)
        assistant = _bearer(_mint(client, member, scopes=["write:time"])["token"])
        sent = {**SESSION, "project_name": "Platform"}
        asked = _ask(client, assistant, "log_session", **sent)["request_id"]
        left = client.post(f"/api/organisations/{org['id']}/leave", headers=member)
        assert left.status_code in (200, 204), left.text
        assert _decide(client, member, asked).status_code == 404
        for session in (desk.session, member):
            assert _sessions(client, session) == []

    def test_an_erased_account_leaves_none_and_no_backup_has_one(self, client, desk, mongo):
        _ask(client, desk.assistant, "log_session", **SESSION)
        backup = client.get("/api/export/full", headers=desk.session)
        assert "Claude Code" not in backup.text

        async def erase():
            return await erase_account(Database.get_db(), desk.user_id)

        assert client.portal.call(erase).deleted["assistant_requests"] == 1
        assert mongo.assistant_requests.count_documents({"user_id": desk.user_id}) == 0


class TestInTheClient:
    """URL elicitation: a client that can open a link for the person is asked
    to, once, on the one revision where a tool may answer by asking."""

    @pytest.fixture
    def https(self, monkeypatch):
        monkeypatch.setattr(settings, "webauthn_origin", "https://app.example")

    @staticmethod
    def _through_the_sdk(client, desk, mode: str, *, answers: list | None, act=None):
        """One call through the SDK's own client, which shows the link by
        `answers` when it is given any, and then retries by itself."""
        import httpx2
        import jsonschema
        from mcp import Client
        from mcp.client.streamable_http import streamable_http_client
        from mcp_types import ElicitResult

        shown = []

        async def show(context, params):
            shown.append(params)
            assert answers is not None
            if act is not None:
                await act(params.url)
            return ElicitResult(action=answers[len(shown) - 1])

        async def ask():
            http = httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=client.app), headers=desk.assistant
            )
            url = f"http://testserver/api/mcp?tz={BERLIN}"
            async with (
                http,
                Client(
                    streamable_http_client(url, http_client=http),
                    mode=mode,
                    elicitation_callback=None if answers is None else show,
                ) as assistant,
            ):
                (tool,) = [
                    t for t in (await assistant.list_tools()).tools if t.name == "log_session"
                ]
                answer = await assistant.call_tool("log_session", SESSION)
                jsonschema.validate(answer.structured_content, tool.output_schema)
                return answer

        return client.portal.call(ask), shown

    def test_it_is_shown_the_link_and_told_the_outcome(self, client, desk, https):
        from beats.coach.reach import build_requests

        async def approve(url: str):
            await build_requests(desk.user_id).approve(url.rpartition("/")[2])

        answer, shown = self._through_the_sdk(
            client, desk, "2026-07-28", answers=["accept"], act=approve
        )
        (page,) = shown
        assert page.mode == "url"
        assert page.url.startswith("https://app.example/assistant-requests/")
        assert '"Harbour", 2026-03-03 09:00 to 10:30' in page.message
        assert answer.structured_content["state"] == "approved"
        assert len(_sessions(client, desk.session)) == 1

    @pytest.mark.parametrize("action", ["accept", "decline", "cancel"])
    def test_still_undecided_it_is_not_shown_again(self, client, desk, https, action):
        """Closing the link is not a no: that is said on the page."""
        for times_shown in (1, 0):
            answer, shown = self._through_the_sdk(client, desk, "2026-07-28", answers=[action])
            assert answer.structured_content["state"] == "pending"
            assert answer.content[0].text.startswith("Nothing has been written yet.")
            # Not by the retry, and not by the same call made again.
            assert len(shown) == times_shown
        assert len(_waiting(client, desk.session)) == 1

    @pytest.mark.parametrize("mode", ["legacy", "2026-07-28"])
    def test_a_client_that_cannot_is_answered_in_words(self, client, desk, https, mode):
        answers = ["accept"] if mode == "legacy" else None
        answer, shown = self._through_the_sdk(client, desk, mode, answers=answers)
        assert shown == []
        assert "https://app.example/assistant-requests/" in answer.content[0].text

    def test_every_answer_is_in_the_shape_its_tool_declares(self, client, desk):
        import jsonschema

        listed = _rpc(client, desk.assistant, "tools/list").json()["result"]["tools"]
        schemas = {tool["name"]: tool["outputSchema"] for tool in listed}
        off = {"project_name": desk.job["id"], "date": "2026-03-04", "type": "other"}
        plan = {"targets": [{"project_name": "Harbour", "hours": 2}]}
        calls: tuple[tuple[str, dict], ...] = (
            ("log_session", SESSION),
            ("mark_day_off", off),
            ("set_plan_targets", plan),
        )
        for tool, sent in calls:
            asked = _ask(client, desk.assistant, tool, BERLIN, **sent)
            _approved(client, desk.session, asked["request_id"])
            for data in (asked, _ask(client, desk.assistant, tool, BERLIN, **sent)):
                jsonschema.validate(data, schemas[tool])
                assert data["timezone"] == BERLIN
            assert data["state"] == "approved"

    def test_a_link_that_is_not_https_is_given_in_words(self, client, desk):
        assert settings.webauthn_origin.startswith("http://")
        answer, shown = self._through_the_sdk(client, desk, "2026-07-28", answers=["accept"])
        assert shown == []
        assert settings.webauthn_origin in answer.content[0].text

    def test_a_state_it_was_not_given_for_this_is_ignored(self, client, desk):
        """The id a client comes back with finds its request once it was
        decided, though the call it repeats wanted it asked again, and only for
        the token and the arguments it was for."""
        asked = _ask(client, desk.assistant, "log_session", **SESSION)["request_id"]
        assert _decide(client, desk.session, asked, "decline").status_code == 200

        def back(assistant, state: str, **changed) -> dict:
            sent = {"name": "log_session", "arguments": {**SESSION, "ask_again": True, **changed}}
            resp = _rpc(client, assistant, "tools/call", {**sent, "requestState": state}, BERLIN)
            return _data(resp.json())

        assert back(desk.assistant, asked)["state"] == "declined"
        assert back(desk.assistant, asked, end="2026-03-03T10:45")["state"] == "pending"
        for state in ("x", NOWHERE):
            answer = back(desk.assistant, state, end="2026-03-03T10:50")
            assert answer["state"] == "pending"
        other = _bearer(_mint(client, desk.session, scopes=["write:time"])["token"])
        assert back(other, asked)["state"] == "pending"
