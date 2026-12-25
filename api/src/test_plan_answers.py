"""Answers to the marketing plan (docs/backoffice.md § The plan): which one
counts, and what a press on the page writes. The plan is made up."""

import json
from datetime import UTC, date, datetime

import pytest

from beats.operator.bucket import GenerationMoved
from beats.operator.plan import Plan, parse
from beats.operator.plan_answers import Answers, Given, PlanAnswersUnreachable, counts, hash_of

CHOICES = [
    {"key": "out", "label": "It is out", "recommended": True},
    {"key": "later", "label": "Not this week"},
]


def _plan(**store) -> Plan:
    step = {"why": "Because.", "holder": "owner", "minutes": 5, "state": "ready"}
    raw = {
        "format": 1,
        "written_at": "2030-05-14T08:00:00Z",
        "minutes_a_week": 90,
        "note": [],
        "bets": [],
        "steps": [
            {**step, "id": "store", "title": "Send it", "answers": CHOICES, **store},
            {**step, "id": "picture", "title": "Choose one", "answers": CHOICES},
        ],
        "places": [],
        "words": [],
    }
    return parse(json.dumps(raw))


SUNDAY = datetime(2030, 5, 19, 23, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("key", "today", "changed", "expected"),
    [
        ("out", date(2030, 7, 1), {}, True),
        ("later", date(2030, 5, 19), {}, True),
        ("later", date(2030, 5, 20), {}, False),
        ("out", date(2030, 5, 19), {"title": "Send it again"}, False),
    ],
)
def test_an_answer_counts_for_what_was_asked_and_later_for_its_week(key, today, changed, expected):
    given = Given(key=key, seen=hash_of(_plan().steps[0]), given_at=SUNDAY)
    assert counts(_plan(**changed).steps[0], given, today) is expected


class _Plan:
    def __init__(self, plan: Plan):
        self.plan = plan

    async def read(self) -> Plan:
        return self.plan


class _Answers:
    """The bucket: a write over a version that is not the newest is refused."""

    def __init__(self):
        self.text, self.version = Answers().model_dump_json(), 0
        self.before_write = lambda: None
        self.away = False

    async def read(self) -> tuple[Answers, int]:
        if self.away:
            raise PlanAnswersUnreachable
        return Answers.model_validate_json(self.text), self.version

    async def write(self, answers: Answers, over: int) -> None:
        self.before_write()
        if over != self.version:
            raise GenerationMoved
        self.text, self.version = answers.model_dump_json(), over + 1


class TestAPress:
    @pytest.fixture(autouse=True)
    def _stores(self, operator_client):
        self.client, self.state = operator_client, operator_client.app.state
        was = self.state.plan_store, self.state.plan_answers
        self.plan, self.answers = _Plan(_plan()), _Answers()
        self.state.plan_store, self.state.plan_answers = self.plan, self.answers
        yield
        self.state.plan_store, self.state.plan_answers = was

    def _press(self, answer: str | None, *, step: str = "store", seen: str | None = None):
        asked = {one["step"]: one["seen"] for one in self._read()["asked"]}
        return self.client.post(
            "/api/operator/commands/plan.answer",
            json={"args": {"step": step, "answer": answer, "seen": seen or asked[step]}},
            headers={"Origin": self.state.operator_settings.origin},
        )

    def _read(self) -> dict:
        return self.client.get("/api/operator/plan").json()

    def _answered(self) -> dict:
        return {one["step"]: one["answer"] for one in self._read()["asked"]}

    def test_is_kept_and_taken_back_and_audited_without_a_word_of_the_plan(self):
        done = self._press("out")
        assert done.status_code == 200, done.text
        assert self._answered() == {"store": "out", "picture": None}
        entry = done.json()
        assert (entry["subject_id"], entry["before"], entry["after"]) == (
            "store",
            {"answer": None},
            {"answer": "out"},
        )
        assert "Send it" not in done.text
        assert "Send it" not in self.answers.text

        assert self._press(None).json()["before"] == {"answer": "out"}
        assert self._answered()["store"] is None

    def test_on_a_step_that_changed_since_is_refused(self):
        seen = hash_of(self.plan.plan.steps[0])
        self.plan.plan = _plan(minutes=50)
        refused = self._press("out", seen=seen)
        assert (refused.status_code, refused.json()["code"]) == (409, "PLAN_MOVED")
        assert self.answers.version == 0

    def test_must_be_one_of_the_answers_offered(self):
        assert self._press("maybe").json()["code"] == "PLAN_MOVED"

    def test_at_the_same_moment_as_another_loses_neither(self):
        # What the first press read is old by the time that it writes.
        other = Given(
            key="later", seen=hash_of(self.plan.plan.steps[1]), given_at=datetime.now(UTC)
        )

        def moved():
            self.answers.before_write = lambda: None
            self.answers.text = Answers(given={"picture": other}).model_dump_json()
            self.answers.version += 1

        self.answers.before_write = moved
        assert self._press("out").status_code == 200
        assert self._answered() == {"store": "out", "picture": "later"}

    def test_with_the_answers_away_the_plan_still_shows_and_says_so(self):
        seen = hash_of(self.plan.plan.steps[0])
        self.answers.away = True
        read = self._read()
        assert (read["answers"], read["asked"]) == ("unknown", [])
        assert read["plan"]["steps"][0]["id"] == "store"
        refused = self.client.post(
            "/api/operator/commands/plan.answer",
            json={"args": {"step": "store", "answer": "out", "seen": seen}},
            headers={"Origin": self.state.operator_settings.origin},
        )
        assert (refused.status_code, refused.json()["code"]) == (503, "PLAN_ANSWERS_UNREACHABLE")
