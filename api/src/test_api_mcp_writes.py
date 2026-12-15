"""What an assistant may change, over HTTP: the timer (docs/mcp.md).

A token does nothing but read unless it was made to do more; a tool that
changes the timer does what the app's own buttons do, and refuses in words the
assistant can repeat; and each change is in the person's record, which is
theirs alone. The wall round a token limited to some projects, for these tools
as for the reads, is `test_api_mcp_reach.py`'s.
"""

from datetime import UTC, datetime, timedelta
from typing import NamedTuple

import pytest
from bson import ObjectId

from api_helpers import NOWHERE, _create_project
from beats.infrastructure.project_repositories import MongoBeatRepository
from mcp_helpers import _bearer, _call, _data, _mint, _rpc, _text
from organisation_helpers import (
    _assign,
    _create_org,
    _member_of,
    _new_user,
    _org_project,
    _seeded_id,
)

WRITER = ["write:timer"]
TOOLS = ["start_timer", "switch_timer", "stop_timer"]


class Desk(NamedTuple):
    """A person with two projects and an assistant that may run their timer."""

    session: dict[str, str]
    user_id: str
    harbour: dict
    side: dict
    assistant: dict[str, str]


@pytest.fixture
def desk(client) -> Desk:
    session = _new_user()
    return Desk(
        session,
        _seeded_id(session),
        _create_project(client, session, name="Harbour"),
        _create_project(client, session, name="Side"),
        _bearer(_mint(client, session, scopes=WRITER)["token"]),
    )


def _said(result: dict) -> tuple[bool, str]:
    return result["result"].get("isError", False), _text(result)


def _status(client, session) -> dict:
    return client.get("/api/timer/status", headers=session).json()


def _sessions(mongo, desk: Desk) -> list[dict]:
    return [*mongo.timeLogs.find({"user_id": desk.user_id}).sort("start", 1)]


def _changes(client, session) -> list[dict]:
    resp = client.get("/api/account/assistant-changes", headers=session)
    assert resp.status_code == 200, resp.text
    return resp.json()


class TestScopes:
    def test_a_token_reads_unless_it_is_given_more(self, client):
        session = _new_user()
        made = [_mint(client, session)["scopes"]]
        made += [_mint(client, session, scopes=scopes)["scopes"] for scopes in (None, [], WRITER)]
        assert made == [["read"], ["read"], ["read"], ["read", "write:timer"]]
        listed = client.get("/api/account/mcp-tokens", headers=session).json()
        assert [token["scopes"] for token in listed] == made

    def test_a_scope_nothing_answers_to_is_refused(self, client, mongo):
        session = _new_user()
        for scope in ("write:contract", "write", "*"):
            body = {"name": "x", "scopes": ["read", scope]}
            resp = client.post("/api/account/mcp-tokens", json=body, headers=session)
            assert resp.status_code == 422
            assert resp.json()["code"] == "VALIDATION_ERROR"
        assert mongo.mcp_tokens.count_documents({"user_id": _seeded_id(session)}) == 0

    def test_a_token_made_before_scopes_reads_and_no_more(self, client, desk, mongo):
        mongo.mcp_tokens.update_one({"user_id": desk.user_id}, {"$unset": {"scopes": ""}})
        listed = client.get("/api/account/mcp-tokens", headers=desk.session).json()
        assert listed[0]["scopes"] == ["read"]
        assert _data(_call(client, desk.assistant, "get_projects"))["projects"]
        assert "error" in _call(client, desk.assistant, "start_timer", {"project_name": "Side"})

    def test_its_tools_say_which_of_them_change_something(self, client, desk):
        listed = _rpc(client, desk.assistant, "tools/list").json()["result"]["tools"]
        hints = {tool["name"]: tool["annotations"] for tool in listed}
        assert [name for name, hint in hints.items() if not hint["readOnlyHint"]] == TOOLS
        for name in TOOLS:
            assert hints[name]["destructiveHint"] is False
            assert hints[name]["idempotentHint"] is True


