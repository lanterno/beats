"""Connecting an assistant by signing in to LifePete (docs/mcp.md).

Three kinds of route, for three callers:

- **the documents a client finds the rest by** (`/.well-known/…`), public and
  the same for everyone;
- **what the person decides** (`/api/oauth/authorization/…`), behind their
  session. The client sends the browser to the web app's page, which hands this
  API the query string of its own address as it came and shows what it answers.
  Each route reads that string from scratch, so nothing the page says about the
  request is taken from it;
- **where the client gets its tokens** (`/api/oauth/token`, `/api/oauth/revoke`),
  public, since what is presented there is the whole of the authorisation.

None of it is served on an address a client would refuse (`oauth.is_served`).
"""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from functools import partial
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, StringConstraints
from pymongo.asynchronous.database import AsyncDatabase

from beats.api.dependencies import CurrentUserId, ProjectRepoDep, known_zone
from beats.api.fresh_sign_in import require_fresh_sign_in
from beats.api.notices import NoticesDep
from beats.api.rate_limits import account_key
from beats.api.routers.auth import limiter
from beats.api.routers.mcp_tokens import AssistantAllowed, chosen_projects, require_room
from beats.auth import oauth
from beats.auth.client_metadata import ClientReader
from beats.auth.mcp_tokens import MCP_PATH
from beats.auth.oauth import AuthorizationRequest, RequestRefused, SentBack
from beats.auth.oauth_grants import TokenRefused, exchange_code, new_code, refresh, revoke
from beats.infrastructure.database import Database

METADATA_MAX_AGE = 5 * 60

TOKEN_CALLS_PER_MINUTE = "600/minute"
"""Per address, against load alone: what is presented is 256 random bits, so
there is nothing to guess. High, because everyone who uses claude.ai comes from
a few addresses of Anthropic's, and each assistant calls about once an hour."""


def require_served() -> None:
    if not oauth.is_served():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "OAUTH_NOT_SERVED",
                "message": "Assistants can sign in only where this server is reached over "
                "https. Use a token from Settings.",
            },
        )


router = APIRouter(tags=["oauth"], dependencies=[Depends(require_served)])

_clients = ClientReader()


def get_client_reader() -> ClientReader:
    return _clients


ClientReaderDep = Annotated[ClientReader, Depends(get_client_reader)]


def _document(content: dict[str, object]) -> JSONResponse:
    return JSONResponse(content, headers={"Cache-Control": f"public, max-age={METADATA_MAX_AGE}"})


@router.get(oauth.RESOURCE_METADATA_PATH + MCP_PATH, include_in_schema=False)
@router.get(oauth.RESOURCE_METADATA_PATH, include_in_schema=False)
async def resource_metadata() -> JSONResponse:
    """What the MCP server is. The web app reads it too, to know whether an
    assistant can sign in here: 404 where none can."""
    return _document(oauth.resource_metadata())


@router.get(oauth.SERVER_METADATA_PATH, include_in_schema=False)
async def server_metadata() -> JSONResponse:
    return _document(oauth.server_metadata())


class AuthorizationQuery(BaseModel):
    # The query string of the page's address, as the client wrote it and with
    # or without its "?". Not taken apart by the page, so that what is refused
    # here, such as a parameter given twice, is what the client sent.
    query: Annotated[str, StringConstraints(max_length=8192)]


class AuthorizationChecked(BaseModel):
    """What the page shows the person before they decide."""

    # What the assistant calls itself: one plain line. Anybody can write any
    # name, so it is shown beside `client_domain`, which is what vouches for it.
    client_name: str
    # The site its description is on, in ASCII.
    client_domain: str
    # The host the browser will be sent to with the answer, and whether that is
    # an app on this computer. Any app here could be listening, so the page
    # says so.
    redirect_host: str
    redirect_is_local: bool
    # What it asks for, "read" always among them. Strings, so that a page reads
    # one it does not know yet.
    scopes: list[str]
    # Set when there is nothing to decide: the request is wrong in a way the
    # assistant has to be told, by sending the browser here. `error` says what,
    # for the person.
    redirect_to: str | None = None
    error: str | None = None


class AuthorizationApproval(AuthorizationQuery, AssistantAllowed):
    # The person's timezone, for an assistant that is given no `?tz=`.
    tz: Annotated[str, StringConstraints(min_length=1, max_length=100)] | None = None


class AuthorizationAnswer(BaseModel):
    # Where the browser goes now: the assistant's own address.
    redirect_to: str


async def _read(query: str, clients: ClientReader) -> AuthorizationRequest:
    try:
        return await oauth.read_request(query, clients)
    except RequestRefused as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": exc.code, "message": exc.message},
        ) from None


def _send_back(request: AuthorizationRequest, refusal: SentBack) -> str:
    return request.answer(error=refusal.error, error_description=refusal.description)


@router.post("/api/oauth/authorization/check", response_model=AuthorizationChecked)
@limiter.limit("20/minute", key_func=account_key)
async def check_authorization(
    request: Request, body: AuthorizationQuery, _user_id: CurrentUserId, clients: ClientReaderDep
) -> AuthorizationChecked:
    """Who is asking, for what, and where the answer goes. 400
    OAUTH_REQUEST_INVALID, OAUTH_CLIENT_REFUSED or OAUTH_REDIRECT_REFUSED when
    the browser must not be sent anywhere. Nothing is written."""
    asked = await _read(body.query, clients)
    checked = AuthorizationChecked(
        client_name=asked.client.client_name,
        client_domain=asked.client.domain,
        redirect_host=asked.redirect.host,
        redirect_is_local=asked.redirect.is_local,
        scopes=list(asked.asked()),
    )
    try:
        asked.check()
    except SentBack as refusal:
        checked.redirect_to = _send_back(asked, refusal)
        checked.error = refusal.description
    return checked


