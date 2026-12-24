"""The operator's commands and the job queue (docs/backoffice.md § Commands,
§ Jobs): the runner's gates, the organisation acts, and the window the
irreversible work waits out. The reads, the wall and the IAP checks are
test_operator.py; the operator env and the `operator_client` fixture are
conftest.py's.
"""

import os
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar

import pytest
from bson import ObjectId

from beats.domain.accounts import ERASURE_WINDOW_DAYS
from conftest import OPERATOR_ORIGIN as ORIGIN
from conftest import OPERATOR_SUB, VIEWER_SUB


class TestOperatorCommands:
    """POST /commands/{name}: the one path a mutation takes. The runner's
    gates (confirmation, role, unknown command), the delegation to the
    services that own each rule, and the audit that cannot be forgotten."""

    OWN: ClassVar[dict[str, str]] = {"Origin": ORIGIN}

    @pytest.fixture(autouse=True)
    def _clean(self, mongo):
        yield
        mongo.operator_audit.delete_many({})
        mongo.account_limits.delete_many({})

    def _user(self, mongo, email="cmd@example.test") -> str:
        user_id = str(ObjectId())
        mongo.users.insert_one(
            {"_id": ObjectId(user_id), "email": email, "created_at": datetime.now(UTC)}
        )
        return user_id

    def _run(self, operator_client, name, args, confirmation=None):
        return operator_client.post(
            f"/api/operator/commands/{name}",
            json={"args": args, "confirmation": confirmation},
            headers=self.OWN,
        )

    def test_suspend_needs_the_accounts_email_typed_back(self, operator_client, mongo):
        user_id = self._user(mongo)
        wrong = self._run(
            operator_client,
            "account.suspend",
            {"user_id": user_id, "reason": "scraping"},
            confirmation="someone-else@example.test",
        )
        assert wrong.status_code == 409
        assert wrong.json()["code"] == "CONFIRMATION_MISMATCH"
        assert mongo.users.find_one({"_id": ObjectId(user_id)}).get("suspended_at") is None

        right = self._run(
            operator_client,
            "account.suspend",
            {"user_id": user_id, "reason": "scraping"},
            confirmation="cmd@example.test",
        )
        assert right.status_code == 200, right.text
        assert mongo.users.find_one({"_id": ObjectId(user_id)})["suspended_at"] is not None

        # The audit cannot be forgotten: the runner is the only path, and the
        # entry carries before and after, the subject as subject_id (never
        # user_id, which erasure's sweep would take), and no address.
        entry = right.json()
        assert entry["command"] == "account.suspend"
        assert entry["subject_id"] == user_id
        assert entry["before"]["suspended"] is False
        assert entry["after"]["suspended"] is True
        stored = mongo.operator_audit.find_one({"subject_id": user_id})
        assert stored is not None
        assert "user_id" not in stored
        assert "cmd@example.test" not in str(stored)

    def test_unsuspend_set_limits_and_revoke_delegate(
        self, operator_client, mongo, auth_info, client
    ):
        user_id = self._user(mongo, "acts@example.test")
        self._run(
            operator_client,
            "account.suspend",
            {"user_id": user_id, "reason": "r"},
            confirmation="acts@example.test",
        )
        assert (
            self._run(operator_client, "account.unsuspend", {"user_id": user_id}).status_code == 200
        )
        assert mongo.users.find_one({"_id": ObjectId(user_id)})["suspended_at"] is None

        limits = self._run(
            operator_client,
            "account.set_limits",
            {"user_id": user_id, "writes_per_minute_beats": 5, "webhooks_disabled": True},
        )
        assert limits.status_code == 200, limits.text
        doc = mongo.account_limits.find_one({"user_id": user_id})
        assert doc["writes_per_minute_beats"] == 5
        assert doc["webhooks_disabled"] is True
        assert doc["set_by"] == OPERATOR_SUB
        # A set with nothing in it clears them, and is no override of its own.
        emptied = self._run(
            operator_client,
            "account.set_limits",
            {"user_id": user_id, "webhooks_disabled": False},
        )
        assert emptied.status_code == 200, emptied.text
        assert mongo.account_limits.find_one({"user_id": user_id}) is None
        assert (
            self._run(operator_client, "account.clear_limits", {"user_id": user_id}).status_code
            == 200
        )
        assert mongo.account_limits.find_one({"user_id": user_id}) is None

        # device.revoke: the narrow answer to one broken daemon.
        code = client.post("/api/device/pair/code", headers=auth_info["headers"]).json()["code"]
        device_id = client.post("/api/device/pair/exchange", json={"code": code}).json()[
            "device_id"
        ]
        revoked = self._run(
            operator_client,
            "device.revoke",
            {"user_id": auth_info["user_id"], "device_id": device_id},
        )
        assert revoked.status_code == 200, revoked.text
        assert mongo.device_registrations.find_one({"device_id": device_id})["revoked"] is True

    def test_sign_out_everywhere_sets_the_cut_and_revokes_assistants(self, operator_client, mongo):
        """The answer to a taken-over account: a token minted by whoever took
        it must go with the sessions, and the preview says how many will.
        Only the account is written: the operator's database role may not
        write `mcp_tokens`, so the tokens stay stored and stop working."""
        user_id = self._user(mongo, "cut@example.test")
        mongo.mcp_tokens.insert_many(
            [
                {
                    "user_id": user_id,
                    "name": f"a{n}",
                    "token_hash": f"{user_id}-{n}",
                    "created_at": (datetime.now(UTC) - timedelta(days=1)).isoformat(),
                }
                for n in range(2)
            ]
        )
        # Never used in the 90 days since it was made: no way in, so not
        # counted, though nothing has met it to delete it yet.
        made = datetime.now(UTC) - timedelta(days=100)
        mongo.mcp_tokens.insert_one(
            {
                "user_id": user_id,
                "name": "idle",
                "token_hash": f"{user_id}-idle",
                "created_at": made.isoformat(),
                "expires_at": made + timedelta(days=365),
            }
        )
        preview = self._run(
            operator_client, "account.sign_out_everywhere/preview", {"user_id": user_id}
        )
        assert preview.status_code == 200, preview.text
        assert preview.json()["before"]["assistant_tokens"] == 2
        assert mongo.mcp_tokens.count_documents({"user_id": user_id}) == 3

        resp = self._run(operator_client, "account.sign_out_everywhere", {"user_id": user_id})
        assert resp.status_code == 200
        assert mongo.users.find_one({"_id": ObjectId(user_id)})["sessions_valid_after"]
        assert mongo.mcp_tokens.count_documents({"user_id": user_id}) == 3
        assert resp.json()["before"]["assistant_tokens"] == 2
        assert resp.json()["after"]["assistant_tokens"] == 0
        account = operator_client.get(f"/api/operator/accounts/{user_id}").json()
        assert account["assistant_tokens"] == []

    def test_suspend_refuses_the_erasure_kind(self, operator_client, mongo):
        """An erasure-kind suspension minted here would falsely promise a
        deletion date with no job behind it; that kind belongs to the
        erasure's own queueing."""
        user_id = self._user(mongo, "no-fake-erasure@example.test")
        resp = self._run(
            operator_client,
            "account.suspend",
            {"user_id": user_id, "kind": "erasure", "reason": "r"},
            confirmation="no-fake-erasure@example.test",
        )
        assert resp.status_code == 422
        assert resp.json()["code"] == "INVALID_COMMAND_ARGS"

    def test_an_unknown_command_is_404_and_bad_args_422(self, operator_client):
        assert self._run(operator_client, "account.explode", {"user_id": "x"}).status_code == 404
        bad = self._run(operator_client, "account.suspend", {"user_id": ""})
        assert bad.status_code == 422
        assert bad.json()["code"] == "INVALID_COMMAND_ARGS"
        # Each argument that failed is named, so the review can say which box.
        assert {f["path"] for f in bad.json()["fields"]} == {"user_id", "reason"}

    def test_a_malformed_id_is_refused_on_its_box(self, operator_client, mongo):
        """A fragment of an account id reached ObjectId() in the user
        repository and answered 500, and a malformed organisation or job id
        read as "no such thing"; each is refused when the arguments are
        parsed, naming the box, in the preview as in the act."""
        for name, args, boxes in (
            ("account.suspend", {"user_id": "6633f0a1", "reason": "r"}, {"user_id"}),
            ("account.erase", {"user_id": "6633f0a1"}, {"user_id"}),
            ("device.revoke", {"user_id": "6633f0a1", "device_id": "d"}, {"user_id"}),
            (
                "organisation.grant_owner",
                {"organisation_id": "acme", "user_id": "6633f0a1"},
                {"organisation_id", "user_id"},
            ),
            ("job.cancel", {"job_id": "last-one"}, {"job_id"}),
        ):
            for path in (f"{name}/preview", name):
                refused = self._run(operator_client, path, args)
                assert refused.status_code == 422, (path, refused.text)
                assert {f["path"] for f in refused.json()["fields"]} == boxes, path

    def test_an_id_typed_in_capitals_is_the_same_subject(self, operator_client, mongo):
        """Erasure sweeps `user_id` by exact match, so an erasure queued under
        an upper-case id would have deleted the account and nothing keyed on
        it; the id is the account page's, lower-case, however it was typed."""
        user_id = self._user(mongo, "capitals@example.test")
        preview = self._run(
            operator_client, "account.erase/preview", {"user_id": f" {user_id.upper()} "}
        )
        assert preview.status_code == 200, preview.text
        assert preview.json()["subject_id"] == user_id

    async def test_a_viewer_runs_no_command(self):
        """The role gate is the runner's, so it holds for every command at
        once — pinned at the runner, since the dev stand-in fixes one
        identity per process."""
        from typing import cast

        from beats.operator.commands import CommandContext
        from beats.operator.runner import ViewerCannotAct, run_command
        from beats.operator.settings import OperatorIdentity

        # None stands in for everything after the role gate, which refuses
        # before any of it is touched.
        absent = cast("Any", None)
        ctx = CommandContext(
            operator=OperatorIdentity(sub=VIEWER_SUB, email="v@example.test", role="viewer"),
            db=absent,
            accounts=absent,
            organisations=absent,
            devices=absent,
        )
        with pytest.raises(ViewerCannotAct):
            await run_command(ctx, "account.unsuspend", {"user_id": "u"}, None)


