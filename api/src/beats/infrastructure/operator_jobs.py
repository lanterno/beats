"""`operator_jobs` — the queue the irreversible work waits in.

A queued job is just a serialised command: one abstraction, not two
mechanisms (docs/backoffice.md § Jobs). Like `operator_audit`, the
subject is `subject_id`, **never `user_id`** — erasure's sweep would
otherwise delete the erasure job's own entry mid-run.

Claiming is one `find_one_and_update`: an entry that is `queued` with its
`run_after` past, or `running` with a `claimed_at` over an hour old (a run
that died). Overlapping runs cannot take the same entry, and a re-run of a
claimed entry is the command's own problem to make safe — erasure tombstones
before it deletes, the purge is idempotent by decision 30, and a deletion's
hand-back takes the assignment with it (#414).
"""

from collections.abc import Container
from datetime import UTC, datetime, timedelta
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

# A running claim older than this belonged to a run that died.
STALE_CLAIM = timedelta(hours=1)
# After this many attempts an entry is failed: it shows on the landing page,
# and the job logs at ERROR, which the Terraform alert sends to the owner.
MAX_ATTEMPTS = 3


def unfinished(now: datetime) -> dict[str, Any]:
    """The entries whose command is still to be carried out: those queued, and
    one claimed by a run that died, whose claim nothing ended."""
    stale = (now - STALE_CLAIM).isoformat()
    return {"$or": [{"state": "queued"}, {"state": "running", "claimed_at": {"$lt": stale}}]}


def its_run_died(job: dict[str, Any], now: datetime) -> bool:
    """Whether an entry is claimed by a run that is no more: the second half
    of `unfinished`, of one entry already read."""
    claimed = job.get("claimed_at")
    died = claimed is not None and claimed < (now - STALE_CLAIM).isoformat()
    return job.get("state") == "running" and died


def _public(doc: dict[str, Any]) -> dict[str, Any]:
    doc["id"] = str(doc.pop("_id"))
    return doc


