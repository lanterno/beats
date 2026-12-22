"""What a review is told, and what an act that changed nothing answers
(docs/backoffice.md § The pages, Review): the page says "Done. Here is what
changed." of whatever the API carries out, so a cancel or a revocation with
nothing to change is refused, and the day a job runs is the waiting job's own."""

from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId

from conftest import OPERATOR_ORIGIN

OWN = {"Origin": OPERATOR_ORIGIN}


@pytest.fixture(autouse=True)
def _clean(mongo):
    yield
    for name in ("operator_jobs", "operator_audit", "device_registrations", "users"):
        mongo[name].delete_many({})


def _user(mongo) -> str:
    row = {"email": "review@example.test", "created_at": datetime.now(UTC).isoformat()}
    return str(mongo.users.insert_one(row).inserted_id)


def _post(client, path: str, args: dict, confirmation: str | None = None):
    return client.post(
        f"/api/operator/commands/{path}",
        json={"args": args, "confirmation": confirmation},
        headers=OWN,
    )


def _job(mongo, state: str, **over) -> str:
    now = datetime.now(UTC)
    job = {
        "command": "account.erase",
        "subject_kind": "account",
        "subject_id": str(ObjectId()),
        "queued_at": now.isoformat(),
        "run_after": now.isoformat(),
        "state": state,
        "attempts": 1,
    }
    return str(mongo.operator_jobs.insert_one(job | over).inserted_id)


class TestWhenItRuns:
    def test_a_job_that_waits_keeps_its_day(self, operator_client, mongo):
        """A second look at a queued erasure used to give seven days from the
        look, which is how somebody misses the last day to stop it."""
        user_id = _user(mongo)
        in_a_day = datetime.now(UTC) + timedelta(days=1)
        _job(mongo, "queued", subject_id=user_id, run_after=in_a_day.isoformat())
        review = _post(operator_client, "account.erase/preview", {"user_id": user_id}).json()
        assert review["already_queued"] is True
        assert datetime.fromisoformat(review["runs_after"]) == in_a_day

    def test_one_not_queued_yet_waits_its_window_from_now(self, operator_client, mongo):
        review = _post(operator_client, "account.erase/preview", {"user_id": _user(mongo)}).json()
        wait = datetime.fromisoformat(review["runs_after"]) - datetime.now(UTC)
        assert review["already_queued"] is False
        assert timedelta(days=6, hours=23) < wait <= timedelta(days=7)


class TestNothingToChange:
    @pytest.mark.parametrize("state", ["running", "done", "failed", "cancelled"])
    def test_a_job_past_its_window_is_not_cancelled(self, operator_client, mongo, state):
        job_id = _job(mongo, state)
        answer = _post(operator_client, "job.cancel", {"job_id": job_id})
        assert (answer.status_code, answer.json()["code"]) == (409, "JOB_NOT_WAITING")
        assert mongo.operator_jobs.find_one({"_id": ObjectId(job_id)})["state"] == state
        assert mongo.operator_audit.count_documents({}) == 0

    def test_a_device_that_is_not_the_accounts_is_not_revoked(self, operator_client, mongo):
        user_id = _user(mongo)
        mongo.device_registrations.insert_one(
            {"user_id": user_id, "device_id": "laptop", "revoked": False}
        )

        def revoke(device_id: str):
            args = {"user_id": user_id, "device_id": device_id}
            return _post(operator_client, "device.revoke", args)

        mistyped = revoke("laptpo")
        assert (mistyped.status_code, mistyped.json()["code"]) == (404, "DEVICE_NOT_FOUND")
        assert revoke("laptop").json()["after"]["revoked"] is True
        # As it should be already: nothing to refuse.
        assert revoke("laptop").json()["after"]["revoked"] is True