class TestStart:
    def test_it_starts_now_and_again_changes_nothing(self, client, desk, mongo):
        before = datetime.now(UTC) - timedelta(seconds=1)
        # Sent twice, as a client does whose first answer was lost.
        first, again = (
            _call(client, desk.assistant, "start_timer", {"project_name": "harbour"})
            for _ in range(2)
        )
        assert _data(first)["changed"] is True
        assert _data(again)["changed"] is False
        started = datetime.fromisoformat(_data(first)["running_timer"]["started"])
        assert before <= started <= datetime.now(UTC)
        assert _data(again)["running_timer"]["started"] == _data(first)["running_timer"]["started"]
        # With the session's id, which a note can then be left on.
        session = f"(session {_data(first)['running_timer']['session_id']})"
        assert session == f"(session {_sessions(mongo, desk)[0]['_id']})"
        assert _text(first) == f'Timer started on "Harbour" at {started:%H:%M} {session}.'
        assert _text(again) == (
            f'The timer was already running on "Harbour", since {started:%H:%M} {session}. '
            "Nothing was changed."
        )
        assert len(_sessions(mongo, desk)) == 1
        assert _status(client, desk.session)["project"]["id"] == desk.harbour["id"]

    def test_with_another_running_it_is_refused_and_says_which(self, client, desk, mongo):
        _call(client, desk.assistant, "start_timer", {"project_name": "Harbour"})
        before = _sessions(mongo, desk)
        is_error, text = _said(
            _call(client, desk.assistant, "start_timer", {"project_name": desk.side["id"]})
        )
        assert is_error
        assert 'The timer is already running on "Harbour", since ' in text
        assert "switch_timer" in text
        assert _sessions(mongo, desk) == before

    def test_the_start_takes_no_time(self, client, desk):
        """By the server's clock only: a past start would be a logged session."""
        sent = {"project_name": "Side", "start": "2026-01-01T09:00:00Z"}
        started = _data(_call(client, desk.assistant, "start_timer", sent))["running_timer"]
        assert started["minutes_so_far"] == 0

    def test_a_name_nothing_has_is_refused(self, client, desk):
        for tool in ("start_timer", "switch_timer"):
            assert _said(_call(client, desk.assistant, tool, {"project_name": "Pier"})) == (
                True,
                "No project is called 'Pier'; get_projects lists them",
            )
            assert _said(_call(client, desk.assistant, tool))[0]