class MongoOperatorJobs:
    def __init__(self, db: AsyncDatabase):
        self._col = db.operator_jobs
        # Where a job's subject is, by its kind.
        self._subjects = {"account": db.users, "organisation": db.organisations}

    async def enqueue(
        self,
        *,
        command: str,
        args: dict[str, Any],
        subject_kind: str,
        subject_id: str,
        queued_by_sub: str,
        queued_by_email: str,
        window: timedelta,
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        doc: dict[str, Any] = {
            "command": command,
            "args": args,
            "subject_kind": subject_kind,
            "subject_id": subject_id,
            "queued_by": {"sub": queued_by_sub, "email": queued_by_email},
            "queued_at": now.isoformat(),
            "run_after": (now + window).isoformat(),
            "state": "queued",
            "attempts": 0,
            "claimed_at": None,
            "finished_at": None,
            "error": None,
        }
        result = await self._col.insert_one(dict(doc))
        doc["_id"] = result.inserted_id
        return _public(doc)

    async def find_queued(self, command: str, subject_id: str) -> dict[str, Any] | None:
        """The entry for a command and subject that waits or has started, if
        there is one. What the runner's dedup and the unsuspend guard read: two
        queued erasures for one account would let a cancel lift the suspension
        while the other ran on schedule. And one whose run died is taken up
        again by the next, so an account given back meanwhile would be erased
        after all."""
        waits = {"$in": ["queued", "running"]}
        doc = await self._col.find_one(
            {"command": command, "subject_id": subject_id, "state": waits}
        )
        return _public(doc) if doc else None

    async def failures(self, with_owner: Container[str]) -> list[dict[str, Any]]:
        """The failed entries that still need somebody. One whose command was
        queued for its subject again since is that entry's business; one whose
        subject is gone, by a script, by its owner or by a run that died before
        it said so, is nobody's; and a deletion whose organisation has an owner
        (`with_owner`) was refused rightly, and is wanted no more."""
        standing = []
        async for job in self._col.find({"state": "failed"}):
            command, subject = job.get("command"), job.get("subject_id")
            if command == "organisation.delete" and subject in with_owner:
                continue
            since = {"$gt": job.get("queued_at")}
            again = {"command": command, "subject_id": subject, "queued_at": since}
            if await self._col.find_one(again, projection=["_id"]) is not None:
                continue
            if not await self._is_gone(job.get("subject_kind"), subject):
                standing.append(_public(job))
        return standing

    async def _is_gone(self, kind: str | None, subject: str | None) -> bool:
        """Whether a job's subject is there no more. "all", which a purge of
        the whole platform is about, always is."""
        subjects = self._subjects.get(kind or "")
        if subjects is None or not ObjectId.is_valid(subject):
            return False
        return await subjects.find_one({"_id": ObjectId(subject)}, projection=["_id"]) is None

    async def give_up(self) -> list[dict[str, Any]]:
        """Fail each entry whose last attempt died with its run, and answer
        them: a command that ends its run would otherwise be taken up again
        every hour for good."""
        now = datetime.now(UTC)
        stale = (now - STALE_CLAIM).isoformat()
        given_up = []
        while doc := await self._col.find_one_and_update(
            {
                "state": "running",
                "claimed_at": {"$lt": stale},
                "attempts": {"$gte": MAX_ATTEMPTS},
            },
            {
                "$set": {
                    "state": "failed",
                    "finished_at": now.isoformat(),
                    "error": "Its run ended before it did, each time",
                }
            },
            return_document=ReturnDocument.AFTER,
        ):
            given_up.append(_public(doc))
        return given_up

    async def claim(self) -> dict[str, Any] | None:
        """One due entry, marked running — or None when nothing is due."""
        now = datetime.now(UTC)
        stale = (now - STALE_CLAIM).isoformat()
        doc = await self._col.find_one_and_update(
            {
                "$or": [
                    {"state": "queued", "run_after": {"$lte": now.isoformat()}},
                    {
                        "state": "running",
                        "claimed_at": {"$lt": stale},
                        "attempts": {"$lt": MAX_ATTEMPTS},
                    },
                ]
            },
            {
                "$set": {"state": "running", "claimed_at": now.isoformat()},
                "$inc": {"attempts": 1},
            },
            return_document=ReturnDocument.AFTER,
        )
        return _public(doc) if doc else None

    async def finish(self, job_id: str, *, error: str | None = None) -> None:
        """Done on success; on failure, back to queued until MAX_ATTEMPTS,
        then failed."""
        oid = ObjectId(job_id)
        now = datetime.now(UTC).isoformat()
        if error is None:
            await self._col.update_one(
                {"_id": oid}, {"$set": {"state": "done", "finished_at": now, "error": None}}
            )
            return
        doc = await self._col.find_one({"_id": oid})
        attempts = int(doc.get("attempts", 0)) if doc else MAX_ATTEMPTS
        state = "failed" if attempts >= MAX_ATTEMPTS else "queued"
        update: dict[str, Any] = {"state": state, "error": error}
        if state == "failed":
            update["finished_at"] = now
        await self._col.update_one({"_id": oid}, {"$set": update})

    async def cancel(self, job_id: str) -> dict[str, Any] | None:
        """A queued entry becomes cancelled; a running or finished one is
        left alone — second thoughts have a window, not a brake."""
        try:
            oid = ObjectId(job_id)
        except InvalidId:
            return None
        doc = await self._col.find_one_and_update(
            {"_id": oid, "state": "queued"},
            {"$set": {"state": "cancelled", "finished_at": datetime.now(UTC).isoformat()}},
            return_document=ReturnDocument.AFTER,
        )
        return _public(doc) if doc else None

    async def get(self, job_id: str) -> dict[str, Any] | None:
        try:
            oid = ObjectId(job_id)
        except InvalidId:
            return None
        doc = await self._col.find_one({"_id": oid})
        return _public(doc) if doc else None
