"""Deleting what the coach kept, over HTTP: `DELETE /api/coach/memory` and
`/api/coach/data`. Both take a person's data for good, so each is held to whose
it is as much as to what goes. What a deletion keeps of a month's usage is
`beats/test_coach.py`'s.
"""

from datetime import UTC, datetime, timedelta

import pytest

COLLECTIONS = (
    "coach_memory",
    "daily_briefs",
    "coach_conversations",
    "review_answers",
    "llm_usage",
)
EACH = dict.fromkeys(COLLECTIONS, 1)
NONE = dict.fromkeys(COLLECTIONS, 0)


@pytest.fixture(autouse=True)
def _nothing_kept(mongo):
    for name in COLLECTIONS:
        mongo[name].delete_many({})


def _keep(mongo, user_id: str) -> None:
    """One row in each collection, as somebody who uses the coach has."""
    now = datetime.now(UTC)
    mine = {"user_id": user_id}
    mongo.coach_memory.insert_one(mine | {"content": "be kind", "updated_at": now})
    mongo.daily_briefs.insert_one(mine | {"date": "2026-04-01", "body": "morning"})
    turn = {"conversation_id": "c-1", "role": "user", "content": "hi", "created_at": now}
    mongo.coach_conversations.insert_one(mine | turn)
    answers = [{"text": "The parser."}, None, None]
    mongo.review_answers.insert_one(mine | {"date": "2026-07-01", "answers": answers})
    mongo.llm_usage.insert_one(mine | {"ts": now, "purpose": "chat", "cost_usd": 0.01})


def _kept(mongo, user_id: str) -> dict[str, int]:
    return {name: mongo[name].count_documents({"user_id": user_id}) for name in COLLECTIONS}


class TestDeletingWhatTheCoachKept:
    def test_the_memory_goes_alone_and_only_the_callers(self, client, auth_info, mongo):
        # The other's row first: a delete of one that names nobody would take it.
        _keep(mongo, "other-user")
        _keep(mongo, auth_info["user_id"])
        resp = client.delete("/api/coach/memory", headers=auth_info["headers"])
        assert (resp.status_code, resp.json()["status"]) == (200, "ok")
        assert _kept(mongo, auth_info["user_id"]) == EACH | {"coach_memory": 0}
        assert _kept(mongo, "other-user") == EACH

    def test_the_data_goes_but_for_what_this_month_cost(self, client, auth_info, mongo):
        """The "factory reset": every collection, so that one a refactor skips
        is caught. The month the budget is counted from stays."""
        _keep(mongo, auth_info["user_id"])
        _keep(mongo, "other-user")
        earlier = {"ts": datetime.now(UTC) - timedelta(days=40), "cost_usd": 5.0}
        mongo.llm_usage.insert_one({"user_id": auth_info["user_id"]} | earlier)
        resp = client.delete("/api/coach/data", headers=auth_info["headers"])
        assert (resp.status_code, resp.json()["status"]) == (200, "ok")
        assert "all coach data" in resp.json()["deleted"]
        assert _kept(mongo, auth_info["user_id"]) == NONE | {"llm_usage": 1}
        usage = client.get("/api/coach/usage", headers=auth_info["headers"]).json()
        assert usage["month_total_usd"] == 0.01
        assert _kept(mongo, "other-user") == EACH

    def test_a_spent_budget_is_spent_after_it_too(self, client, auth_info, mongo, monkeypatch):
        """Deleting the data once set the month's spending back to nothing."""
        from beats.coach import gateway
        from beats.settings import settings

        def nobody():
            raise AssertionError("the model was asked")

        monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
        monkeypatch.setattr(gateway, "_get_client", nobody)
        spent = {"user_id": auth_info["user_id"], "ts": datetime.now(UTC), "cost_usd": 10.02}
        mongo.llm_usage.insert_one(spent)
        headers = auth_info["headers"]

        def ask() -> tuple[int, str]:
            answer = client.post("/api/coach/brief/generate", json={}, headers=headers)
            return answer.status_code, answer.json()["code"]

        assert ask() == (429, "BUDGET_EXCEEDED")
        assert client.delete("/api/coach/data", headers=headers).status_code == 200
        assert ask() == (429, "BUDGET_EXCEEDED")

    def test_both_need_a_session(self, client, auth_info, mongo):
        _keep(mongo, auth_info["user_id"])
        assert client.delete("/api/coach/memory").status_code == 401
        assert client.delete("/api/coach/data").status_code == 401
        assert _kept(mongo, auth_info["user_id"]) == EACH