class TestSwitch:
    def test_one_session_ends_where_the_other_starts(self, client, desk, mongo):
        _call(client, desk.assistant, "start_timer", {"project_name": "Harbour"})
        switched = _call(client, desk.assistant, "switch_timer", {"project_name": "Side"})
        first, second = _sessions(mongo, desk)
        assert first["end"] == second["start"]
        assert "end" not in second
        data = _data(switched)
        assert data["changed"] is True
        assert data["stopped_session"]["project_name"] == "Harbour"
        assert data["running_timer"]["project_name"] == "Side"
        assert _text(switched).startswith('Stopped "Harbour": ')

    def test_with_none_running_it_starts_and_there_already_it_does_nothing(
        self, client, desk, mongo
    ):
        first, again = (
            _data(_call(client, desk.assistant, "switch_timer", {"project_name": "Side"}))
            for _ in range(2)
        )
        assert (first["changed"], first["stopped_session"]) == (True, None)
        assert (again["changed"], again["stopped_session"]) == (False, None)
        assert len(_sessions(mongo, desk)) == 1

    def test_an_approved_month_refuses_in_its_own_words_and_the_timer_runs_on(
        self, client, auth_headers, desk, mongo
    ):
        org = _create_org(client, auth_headers)
        _member_of(client, auth_headers, org["id"], desk.session)
        job = _org_project(client, auth_headers, org["id"], "Platform", kind="day_job")
        _assign(client, auth_headers, org["id"], job["id"], desk.user_id)
        # A month is approved once it is over; stored here for one that is not.
        today = datetime.now(UTC).date()
        for month in (today.replace(day=1), (today + timedelta(days=1)).replace(day=1)):
            mongo.org_timesheets.update_one(
                {"project_id": job["id"], "user_id": desk.user_id, "month": month.isoformat()},
                {"$set": {"status": "approved", "organisation_id": org["id"]}},
                upsert=True,
            )
        refused = _said(_call(client, desk.assistant, "start_timer", {"project_name": "Platform"}))
        assert refused[0]
        assert "is approved; ask for it to be reopened" in refused[1]

        _call(client, desk.assistant, "start_timer", {"project_name": "Harbour"})
        before = _sessions(mongo, desk)
        assert (
            _said(_call(client, desk.assistant, "switch_timer", {"project_name": "Platform"}))
            == refused
        )
        assert _sessions(mongo, desk) == before
        assert len(_changes(client, desk.session)) == 1

    @pytest.fixture
    def heard(self, monkeypatch) -> list[str]:
        events: list[str] = []

        async def dispatch(event, *_args):
            events.append(event)

        monkeypatch.setattr("beats.api.timer_actions.dispatch_webhook_event", dispatch)
        return events

    def test_a_start_that_fails_after_the_stop_does_not_hide_the_stop(
        self, client, desk, mongo, monkeypatch, heard
    ):
        _call(client, desk.assistant, "start_timer", {"project_name": "Harbour"})

        async def create(_self, _beat):
            raise RuntimeError("the store went away")

        monkeypatch.setattr(MongoBeatRepository, "create", create)
        is_error, text = _said(
            _call(client, desk.assistant, "switch_timer", {"project_name": "Side"})
        )
        assert is_error
        assert text.startswith('Stopped "Harbour": ')
        assert 'could not then be started on "Side"' in text
        assert "end" in _sessions(mongo, desk)[0]
        assert heard == ["timer.start", "timer.stop"]
        stop, start = _changes(client, desk.session)
        assert (stop["action"], stop["beat_id"]) == ("timer.stop", start["beat_id"])

    def test_sent_twice_at_once_the_one_that_stopped_says_so(
        self, client, desk, mongo, monkeypatch, heard
    ):
        """The other call found nothing left to stop, and started first."""
        _call(client, desk.assistant, "start_timer", {"project_name": "Harbour"})
        create = MongoBeatRepository.create

        async def second(self, beat):
            await create(self, beat.model_copy())
            return await create(self, beat)

        monkeypatch.setattr(MongoBeatRepository, "create", second)
        data = _data(_call(client, desk.assistant, "switch_timer", {"project_name": "Side"}))
        assert data["changed"] is True
        assert data["stopped_session"]["project_name"] == "Harbour"
        assert data["running_timer"]["project_name"] == "Side"
        assert len(_sessions(mongo, desk)) == 2
        assert heard == ["timer.start", "timer.stop"]
        assert [c["action"] for c in _changes(client, desk.session)] == [
            "timer.stop",
            "timer.start",
        ]

    def test_a_timer_on_a_project_they_can_no_longer_open_is_for_stop_timer(
        self, client, desk, mongo
    ):
        """Neither tool sends the assistant to the other, which would refuse."""
        mongo.timeLogs.insert_one(
            {"user_id": desk.user_id, "project_id": NOWHERE, "start": datetime.now(UTC)}
        )
        for tool in ("start_timer", "switch_timer"):
            is_error, text = _said(_call(client, desk.assistant, tool, {"project_name": "Side"}))
            assert is_error
            assert "a project the person can no longer open" in text
            assert "stop_timer does that" in text
            assert "switch_timer" not in text
        # And a stop of another project says that one runs, with no name to it.
        stop = _call(client, desk.assistant, "stop_timer", {"project_name": "Side"})
        timer = _data(stop)["running_timer"]
        assert (timer["project_id"], timer["project_name"]) == (NOWHERE, None)
        assert "It runs on a project the person can no longer open, since " in _text(stop)
        assert _data(_call(client, desk.assistant, "stop_timer"))["changed"] is True
        started = _call(client, desk.assistant, "start_timer", {"project_name": "Side"})
        assert _data(started)["changed"] is True


