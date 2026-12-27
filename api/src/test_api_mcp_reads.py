"""Single tools of the MCP server against the routes they answer for (docs/mcp.md).

A figure an assistant reads is the one the app shows, so each test asks the
tool and the page's route about the same data and compares. Every answer is
held to the schema its tool declares. The words and the edges are
`beats/test_coach_reads.py`'s; the tokens, the wall and the protocol
`test_api_mcp.py`'s.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import jsonschema
import pytest

from api_helpers import (
    COMPANY_DAY,
    EASTER_MONDAY,
    KITE_RATE,
    VACATION,
    WEEK,
    _bill,
    _billable_from,
    _billing_budgets,
    _create_client,
    _create_project,
    _freelance,
    _log,
    _month,
    _put_billing_budget,
    signed_in,
)
from mcp_helpers import _bearer, _call, _data, _mint, _rpc, _text
from organisation_helpers import (
    FULL_TIME,
    _assign,
    _beat,
    _decide_sheet,
    _employed,
    _member_of,
    _new_user,
    _submit,
)

Ask = Callable[..., tuple[str, dict]]


def _ask_as(client, session: dict[str, str]) -> Ask:
    """Ask a tool over the server as the person signed in, on one token."""
    headers = _bearer(_mint(client, session)["token"])
    tools = _rpc(client, headers, "tools/list").json()["result"]["tools"]
    schemas = {tool["name"]: tool["outputSchema"] for tool in tools}

    def ask(tool: str, arguments: dict | None = None, tz: str = "UTC") -> tuple[str, dict]:
        result = _call(client, headers, tool, arguments, tz)
        assert "structuredContent" in result["result"], result
        jsonschema.validate(_data(result), schemas[tool])
        return _text(result), _data(result)

    return ask


@pytest.fixture
def auth_headers(auth_info) -> dict[str, str]:
    """A session signed in just now: making a token takes one."""
    return signed_in(auth_info["user_id"])


@pytest.fixture
def ask(client, auth_headers, mongo) -> Ask:
    mongo.mcp_tokens.delete_many({})
    return _ask_as(client, auth_headers)


def _get(client, headers, path: str, **params):
    resp = client.get(path, params=params, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _employment(client, headers, name: str, **contract) -> dict:
    """A day job by its name, which the tools find it by."""
    return _create_project(
        client, headers, name=name, kind="day_job", contract={"terms": FULL_TIME, **contract}
    )


def _absence(client, headers, project_id: str, day: str, type_: str = "vacation", **fields):
    resp = client.post(
        f"/api/projects/{project_id}/absences",
        json={"date": day, "type": type_, **fields},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text


class TestDayJob:
    def test_the_vacation_is_the_pages(self, client, auth_headers, ask):
        job = _employment(client, auth_headers, name="Harbour", vacation=VACATION)
        _absence(client, auth_headers, job["id"], "2026-03-04")
        _absence(client, auth_headers, job["id"], "2026-03-05", half_day=True)
        _absence(client, auth_headers, job["id"], "2026-03-06", "sick")
        _absence(client, auth_headers, job["id"], "2027-03-02")

        for year in (2026, 2027):
            page = _get(client, auth_headers, f"/api/projects/{job['id']}/vacation", year=year)
            _, data = ask("get_vacation", {"project_name": "Harbour", "year": year})
            (row,) = data["projects"]
            assert {
                "year": data["year"],
                "accrued": row["given_this_year_days"],
                "carried_in": row["carried_in_days"],
                "available": row["available_days"],
                "booked": row["booked_days"],
                "remaining": row["left_days"],
            } == page
            assert row["taken_days"] + row["planned_days"] == page["booked"]

    def test_the_days_off_are_the_calendars(self, client, auth_headers, ask):
        job = _employment(
            client,
            auth_headers,
            name="Quay",
            holiday_country="GB",
            holiday_subdivision="ENG",
            company_holidays=[COMPANY_DAY],
            holidays_not_given=[EASTER_MONDAY],
        )
        _absence(client, auth_headers, job["id"], "2026-03-05", "sick", note="the knee")
        # New Year's Day comes before the contract, so it is not a day off it.
        page = [
            h
            for h in _get(
                client,
                auth_headers,
                f"/api/projects/{job['id']}/holidays",
                year=2026,
                include="not_given",
            )
            if h["date"] >= "2026-01-05"
        ]

        text, data = ask("get_days_off", {"project_name": "Quay", "year": 2026})
        (row,) = data["projects"]
        assert {d["date"] for d in row["days_off"]} == {
            "2026-03-05",
            *(h["date"] for h in page if h["given"]),
        }
        assert [d["date"] for d in row["public_holidays_not_given"]] == [EASTER_MONDAY]
        for private in (COMPANY_DAY["name"], "knee", "sick"):
            assert private not in text
            assert private not in str(data)

    def test_the_ledger_is_the_pages(self, client, auth_headers, ask):
        tz = "Pacific/Auckland"
        today = datetime.now(ZoneInfo(tz)).date()
        monday = today - timedelta(days=today.weekday())
        start = monday - timedelta(weeks=5)
        job = _employment(
            client,
            auth_headers,
            name="Dock",
            terms=[
                {
                    "effective_from": start.isoformat(),
                    "schedule_type": "full_time",
                    "full_time_hours": 40,
                }
            ],
            opening_balance_hours=3,
        )
        for weeks_ago, minutes in ((4, 500), (3, 2500), (1, 431)):
            day = monday - timedelta(weeks=weeks_ago)
            _log(client, auth_headers, job["id"], f"{day}T02:00:00+00:00", minutes)
        _absence(client, auth_headers, job["id"], (monday - timedelta(days=6)).isoformat())
        resp = client.post(
            f"/api/projects/{job['id']}/adjustments",
            params={"tz": tz},
            json={"date": (monday - timedelta(days=5)).isoformat(), "kind": "reset", "hours": 1},
            headers=auth_headers,
        )
        assert resp.status_code == 201, resp.text

        page = _get(client, auth_headers, f"/api/projects/{job['id']}/ledger", weeks=8, tz=tz)
        _, data = ask("get_ledger", {"project_name": "dock"}, tz)
        assert [
            (
                w["week_of"],
                w["worked_hours"],
                w["balance_at_close"] and w["balance_at_close"]["hours"],
                w["balance_moved_hours"],
                [(a["date"], a["moved_balance_by_hours"]) for a in w["adjustments"]],
            )
            for w in data["weeks"]
        ] == [
            (
                w["week_of"],
                w["worked"],
                w["balance_end"],
                w["balance_moved"],
                [(a["date"], a["applied"]) for a in w["adjustments"]],
            )
            for w in page["weeks"]
        ]
        assert [w["goal_hours"] for w in data["weeks"]] == [
            w["contract_expected"] for w in page["weeks"]
        ]
        assert [d["date"] for d in data["weeks"][1]["days_off"]] == [
            (monday - timedelta(days=6)).isoformat()
        ]
        today_ = data["balance_today"]
        assert today_["opening_hours"] == 3
        assert {
            "balance": today_["balance"]["hours"],
            "worked": today_["worked_hours"],
            "expected": today_["expected_hours"],
            "adjusted": today_["adjusted_hours"],
        }.items() <= page["totals"].items()

    def test_an_argument_out_of_bounds_is_an_error_the_assistant_sees(self, client, auth_headers):
        headers = _bearer(_mint(client, auth_headers)["token"])
        result = _call(client, headers, "get_ledger", {"project_name": "Dock", "weeks": 60})
        assert result["result"]["isError"] is True
        assert "from 1 to 26" in _text(result)


class TestPlanAndFocus:
    def test_the_plan_is_the_saved_one_against_the_ledgers_hours(self, client, auth_headers, ask):
        today = datetime.now(UTC).date()
        monday = today - timedelta(days=today.weekday())
        book = _create_project(client, auth_headers, name="Book")
        yard = _create_project(client, auth_headers, name="Yard")
        last_monday = monday - timedelta(weeks=1)
        _log(client, auth_headers, book["id"], f"{last_monday}T08:00:00+00:00", 100)
        _log(client, auth_headers, yard["id"], f"{last_monday}T11:00:00+00:00", 50)
        resp = client.put(
            "/api/plans/weekly",
            json={
                "week_of": last_monday.isoformat(),
                "budgets": [{"project_id": book["id"], "planned_hours": 6}],
            },
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text

        wednesday = (last_monday + timedelta(days=2)).isoformat()
        _, data = ask("get_plan", {"week": wednesday})
        rows = {p["project_name"]: p for p in data["projects"]}
        for project in (book, yard):
            ledger = _get(client, auth_headers, f"/api/projects/{project['id']}/ledger", weeks=2)
            assert rows[project["name"]]["worked_hours"] == ledger["weeks"][1]["worked"]
        assert rows["Book"]["planned_hours"] == 6
        assert rows["Yard"]["planned_hours"] is None

    def test_flow_and_focus_are_the_pages(self, client, auth_headers, auth_info, mongo, ask):
        tz, day = "Europe/Berlin", "2026-03-04"
        project = _create_project(client, auth_headers, name="Crane")
        for start, minutes in (("08:00", 95), ("10:00", 20), ("13:00", 50)):
            _log(client, auth_headers, project["id"], f"{day}T{start}:00+00:00", minutes)
        # Through the repository's own stored form: the route takes only a
        # device's token.
        mongo.flow_windows.insert_many(
            {
                "user_id": auth_info["user_id"],
                "window_start": f"{at}:00Z",
                "window_end": f"{at}:59Z",
                "flow_score": score,
                "dominant_category": category,
                "dominant_bundle_id": "com.secret.app",
                "editor_repo": "/home/me/secret",
            }
            for at, score, category in (
                ("2026-03-03T22:59", 1.0, "coding"),
                ("2026-03-03T23:00", 0.61, "coding"),
                ("2026-03-04T09:00", 0.83, "coding"),
                ("2026-03-04T09:10", 0.0, "drift"),
                ("2026-03-04T23:00", 1.0, "coding"),
            )
        )

        text, data = ask("get_focus", {"date": day}, tz)
        page = _get(
            client,
            auth_headers,
            "/api/signals/flow-windows/summary",
            start="2026-03-03T23:00:00Z",
            end="2026-03-04T22:59:59Z",
        )
        assert data["flow"]["readings"] == page["count"] == 3
        assert data["flow"]["average"] == round(page["avg"] * 100)
        assert data["flow"]["peak"] == round(page["peak"] * 100)
        assert datetime.fromisoformat(data["flow"]["peak_at"]) == datetime.fromisoformat(
            page["peak_at"]
        )
        scores = _get(client, auth_headers, "/api/intelligence/focus-scores", week_of=WEEK, tz=tz)
        assert len(scores) == 3
        assert [(s["focus_score"], s["parts"]) for s in data["scored_sessions"]] == [
            (s["score"], s["components"]) for s in scores
        ]
        assert "secret" not in text + str(data)

        _, week = ask("get_focus", {"week": day}, tz)
        # Tuesday's 23:59 and Wednesday's midnight are the person's days.
        flows = {d["date"]: d["flow"] for d in week["days"]}
        assert (flows["2026-03-03"]["average"], flows["2026-03-05"]["average"]) == (100, 100)
        assert flows["2026-03-04"] == data["flow"]


class TestApprovals:
    """What a member sent in and what came of it: theirs alone, whatever
    their role, and with nobody's name."""

    def test_no_byte_of_it_is_another_members(self, client, auth_headers):
        owner = auth_headers
        member, admin = _new_user(), _new_user()
        org, project, member_id = _employed(client, owner, member)
        admin_id = _member_of(client, owner, org["id"], admin, role="admin")
        _assign(client, owner, org["id"], project["id"], admin_id)
        url = f"/api/organisations/{org['id']}"
        resp = client.put(
            f"{url}/projects/{project['id']}/members/{admin_id}/contract",
            json={"contract": {"terms": FULL_TIME}, "managed": True},
            headers=owner,
        )
        assert resp.status_code == 200, resp.text

        sent: dict[str, str] = {}
        for who, session, day in (
            ("member", member, "2026-04-07"),
            ("admin", admin, "2026-04-09"),
        ):
            _beat(client, session, project["id"], f"{WEEK}T08:00", 300 if who == "member" else 60)
            sheet = _submit(client, session, org["id"], project["id"], "2026-03")
            assert sheet.status_code == 201, sheet.text
            sent[who] = sheet.json()["id"]
            asked = client.post(
                f"{url}/absence-requests",
                json={
                    "project_id": project["id"],
                    "date": day,
                    "type": "sick",
                    "note": f"{who}-note",
                },
                headers=session,
            )
            assert asked.status_code == 201, asked.text
            declined = client.post(
                f"{url}/absence-requests/{asked.json()['id']}/decision",
                json={"approve": False, "comment": f"{who}-declined"},
                headers=owner,
            )
            assert declined.status_code == 200, declined.text
        back = _decide_sheet(
            client, owner, org["id"], sent["member"], approve=False, comment="member-back"
        )
        assert back.status_code == 200, back.text
        approved = _decide_sheet(client, owner, org["id"], sent["admin"], approve=True)
        assert approved.status_code == 200, approved.text

        text, data = _ask_as(client, member)("get_approvals")
        (sheet,), (request,) = data["timesheets"], data["absence_requests"]
        assert data["organisations"] == [org["name"]]
        assert (sheet["project_name"], sheet["month"]) == (project["name"], "2026-03")
        assert (sheet["status"], sheet["reason"]) == ("sent back", "member-back")
        assert (request["date"], request["status"]) == ("2026-04-07", "declined")
        assert request["reason"] == "member-declined"
        theirs = text + str(data)

        # The admin decides for everyone and still reads only their own.
        text, data = _ask_as(client, admin)("get_approvals")
        (sheet,) = data["timesheets"]
        [own] = [
            s
            for s in _get(client, admin, f"{url}/timesheets")
            if s["user_id"] == admin_id  # the route gives a decider everyone's
        ]
        assert sheet["approved_worked_hours"] == own["frozen"]["worked"]
        assert sheet["approved_expected_hours"] == own["frozen"]["expected"]
        assert [r["date"] for r in data["absence_requests"]] == ["2026-04-09"]
        admins = text + str(data)

        for answer, other, other_id, other_day in (
            (theirs, "admin-", admin_id, "2026-04-09"),
            (admins, "member-", member_id, "2026-04-07"),
        ):
            for private in (other, other_id, other_day, "-note", "sick", "@example.com"):
                assert private not in answer

        # The owner sent nothing in, and is told only that.
        text, data = _ask_as(client, owner)("get_approvals")
        assert (data["timesheets"], data["absence_requests"]) == ([], [])
        assert "member" not in text
        assert "admin" not in text

    def test_someone_who_left_reads_nothing_of_it(self, client, auth_headers):
        member = _new_user()
        org, project, _ = _employed(client, auth_headers, member)
        sheet = _submit(client, member, org["id"], project["id"], "2026-03")
        assert sheet.status_code == 201, sheet.text
        resp = client.post(f"/api/organisations/{org['id']}/leave", headers=member)
        assert resp.status_code < 300, resp.text
        text, data = _ask_as(client, member)("get_approvals")
        assert (data["organisations"], data["timesheets"]) == ([], [])
        assert "in no organisation" in text

    def test_a_long_history_stops_and_says_so(self, client, auth_headers, mongo):
        member = _new_user()
        org, project, member_id = _employed(client, auth_headers, member)
        mongo.org_timesheets.insert_many(
            {
                "organisation_id": org["id"],
                "project_id": project["id"],
                "user_id": member_id,
                "month": date(2020 + n // 12, n % 12 + 1, 1).isoformat(),
                "status": "submitted",
                "submitted_at": "2026-03-01T00:00:00Z",
                "history": [],
            }
            for n in range(20)
        )
        _, data = _ask_as(client, member)("get_approvals")
        assert [s["month"] for s in data["timesheets"]][:2] == ["2021-08", "2021-07"]
        assert len(data["timesheets"]) == 12
        assert data["older_timesheets_left_out"] is True


def _billed(client, headers, name: str, project: str, rate: int | None, **fields) -> dict:
    """A freelance project billed to a new client from March on, at the
    client's rate or with none: the client's and the project's ids."""
    rates = [{"effective_from": "2026-01-01", "rate_minor": rate}] if rate else []
    owes = _create_client(client, headers, name=name, rates=rates, **fields)
    work = _freelance(client, headers, project)
    resp = _bill(client, headers, work["id"], owes["id"], _billable_from("2026-03-01"))
    assert resp.status_code == 200, resp.text
    return {"client": owes["id"], "project": work["id"]}


class TestBilling:
    @pytest.fixture(autouse=True)
    def _no_billing(self, mongo):
        # clean_db is class-scoped, and both reads list everything.
        for name in ("clients", "project_billing", "billing_budgets", "billable_overrides"):
            mongo[name].delete_many({})
        mongo.timeLogs.delete_many({})

    def test_a_month_is_the_clients_pages(self, client, auth_headers, ask):
        """Two rates on one project, an hour with no rate, one marked not
        billable, and the month's first hour in Berlin, which is February's in
        UTC."""
        contact = {"contact_name": "Mira Ott", "contact_email": "mira@kite.example"}
        kite = _create_client(client, auth_headers, name="Studio\nKite", rates=KITE_RATE, **contact)
        website = _freelance(client, auth_headers, "Website")
        terms = [
            {"effective_from": "2026-03-01", "billable": True},
            {"effective_from": "2026-03-16", "billable": True, "rate_minor": 123450},
        ]
        assert _bill(client, auth_headers, website["id"], kite["id"], terms).status_code == 200
        _beat(client, auth_headers, website["id"], "2026-02-28T23:30:00", 60)
        _beat(client, auth_headers, website["id"], "2026-03-20T09:00:00", 90)
        marked = _beat(client, auth_headers, website["id"], "2026-03-21T09:00:00", 45)
        resp = client.put(
            f"/api/billing/entries/{marked['id']}", json={"billable": False}, headers=auth_headers
        )
        assert resp.status_code == 200, resp.text
        unpriced = _billed(client, auth_headers, "Acme", "Rebrand", None)
        _beat(client, auth_headers, unpriced["project"], "2026-03-05T09:00:00", 30)
        yen = _billed(client, auth_headers, "Tokyo", "Kiosk", 8000, currency="JPY")
        _beat(client, auth_headers, yen["project"], "2026-03-05T09:00:00", 90)
        dinar = _billed(client, auth_headers, "Kuwait", "Harbour", 1234, currency="KWD")
        _beat(client, auth_headers, dinar["project"], "2026-03-05T09:00:00", 60)
        _create_client(client, auth_headers, name="Idle")
        logo = _freelance(client, auth_headers, "Logo")
        _beat(client, auth_headers, logo["id"], "2026-03-12T09:00:00", 240)

        text, data = ask("get_billing", {"month": "2026-03"}, tz="Europe/Berlin")
        page = _month(client, auth_headers, "2026-03", tz="Europe/Berlin")
        for owes in page["clients"]:
            owes["name"] = " ".join(owes["name"].split())
            del owes["entries"]
        assert {key: data[key] for key in page} == page

        assert text.splitlines() == [
            "Billing for 2026-03-01 to 2026-03-31:",
            "Total in EUR: EUR 1,936.75 for 3h, 0.5h of them with no rate and in no amount",
            "Total in JPY: JPY 12,000 for 1.5h",
            "Total in KWD: KWD 1.234 for 1h",
            "- Acme: EUR 0.00 for 0.5h, 0.5h of them with no rate and in no amount",
            "  - Rebrand, 2026-03-01 to 2026-03-31: 0.5h with no rate",
            "- Kuwait: KWD 1.234 for 1h",
            "  - Harbour, 2026-03-01 to 2026-03-31: 1h at KWD 1.234 an hour (the client's rate),"
            " KWD 1.234",
            "- Studio Kite: EUR 1,936.75 for 2.5h; 0.75h more not billable",
            "  - Website, 2026-03-01 to 2026-03-15: 1h at EUR 85.00 an hour (the client's rate),"
            " EUR 85.00",
            "  - Website, 2026-03-16 to 2026-03-31: 1.5h at EUR 1,234.50 an hour (the project's"
            " rate), EUR 1,851.75",
            "- Tokyo: JPY 12,000 for 1.5h",
            "  - Kiosk, 2026-03-01 to 2026-03-31: 1.5h at JPY 8,000 an hour (the client's rate),"
            " JPY 12,000",
            "Clients with no hours: Idle",
            "Freelance hours billed to no one, in no figure above:",
            "- Logo: 4h",
        ]
        assert "Mira" not in text + repr(data)
        assert "mira@" not in text + repr(data)

    def test_this_month_is_the_one_read_and_a_timer_is_in_no_figure(
        self, client, auth_headers, ask
    ):
        kite = _billed(client, auth_headers, "Kite", "Website", 8500)
        text, data = ask("get_billing")
        assert "Nothing to bill." in text
        assert (data["month"], data["last"]) == (data["today"][:7], data["today"])
        now = datetime.now(UTC).replace(second=0, microsecond=0, tzinfo=None)
        _beat(client, auth_headers, kite["project"], now.isoformat(), None)
        text, data = ask("get_billing")
        [owes] = data["clients"]
        assert (owes["running"], owes["billable_hours"], owes["amount_minor"]) == (True, 0.0, 0)
        assert "a billable timer is running, which counts once it stops" in text

    @pytest.mark.parametrize("month", ["2026-3", "2026-03-01", "March", 3])
    def test_what_is_no_month_is_refused(self, client, auth_headers, ask, month):
        headers = _bearer(_mint(client, auth_headers)["token"])
        result = _call(client, headers, "get_billing", {"month": month})
        assert result["result"]["isError"] is True
        assert _text(result) == f"month must be a month as YYYY-MM, not {month!r}"

    def test_a_month_not_started_is_refused_in_words(self, client, auth_headers, ask):
        headers = _bearer(_mint(client, auth_headers)["token"])
        result = _call(client, headers, "get_billing", {"month": "2999-01"})
        assert result["result"]["isError"] is True
        assert "structuredContent" not in result["result"]
        assert _text(result) == (
            f"January 2999 has not started yet; this month is {datetime.now(UTC):%Y-%m}"
        )

    def test_the_budgets_are_the_pages(self, client, auth_headers, ask):
        """One in money that is nearly spent, one in hours that is passed, one
        that has not started, and one on an archived client."""

        def budget(scope: str, scope_id: str, **fields) -> None:
            resp = _put_billing_budget(client, auth_headers, scope, scope_id, **fields)
            assert resp.status_code == 200, resp.text

        in_money = {"unit": "money", "limit_hours": None}
        from_march = {"period": "total", "starts_on": "2026-03-01"}
        kite = _billed(client, auth_headers, "Kite", "Website", 8500)
        _beat(client, auth_headers, kite["project"], "2026-03-02T09:00:00", 120)
        budget("clients", kite["client"], **in_money, **from_march, limit_minor=20000)
        budget("projects", kite["project"], **from_march, limit_hours=1.5)
        yen = _billed(client, auth_headers, "Tokyo", "Kiosk", None, currency="JPY")
        later = {"period": "total", "starts_on": "2999-01-01"}
        budget("clients", yen["client"], **in_money, **later, limit_minor=1200000)
        old = _billed(client, auth_headers, "Zeta", "Attic", None)
        _beat(client, auth_headers, old["project"], "2026-03-02T09:00:00", 60)
        budget("clients", old["client"], **from_march)
        resp = client.post(f"/api/clients/{old['client']}/archive", headers=auth_headers)
        assert resp.status_code < 300, resp.text

        text, data = ask("get_billing_budgets")
        page = _billing_budgets(client, auth_headers)
        assert len(page) == 4
        shown = [{k: row[k] for k in page[0]} for row in data["budgets"]]
        assert shown == page
        assert [row["client_name"] for row in data["budgets"]] == ["Kite", "Kite", "Tokyo", "Zeta"]
        assert text.splitlines() == [
            f"Billing budgets as of {data['today']}:",
            "- Kite, all its projects, in all from 2026-03-01: EUR 30.00 left of EUR 200.00;"
            " 85% used, 2h and EUR 170.00 so far; past the warning at 80%",
            "- Website, a project for Kite, in all from 2026-03-01: 0.5h over a limit of 1.5h;"
            " 133% used, 2h and EUR 170.00 so far; used up",
            "- Tokyo, all its projects, in all from 2999-01-01: JPY 1,200,000 left of"
            " JPY 1,200,000; not started, so nothing is counted yet",
            "- Zeta, all its projects, in all from 2026-03-01: 39h left of 40h;"
            " 2% used, 1h and EUR 0.00 so far, 1h of them with no rate and in no amount;"
            " the warning is at 80%; archived, so it no longer warns",
        ]

    def test_a_running_timer_is_given_by_the_persons_clock(self, client, auth_headers, ask):
        assert ask("get_billing_budgets")[0] == "No billing budgets."
        kite = _billed(client, auth_headers, "Kite", "Website", 8500)
        resp = _put_billing_budget(
            client, auth_headers, "clients", kite["client"], limit_hours=10, warn_at_percent=50
        )
        assert resp.status_code == 200, resp.text
        # On the minute, so that it started today in both zones.
        since = datetime.now(UTC).replace(second=0, microsecond=0)
        _beat(client, auth_headers, kite["project"], since.replace(tzinfo=None).isoformat(), None)
        text, data = ask("get_billing_budgets", tz="Asia/Kolkata")
        [row] = data["budgets"]
        [page] = _billing_budgets(client, auth_headers, tz="Asia/Kolkata")
        assert (row["running"]["project_name"], row["running"]["priced"]) == ("Website", True)
        for key, hours in (("since", 0), ("near_at", 5), ("over_at", 10)):
            assert row["running"][key].endswith("+05:30")
            at = datetime.fromisoformat(row["running"][key])
            assert at == since + timedelta(hours=hours)
            assert at == datetime.fromisoformat(page["running"][key])
        near, over = (
            f"{datetime.fromisoformat(row['running'][key]):%Y-%m-%d %H:%M}"
            for key in ("near_at", "over_at")
        )
        assert f"it reaches the warning around {near}; left running, it reaches" in text
        assert f"the limit around {over}" in text
        assert row["billable_hours"] == 0.0
