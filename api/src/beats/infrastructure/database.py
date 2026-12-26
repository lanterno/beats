"""Database connection management using the PyMongo async MongoDB driver.

Deliberately free of `beats.settings`: importing that module demands the
API's secrets (JWT_SECRET among them), and this file is imported by every
`beats.infrastructure.*` module — which the operator deployment composes
too, and it must never hold the session secret
(docs/backoffice.md § Architecture). The caller names the
database; `server.py` passes the API's settings, `operator_server.py` its
own.
"""

import logging

from pymongo import AsyncMongoClient
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError, OperationFailure

from beats.domain.addresses import KEPT_AFTER
from beats.domain.models import (
    ASSISTANT_CHANGE_DAYS,
    ASSISTANT_REQUEST_KEPT_DAYS,
    OAUTH_CODE_KEPT_SECONDS,
)

logger = logging.getLogger(__name__)

_INDEX_NOT_FOUND = 27


async def ensure_indexes(db: AsyncDatabase) -> None:
    """Create every index the application relies on.

    Takes the database explicitly rather than reading the ``Database``
    singleton so the test suite can build the same index set once per
    run without standing up a second connection manager.
    """
    # The address an account was made with: a label, which several may carry
    # (docs/account-controls.md § Addresses). The index was unique until
    # 2026-12-16, and an API from before then can't start once two do.
    await db.users.create_index("email", name="email_label")
    await _drop_index(db.users, "email_1")
    # A proved address is one account's alone; one only typed (`email`) is not in
    # here. Partial for the reason below, and by `$exists`, since the planner
    # does not use an index partial by `$type` to look a value up.
    await db.users.create_index(
        "emails.address", unique=True, partialFilterExpression={"emails.address": {"$exists": True}}
    )
    # One identity at a provider maps to exactly one beats account. Partial,
    # because a multikey index gives every user without identities the same
    # missing key, and a plain unique index would allow only one of them.
    # By `$exists`, as above; the one it takes the place of was by `$type`.
    await db.users.create_index(
        [("identities.issuer", 1), ("identities.subject", 1)],
        name="identity_holder",
        unique=True,
        partialFilterExpression={"identities.subject": {"$exists": True}},
    )
    await _drop_index(db.users, "identities.issuer_1_identities.subject_1")
    # Sign-ins in progress: single-use, gone ten minutes after they start.
    await db.sso_flows.create_index("expires_at", expireAfterSeconds=0)
    # Somebody who came through one and has no account, while they are asked what to do.
    await db.sso_sign_ups.create_index("expires_at", expireAfterSeconds=0)
    # Passkey ceremonies in progress, the same: gone after five.
    await db.webauthn_challenges.create_index("expires_at", expireAfterSeconds=0)
    # Codes sent by mail, gone when they end, and how many were sent a day. Both are
    # found by their `_id` (infrastructure/email_codes.py).
    await db.email_codes.create_index("expires_at", expireAfterSeconds=0)
    await db.email_code_counts.create_index("expires_at", expireAfterSeconds=0)
    # An account's authenticator app, and the sign-ins that wait for its code, found
    # by their `_id` (infrastructure/second_factors.py).
    await db.second_factors.create_index("user_id", unique=True)
    await db.second_factor_tickets.create_index("expires_at", expireAfterSeconds=0)
    # Addresses taken off an account (infrastructure/addresses.py).
    await db.former_addresses.create_index(
        "removed_at", expireAfterSeconds=int(KEPT_AFTER.total_seconds())
    )
    await db.former_addresses.create_index([("user_id", 1), ("address", 1)], unique=True)
    await db.credentials.create_index("credential_id", unique=True)
    await db.credentials.create_index("user_id")
    await db.pairing_codes.create_index("expires_at", expireAfterSeconds=0)
    await db.pairing_codes.create_index("code_hash", unique=True)
    await db.device_registrations.create_index("device_id", unique=True)
    await db.device_registrations.create_index("user_id")
    # An outside assistant's token is found by its hash on every MCP call.
    await db.mcp_tokens.create_index("token_hash", unique=True)
    await db.mcp_tokens.create_index("user_id")
    # Gone once its lifetime ends. The middleware refuses it from that instant
    # too, since the TTL monitor runs once a minute.
    await db.mcp_tokens.create_index("expires_at", expireAfterSeconds=0)
    # What an assistant that signed in holds: each found by its hash, which is
    # the document's id, and gone with its grant or its person.
    await db.oauth_tokens.create_index("grant_id")
    await db.oauth_tokens.create_index("user_id")
    await db.oauth_tokens.create_index("expires_at", expireAfterSeconds=0)
    # A code is kept past its minute, so that one presented again is known.
    await db.oauth_codes.create_index("expires_at", expireAfterSeconds=OAUTH_CODE_KEPT_SECONDS)
    # What assistants changed, newest first for its person, and gone by itself.
    await db.assistant_changes.create_index([("user_id", 1), ("at", -1)])
    await db.assistant_changes.create_index(
        "at", expireAfterSeconds=ASSISTANT_CHANGE_DAYS * 24 * 60 * 60
    )
    # The notes assistants left: all of a person's, a project's and a session's,
    # newest first, the id telling apart two left at one instant.
    newest = [("at", -1), ("_id", -1)]
    await db.assistant_notes.create_index([("user_id", 1), *newest])
    await db.assistant_notes.create_index([("user_id", 1), ("project_id", 1), *newest])
    await db.assistant_notes.create_index([("user_id", 1), ("beat_id", 1), *newest])
    # What assistants ask the person to approve, newest first, gone some days
    # after it stopped waiting.
    await db.assistant_requests.create_index([("user_id", 1), ("at", -1)])
    await db.assistant_requests.create_index(
        "expires_at", expireAfterSeconds=ASSISTANT_REQUEST_KEPT_DAYS * 24 * 60 * 60
    )
    await db.flow_windows.create_index([("user_id", 1), ("window_start", -1)])
    await db.signal_summaries.create_index(
        [("user_id", 1), ("device_id", 1), ("hour", 1)], unique=True
    )
    await db.biometric_days.create_index([("user_id", 1), ("date", 1), ("source", 1)], unique=True)
    await db.fitbit_integrations.create_index("user_id", unique=True)
    await db.oura_integrations.create_index("user_id", unique=True)
    await db.google_health_connections.create_index("user_id", unique=True)
    # One absence per day per project: a second one replaces the first.
    await db.absences.create_index([("user_id", 1), ("project_id", 1), ("date", 1)], unique=True)
    # One balance adjustment per day per project, the same way.
    await db.balance_adjustments.create_index(
        [("user_id", 1), ("project_id", 1), ("date", 1)], unique=True
    )
    # A user's sessions by project and start: the billing month's range read
    # over its projects, and every per-project read before it.
    await db.timeLogs.create_index([("user_id", 1), ("project_id", 1), ("start", 1)])
    # The same across every project, in the order the assistants' session lists
    # are paged in (`completed_page`), and every date-range read.
    await db.timeLogs.create_index([("user_id", 1), ("start", 1), ("_id", 1)])
    await _one_running_timer(db)
    # The project list, as `MongoProjectRepository.list` asks for it. Until
    # organisations this was the one collection read by `user_id` without an
    # index — a scan at one person's scale, and wrong once the read became
    # "mine, plus every organisation project I am assigned to" across every
    # tenant (the roadmap's stage 2 note; measured in test_organisations).
    await db.projects.create_index([("user_id", 1), ("archived", 1)])
    # An organisation's own projects.
    await db.projects.create_index("organisation_id", sparse=True)
    # The organisation's read of its working-time record is keyed on its own
    # stamp and nothing else (docs/organisations.md): the stamp is sparse,
    # since a personal beat carries none.
    await db.timeLogs.create_index(
        [("organisation_id", 1), ("project_id", 1), ("start", 1)], sparse=True
    )
    await db.absences.create_index([("organisation_id", 1), ("project_id", 1)], sparse=True)
    # One membership per person per organisation, reopened on rejoining.
    await db.org_members.create_index([("organisation_id", 1), ("user_id", 1)], unique=True)
    await db.org_members.create_index("user_id")
    # An invite is found by its token alone, as a report link is.
    await db.org_invites.create_index("token", unique=True)
    await db.org_invites.create_index("organisation_id")
    # The invitations waiting for an address, read at sign-in.
    await db.org_invites.create_index("email", sparse=True)
    await db.org_join_requests.create_index([("organisation_id", 1), ("user_id", 1)])
    # One assignment per member per project, reopened on reassigning; and a
    # member's own, which every project read joins on.
    await db.org_assignments.create_index([("project_id", 1), ("user_id", 1)], unique=True)
    await db.org_assignments.create_index([("user_id", 1), ("ended_at", 1)])
    await db.org_assignments.create_index("organisation_id")
    await db.org_audit.create_index([("organisation_id", 1), ("at", -1)])
    # A member's own entries (`GET /{id}/audit/me`): one person's few rows
    # out of the whole organisation's log, without scanning the rest.
    await db.org_audit.create_index([("organisation_id", 1), ("subject_user_id", 1), ("at", -1)])
    # Stage 3: one timesheet per member per project per month — a project is
    # one organisation's, so the organisation needs no place in the key —
    # and the lock check reads the same three fields plus the status.
    await db.org_timesheets.create_index(
        [("project_id", 1), ("user_id", 1), ("month", 1)], unique=True
    )
    await db.org_timesheets.create_index("organisation_id")
    # The deciders' list of what is waiting, and a member's own requests.
    await db.org_absence_requests.create_index([("organisation_id", 1), ("status", 1)])
    await db.org_absence_requests.create_index("user_id")
    # Stage 4: a manager's scope is the teams they are in.
    await db.org_teams.create_index([("organisation_id", 1), ("member_ids", 1)])
    await db.clients.create_index("user_id")
    # One billing per project: a second write replaces the first. By client
    # too, for the reads that ask what is billed to one.
    await db.project_billing.create_index([("user_id", 1), ("project_id", 1)], unique=True)
    await db.project_billing.create_index([("user_id", 1), ("client_id", 1)])
    # One billable override per beat, the same way.
    await db.billable_overrides.create_index([("user_id", 1), ("beat_id", 1)], unique=True)
    # One billing budget per scope — a client, or a billed project — the same
    # way. Every other read lists the whole collection, a small set.
    await db.billing_budgets.create_index(
        [("user_id", 1), ("scope", 1), ("scope_id", 1)], unique=True
    )
    # A report link is found by its token alone: the public read has no
    # session, so this is the one index that is not led by user_id. Unique,
    # because the token is the whole of a link's identity to its reader.
    await db.report_links.create_index("token", unique=True)
    # The owner's list, per client.
    await db.report_links.create_index([("user_id", 1), ("client_id", 1)])
    # The operator's collections (docs/backoffice.md): built here because
    # the public API is the one deployment with the index grant — the
    # operator's narrow database user creates none. One account_limits
    # document per account; the job claim reads state + run_after; the audit
    # is read newest-first and purged by age.
    await db.account_limits.create_index("user_id", unique=True)
    await db.operator_jobs.create_index([("state", 1), ("run_after", 1)])
    await db.operator_audit.create_index("at")
    # The erasure request log (docs/backoffice.md § The pages, Compliance):
    # a closed request goes a year after it was closed, by `expires_at` set
    # on close. The operator deployment creates no index, so this one is the
    # public API's, like the rest.
    await db.erasure_requests.create_index("expires_at", expireAfterSeconds=0)
    # A sign-up slow-down on one network goes when it ends: it holds the
    # network's key, kept no longer than the control that needs it. Only a
    # network's document carries `expires_at` (MongoPlatformControlsStore).
    await db.platform_controls.create_index("expires_at", expireAfterSeconds=0)
    # The sign-up network signal's hourly counters (auth/signup_networks.py):
    # 48 hours, by the TTL on `expires_at`; one row per hour and network.
    await db.signup_network_counts.create_index("expires_at", expireAfterSeconds=0)
    await db.signup_network_counts.create_index([("hour", 1), ("key", 1)], unique=True)
    # What a person's calls to the coach cost this month, once they delete its data:
    # it goes when their budget renews (UsageTracker.forget). No other row has the field.
    await db.llm_usage.create_index("expires_at", expireAfterSeconds=0)
    # The database's size a day, kept by the job runner for Capacity's pace
    # (infrastructure/database_sizes.py): SIZE_KEEP_DAYS, by the TTL on
    # `expires_at`. Keyed on the day as its _id, so it needs no other index.
    await db.database_sizes.create_index("expires_at", expireAfterSeconds=0)
    # Where people heard of the product, a number per week and place
    # and the links pressed on the month sheet, the same way
    # (infrastructure/weekly_counts.py): KEPT, by the TTL on `expires_at`.
    await db.heard_of.create_index("expires_at", expireAfterSeconds=0)
    await db.sheet_presses.create_index("expires_at", expireAfterSeconds=0)


