"""FastAPI application entry point with DDD architecture."""

import logging
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version

from bson import ObjectId
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from beats import platform_controls
from beats.api.errors import envelope as error_envelope
from beats.api.errors import (
    http_exception_handler,
    rate_limit_exceeded_handler,
    validation_exception_handler,
)
from beats.api.mail import email_signs_in, get_mail
from beats.api.mcp_server import mcp_sessions
from beats.api.mcp_server import router as mcp_router
from beats.api.middleware import IdempotencyMiddleware, ensure_mutation_log_indexes
from beats.api.routers.absences import router as absences_router
from beats.api.routers.account import router as account_router
from beats.api.routers.addresses import router as addresses_router
from beats.api.routers.adjustments import router as adjustments_router
from beats.api.routers.analytics import router as analytics_router
from beats.api.routers.api_keys import router as api_keys_router
from beats.api.routers.assistant_changes import router as assistant_changes_router
from beats.api.routers.assistant_notes import router as assistant_notes_router
from beats.api.routers.assistant_requests import router as assistant_requests_router
from beats.api.routers.auth import get_session_manager, limiter
from beats.api.routers.auth import router as auth_router
from beats.api.routers.beats import router as beats_router
from beats.api.routers.billing import router as billing_router
from beats.api.routers.biometrics import router as biometrics_router
from beats.api.routers.calendar import router as calendar_router
from beats.api.routers.clients import router as clients_router
from beats.api.routers.coach import router as coach_router
from beats.api.routers.device import router as device_router
from beats.api.routers.email_sign_in import router as email_sign_in_router
from beats.api.routers.employment import router as employment_router
from beats.api.routers.export import router as export_router
from beats.api.routers.fitbit import router as fitbit_router
from beats.api.routers.github import router as github_router
from beats.api.routers.google_health import router as google_health_router
from beats.api.routers.heard_of import router as heard_of_router
from beats.api.routers.intelligence import router as intelligence_router
from beats.api.routers.mcp_tokens import router as mcp_tokens_router
from beats.api.routers.meta import router as meta_router
from beats.api.routers.oauth import router as oauth_router
from beats.api.routers.organisations import router as organisations_router
from beats.api.routers.oura import router as oura_router
from beats.api.routers.planning import router as planning_router
from beats.api.routers.projects import router as projects_router
from beats.api.routers.public_api import router as public_api_router
from beats.api.routers.reports import router as reports_router
from beats.api.routers.second_factor import router as second_factor_router
from beats.api.routers.sheet_presses import router as sheet_presses_router
from beats.api.routers.signals import router as signals_router
from beats.api.routers.sso import router as sso_router
from beats.api.routers.sso_sign_ups import router as sso_sign_ups_router
from beats.api.routers.time_import import router as time_import_router
from beats.api.routers.timer import router as timer_router
from beats.api.routers.ways_in import router as ways_in_router
from beats.api.routers.webhooks import router as webhooks_router
from beats.auth import account_access, device_access
from beats.auth import oauth as assistant_sign_in
from beats.auth.mcp_tokens import (
    API_KEY_PREFIX,
    ASSISTANT_PREFIXES,
    PUBLIC_API_PATH,
    find_key,
    is_mcp_path,
)
from beats.auth.oauth_grants import find_presented
from beats.auth.session import session_id_of
from beats.domain.accounts import suspension_detail
from beats.domain.exceptions import DomainException
from beats.infrastructure.database import Database, ensure_indexes
from beats.infrastructure.migrations import (
    clear_personal_goal_on_day_jobs,
    date_mcp_tokens,
    date_pairing_codes,
    drop_erased_invitees_invites,
    drop_retired_collections,
    forget_erased_invitees,
    mark_connected_assignments,
    mark_entered_adjustments,
    migrate_project_kinds,
    respell_invited_addresses,
    unname_invented_addresses,
)
from beats.infrastructure.plan_migration import move_sunday_plans_to_monday
from beats.infrastructure.repositories import (
    MongoDeviceRegistrationRepository,
    MongoMcpTokenRepository,
)
from beats.infrastructure.ways_in import call_off_while_closed
from beats.settings import settings

logger = logging.getLogger(__name__)

