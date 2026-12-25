"""The marketing plan (docs/backoffice.md § The plan): what `scripts/plan.py`
refuses to push, and what the page is told when the file cannot be read.

Everything in it is made up: the real one is private, and this repository is not.
"""

import copy
import json
from datetime import date

import httpx
import pytest

from beats.operator.plan import GcsPlan, PlanUnreadable, parse, problems

TODAY = date(2030, 5, 15)  # a Wednesday

ANSWERS = [
    {"key": "out", "label": "It is out", "recommended": True},
    {"key": "later", "label": "Not this week"},
]
GOOD = {
    "format": 1,
    "written_at": "2030-05-14T08:00:00Z",
    "minutes_a_week": 90,
    "note": ["Nine signed up."],
    "bets": [
        {
            "id": "stay",
            "title": "People who stay",
            "whom": "Whoever comes by themselves",
            "count": "regulars",
            "counts_from": "2030-05-01",
            "go": 8,
            "between": "Work on their first week",
            "stop": 2,
            "at_least": 50,
            "read_from": "2030-05-14",
            "decide_on": "2030-07-01",
            "state": "running",
            "why": "Nothing else matters if nobody stays.",
        }
    ],
    "steps": [
        {
            "id": "pictures",
            "title": "Pictures",
            "why": "The store asks for them.",
            "holder": "claude",
            "state": "done",
        },
        {
            "id": "store",
            "bet": "stay",
            "title": "Send it to the store",
            "why": "People look there.",
            "holder": "owner",
            "minutes": 35,
            "week": "2030-05-13",
            "waits_for": ["pictures"],
            "place": "store",
            "words": [{"label": "Name", "text": "A timer"}],
            "state": "ready",
            "answers": ANSWERS,
        },
    ],
    "places": [
        {
            "id": "store",
            "name": "A store",
            "url": "https://example.com",
            "who_writes": "claude_drafts",
            "rules": ["Five pictures at most"],
            "read_on": "2030-05-10",
        }
    ],
    "words": [
        {"id": "line", "label": "In one line", "text": "npx pnpm@12.30.1 or hello@lifepete.com"}
    ],
}


# What the page is told where there is no plan to show.
NOTHING = {
    "available": True,
    "plan": None,
    "problem": None,
    "answers": "not_kept",
    "asked": [],
}


def _with(change) -> dict:
    raw = copy.deepcopy(GOOD)
    change(raw)
    return raw


def _broken(change, *, today: date = TODAY, before: dict | None = None) -> list[str]:
    plan = parse(json.dumps(_with(change)))
    return problems(plan, today=today, before=parse(json.dumps(before)) if before else None)


def _another(raw: dict, id: str, **more) -> None:
    raw["steps"].append({**raw["steps"][1], "id": id, **more})


