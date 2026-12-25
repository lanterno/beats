"""Which jobs are on the work queue (docs/backoffice.md § The pages, Work
queue). A row is the condition itself, and Today's title is read off the rows:
a failure that was dealt with and stayed would have the page say that something
is overdue for good, and a job whose run died and is on no list, that nothing
is."""

import asyncio
import os
from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId
from pymongo import AsyncMongoClient

from beats.operator.jobs import run_due_jobs
from conftest import OPERATOR_ORIGIN

NOW = datetime.now(UTC)
OWN = {"Origin": OPERATOR_ORIGIN}


@pytest.fixture(autouse=True)
def _clean(mongo):
    yield
    for name in (
        "operator_jobs",
        "operator_audit",
        "organisations",
        "org_members",
        "org_timesheets",
        "org_audit",
        "users",
    ):
        mongo[name].delete_many({})


def _job(mongo, state: str, days_ago: int, command="retention.purge", subject="all") -> str:
    at = (NOW - timedelta(days=days_ago)).isoformat()
    job = {
        "command": command,
        "subject_kind": "account" if command.startswith("account.") else "organisation",
        "subject_id": subject,
        "queued_at": at,
        "run_after": at,
        "finished_at": at,
        "state": state,
        "attempts": 3,
    }
    return str(mongo.operator_jobs.insert_one(job).inserted_id)


def _failed(client) -> tuple[list[str], int, list[str]]:
    """The failed jobs the queue lists, how many the count beside it says,
    and those the job list marks."""
    rows = client.get("/api/operator/queue").json()
    counted = client.get("/api/operator/attention").json()["jobs_failed"]
    jobs = client.get("/api/operator/jobs").json()
    return (
        [r["subject_id"] for r in rows if r["kind"] == "job_failed"],
        counted,
        [j["id"] for j in jobs if j["needs_somebody"]],
    )


def test_a_failure_stands_until_the_command_is_queued_again(operator_client, mongo):
    failed = _job(mongo, "failed", 40)
    # Another subject's, and one from before it, settle nothing.
    _job(mongo, "done", 1, subject=str(ObjectId()))
    _job(mongo, "done", 60)
    assert _failed(operator_client) == ([failed], 1, [failed])

    # What came after it is that job's business: done, waiting or failed.
    again = _job(mongo, "queued", 1)
    assert _failed(operator_client) == ([], 0, [])
    mongo.operator_jobs.update_one({"_id": ObjectId(again)}, {"$set": {"state": "failed"}})
    assert _failed(operator_client) == ([again], 1, [again])


def test_a_deletion_refused_because_of_an_owner_was_refused_rightly(operator_client, mongo):
    organisation = str(mongo.organisations.insert_one({"name": "Queue Org"}).inserted_id)
    failed = _job(mongo, "failed", 2, "organisation.delete", organisation)
    assert _failed(operator_client) == ([failed], 1, [failed])
    mongo.org_members.insert_one(
        {"organisation_id": organisation, "user_id": str(ObjectId()), "role": "owner"}
    )
    assert _failed(operator_client) == ([], 0, [])


@pytest.mark.parametrize(
    ("command", "collection"),
    [
        ("account.erase", "users"),
        ("organisation.delete", "organisations"),
        ("retention.purge", "organisations"),
    ],
)
def test_a_failure_about_what_is_gone_needs_nobody(operator_client, mongo, command, collection):
    """An account erased by the script after its job failed, an organisation its
    owner deleted meanwhile, or a run that died between the last delete and
    saying so. The command cannot be queued again: there is nothing to queue it
    for."""
    subject = mongo[collection].insert_one({"name": "Gone"}).inserted_id
    failed = _job(mongo, "failed", 2, command, str(subject))
    assert _failed(operator_client) == ([failed], 1, [failed])
    mongo[collection].delete_one({"_id": subject})
    assert _failed(operator_client) == ([], 0, [])