# uvicorn's default logging config covers only its own loggers and leaves the
# root logger without a handler, so without this the app's INFO lines — the
# startup migrations' audit trail among them — reach nothing and are dropped
# (Python's last-resort handler passes WARNING and up). The root handler sits
# at WARNING to keep third-party INFO chatter (httpx logs every request) out;
# the app's own loggers are opened at INFO. `basicConfig` does nothing when
# a handler is already installed — pytest's capture, a `--log-config` — so
# those keep their setup.
logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
for _app_logger in ("beats", __name__):
    logging.getLogger(_app_logger).setLevel(logging.INFO)

try:
    API_VERSION = package_version("beats")
except PackageNotFoundError:  # running from a source tree without an install
    API_VERSION = "0.0.0+unknown"

# Paths that never require authentication.
#
# /api/reports is the only one that serves a user's data. A report link's
# token is the whole of its authorisation, and the route serves exactly one
# shape, assembled from one client's inputs (docs/billing.md, phase 1c).
# Nothing else belongs here on those terms.
#
# Beside these are the few whole paths an assistant signs in through
# (`PUBLIC_PATHS` in auth/oauth.py).
PUBLIC_PREFIXES = (
    "/api/auth",
    "/health",
    "/api/device/pair/exchange",
    "/api/reports",
    # Adds one to a weekly count and reads nothing: the month sheet has no account.
    "/api/sheet-presses",
)

# Paths that device tokens (daemon) are allowed to access.
#
# Money lives under /api/clients and /api/billing on purpose — clients and
# their rates, project billing, billable marks, and billing budgets with what
# they have spent. Never add them here, and never put billing under
# /api/projects or /api/beats, which are prefix matches (docs/billing.md).
# Organisations live under /api/organisations for the same reason: a paired
# device tracks on an organisation's project like any other, through
# /api/projects, but must not be able to invite, assign, read the record or
# hand a project over (docs/organisations.md).
DEVICE_ALLOWED_PREFIXES = (
    # Wall-clock firmware reads /status on a 10s poll for the timer
    # state + today_minutes + theme. Without this prefix, the
    # device-token middleware 403s every poll and the wall-clock
    # never sees real data — only the test_device_status_shape_…
    # coverage caught the absence.
    "/api/device/status",
    "/api/device/heartbeat",
    "/api/device/favorites",
    "/api/device/weekly",
    "/api/signals",
    "/api/biometrics/daily",
    "/api/timer",
    "/api/projects",
    # The companion logs a forgotten session, moves a start, and undoes a
    # stop through POST and PUT /api/beats/.
    "/api/beats",
    "/api/coach/brief",
    # The companion polls what Pete would say and raises it as a notification.
    # A read of rules over figures the device already reads through
    # /api/projects; it spends no coach budget.
    "/api/coach/nudges",
    # Companion timer screen renders today/week totals + streak from the heatmap.
    # Other /api/analytics/* endpoints remain off-limits.
    "/api/analytics/heatmap",
    "/api/analytics/tags",
    # The Mac app's Body screen reads the week's biometrics (GET /api/biometrics/),
    # not just the daily push above, and its Settings remove a Fitbit
    # or Oura token kept from before.
    "/api/biometrics",
    "/api/fitbit",
    "/api/oura",
    # Its Today screen lays the day's calendar beside the day's sessions.
    "/api/calendar/events",
    # Its Coach screen chats. Every message spends the user's coach budget,
    # which /api/coach/chat enforces on its own (BUDGET_EXCEEDED).
    "/api/coach/chat",
)

# Paths a device token may only read (GET, HEAD). The rest of each prefix
# changes or deletes data a paired device has no reason to touch.
DEVICE_READ_ONLY_PREFIXES = (
    # The Mac app's Coach shows what the coach remembers. Deleting the memory
    # (DELETE /memory) and rewriting it (POST /memory/rewrite, which also
    # spends budget) stay with a signed-in browser.
    "/api/coach/memory",
)

# What a device token may not do under a prefix it otherwise may use.
DEVICE_REFUSED = (
    # Emptying what the daemon sent, or what a phone did, is for a signed-in
    # person: any paired device's token reaches the same prefixes.
    ("DELETE", "/api/signals"),
    ("DELETE", "/api/biometrics"),
)