class TestStop:
    def test_it_gives_the_session_it_closed(self, client, desk, mongo):
        start = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=95)
        client.post(
            f"/api/projects/{desk.harbour['id']}/start",
            json={"time": start.isoformat()},
            headers=desk.session,
        )
        stopped = _call(client, desk.assistant, "stop_timer", tz="Asia/Tokyo")
        data = _data(stopped)
        session = data["stopped_session"]
        assert (data["changed"], data["running_timer"]) == (True, None)
        assert session["project_name"] == "Harbour"
        assert session["duration_minutes"] == 95
        assert datetime.fromisoformat(session["start"]) == start
        assert session["start"].endswith("+09:00")
        assert session["session_id"] == str(_sessions(mongo, desk)[0]["_id"])
        assert _text(stopped).endswith(f", 1h 35m (session {session['session_id']}).")
        assert "end" in _sessions(mongo, desk)[0]

    def test_with_none_running_it_says_so_and_is_no_error(self, client, desk):
        for arguments in ({}, {"project_name": "Side"}):
            result = _call(client, desk.assistant, "stop_timer", arguments)
            assert _said(result) == (False, "No timer is running, so nothing was stopped.")
            assert _data(result)["changed"] is False

    def test_a_late_stop_leaves_a_newer_timer_on_something_else(self, client, desk, mongo):
        _call(client, desk.assistant, "start_timer", {"project_name": "Side"})
        before = _sessions(mongo, desk)
        late = _call(client, desk.assistant, "stop_timer", {"project_name": "Harbour"})
        assert _data(late)["changed"] is False
        assert _data(late)["running_timer"]["project_name"] == "Side"
        assert _text(late).startswith(
            'The timer is not running on "Harbour", so nothing was stopped. It runs on "Side"'
        )
        assert _sessions(mongo, desk) == before


class TestTheSameAsTheApp:
    def test_the_webhooks_hear_what_the_buttons_would_send(self, client, desk, monkeypatch):
        heard: list[tuple] = []

        async def dispatch(event, payload, _repo, user_id):
            heard.append((event, {**payload, "beat_id": bool(payload["beat_id"])}, user_id))

        monkeypatch.setattr("beats.api.timer_actions.dispatch_webhook_event", dispatch)
        for project in (desk.harbour, desk.side):
            client.post(f"/api/projects/{project['id']}/start", json={}, headers=desk.session)
            client.post("/api/projects/stop", json={}, headers=desk.session)
        by_hand, heard = heard, []

        _call(client, desk.assistant, "start_timer", {"project_name": "Harbour"})
        _call(client, desk.assistant, "switch_timer", {"project_name": "Side"})
        _call(client, desk.assistant, "stop_timer")
        assert [event for event, *_ in by_hand] == ["timer.start", "timer.stop"] * 2
        assert heard == by_hand

    def test_a_webhook_that_cannot_be_looked_up_does_not_unsay_the_start(
        self, client, desk, monkeypatch
    ):
        async def dispatch(*_args):
            raise RuntimeError("no webhooks today")

        monkeypatch.setattr("beats.api.timer_actions.dispatch_webhook_event", dispatch)
        started = _call(client, desk.assistant, "start_timer", {"project_name": "Side"})
        assert _data(started)["changed"] is True
        assert len(_changes(client, desk.session)) == 1