def test_an_account_is_not_given_back_under_an_erasure_whose_run_died(operator_client, mongo):
    """The next run takes that erasure up again, so the account would be erased
    after all, and with nobody expecting it any more."""
    user = {"email": "queue@example.test", "suspended_kind": "erasure"}
    user_id = str(mongo.users.insert_one(user | {"suspended_at": NOW.isoformat()}).inserted_id)
    job_id = _job(mongo, "running", 1, "account.erase", user_id)
    claim = {"claimed_at": (NOW - timedelta(hours=2)).isoformat(), "attempts": 1}
    mongo.operator_jobs.update_one({"_id": ObjectId(job_id)}, {"$set": claim})

    def ask(path: str):
        body = {"args": {"user_id": user_id}}
        return operator_client.post(f"/api/operator/commands/{path}", json=body, headers=OWN)

    refused = ask("account.unsuspend")
    assert (refused.status_code, refused.json()["code"]) == (409, "ERASURE_QUEUED")
    assert mongo.users.find_one({"_id": ObjectId(user_id)})["suspended_kind"] == "erasure"
    # Nor does the review offer a second one, or a day a week from now.
    review = ask("account.erase/preview").json()
    assert review["already_queued"] is True
    assert datetime.fromisoformat(review["runs_after"]) < NOW
    # And the page the queue sends to says so of the same job.
    [listed] = operator_client.get("/api/operator/jobs").json()
    assert (listed["state"], listed["needs_somebody"]) == ("running", True)


def test_a_job_whose_run_died_is_on_the_list_until_it_is_done_or_given_up(
    operator_client, mongo, caplog
):
    """Nothing ends such a run's claim, so it would stay "running", and be
    taken up again every hour for good. After its third attempt it is failed,
    in the log at ERROR as any other failure, which is what pages."""

    def listed() -> list[tuple[str, str]]:
        rows = operator_client.get("/api/operator/queue").json()
        return [(r["kind"], r["due"][:10]) for r in rows]

    due = NOW - timedelta(days=1)
    job_id = _job(mongo, "running", 1)
    claim = {"$set": {"claimed_at": NOW.isoformat(), "attempts": 3}}
    mongo.operator_jobs.update_one({"_id": ObjectId(job_id)}, claim)
    assert listed() == []

    claim["$set"]["claimed_at"] = (NOW - timedelta(hours=2)).isoformat()
    mongo.operator_jobs.update_one({"_id": ObjectId(job_id)}, claim)
    assert listed() == [("job_queued", due.date().isoformat())]
    assert operator_client.get("/api/operator/attention").json()["jobs_queued"] == 1

    async def drain() -> int:
        db = AsyncMongoClient(os.environ["DB_DSN"])[os.environ["DB_NAME"]]
        return await run_due_jobs(db)

    assert asyncio.run(drain()) == 0
    assert mongo.operator_jobs.find_one({"_id": ObjectId(job_id)})["state"] == "failed"
    assert [kind for kind, _ in listed()] == ["job_failed"]
    assert job_id in caplog.text


def test_a_row_says_which_organisation_and_what_a_job_does(operator_client, mongo):
    """An id's last six characters tell nobody what is about to be deleted."""
    acme = str(mongo.organisations.insert_one({"name": "Acme"}).inserted_id)
    _job(mongo, "queued", -1, "organisation.delete", acme)
    _job(mongo, "queued", -2, "account.erase", str(ObjectId()))

    rows = operator_client.get("/api/operator/queue").json()
    assert [(r["kind"], r["organisation"], r["command"]) for r in rows] == [
        ("organisation_without_owner", "Acme", None),
        ("job_queued", "Acme", "organisation.delete"),
        ("job_queued", None, "account.erase"),
    ]
    jobs = operator_client.get("/api/operator/jobs").json()
    assert {j["command"]: j["organisation"] for j in jobs} == {
        "organisation.delete": "Acme",
        "account.erase": None,
    }


def test_how_much_an_organisation_relies_on_it(operator_client, mongo):
    acme = str(mongo.organisations.insert_one({"name": "Acme"}).inserted_id)
    mongo.org_timesheets.insert_many(
        [
            {"organisation_id": acme, "month": month, "status": status}
            for month, status in (
                ("2026-09", "approved"),
                ("2026-10", "approved"),
                ("2026-11", "submitted"),
            )
        ]
    )
    # Purging its old records is the operator's act, and no sign of life.
    mongo.org_audit.insert_many(
        [
            {"organisation_id": acme, "event": "a", "at": "2026-11-02T16:40:00+00:00"},
            {
                "organisation_id": acme,
                "event": "b",
                "at": "2026-12-01T09:00:00+00:00",
                "actor_kind": "operator",
            },
            # As the script wrote it before it said whose act it is.
            {
                "organisation_id": acme,
                "event": "retention.purged",
                "at": "2026-12-02T09:00:00+00:00",
                "actor_kind": "system",
            },
        ]
    )
    [row] = operator_client.get("/api/operator/organisations").json()
    assert (row["months_approved"], row["last_act_on"]) == (2, "2026-11-02")