@router.post("/api/oauth/authorization/approve", response_model=AuthorizationAnswer)
@limiter.limit("10/minute", key_func=account_key)
async def approve_authorization(
    request: Request,
    body: AuthorizationApproval,
    user_id: CurrentUserId,
    projects: ProjectRepoDep,
    clients: ClientReaderDep,
) -> AuthorizationAnswer:
    """Let the assistant in, to what the person chose: a code for it, good for
    a minute, in the address to send the browser to. Refused as making a token
    is (403 REAUTH_REQUIRED, 409 MCP_TOKEN_LIMIT, 422
    MCP_TOKEN_PROJECT_NOT_FOUND), and with 422 OAUTH_SCOPE_NOT_ASKED for a
    permission the assistant did not ask for."""
    # Before the account is read, as in `create_mcp_token`.
    approved_at = datetime.now(UTC)
    await require_fresh_sign_in(request, user_id, "connect an assistant")
    asked = await _read(body.query, clients)
    try:
        asked.check()
    except SentBack as refusal:
        return AuthorizationAnswer(redirect_to=_send_back(asked, refusal))
    scopes = body.granted()
    if not set(scopes) <= set(asked.asked()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "OAUTH_SCOPE_NOT_ASKED",
                "message": "The assistant did not ask for one of the permissions chosen.",
            },
        )
    tz = known_zone(body.tz).key if body.tz else None
    project_ids = await chosen_projects(projects, body.project_ids)
    await require_room(user_id)
    code = await new_code(
        Database.get_db(),
        asked,
        user_id=user_id,
        scopes=scopes,
        project_ids=project_ids,
        lifetime_days=body.lifetime_days,
        tz=tz,
        approved_at=approved_at,
    )
    return AuthorizationAnswer(redirect_to=asked.answer(code=code))


@router.post("/api/oauth/authorization/decline", response_model=AuthorizationAnswer)
@limiter.limit("20/minute", key_func=account_key)
async def decline_authorization(
    request: Request, body: AuthorizationQuery, _user_id: CurrentUserId, clients: ClientReaderDep
) -> AuthorizationAnswer:
    """Tell the assistant no. Nothing is written."""
    asked = await _read(body.query, clients)
    refusal = SentBack("access_denied", "The person said no")
    return AuthorizationAnswer(redirect_to=_send_back(asked, refusal))


# A client reads the two below by OAuth's own names, so what they answer is RFC
# 6749's JSON, `error` and `error_description`, and not the envelope the rest of
# this API answers with. Nothing they are sent or answer is logged, and no
# answer is stored for a replay (`IDEMPOTENT_PATH_PREFIXES`).


async def _answer(
    request: Request,
    what: Callable[[AsyncDatabase, dict[str, str]], Awaitable[dict[str, object] | None]],
    required: str,
) -> Response:
    headers = {"Cache-Control": "no-store", "Pragma": "no-cache"}
    try:
        answer = await what(Database.get_db(), await _form(request, required))
    except TokenRefused as exc:
        return JSONResponse(
            {"error": exc.error, "error_description": exc.description},
            status_code=status.HTTP_400_BAD_REQUEST,
            headers=headers,
        )
    return JSONResponse(answer or {}, headers=headers)


async def _form(request: Request, required: str) -> dict[str, str]:
    kind = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if kind != "application/x-www-form-urlencoded":
        raise TokenRefused("invalid_request", "Send application/x-www-form-urlencoded")
    try:
        sent = oauth.read_parameters((await request.body()).decode())
    except ValueError:
        raise TokenRefused(
            "invalid_request", "The form cannot be read, or gives a parameter twice"
        ) from None
    for name in (required, "client_id"):
        if name not in sent:
            raise TokenRefused("invalid_request", f"{name} is required")
    return sent


async def _by_grant_type(
    connected: Callable[[str], Awaitable[None]], db: AsyncDatabase, sent: dict[str, str]
) -> dict[str, object]:
    match sent["grant_type"]:
        case "authorization_code":
            return await exchange_code(db, sent, connected)
        case "refresh_token":
            return await refresh(db, sent)
    raise TokenRefused(
        "unsupported_grant_type", "Only authorization_code and refresh_token are answered"
    )


@router.post(oauth.TOKEN_PATH, include_in_schema=False)
@limiter.limit(TOKEN_CALLS_PER_MINUTE)
async def token_endpoint(request: Request, notices: NoticesDep) -> Response:
    async def connected(user_id: str) -> None:
        if notices:
            await notices.tell(user_id, "assistant_connected")

    return await _answer(request, partial(_by_grant_type, connected), "grant_type")


@router.post(oauth.REVOKE_PATH, include_in_schema=False)
@limiter.limit(TOKEN_CALLS_PER_MINUTE)
async def revoke_endpoint(request: Request) -> Response:
    """RFC 7009. 200 also for a token nothing knows."""
    return await _answer(request, revoke, "token")