class TestTheRecord:
    def test_each_real_change_is_there_once_newest_first(self, client, desk):
        for tool, arguments in (
            ("switch_timer", {"project_name": "Harbour"}),  # with none running, a start
            ("start_timer", {"project_name": "Harbour"}),  # already so
            ("start_timer", {"project_name": "Side"}),  # refused
            ("switch_timer", {"project_name": "Side"}),
            ("stop_timer", {"project_name": "Harbour"}),  # not the one running
            ("stop_timer", {}),
            ("stop_timer", {}),  # none running
        ):
            _call(client, desk.assistant, tool, arguments)
        # What the person does by hand is no assistant's.
        client.post(f"/api/projects/{desk.side['id']}/start", json={}, headers=desk.session)

        stop, switch, start = _changes(client, desk.session)
        harbour, side = desk.harbour["id"], desk.side["id"]
        assert [
            (c["action"], c["project_id"], c["from_project_id"]) for c in (start, switch, stop)
        ] == [
            ("timer.start", harbour, None),
            ("timer.switch", side, harbour),
            ("timer.stop", side, None),
        ]
        assert switch["from_beat_id"] == start["beat_id"]
        assert switch["beat_id"] == stop["beat_id"]
        assert {c["assistant"] for c in (start, switch, stop)} == {"Claude Code"}
        assert datetime.fromisoformat(stop["at"]) <= datetime.now(UTC)

    def test_it_outlives_the_token_and_is_the_persons_alone(
        self, client, auth_headers, desk, mongo
    ):
        _call(client, desk.assistant, "start_timer", {"project_name": "Side"})
        [token] = client.get("/api/account/mcp-tokens", headers=desk.session).json()
        client.delete(f"/api/account/mcp-tokens/{token['id']}", headers=desk.session)
        [change] = _changes(client, desk.session)
        assert change["token_id"] == token["id"]
        assert _changes(client, auth_headers) == []
        # Nothing on the session says who started it.
        [session] = client.get("/api/beats/", headers=desk.session).json()
        assert session["entered_by"] is None
        assert "Claude Code" not in repr(_sessions(mongo, desk))

    def test_the_list_stops_at_fifty(self, client, desk, mongo):
        now = datetime.now(UTC)
        mongo.assistant_changes.insert_many(
            {
                "user_id": desk.user_id,
                "token_id": "t",
                "assistant": "Claude Code",
                "action": "timer.start",
                "project_id": desk.side["id"],
                "beat_id": str(minutes),
                "at": now - timedelta(minutes=minutes),
            }
            for minutes in range(60)
        )
        assert [c["beat_id"] for c in _changes(client, desk.session)] == [
            str(minutes) for minutes in range(50)
        ]

    def test_one_of_a_kind_this_release_does_not_know_is_listed(self, client, desk, mongo):
        """Two releases run side by side during a deploy, and the newer one's
        row must not take the rest of the list with it."""
        mongo.assistant_changes.insert_one(
            {
                "user_id": desk.user_id,
                "token_id": "t",
                "assistant": "Claude Code",
                "action": "something.newer",
                "project_id": desk.side["id"],
                "at": datetime.now(UTC),
            }
        )
        assert [c["action"] for c in _changes(client, desk.session)] == ["something.newer"]

    def test_a_change_that_cannot_be_recorded_still_happened(self, client, desk, monkeypatch):
        async def create(_self, _change):
            raise RuntimeError("the record is full")

        monkeypatch.setattr(
            "beats.infrastructure.repositories.MongoAssistantChangeRepository.create", create
        )
        started = _call(client, desk.assistant, "start_timer", {"project_name": "Side"})
        assert _data(started)["changed"] is True
        assert _status(client, desk.session)["isBeating"] is True

    def test_erasing_the_account_takes_it(self, client, desk, mongo):
        from beats.infrastructure.database import Database
        from beats.infrastructure.erasure import erase_account

        _call(client, desk.assistant, "start_timer", {"project_name": "Side"})

        async def erase():
            return await erase_account(Database.get_db(), desk.user_id)

        assert client.portal.call(erase).deleted["assistant_changes"] == 1

    def test_a_merged_project_is_the_one_it_went_into(self, client, auth_headers, desk):
        org = _create_org(client, auth_headers)
        _member_of(client, auth_headers, org["id"], desk.session)
        old, into = (_org_project(client, auth_headers, org["id"], n) for n in ("Old", "Into"))
        for project in (old, into):
            _assign(client, auth_headers, org["id"], project["id"], desk.user_id)
        _call(client, desk.assistant, "start_timer", {"project_name": "Old"})
        _call(client, desk.assistant, "switch_timer", {"project_name": "Side"})
        resp = client.post(
            f"/api/organisations/{org['id']}/projects/{old['id']}/merge",
            json={"into": into["id"]},
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        assert "assistant" not in resp.text
        switch, start = _changes(client, desk.session)
        assert switch["from_project_id"] == start["project_id"] == into["id"]


class TestResolveProject:
    @pytest.fixture
    def reader(self, client, desk, mongo) -> dict[str, str]:
        for project, paths, repository in (
            (desk.harbour, ["/home/me/harbour"], "acme/harbour"),
            (desk.side, ["/home/me/harbour/side", "/srv/shared"], None),
        ):
            mongo.projects.update_one(
                {"_id": ObjectId(project["id"])},
                {"$set": {"autostart_repos": paths, "github_repo": repository}},
            )
        return _bearer(_mint(client, desk.session)["token"])

    @pytest.mark.parametrize(
        ("sent", "matched_by", "found"),
        [
            ({"path": "/home/me/harbour/api"}, "path", ["Harbour"]),
            ({"path": "/home/me/harbour/side"}, "path", ["Side"]),
            ({"repository": "git@github.com:Acme/harbour.git"}, "repository", ["Harbour"]),
            # The directory is the nearer answer, and the repository the next.
            ({"path": "/srv/shared", "repository": "acme/harbour"}, "path", ["Side"]),
            ({"path": "/tmp", "repository": "acme/harbour"}, "repository", ["Harbour"]),
            ({"path": "/tmp"}, None, []),
        ],
    )
    def test_it_names_the_project_and_prints_no_path(self, client, reader, sent, matched_by, found):
        answer = _call(client, reader, "resolve_project", sent)
        data = _data(answer)
        assert data["matched_by"] == matched_by
        assert [p["project_name"] for p in data["projects"]] == found
        for place in ("/home/me", "/srv", "acme/harbour"):
            assert place not in repr(answer)

    def test_a_directory_of_a_project_not_given_is_not_the_given_ones_around_it(
        self, client, desk, reader
    ):
        """Else the person's own time would start on the project around it.
        Its repository is no second guess, and nothing says whose it is."""
        limited = _bearer(_mint(client, desk.session, project_ids=[desk.harbour["id"]])["token"])
        inside, nowhere = (
            _call(client, limited, "resolve_project", {"path": path, **also})
            for path, also in (
                ("/home/me/harbour/side/src", {"repository": "acme/harbour"}),
                ("/tmp", {}),
            )
        )
        assert _data(inside)["projects"] == []
        assert inside["result"] == nowhere["result"]
        around = _call(client, limited, "resolve_project", {"path": "/home/me/harbour/api"})
        assert [p["project_name"] for p in _data(around)["projects"]] == ["Harbour"]

    def test_with_nothing_to_look_for_it_is_refused(self, client, reader):
        assert _said(_call(client, reader, "resolve_project", {"path": " "})) == (
            True,
            "send a path, a repository or both",
        )


@pytest.mark.parametrize(
    ("mode", "revision"), [("legacy", "2025-11-25"), ("2026-07-28", "2026-07-28")]
)
def test_each_change_goes_through_the_sdks_client_on_both_revisions(client, desk, mode, revision):
    import httpx2
    import jsonschema
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client

    async def change_everything():
        http = httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=client.app), headers=desk.assistant
        )
        url = "http://testserver/api/mcp?tz=Europe/Berlin"
        async with (
            http,
            Client(streamable_http_client(url, http_client=http), mode=mode) as assistant,
        ):
            listed = {tool.name: tool for tool in (await assistant.list_tools()).tools}
            answers = [
                (listed[name], await assistant.call_tool(name, arguments))
                for name, arguments in (
                    ("start_timer", {"project_name": "Harbour"}),
                    ("switch_timer", {"project_name": "Side"}),
                    ("stop_timer", {"project_name": "Harbour"}),
                    ("stop_timer", {}),
                )
            ]
            return assistant.protocol_version, answers

    spoken, answers = client.portal.call(change_everything)
    assert spoken == revision
    for tool, answer in answers:
        assert not answer.is_error, answer.content
        assert tool.annotations.read_only_hint is False
        jsonschema.validate(answer.structured_content, tool.output_schema)
    assert [a.structured_content["changed"] for _, a in answers] == [True, True, False, True]