async def _drop_index(collection: AsyncCollection, name: str) -> None:
    """Drop an index that another has taken the place of, if it is still there.
    The other has a name of its own and is built first, so there is no moment
    without either, and an older release that starts again can still build its.
    While one is building it the drop is refused. That is no reason not to start:
    the next start drops it."""
    try:
        await collection.drop_index(name)
    except OperationFailure as e:
        if e.code != _INDEX_NOT_FOUND:
            logger.warning("index %s is still there: %s", name, e)


async def _one_running_timer(db: AsyncDatabase) -> None:
    """One open session an account, held by the store: two starts at once both
    find nothing running, and the second is refused when it is written
    (`MongoBeatRepository`). `end: None` is also a document without the field,
    which is how a running session is stored.

    An account that already has two open sessions keeps the index from being
    built at all. The API starts without it, as it ran before there was one,
    and the next start tries again once one of the two is stopped."""
    try:
        await db.timeLogs.create_index(
            [("user_id", 1)],
            name="one_running_timer",
            unique=True,
            partialFilterExpression={"end": None},
        )
    except DuplicateKeyError:
        logger.warning(
            "an account has two sessions running: two starts at once are not told apart "
            "until one of them is stopped and the API starts again"
        )


class Database:
    """Async MongoDB connection manager.

    Manages the lifecycle of the PyMongo async client connection.
    Should be connected during app startup and disconnected on shutdown.
    """

    client: AsyncMongoClient | None = None
    db: AsyncDatabase | None = None

    @classmethod
    async def connect(cls, dsn: str, db_name: str) -> None:
        """Establish connection to MongoDB.

        Builds nothing: index building moved to the public API's lifespan
        (`server.py` calls `ensure_indexes` after connecting), so the one
        deployment that holds the index grant is the one that builds them,
        and a caller on a narrow credential — the operator deployment, a
        script — can connect without needing one.
        """
        cls.client = AsyncMongoClient(dsn)
        cls.db = cls.client[db_name]

    @classmethod
    async def disconnect(cls) -> None:
        """Close the MongoDB connection."""
        if cls.client:
            await cls.client.close()
            cls.client = None
            cls.db = None

    @classmethod
    def get_db(cls) -> AsyncDatabase:
        """Get the database instance.

        Raises:
            RuntimeError: If database is not connected.
        """
        if cls.db is None:
            raise RuntimeError("Database not connected. Call Database.connect() first.")
        return cls.db
