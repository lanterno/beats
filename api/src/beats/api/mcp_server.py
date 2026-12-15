"""The MCP server: Pete's tools, opened to assistants outside LifePete (docs/mcp.md).

One POST route, `/api/mcp`, speaking the protocol's Streamable HTTP transport
through the `mcp` SDK, stateless and answering in JSON: every request stands
alone, so Cloud Run may send each to any instance and nothing is kept between
them. The tools are the registry's (`coach/tools.py`) as offered on the `mcp`
door, run by the same `execute_tool` Pete's chat loop calls, so an outside
assistant quotes the figures the app shows.

Who is asking is settled before the SDK sees the request: the auth middleware
lets only an MCP token through to this path, and stamps the account on
`request.state`, which the SDK hands each handler as `ctx.request`. The
request's `tz` query parameter, read here as every other route reads it,
decides the person's days and weeks.
"""

import contextlib
import logging
from collections.abc import AsyncGenerator
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from typing import Any
from zoneinfo import ZoneInfo

import mcp_types as types
from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import Response
from mcp.server.lowlevel.server import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.shared.exceptions import MCPError
from starlette.types import Receive, Scope, Send

from beats.api.dependencies import TimezoneDep
from beats.api.errors import envelope
from beats.api.routers.auth import limiter
from beats.auth.mcp_tokens import MCP_PATH
from beats.brand import APP_NAME, ASSISTANT_NAME
from beats.coach.tools import ToolInputError, execute_tool, tools_for
from beats.settings import settings

logger = logging.getLogger(__name__)

UTC = ZoneInfo("UTC")

INSTRUCTIONS = (
    f"{APP_NAME} is the person's own time tracker. These tools read their projects, "
    "work sessions, weekly goals and work contracts, and answer with the figures the "
    f"{APP_NAME} app shows, in the person's timezone. Every tool reads; none changes "
    f"anything. {ASSISTANT_NAME} is the assistant inside {APP_NAME}: get_nudges is what "
    "he would raise right now."
)

MCP_CALLS_PER_MINUTE = "120/minute"
"""Per token. An assistant answering one question calls a handful of tools;
this is a loop gone wrong, not a person, and it caps what a leaked token can
read in a minute."""


def _version() -> str:
    try:
        return package_version("beats")
    except PackageNotFoundError:
        return "0.0.0+unknown"


def _caller(ctx: Any) -> tuple[str, ZoneInfo]:
    """The account and timezone the route stamped on the request."""
    state = getattr(ctx.request, "state", None)
    user_id = getattr(state, "user_id", None)
    if not user_id:
        # Unreachable behind the middleware, which refuses this path without
        # an MCP token; refused here too rather than read for nobody.
        raise MCPError(types.INVALID_REQUEST, "No account on this request")
    return user_id, getattr(state, "mcp_tz", UTC)


async def _list_tools(
    _ctx: Any, _params: types.PaginatedRequestParams | None
) -> types.ListToolsResult:
    return types.ListToolsResult(
        tools=[
            types.Tool(
                name=tool.name,
                description=tool.description,
                input_schema=tool.input_schema,
                # Every tool in the registry reads, over LifePete's own data.
                annotations=types.ToolAnnotations(read_only_hint=True, open_world_hint=False),
            )
            for tool in tools_for("mcp")
        ]
    )


async def _call_tool(ctx: Any, params: types.CallToolRequestParams) -> types.CallToolResult:
    if params.name not in {tool.name for tool in tools_for("mcp")}:
        # A protocol error, as the spec asks for a tool that does not exist;
        # `execute_tool` would also refuse it, as an unknown tool, in prose.
        raise MCPError(types.INVALID_PARAMS, f"Unknown tool: {params.name}")
    user_id, tz = _caller(ctx)
    try:
        text = await execute_tool(user_id, params.name, params.arguments or {}, tz=tz, door="mcp")
    except ToolInputError as exc:
        # An argument the tool could not read, such as a date that is not
        # YYYY-MM-DD: said to the assistant, which can ask again. Only this
        # type's text is shown; any other exception's stays in the log.
        return types.CallToolResult(content=[types.TextContent(text=str(exc))], is_error=True)
    except Exception:
        logger.exception("MCP tool %s failed", params.name)
        return types.CallToolResult(
            content=[types.TextContent(text=f"{APP_NAME} could not answer that just now.")],
            is_error=True,
        )
    return types.CallToolResult(content=[types.TextContent(text=text)])


def build_server() -> Server[Any]:
    return Server(
        APP_NAME,
        version=_version(),
        instructions=INSTRUCTIONS,
        # The web app this deployment serves, which is lifepete.com only on
        # lifepete.com: a self-hosted instance names its own.
        website_url=settings.webauthn_origin,
        on_list_tools=_list_tools,
        on_call_tool=_call_tool,
    )


@contextlib.asynccontextmanager
async def mcp_sessions(app: FastAPI) -> AsyncGenerator[None]:
    """Run the transport for the app's lifetime. A manager runs once, so each
    lifespan (each TestClient, in the suite) makes its own.

    No DNS-rebinding check (`security_settings` left unset): it guards a
    server on a person's own machine that a web page could reach with their
    cookies, and this one is public and reads only a bearer token, which no
    browser attaches by itself."""
    manager = StreamableHTTPSessionManager(build_server(), stateless=True, json_response=True)
    app.state.mcp_sessions = manager
    async with manager.run():
        yield


class _Transport(Response):
    """Hands the request to the SDK's transport, which writes the response."""

    def __init__(self, manager: StreamableHTTPSessionManager) -> None:
        super().__init__()
        self.manager = manager

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self.manager.handle_request(scope, receive, send)


def mcp_token_key(request: Request) -> str:
    """Rate-limit per token, not per address: claude.ai calls from
    Anthropic's cloud, where many people's assistants share addresses."""
    return getattr(request.state, "mcp_token_id", "")


router = APIRouter(tags=["mcp"])


@router.post(MCP_PATH, include_in_schema=False)
@limiter.limit(MCP_CALLS_PER_MINUTE, key_func=mcp_token_key)
async def mcp_endpoint(request: Request, tz: TimezoneDep) -> Response:
    request.state.mcp_tz = tz
    return _Transport(request.app.state.mcp_sessions)


@router.api_route(MCP_PATH, methods=["GET", "DELETE"], include_in_schema=False)
async def mcp_no_stream() -> Response:
    """No server-to-client stream and no sessions to end: the spec's answer
    for a stateless server is 405. The SDK would hold a GET open until the
    request timed out, an instance's connection for nothing."""
    response = envelope(
        status_code=405, detail="This MCP server answers POST only", code="METHOD_NOT_ALLOWED"
    )
    response.headers["Allow"] = "POST"
    return response