def device_may_reach(method: str, path: str) -> bool:
    """Whether a device token may make this request at all."""
    if any(method == m and path.startswith(p) for m, p in DEVICE_REFUSED):
        return False
    if any(path.startswith(p) for p in DEVICE_ALLOWED_PREFIXES):
        return True
    return method in ("GET", "HEAD") and any(path.startswith(p) for p in DEVICE_READ_ONLY_PREFIXES)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Application lifespan manager for startup/shutdown events."""
    # Startup: Connect to database
    logger.info("Connecting to database...")
    await Database.connect(settings.db_dsn, settings.db_name)
    logger.info("Database connected.")
    # Read here, so that a mail setting nobody could send with stops the start.
    logger.info("Mail is %s.", "on" if get_mail() else "off")
    # The public API is the one deployment that builds indexes — it holds
    # the grant; the operator deployment and the scripts never need one.
    await ensure_indexes(Database.get_db())
    # A project without `kind` predates contracts; stamp it once, here, so
    # the terms derived from its overrides are stored and then owned by the
    # user rather than recomputed on every read. Then — in this order, since
    # the contract is derived from the goal — drop the personal goal on the
    # day jobs whose contract every reader now takes instead.
    await migrate_project_kinds(Database.get_db())
    await clear_personal_goal_on_day_jobs(Database.get_db())
    # The Plan page stored a week under its Monday's UTC date, a Sunday east of
    # Greenwich; it now uses the local date, so those plans move to the Monday.
    await move_sunday_plans_to_monday(Database.get_db())
    # An assignment made by a connect before `private_before` existed has
    # only `shared_from` to say what the member kept back, and that moves;
    # read the connects out of the audit log and write it down (#404).
    await mark_connected_assignments(Database.get_db())
    # Pairing codes were stored with string dates, which their TTL index never
    # expires; give the ones still there dates, or delete them if expired.
    await date_pairing_codes(Database.get_db())
    # Erasure kept an accepted invitation's address; it now deletes the
    # invitation, and this deletes the ones it kept before.
    await drop_erased_invitees_invites(Database.get_db())
    # And what nobody took, with the audit log's lines on inviting them, still named
    # the address, and those on their asking to join the account. Found by the address
    # in its normal form, which an invitation did not always keep.
    await respell_invited_addresses(Database.get_db())
    await forget_erased_invitees(Database.get_db())
    # A balance adjustment now says who entered it, and the employer's write
    # never replaces the member's own; read the employer's out of the audit
    # log and write the rest down as the member's.
    await mark_entered_adjustments(Database.get_db())
    # An assistant token made before lifetimes never expired; it gets the
    # default one, counted from the day it was made.
    await date_mcp_tokens(Database.get_db())
    # The address invented for an account a provider made named the provider.
    await unname_invented_addresses(Database.get_db())
    # What people typed into features taken out in July 2026 was kept and shown nowhere.
    await drop_retired_collections(Database.get_db())
    if not email_signs_in(get_mail()):
        await call_off_while_closed(Database.get_db())
    await ensure_mutation_log_indexes()
    # The MCP server's transport (docs/mcp.md), for as long as the app runs.
    async with mcp_sessions(app):
        yield
    # Shutdown: Disconnect from database
    logger.info("Disconnecting from database...")
    await Database.disconnect()
    logger.info("Database disconnected.")


app = FastAPI(
    title="Beats API",
    description="A time tracking application",
    version=API_VERSION,
    lifespan=lifespan,
)

# A single-origin deployment (the SPA and this API behind one host) needs
# nothing here. These are for the two cases that are genuinely cross-origin:
# local development against a separately served UI, and the Cloud Run / Firebase
# deployment behind lifepete.com, which is split across two origins by design.
# That deployment is still live — dropping its origins here breaks its SPA
# without breaking anything a test or a local run would notice.
origins = [
    "http://localhost",
    "http://localhost:8000",
    "http://localhost:8080",
    "https://lifepete.com",
    "https://api.lifepete.com",
]
# Read by the MCP server's own Origin check (`refuse_web_origin`), so the two
# are one list.
app.state.allowed_origins = origins


class AuthenticationMiddleware(BaseHTTPMiddleware):
    """Async middleware for API authentication.

    All requests (except public paths) require a JWT Bearer token (WebAuthn sessions).
    Sets request.state.user_id on successful auth.
    """

    @staticmethod
    async def _stamp_last_seen(user_id: str, access: account_access.AccountAccess) -> None:
        """Write today onto `User.last_seen_on` — a date, deliberately not a
        time (a session's times are the account's own business). The cached
        entry remembers the day, and the update is conditional, so an account
        costs one write a day, not one a request, however many instances see
        it. The sign-ins a logout ended go with it once their time is up."""
        now = datetime.now(UTC)
        today = now.date()
        if access.last_seen_on == today:
            return
        await Database.get_db().users.update_one(
            {"_id": ObjectId(user_id), "last_seen_on": {"$ne": today.isoformat()}},
            {
                "$set": {"last_seen_on": today.isoformat()},
                "$pull": {"ended_sessions": {"until": {"$lte": now}}},
            },
        )
        account_access.note_seen(user_id, today)

    async def _kept_token(self, request: Request, call_next: Callable, token: str) -> Response:
        """An outside assistant's token (docs/mcp.md), pasted from Settings or
        given to it when it signed in, or a key for the person's own scripts
        (docs/public-api.md): found by its hash, refused for a suspended or
        erased account as the other branches refuse, and let through to
        `/api/mcp`, or a key to the public API, and nowhere else. Not cached:
        an assistant calls a few times a question, and a revoked token must
        stop at once."""
        db = Database.get_db()
        repo = MongoMcpTokenRepository(db.mcp_tokens)
        is_key = token.startswith(API_KEY_PREFIX)
        stored = await (find_key(db, token) if is_key else find_presented(db, token))
        unknown = error_envelope(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or revoked {'API key' if is_key else 'assistant token'}",
            code="INVALID_TOKEN",
        )
        if stored is None or stored.id is None:
            return unknown
        # Its lifetime over, or unused too long (`McpToken.ends_at`). Checked
        # here as well as by the TTL index, which runs once a minute and knows
        # nothing of idleness; deleted, so the Settings list agrees.
        now = datetime.now(UTC)
        if stored.has_lapsed(now):
            await repo.delete(stored.id, stored.user_id)
            what = "API key" if is_key else "assistant token"
            return error_envelope(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="This assistant's access has ended. Connect it again."
                if stored.client_id
                else f"This {what} has expired. Make a new one in Settings.",
                code="INVALID_TOKEN",
            )
        access = await account_access.resolve(db, stored.user_id)
        ended = access.exists and stored.revoked_by(access.assistants_valid_after)
        if ended:
            # A sign-out everywhere ended it; deleted, so nothing lists it.
            await repo.delete(stored.id, stored.user_id)
        if ended or not access.exists:
            return unknown
        if access.suspended:
            return error_envelope(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=suspension_detail(access.suspended_kind, access.suspended_at),
                code="ACCOUNT_SUSPENDED",
            )
        if is_key and not request.url.path.startswith(PUBLIC_API_PATH):
            return error_envelope(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"An API key reaches the addresses under {PUBLIC_API_PATH} only",
                code="API_KEY_PATH_FORBIDDEN",
            )
        if not is_key and not is_mcp_path(request.url.path):
            return error_envelope(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="An assistant token reaches the MCP server only",
                code="MCP_PATH_FORBIDDEN",
            )
        await repo.stamp_used(stored.id, now.date())
        await self._stamp_last_seen(stored.user_id, access)
        await platform_controls.resolve(db)
        request.state.user_id = stored.user_id
        if is_key:
            request.state.api_key = stored
            return await call_next(request)
        request.state.mcp_token_id = stored.id
        request.state.mcp_token_name = stored.name
        request.state.mcp_client_domain = stored.client_domain
        request.state.mcp_project_ids = stored.project_ids
        request.state.mcp_scopes = stored.scopes
        request.state.mcp_signed_in_tz = stored.tz
        return await call_next(request)

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await self._authenticate(request, call_next)
        # How an assistant learns that it can sign in. The MCP server's 401
        # only: no other route is one an assistant signs in to.
        refused = response.status_code == status.HTTP_401_UNAUTHORIZED
        if refused and is_mcp_path(request.url.path) and assistant_sign_in.is_served():
            response.headers["WWW-Authenticate"] = assistant_sign_in.challenge(
                token_sent="Authorization" in request.headers
            )
        return response

    async def _authenticate(self, request: Request, call_next: Callable) -> Response:
        # Allow OPTIONS requests (CORS preflight) to pass through
        if request.method == "OPTIONS":
            return await call_next(request)

        is_public = request.url.path in assistant_sign_in.PUBLIC_PATHS or any(
            request.url.path.startswith(prefix) for prefix in PUBLIC_PREFIXES
        )

        # Try to extract user_id from Bearer token (for both public and protected paths)
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
            if token.startswith((*ASSISTANT_PREFIXES, API_KEY_PREFIX)):
                return await self._kept_token(request, call_next, token)
            # The MCP server takes its own tokens and nothing else: a session
            # would work, but then what an assistant reads would not be on the
            # token page the person revokes it from.
            if is_mcp_path(request.url.path):
                return error_envelope(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="The MCP server takes an assistant's token, not a session or a device's",
                    code="MCP_TOKEN_REQUIRED",
                )
            # So with the public API: what reads there is on the list of keys.
            if request.url.path.startswith(PUBLIC_API_PATH):
                return error_envelope(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="The API takes a key, which you make in Settings",
                    code="API_KEY_REQUIRED",
                )
            session_manager = get_session_manager()

            # Try session token first
            payload = session_manager.validate_session_token(token)
            if payload is not None:
                user_id = payload["sub"]

                # The account behind the session, cached briefly
                # (auth/account_access.py). Runs on public paths too — this
                # branch sits before the is_public check, and SSO linking
                # depends on that: a suspended account linking an identity
                # should be refused, and is.
                access = await account_access.resolve(Database.get_db(), user_id)
                if not access.exists:
                    # Erased while the token lived. The session has ended,
                    # and a client's handling of a 401 is right for it.
                    return error_envelope(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Invalid or expired session token",
                        code="INVALID_TOKEN",
                    )
                if access.suspended:
                    return error_envelope(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=suspension_detail(
                            access.suspended_kind, access.suspended_at, user_id
                        ),
                        code="ACCOUNT_SUSPENDED",
                    )
                # Sign-out everywhere: a session whose sign-in is older than
                # the account's cut is refused. Compared against auth_time,
                # which every refresh copies — iat would read newer on each
                # refresh and never be caught.
                signed_out_everywhere = access.sessions_valid_after is not None and payload[
                    "auth_time"
                ] < int(access.sessions_valid_after.timestamp())
                # A logout ends its sign-in on every instance, not only on the
                # one that took it and holds the token in memory.
                logged_out = session_id_of(payload) in access.ended_sessions
                if signed_out_everywhere or logged_out:
                    return error_envelope(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Invalid or expired session token",
                        code="INVALID_TOKEN",
                    )

                await self._stamp_last_seen(user_id, access)
                # The platform-wide controls, refreshed here so the synchronous
                # rate-limit callables find them in the process.
                await platform_controls.resolve(Database.get_db())
                request.state.user_id = user_id
                # When this session's sign-in happened, for the routes that
                # want a fresh one (making an assistant token), and which
                # sign-in it is. Only this branch sets them: a device or an
                # assistant token has no sign-in to be fresh.
                request.state.auth_time = payload["auth_time"]
                request.state.session_id = session_id_of(payload)
                request.state.stays = payload.get("stay") is True
                return await call_next(request)

            # Try device token
            device_payload = session_manager.validate_device_token(token)
            if device_payload is not None:
                device_id = device_payload["device_id"]

                # Verify device is not revoked. Cached briefly: the wall clock
                # polls every 10s, and re-reading the flag each time was a Mongo
                # round-trip per poll. Revoking clears the entry, so this only
                # delays a revocation made directly in the database.
                allowed = device_access.get(device_id)
                if allowed is None:
                    db = Database.get_db()
                    repo = MongoDeviceRegistrationRepository(db.device_registrations)
                    reg = await repo.get_by_device_id(device_id)
                    allowed = reg is not None and not reg.revoked
                    device_access.remember(device_id, allowed=allowed)
                    if allowed:
                        # The registration's own last-seen, stamped on the
                        # cache miss and conditionally, so it too costs one
                        # write a day.
                        await repo.update_last_seen(device_id)
                if not allowed:
                    return error_envelope(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Device token has been revoked",
                        code="DEVICE_REVOKED",
                    )

                # A device token has no expiry by design, so suspension must
                # hold on this branch too: an account whose daemon still
                # writes flow windows has not been suspended. Checked after
                # revocation, before the path allowlist.
                account_id = device_payload["sub"]
                access = await account_access.resolve(Database.get_db(), account_id)
                if not access.exists:
                    # Erasure deletes registrations too, so this is the
                    # answer that branch already gives.
                    return error_envelope(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Device token has been revoked",
                        code="DEVICE_REVOKED",
                    )
                if access.suspended:
                    return error_envelope(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=suspension_detail(
                            access.suspended_kind, access.suspended_at, account_id
                        ),
                        code="ACCOUNT_SUSPENDED",
                    )

                # Check path allowlist
                if not device_may_reach(request.method, request.url.path):
                    return error_envelope(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Device token not authorized for this endpoint",
                        code="DEVICE_PATH_FORBIDDEN",
                    )

                await self._stamp_last_seen(account_id, access)
                await platform_controls.resolve(Database.get_db())
                request.state.user_id = account_id
                request.state.device_id = device_id
                return await call_next(request)

            if not is_public:
                origin = request.headers.get("origin", "unknown")
                logger.warning(
                    "Invalid JWT token to %s from origin: %s",
                    request.url.path,
                    origin,
                )
                return error_envelope(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired session token",
                    code="INVALID_TOKEN",
                )

        # Public endpoints pass through without auth
        if is_public:
            return await call_next(request)

        # No valid authentication provided for protected endpoint
        origin = request.headers.get("origin", "unknown")
        logger.warning("Unauthorized request to %s from: %s", request.url.path, origin)
        return error_envelope(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a Bearer token.",
            code="MISSING_TOKEN",
        )


# Rate limiting
app.state.limiter = limiter


# Unified error envelope: every HTTP error, validation failure and exhausted
# rate limit flows through the handlers in beats.api.errors so clients see a
# consistent {detail, code, fields?} shape. Registered through the decorator
# rather than add_exception_handler: Starlette types a handler as taking any
# Exception, and these take the one they are for.
app.exception_handler(RateLimitExceeded)(rate_limit_exceeded_handler)
app.exception_handler(HTTPException)(http_exception_handler)
app.exception_handler(StarletteHTTPException)(http_exception_handler)
app.exception_handler(RequestValidationError)(validation_exception_handler)


@app.exception_handler(DomainException)
async def domain_exception_handler(request: Request, exc: DomainException):
    """Handle all domain exceptions with the standard error envelope."""
    return error_envelope(
        status_code=exc.status_code,
        detail=exc.message,
        code=getattr(exc, "code", None),
        fields=getattr(exc, "fields", None),
    )


# Include routers
app.include_router(auth_router)
app.include_router(sso_router)
app.include_router(sso_sign_ups_router)
app.include_router(email_sign_in_router)
app.include_router(account_router)
app.include_router(ways_in_router)
app.include_router(second_factor_router)
app.include_router(addresses_router)
app.include_router(mcp_tokens_router)
app.include_router(api_keys_router)
app.include_router(oauth_router)
app.include_router(assistant_changes_router)
app.include_router(assistant_notes_router)
app.include_router(assistant_requests_router)
app.include_router(heard_of_router)
app.include_router(sheet_presses_router)
app.include_router(projects_router)
app.include_router(absences_router)
app.include_router(adjustments_router)
app.include_router(meta_router)
app.include_router(clients_router)
app.include_router(billing_router)
app.include_router(organisations_router)
app.include_router(employment_router)
app.include_router(reports_router)
app.include_router(beats_router)
app.include_router(timer_router)
app.include_router(analytics_router)
app.include_router(device_router)
app.include_router(export_router)
app.include_router(time_import_router)
app.include_router(intelligence_router)
app.include_router(webhooks_router)
app.include_router(calendar_router)
app.include_router(github_router)
app.include_router(planning_router)
app.include_router(coach_router)
app.include_router(signals_router)
app.include_router(biometrics_router)
app.include_router(fitbit_router)
app.include_router(oura_router)
app.include_router(google_health_router)
app.include_router(mcp_router)
app.include_router(public_api_router)

# Idempotency runs INSIDE authentication (it needs request.state.user_id), so
# it is added to the stack first — add_middleware wraps from inside out.
app.add_middleware(IdempotencyMiddleware)

# Add authentication middleware
app.add_middleware(AuthenticationMiddleware)


@app.get("/health")
async def health_check():
    """Health check endpoint for Docker and monitoring."""
    return {"status": "healthy", "service": "beats-api"}


# CORS middleware - wraps every middleware above
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Outermost: the client's address and scheme as the proxies in front of this
# API saw them, so the rate limits (keyed on `request.client.host`) count per
# visitor rather than per proxy. Only a peer in FORWARDED_ALLOW_IPS is believed,
# and of its X-Forwarded-For, only the right-most entry no trusted proxy wrote:
# the entries left of it are the client's own and could be anything. Applied
# here rather than by uvicorn's flags, so the one checked setting decides
# however the server is started; the launch commands pass --no-proxy-headers
# so uvicorn's own copy, with its loopback default, stays out of it.
app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=settings.forwarded_allow_ips)