class TestOperatorOrganisationActs:
    """The operator acts only for an organisation with no owner, and only
    when asked — and each act lands in the organisation's own audit log
    under actor_kind operator, with no operator id in it."""

    OWN: ClassVar[dict[str, str]] = {"Origin": ORIGIN}

    def _org(self, mongo, *, name="Orphaned Org", owner=False, closes_on=None) -> dict:
        org_id = str(ObjectId())
        mongo.organisations.insert_one(
            {
                "_id": ObjectId(org_id),
                "name": name,
                "created_by": "nobody",
                "created_at": datetime.now(UTC).isoformat(),
                "timezone": "UTC",
                "closes_on": closes_on,
            }
        )
        member_id = str(ObjectId())
        mongo.users.insert_one({"_id": ObjectId(member_id), "email": f"m-{member_id}@x.test"})
        mongo.org_members.insert_one(
            {
                "organisation_id": org_id,
                "user_id": member_id,
                "role": "owner" if owner else "admin",
                "name": "M",
                "email": f"m-{member_id}@x.test",
                "joined_at": datetime.now(UTC).isoformat(),
                "left_at": None,
            }
        )
        return {"org_id": org_id, "member_id": member_id}

    def _run(self, operator_client, name, args, confirmation=None):
        return operator_client.post(
            f"/api/operator/commands/{name}",
            json={"args": args, "confirmation": confirmation},
            headers=self.OWN,
        )

    def test_nothing_while_an_owner_exists(self, operator_client, mongo):
        planted = self._org(mongo, name="Owned Org", owner=True)
        resp = self._run(
            operator_client,
            "organisation.grant_owner",
            {"organisation_id": planted["org_id"], "user_id": planted["member_id"]},
            confirmation="Owned Org",
        )
        assert resp.status_code == 409, resp.text
        assert resp.json()["code"] == "ORGANISATION_HAS_OWNER"

    def test_grant_owner_to_the_requester_with_the_organisations_name_typed(
        self, operator_client, mongo
    ):
        planted = self._org(mongo)
        args = {"organisation_id": planted["org_id"], "user_id": planted["member_id"]}

        unconfirmed = self._run(operator_client, "organisation.grant_owner", args)
        assert unconfirmed.status_code == 409
        assert unconfirmed.json()["code"] == "CONFIRMATION_MISMATCH"

        granted = self._run(
            operator_client, "organisation.grant_owner", args, confirmation="Orphaned Org"
        )
        assert granted.status_code == 200, granted.text
        member = mongo.org_members.find_one({"user_id": planted["member_id"]})
        assert member["role"] == "owner"

        # In the organisation's own log, as the operator and as nobody:
        # actor_kind says whose act it was, and no operator id is in it.
        row = mongo.org_audit.find_one(
            {"organisation_id": planted["org_id"], "event": "member.role_changed"}
        )
        assert row["actor_kind"] == "operator"
        assert row.get("actor_user_id") is None
        assert OPERATOR_SUB not in str(row)

    def test_the_requester_must_hold_the_highest_active_role(self, operator_client, mongo):
        planted = self._org(mongo)  # the candidate is an admin
        lower_id = str(ObjectId())
        mongo.org_members.insert_one(
            {
                "organisation_id": planted["org_id"],
                "user_id": lower_id,
                "role": "member",
                "name": "L",
                "email": "l@x.test",
                "joined_at": datetime.now(UTC).isoformat(),
                "left_at": None,
            }
        )
        refused = self._run(
            operator_client,
            "organisation.grant_owner",
            {"organisation_id": planted["org_id"], "user_id": lower_id},
            confirmation="Orphaned Org",
        )
        assert refused.status_code == 409
        assert refused.json()["code"] == "REQUESTER_NOT_HIGHEST"

    def test_the_preview_says_where_the_requester_stands(self, operator_client, mongo):
        planted = self._org(mongo)  # its one active member is an admin

        def before(user_id: str) -> dict:
            return operator_client.post(
                "/api/operator/commands/organisation.grant_owner/preview",
                json={"args": {"organisation_id": planted["org_id"], "user_id": user_id}},
                headers=self.OWN,
            ).json()["before"]

        requester = before(planted["member_id"])
        assert (requester["requester_role"], requester["highest_role"]) == ("admin", "admin")
        assert before(str(ObjectId()))["requester_role"] is None

    def test_a_closing_notice_may_always_move_later(self, operator_client, mongo):
        """Amends decision 29: a notice with five days left can be extended
        by a week, while a fresh short notice is still refused."""
        soon = (datetime.now(UTC).date() + timedelta(days=5)).isoformat()
        planted = self._org(mongo, name="Closing Org", closes_on=soon)

        later = (datetime.now(UTC).date() + timedelta(days=12)).isoformat()
        moved = self._run(
            operator_client,
            "organisation.begin_closing",
            {"organisation_id": planted["org_id"], "closes_on": later},
            confirmation="Closing Org",
        )
        assert moved.status_code == 200, moved.text
        assert (
            mongo.organisations.find_one({"_id": ObjectId(planted["org_id"])})["closes_on"] == later
        )

        earlier = (datetime.now(UTC).date() + timedelta(days=3)).isoformat()
        refused = self._run(
            operator_client,
            "organisation.begin_closing",
            {"organisation_id": planted["org_id"], "closes_on": earlier},
            confirmation="Closing Org",
        )
        assert refused.status_code == 409
        assert refused.json()["code"] == "CLOSE_NOTICE_TOO_SHORT"

        cancelled = self._run(
            operator_client,
            "organisation.cancel_closing",
            {"organisation_id": planted["org_id"]},
        )
        assert cancelled.status_code == 200
        assert (
            mongo.organisations.find_one({"_id": ObjectId(planted["org_id"])}).get("closes_on")
            is None
        )