class TestRules:
    def test_a_good_plan_breaks_none(self):
        assert _broken(lambda raw: None, before=GOOD) == []

    @pytest.mark.parametrize(
        ("change", "said"),
        [
            (
                lambda raw: [_another(raw, f"s{i}", minutes=1) for i in range(3)],
                "4 steps wait for the owner",
            ),
            (lambda raw: _another(raw, "more", minutes=56), "91 minutes, 90 at most"),
            # A week gone by leaves its open steps to this one.
            (
                lambda raw: _another(
                    raw, "late", minutes=56, week="2030-05-06", state="waiting", waits_for=["store"]
                ),
                "91 minutes, 90 at most",
            ),
            (lambda raw: raw["places"][0].update(who_writes="owner"), "the owner's own words"),
            (lambda raw: raw["places"][0].update(who_writes="nobody"), "nobody writes"),
            (lambda raw: raw["places"][0].update(read_on="2030-04-30"), "read them again"),
            (lambda raw: raw["places"][0].update(not_before="2030-05-16"), "not before"),
            (lambda raw: raw["steps"][0].update(state="waiting"), "still waits for pictures"),
            (lambda raw: raw["steps"][1].pop("minutes"), "without its minutes"),
            (lambda raw: raw["steps"][1].update(answers=ANSWERS[:1]), "two to four answers"),
            (lambda raw: raw["steps"][1].update(answers=ANSWERS[1:] * 2), "one answer is"),
            (lambda raw: raw["steps"][0].update(holder="other"), "who the other is"),
            (lambda raw: raw["bets"][0].update(decide_on="2030-05-02"), "then decided"),
            (lambda raw: raw["bets"][0].pop("at_least"), "how many must have come"),
            (lambda raw: raw["note"].append("Ask ana@example.com"), "note.1: an address"),
            (lambda raw: raw["words"][0].update(text="<b>Now</b>"), "words.line.text: markup"),
        ],
    )
    def test_a_rule_broken_is_said(self, change, said):
        assert any(said in one for one in _broken(change)), _broken(change)

    @pytest.mark.parametrize("line", ["go", "stop", "at_least"])
    def test_a_line_stands_from_the_first_reading_on(self, line):
        def move(raw):
            raw["bets"][0][line] -= 1

        assert _broken(move, before=GOOD) == [f"bet stay: read since 2030-05-14, so {line} stands"]
        assert _broken(move, before=GOOD, today=date(2030, 5, 13)) == []

    def test_the_day_of_the_first_reading_cannot_be_moved_to_free_the_lines(self):
        def move(raw):
            raw["bets"][0].update(read_from="2030-06-01", go=3)

        assert "go, read_from stands" in _broken(move, before=GOOD)[0]

    def test_a_bet_that_was_read_is_decided_and_not_deleted(self):
        def drop(raw):
            raw["bets"].clear()
            raw["steps"][1]["bet"] = None

        assert "decided and not deleted" in _broken(drop, before=GOOD)[0]


@pytest.mark.parametrize(
    "change",
    [
        lambda raw: raw["steps"][1].update(place="elsewhere"),
        lambda raw: raw["steps"][1].update(waits_for=["nothing"]),
        lambda raw: raw["steps"][1].update(week="2030-05-14"),
        lambda raw: raw["steps"][1].update(link="http://example.com"),
        lambda raw: raw["places"][0].update(url="javascript:alert(1)"),
        lambda raw: raw["steps"][1].update(minuets=5),
        lambda raw: raw["steps"].append(raw["steps"][0]),
    ],
)
def test_a_file_the_page_could_not_draw_is_no_plan(change):
    with pytest.raises(PlanUnreadable):
        parse(json.dumps(_with(change)))


class TestRead:
    @pytest.fixture(autouse=True)
    def _store(self, operator_client):
        state = operator_client.app.state
        was = getattr(state, "plan_store", None)
        yield
        state.plan_store = was

    def _read(self, client, answer) -> dict:
        def google(request: httpx.Request) -> httpx.Response:
            if "token" in str(request.url):
                return httpx.Response(200, json={"access_token": "t"})
            return answer(request)

        client.app.state.plan_store = GcsPlan("b", transport=httpx.MockTransport(google))
        read = client.get("/api/operator/plan")
        assert read.status_code == 200
        return read.json()

    @staticmethod
    def _holding(text: str):
        def answer(request: httpx.Request) -> httpx.Response:
            if request.url.params.get("alt") == "media":
                assert request.url.params["generation"] == "7"
                return httpx.Response(200, text=text)
            return httpx.Response(200, json={"generation": "7"})

        return answer

    def test_the_plan_is_served_as_it_was_written(self, operator_client):
        read = self._read(operator_client, self._holding(json.dumps(GOOD)))
        assert read["problem"] is None
        assert read["plan"]["steps"][1]["words"] == [{"label": "Name", "text": "A timer"}]

    def test_one_that_cannot_be_read_is_never_an_empty_plan(self, operator_client):
        cut = self._read(operator_client, self._holding(json.dumps(GOOD)[:-9]))
        assert cut == NOTHING | {"problem": "unreadable"}
        away = self._read(operator_client, lambda request: httpx.Response(403))
        assert away == NOTHING | {"problem": "unreachable"}

    def test_none_written_yet_and_no_bucket_are_two_things(self, operator_client):
        none = self._read(operator_client, lambda request: httpx.Response(404))
        assert none == NOTHING
        operator_client.app.state.plan_store = None
        assert operator_client.get("/api/operator/plan").json()["available"] is False
