"""The job runner: `python -m beats.operator.jobs`, on Cloud Scheduler's tick.

It finds nothing due and exits on almost every run, which on Cloud Run Jobs
costs next to nothing. It is not an app in a costume: no `OperatorSettings`
(which refuses to load unless exactly one of the IAP audience and the local
stand-in is set, and a job has neither), no allowlist, no `JWT_SECRET` — it
reads settings of its own, the DSN and the database's name, and nothing else.

Each claimed entry is run through the same runner the request path uses,
with `from_queue=True`: the role and the typed confirmation were checked
once, by the request that queued it, and the audit is written under the
operator the command carries. A command's rules are checked when it runs,
not when it was queued — a deletion whose organisation has been given an
owner while it waited is refused then, which this runner records as the
job's failure.

After the queue, each run keeps the database's size for the UTC day if it
is not kept yet (`infrastructure/database_sizes.py`), which Capacity reads its
pace off. Second, and on its own: a size that cannot be taken logs a WARNING
and nothing more, because the queue is what this runner is for and an ERROR
here pages somebody (`operator_job_failures` in terraform/operator.tf).
"""

import asyncio
import logging
import os
import sys
from datetime import UTC, datetime

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from beats.infrastructure.database_sizes import MongoDatabaseSizes
from beats.infrastructure.operator_jobs import MongoOperatorJobs
from beats.operator.context import build_command_context
from beats.operator.runner import run_command
from beats.operator.settings import OperatorIdentity

logger = logging.getLogger(__name__)


async def run_due_jobs(db: AsyncDatabase) -> int:
    """Claim and run entries until nothing is due; the count handled."""
    jobs = MongoOperatorJobs(db)
    for job in await jobs.give_up():
        # ERROR for the reason below: nobody else will say that it did not run.
        logger.error("operator job %s (%s) failed: %s", job["id"], job["command"], job["error"])
    handled = 0
    while (job := await jobs.claim()) is not None:
        handled += 1
        queued_by = job.get("queued_by") or {}
        operator = OperatorIdentity(
            sub=str(queued_by.get("sub", "")) or "unknown",
            email=str(queued_by.get("email", "")),
            role="operator",
        )
        try:
            ctx = build_command_context(db, operator)
            await run_command(ctx, job["command"], job["args"], None, from_queue=True)
            await jobs.finish(job["id"])
            logger.info("operator job %s (%s) done", job["id"], job["command"])
        except Exception as e:  # noqa: BLE001 — a job's failure is data, not a crash
            # ERROR is what the log-based alert in terraform/alerts.tf
            # watches: a silently failing erasure must page somebody.
            logger.error("operator job %s (%s) failed: %s", job["id"], job["command"], e)
            # Classified and truncated, never str(e) raw: the error column is
            # the one operator-page field whose text the control plane does
            # not choose, and a future driver error echoing a document must
            # not carry it across the wall whole.
            await jobs.finish(job["id"], error=f"{type(e).__name__}: {e}"[:500])
    return handled


async def keep_todays_size(db: AsyncDatabase) -> None:
    """Keep the database's size for today unless it is kept already. Never
    raises: a failure is a WARNING, which pages nobody, and the page shows
    the last day a size was kept."""
    try:
        if await MongoDatabaseSizes(db).keep(datetime.now(UTC)):
            logger.info("kept today's database size")
    except Exception as e:  # noqa: BLE001 — a missed size must not fail the queue's run
        logger.warning("today's database size was not kept: %s", f"{type(e).__name__}: {e}"[:500])


async def tick(db: AsyncDatabase) -> int:
    """One run of the job: drain the queue, then keep today's size. The
    count handled."""
    handled = await run_due_jobs(db)
    await keep_todays_size(db)
    return handled


def _configure_logging() -> None:
    """INFO to stdout, ERROR and up to stderr — not basicConfig, which sends
    everything to stderr. Cloud Run marks unstructured stderr lines as
    severity ERROR, which is exactly what the failure alert's log filter
    matches: with one stream, a successful job's INFO line would page."""
    fmt = logging.Formatter("%(levelname)s %(name)s: %(message)s")
    out = logging.StreamHandler(sys.stdout)
    out.setFormatter(fmt)
    out.addFilter(lambda record: record.levelno < logging.ERROR)
    err = logging.StreamHandler(sys.stderr)
    err.setFormatter(fmt)
    err.setLevel(logging.ERROR)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers = [out, err]


def main() -> int:
    _configure_logging()
    dsn = os.environ.get("OPERATOR_JOBS_DB_DSN", "")
    db_name = os.environ.get("OPERATOR_JOBS_DB_NAME", "")
    if not dsn or not db_name:
        print(
            "OPERATOR_JOBS_DB_DSN and OPERATOR_JOBS_DB_NAME are required — the job's own "
            "credential, never the API's",
            file=sys.stderr,
        )
        return 2

    async def run() -> int:
        client: AsyncMongoClient = AsyncMongoClient(dsn)
        try:
            return await tick(client[db_name])
        finally:
            await client.close()

    handled = asyncio.run(run())
    print(f"handled {handled} job(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