def _run_jobs() -> int:
    """Drain the queue the way the Cloud Run Job does: a fresh client on a
    fresh loop, because the job runner is its own process in production."""
    import asyncio

    from pymongo import AsyncMongoClient

    from beats.operator.jobs import run_due_jobs

    async def go() -> int:
        client = AsyncMongoClient(os.environ.get("DB_DSN", "mongodb://localhost:27017"))
        try:
            return await run_due_jobs(client[os.environ.get("DB_NAME", "beats_test")])
        finally:
            await client.close()

    return asyncio.run(go())


class TestOperatorJobs:
    """The window, the queue, and the sweep that must not eat its own record."""

    OWN: ClassVar[dict[str, str]] = {"Origin": ORIGIN}

    @pytest.fixture(autouse=True)
    def _clean(self, mongo):
        mongo.operator_jobs.delete_many({})
        mongo.operator_audit.delete_many({})
        yield
        mongo.operator_jobs.delete_many({})
        mongo.operator_audit.delete_many({})
        mongo.erasure_requests.delete_many({})

    def _user(self, mongo, email: str) -> str:
        user_id = str(ObjectId())
        mongo.users.insert_one(
            {"_id": ObjectId(user_id), "email": email, "created_at": datetime.now(UTC)}
        )
        return user_id

    def _run(self, operator_client, name, args, confirmation=None):
        return operator_client.post(
            f"/api/operator/commands/{name}",
            json={"args": args, "confirmation": confirmation},
            headers=self.OWN,
        )

    def _due_now(self, mongo, job_id: str):
        mongo.operator_jobs.update_one(
            {"_id": ObjectId(job_id)},
            {"$set": {"run_after": (datetime.now(UTC) - timedelta(minutes=1)).isoformat()}},
        )

    def test_an_erasure_waits_out_its_window_suspended(self, operator_client, mongo):
        user_id = self._user(mongo, "erase-me@example.test")
        resp = self._run(
            operator_client,
            "account.erase",
            {"user_id": user_id},
            confirmation="erase-me@example.test",
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["queued"] is True
        job = body["job"]
        assert job["state"] == "queued"
        assert job["subject_id"] == user_id
        assert "user_id" not in job

        # Queueing suspended the account with the erasure's own wording — the
        # refusal names the day the window ends, inside the week there is to
        # stop it. Nothing is deleted yet.
        user = mongo.users.find_one({"_id": ObjectId(user_id)})
        assert user["suspended_kind"] == "erasure"
        run_after = datetime.fromisoformat(job["run_after"])
        assert run_after - datetime.now(UTC) > timedelta(days=6)

        # Second thoughts: job.cancel lifts that suspension — it was the
        # erasure's.
        cancelled = self._run(operator_client, "job.cancel", {"job_id": job["id"]})
        assert cancelled.status_code == 200, cancelled.text
        assert mongo.operator_jobs.find_one({"_id": ObjectId(job["id"])})["state"] == "cancelled"
        assert mongo.users.find_one({"_id": ObjectId(user_id)}).get("suspended_at") is None

    def test_cancelling_an_erasure_never_lifts_an_abuse_suspension(self, operator_client, mongo):
        user_id = self._user(mongo, "abusive@example.test")
        # Suspended for abuse first; the erasure queued on top keeps its own
        # wording, but cancelling it must not open the abuse door.
        self._run(
            operator_client,
            "account.suspend",
            {"user_id": user_id, "reason": "scraping"},
            confirmation="abusive@example.test",
        )
        job = self._run(
            operator_client,
            "account.erase",
            {"user_id": user_id},
            confirmation="abusive@example.test",
        ).json()["job"]
        # Put the abuse suspension back the way the operator would after a
        # mistaken queue-on-top: the kind decides what cancel may lift.
        mongo.users.update_one({"_id": ObjectId(user_id)}, {"$set": {"suspended_kind": "abuse"}})

        self._run(operator_client, "job.cancel", {"job_id": job["id"]})

        assert mongo.users.find_one({"_id": ObjectId(user_id)})["suspended_at"] is not None

    def test_the_job_runs_the_erasure_and_the_sweep_spares_its_own_record(
        self, operator_client, mongo
    ):
        user_id = self._user(mongo, "gone@example.test")
        mongo.projects.insert_one({"user_id": user_id, "name": "P"})
        mongo.account_limits.insert_one({"user_id": user_id, "webhooks_disabled": True})

        job = self._run(
            operator_client,
            "account.erase",
            {"user_id": user_id},
            confirmation="gone@example.test",
        ).json()["job"]
        self._due_now(mongo, job["id"])

        assert _run_jobs() == 1

        # The account and everything keyed on it went — account_limits keyed
        # on user_id deliberately, so the sweep takes it — while the job's
        # own entry and the audit of the act survive: their subject is
        # subject_id, which the sweep never matches.
        assert mongo.users.find_one({"_id": ObjectId(user_id)}) is None
        assert mongo.projects.find_one({"user_id": user_id}) is None
        assert mongo.account_limits.find_one({"user_id": user_id}) is None
        job_row = mongo.operator_jobs.find_one({"_id": ObjectId(job["id"])})
        assert job_row["state"] == "done"
        audit = mongo.operator_audit.find_one({"subject_id": user_id})
        assert audit is not None
        assert audit["command"] == "account.erase"
        assert audit["operator_sub"] == OPERATOR_SUB
        assert "gone@example.test" not in str(audit)

    def test_the_erasure_closes_the_request_that_asked_for_it(self, operator_client, mongo):
        """A request's year starts when it is closed, and nothing asked
        anyone to close one whose erasure had run, so it was kept forever.
        The erasure closes it, as erased — only the requests naming that
        account, and one whose id was typed in capitals still names it."""
        user_id = self._user(mongo, "asked@example.test")
        other = self._user(mongo, "other@example.test")
        received = (datetime.now(UTC) - timedelta(days=3)).date().isoformat()

        def log(**args: str) -> str:
            done = self._run(
                operator_client, "erasure_request.log", {"received_on": received, **args}
            )
            assert done.status_code == 200, done.text
            return done.json()["after"]["request_id"]

        asked = log(reference="T-1", user_id=user_id.upper())
        elsewhere = log(reference="T-2", user_id=other)
        no_account = log(reference="T-3")

        job = self._run(
            operator_client,
            "account.erase",
            {"user_id": user_id},
            confirmation="asked@example.test",
        ).json()["job"]
        self._due_now(mongo, job["id"])
        assert _run_jobs() == 1

        states = {
            r["id"]: (r["status"], r["closed_reason"])
            for r in operator_client.get("/api/operator/erasure-requests").json()
        }
        assert states == {
            asked: ("closed", "erased"),
            elsewhere: ("open", None),
            no_account: ("open", None),
        }
        expires = mongo.erasure_requests.find_one({"_id": ObjectId(asked)})["expires_at"]
        kept = expires.replace(tzinfo=UTC) - datetime.now(UTC)
        assert timedelta(days=364) < kept <= timedelta(days=365)
        audit = mongo.operator_audit.find_one({"command": "account.erase", "subject_id": user_id})
        assert audit["after"]["requests_closed"] == 1

    def test_a_deletion_queued_then_outranked_by_a_new_owner_fails_its_job(
        self, operator_client, mongo
    ):
        """A command's rules are checked when it runs, not when it was
        queued; and after three attempts the entry is failed, for the alert
        to see."""
        org_id = str(ObjectId())
        yesterday = (datetime.now(UTC).date() - timedelta(days=1)).isoformat()
        mongo.organisations.insert_one(
            {
                "_id": ObjectId(org_id),
                "name": "Doomed Org",
                "created_by": "x",
                "created_at": datetime.now(UTC).isoformat(),
                "timezone": "UTC",
                "closes_on": yesterday,
            }
        )
        job = self._run(
            operator_client,
            "organisation.delete",
            {"organisation_id": org_id},
            confirmation="Doomed Org",
        ).json()["job"]

        # An owner appears while the job waits.
        mongo.org_members.insert_one(
            {
                "organisation_id": org_id,
                "user_id": str(ObjectId()),
                "role": "owner",
                "name": "O",
                "email": "o@x.test",
                "joined_at": datetime.now(UTC).isoformat(),
                "left_at": None,
            }
        )

        self._due_now(mongo, job["id"])
        # One drain retries a due, failing entry up to its attempt cap —
        # three claims — and then marks it failed, for the alert to see.
        assert _run_jobs() == 3
        row = mongo.operator_jobs.find_one({"_id": ObjectId(job["id"])})
        assert row["state"] == "failed"
        assert row["attempts"] == 3
        assert "owner" in row["error"].lower()
        assert mongo.organisations.find_one({"_id": ObjectId(org_id)}) is not None

    def test_an_ownerless_organisations_deletion_runs_once_due(self, operator_client, mongo):
        org_id = str(ObjectId())
        yesterday = (datetime.now(UTC).date() - timedelta(days=1)).isoformat()
        mongo.organisations.insert_one(
            {
                "_id": ObjectId(org_id),
                "name": "Ends Now",
                "created_by": "x",
                "created_at": datetime.now(UTC).isoformat(),
                "timezone": "UTC",
                "closes_on": yesterday,
            }
        )
        job = self._run(
            operator_client,
            "organisation.delete",
            {"organisation_id": org_id},
            confirmation="Ends Now",
        ).json()["job"]
        self._due_now(mongo, job["id"])

        assert _run_jobs() == 1

        assert mongo.organisations.find_one({"_id": ObjectId(org_id)}) is None
        assert mongo.operator_jobs.find_one({"_id": ObjectId(job["id"])})["state"] == "done"

    def test_the_purge_trims_the_operator_audit_at_four_years(self, mongo):
        import asyncio

        from pymongo import AsyncMongoClient

        from beats.infrastructure.retention import purge_expired_records

        old = (datetime.now(UTC) - timedelta(days=5 * 365)).isoformat()
        fresh = datetime.now(UTC).isoformat()
        mongo.operator_audit.insert_many(
            [
                {"at": old, "command": "account.suspend", "subject_id": "s1"},
                {"at": fresh, "command": "account.suspend", "subject_id": "s2"},
            ]
        )

        async def go():
            client = AsyncMongoClient(os.environ.get("DB_DSN", "mongodb://localhost:27017"))
            try:
                await purge_expired_records(
                    client[os.environ.get("DB_NAME", "beats_test")], apply=True
                )
            finally:
                await client.close()

        asyncio.run(go())

        remaining = list(mongo.operator_audit.find({}))
        assert [r["subject_id"] for r in remaining] == ["s2"]

    def test_one_queued_erasure_per_account_and_no_unsuspend_around_it(
        self, operator_client, mongo
    ):
        """The window must stay visible and cancellable as one thing: a
        second queued erasure would let a cancel lift the suspension while
        the other ran on schedule, and an unsuspend around a queued erasure
        would leave the account working normally — showing none of the
        warning — and still erased in seven days. job.cancel is the one way
        out, and it lifts the suspension itself."""
        user_id = self._user(mongo, "once@example.test")
        first = self._run(
            operator_client, "account.erase", {"user_id": user_id}, "once@example.test"
        )
        assert first.status_code == 200, first.text

        again = self._run(
            operator_client, "account.erase", {"user_id": user_id}, "once@example.test"
        )
        assert again.status_code == 409
        assert again.json()["code"] == "JOB_ALREADY_QUEUED"

        unsuspend = self._run(operator_client, "account.unsuspend", {"user_id": user_id})
        assert unsuspend.status_code == 409
        assert unsuspend.json()["code"] == "ERASURE_QUEUED"

        job_id = first.json()["job"]["id"]
        assert self._run(operator_client, "job.cancel", {"job_id": job_id}).status_code == 200
        assert mongo.users.find_one({"_id": ObjectId(user_id)}).get("suspended_at") is None

    def test_a_mistyped_subject_is_refused_at_queue_time_not_waived(self, operator_client, mongo):
        """A subject that doesn't resolve must never read as 'no confirmation
        required': the typed confirmation exists precisely for the mistyped
        id."""
        resp = self._run(operator_client, "account.erase", {"user_id": str(ObjectId())})
        assert resp.status_code == 404
        assert resp.json()["code"] == "ACCOUNT_NOT_FOUND"
        assert mongo.operator_jobs.count_documents({}) == 0

    def test_a_failed_queue_side_effect_leaves_no_job_standing(self, operator_client, mongo):
        """If queueing's suspension fails, the job is cancelled and the error
        surfaces: a job with no suspension would wait out an invisible window
        while the operator, who saw an error, believes nothing was queued.
        Driven at the runner with the real context, its suspend replaced by
        the transient failure a Mongo hiccup would be."""
        import asyncio

        from pymongo import AsyncMongoClient

        from beats.operator.context import build_command_context
        from beats.operator.runner import run_command
        from beats.operator.settings import OperatorIdentity

        user_id = self._user(mongo, "half@example.test")

        async def queue_with_failing_suspend() -> bool:
            client = AsyncMongoClient(os.environ.get("DB_DSN", "mongodb://localhost:27017"))
            try:
                db = client[os.environ.get("DB_NAME", "beats_test")]
                ctx = build_command_context(
                    db,
                    OperatorIdentity(sub=OPERATOR_SUB, email="op@example.test", role="operator"),
                )

                async def failing_suspend(*args, **kwargs):
                    raise RuntimeError("transient write failure")

                # ty flags replacing a bound method; a cast keeps the patch
                # explicit without widening the service's own type.
                from typing import cast

                cast("Any", ctx.accounts).suspend = failing_suspend
                try:
                    await run_command(
                        ctx, "account.erase", {"user_id": user_id}, "half@example.test"
                    )
                except RuntimeError:
                    return True
                return False
            finally:
                await client.close()

        assert asyncio.run(queue_with_failing_suspend()) is True
        job = mongo.operator_jobs.find_one({"subject_id": user_id})
        assert job is not None
        assert job["state"] == "cancelled"


class TestCommandPreview:
    """POST /commands/{name}/preview: what the act would do, answered
    without doing any of it. The review a page shows comes from here, so it
    has to pass the same gates as the act and change nothing on the way."""

    OWN: ClassVar[dict[str, str]] = {"Origin": ORIGIN}

    @pytest.fixture(autouse=True)
    def _clean(self, mongo):
        yield
        mongo.operator_audit.delete_many({})
        mongo.operator_jobs.delete_many({})
        mongo.users.delete_many({})

    def _user(self, mongo, email="preview@example.test") -> str:
        user_id = str(ObjectId())
        mongo.users.insert_one(
            {"_id": ObjectId(user_id), "email": email, "created_at": datetime.now(UTC)}
        )
        return user_id

    def _preview(self, operator_client, name, args):
        return operator_client.post(
            f"/api/operator/commands/{name}/preview", json={"args": args}, headers=self.OWN
        )

    def test_an_inline_command_answers_its_subject_and_no_window(self, operator_client, mongo):
        user_id = self._user(mongo)
        body = self._preview(
            operator_client, "account.sign_out_everywhere", {"user_id": user_id}
        ).json()
        assert body["command"] == "account.sign_out_everywhere"
        assert body["subject_kind"] == "account"
        assert body["subject_id"] == user_id
        assert body["confirmation_required"] is False
        assert body["window_days"] is None
        assert body["runs_after"] is None
        assert body["already_queued"] is False
        # describe()'s own answer, which the audit will keep as `before`.
        assert body["before"]["suspended"] is False

    def test_a_command_that_asks_for_the_subject_says_so_without_naming_it(
        self, operator_client, mongo
    ):
        """The operator types the address because they know it. A preview
        that handed it back could be autofilled, and the typing would stop
        proving anything."""
        user_id = self._user(mongo, email="typed@example.test")
        response = self._preview(
            operator_client, "account.suspend", {"user_id": user_id, "reason": "scraping"}
        )
        assert response.json()["confirmation_required"] is True
        assert "typed@example.test" not in response.text

    def test_a_windowed_command_says_when_it_would_run(self, operator_client, mongo):
        user_id = self._user(mongo)
        body = self._preview(operator_client, "account.erase", {"user_id": user_id}).json()
        assert body["window_days"] == ERASURE_WINDOW_DAYS
        runs_after = datetime.fromisoformat(body["runs_after"])
        expected = datetime.now(UTC) + timedelta(days=ERASURE_WINDOW_DAYS)
        assert abs((runs_after - expected).total_seconds()) < 60

    def test_previewing_changes_nothing(self, operator_client, mongo):
        """The whole point: it is a read of what the act would do. Every
        command is previewed, including the ones that suspend, erase and
        delete, and nothing moves."""
        user_id = self._user(mongo)
        before = mongo.users.find_one({"_id": ObjectId(user_id)})
        for name, args in (
            ("account.suspend", {"user_id": user_id, "reason": "scraping"}),
            ("account.unsuspend", {"user_id": user_id}),
            ("account.sign_out_everywhere", {"user_id": user_id}),
            ("account.clear_limits", {"user_id": user_id}),
            ("account.erase", {"user_id": user_id}),
        ):
            assert self._preview(operator_client, name, args).status_code == 200

        assert mongo.users.find_one({"_id": ObjectId(user_id)}) == before
        assert mongo.operator_audit.count_documents({}) == 0
        assert mongo.operator_jobs.count_documents({}) == 0

    def test_an_unknown_command_and_bad_arguments_refuse_as_the_act_does(
        self, operator_client, mongo
    ):
        unknown = self._preview(operator_client, "account.explode", {"user_id": "x"})
        assert unknown.status_code == 404
        bad = self._preview(operator_client, "account.suspend", {"user_id": ""})
        assert bad.status_code == 422
        assert bad.json()["code"] == "INVALID_COMMAND_ARGS"

    def test_a_rule_on_the_arguments_as_a_whole_has_no_path(self, operator_client):
        """The review puts each reason beside the box it names, and says one
        that names none by the button: a model-level rule has an empty path,
        and its message is the validator's own sentence, without pydantic's
        "Value error, " in front of it."""
        too_far = (datetime.now(UTC) + timedelta(days=8)).isoformat()
        whole = self._preview(
            operator_client, "control.set", {"name": "coach", "until": too_far, "reason": "r"}
        ).json()
        assert whole["code"] == "INVALID_COMMAND_ARGS"
        assert whole["fields"] == [
            {
                "path": "",
                "message": "a pause lasts at most 7 days; set it again after",
                "type": "value_error",
            }
        ]

    def test_a_device_is_previewed_only_on_the_account_it_belongs_to(self, operator_client, mongo):
        """revoke is scoped to the account; a preview that found another
        account's device would promise an act that touches nothing."""
        owner, other = self._user(mongo, "owner@example.test"), self._user(mongo, "o@example.test")
        mongo.device_registrations.insert_one(
            {"user_id": owner, "device_id": "dev-preview", "revoked": False}
        )
        try:
            mine = self._preview(
                operator_client, "device.revoke", {"user_id": owner, "device_id": "dev-preview"}
            ).json()
            theirs = self._preview(
                operator_client, "device.revoke", {"user_id": other, "device_id": "dev-preview"}
            ).json()
        finally:
            mongo.device_registrations.delete_many({"device_id": "dev-preview"})
        assert mine["before"]["revoked"] is False
        assert theirs["before"]["revoked"] is None

    def test_a_purge_counts_what_it_would_change_not_every_organisation(
        self, operator_client, mongo
    ):
        """An organisation with nothing past its period is read and left
        alone; the review counts the ones that would change, and the rows."""
        quiet, stale = ObjectId(), ObjectId()
        mongo.organisations.insert_many(
            [{"_id": oid, "name": oid.binary.hex(), "created_by": "x"} for oid in (quiet, stale)]
        )
        mongo.org_audit.insert_one(
            {"organisation_id": str(stale), "at": "2000-01-01T00:00:00", "event": "old"}
        )
        try:
            every = self._preview(operator_client, "retention.purge", {}).json()["before"]
            one = self._preview(
                operator_client, "retention.purge", {"organisation_id": str(quiet)}
            ).json()["before"]
        finally:
            mongo.organisations.delete_many({"_id": {"$in": [quiet, stale]}})
            mongo.org_audit.delete_many({"organisation_id": str(stale)})
        assert (every["would_touch_organisations"], every["rows_deleted"]) == (1, 1)
        assert (one["would_touch_organisations"], one["rows_deleted"]) == (0, 0)

    def test_a_subject_that_does_not_resolve_refuses_before_anything_is_typed(
        self, operator_client, mongo
    ):
        """A mistyped id is the case the typed confirmation exists for, and
        the review is where the operator should learn of it."""
        missing = self._preview(
            operator_client, "account.suspend", {"user_id": str(ObjectId()), "reason": "x"}
        )
        assert missing.status_code == 404

    def test_a_queued_window_is_named_before_the_second_attempt(self, operator_client, mongo):
        user_id = self._user(mongo, email="queued@example.test")
        assert (
            self._preview(operator_client, "account.erase", {"user_id": user_id}).json()[
                "already_queued"
            ]
            is False
        )

        queued = operator_client.post(
            "/api/operator/commands/account.erase",
            json={"args": {"user_id": user_id}, "confirmation": "queued@example.test"},
            headers=self.OWN,
        )
        assert queued.status_code == 200

        assert (
            self._preview(operator_client, "account.erase", {"user_id": user_id}).json()[
                "already_queued"
            ]
            is True
        )

    async def test_a_viewer_previews_nothing(self):
        """Same gate as the act, at the runner for the same reason: a
        preview a viewer could read would say whether an id exists."""
        from typing import cast

        from beats.operator.commands import CommandContext
        from beats.operator.runner import ViewerCannotAct, preview_command
        from beats.operator.settings import OperatorIdentity

        absent = cast("Any", None)
        ctx = CommandContext(
            operator=OperatorIdentity(sub=VIEWER_SUB, email="v@example.test", role="viewer"),
            db=absent,
            accounts=absent,
            organisations=absent,
            devices=absent,
        )
        with pytest.raises(ViewerCannotAct):
            await preview_command(ctx, "account.unsuspend", {"user_id": "u"})
