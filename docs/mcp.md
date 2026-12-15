# The MCP server

An assistant the person already uses (claude.ai, Claude Desktop, Claude Code,
an editor's assistant) can read their LifePete figures through one standard
door: the Model Context Protocol. Ask it "how is my week against the
contract?" or "what did I work on for Acme last Tuesday?" and it answers with
the figures the project page shows. Designed 2026-12-13 and decided by the
owner the same day; built 2026-12-15. What is not built, OAuth and writes
among it, is planned in [roadmaps/mcp.md](../roadmaps/mcp.md).

## Decided by the owner, 2026-12-13

1. **One set of tools, two doors.** Pete keeps calling his tools in process;
   the MCP server opens the same tools to outside assistants. The registry
   both read is [docs/pete.md](pete.md), *Pete's tools*. Pete does not go
   through MCP: it would add a network hop, a token sent on every chat turn
   and a beta to the chat path, and lose the per-turn tool cap and budget the
   chat loop holds.
2. **Reads only.** Writes come later, behind a scope of their own: a client
   may or may not ask the person before a call runs, and a write is safe to
   expose only once the server itself can refuse what the person did not mean.
3. **The person's own figures**, without billing, an organisation's record,
   biometrics, calendar or coach memory (*What it reads*, below).
4. **A pasted bearer token first**; OAuth later.
5. **Every account.**

Decided while building it, 2026-12-15:

6. **The timezone is on the URL** (`?tz=Europe/Berlin`), as every other route
   takes it, and Settings writes it into the URL it hands out. Without one, UTC.
7. **`/api/mcp` takes an MCP token and nothing else.** A session would work,
   but what it read would not be on the token page the person revokes access
   from.
8. **GET and DELETE answer 405.** The server is stateless, with no
   server-to-client stream and no sessions to end, and the SDK would otherwise
   hold a GET open until the request timed out.

## The token

Made, listed and revoked in Settings → Integrations → *Assistants*
(`ui/client/pages/settings/AssistantsSection.tsx`), through
`/api/account/mcp-tokens` (`api/src/beats/api/routers/mcp_tokens.py`), which
only a signed-in browser reaches.

- **Opaque**: `lpm_` and 256 random bits (`auth/mcp_tokens.py`). The prefix
  tells the middleware what it holds before it reads anything, and tells a
  person or a secret scanner what a pasted string is.
- **Stored as its SHA-256 only**, in `mcp_tokens`, with its name, when it was
  made and the day it was last used. A fast hash is enough for a value with
  that much entropy. The token is in the POST's response and nowhere else.
- **At most ten per account** (409 `MCP_TOKEN_LIMIT`), and ten made a minute.
- **Revoking deletes it.** Nothing caches a token's verdict, so the next call
  is refused: one indexed read per call, which an assistant's handful of calls
  a question can afford.
- **Erasing the account deletes them** with every other collection keyed on
  `user_id` (`infrastructure/erasure.py`).

## The wall

`AuthenticationMiddleware` in `api/src/server.py` has a third branch beside
sessions and device tokens:

- An MCP token is found by its hash, refused for an erased account (401
  `INVALID_TOKEN`) or a suspended one (403 `ACCOUNT_SUSPENDED`) as the other
  branches refuse, and let through to `/api/mcp` and **no other path** (403
  `MCP_PATH_FORBIDDEN`). The match is exact, not a prefix, so a route someone
  later puts under `/api/mcp…` is not reachable by accident.
- At `/api/mcp`, any other bearer is refused (403 `MCP_TOKEN_REQUIRED`) and no
  bearer is the usual 401.
- A call stamps the token's `last_used_on` and the account's `last_seen_on`,
  each at most once a day.

`/api/mcp` is in no device prefix list, and `/api/account` is in none either,
so neither a device nor an assistant can mint or revoke a token.

## The server

`api/src/beats/api/mcp_server.py`: the protocol's Streamable HTTP transport
from the official `mcp` SDK (2.x), **stateless and answering in JSON**. Each
request stands alone, so Cloud Run may send it to any instance and nothing is
kept between requests. The transport runs for the app's lifetime from the
lifespan in `server.py`. The SDK serves both protocol generations: the
2025-11-25 `initialize` handshake and 2026-07-28's discovery.

- **Who is asking** is settled before the SDK sees the request. The
  middleware stamps the account on `request.state`, the route adds the
  timezone, and the SDK hands both to each handler as `ctx.request`.
- **The tools** are `tools_for("mcp")` from the registry, each marked
  read-only, run by the same `execute_tool` as the chat loop with
  `door="mcp"`. A tool the door does not offer is a protocol error
  (`INVALID_PARAMS`). An argument a tool cannot read, such as a date that is
  not `YYYY-MM-DD`, raises `ToolInputError`, whose message repeats only what
  was sent: it becomes a tool result with `isError`, so the assistant can ask
  again. Any other failure is logged and answered "LifePete could not answer
  that just now", and a tool that catches its own failure (the score, the
  patterns) answers in a fixed sentence too: an exception's text is never
  shown to an assistant, Pete included.
- **Lists say where they stop.** `get_beats` lists 50 sessions and
  `search_beats` 20; past that, the answer says how many there were and
  where the list ended, so a busy month is not read as its first fortnight.
- **Rate-limited per token**, 120 calls a minute: claude.ai calls from
  Anthropic's cloud, where many people's assistants share addresses.
- **No DNS-rebinding check.** That check guards a server on a person's own
  machine that a web page could reach with their cookies. This one is public
  and reads only a bearer token, which no browser attaches by itself.

## What it reads

The eight tools of the first cut, every one a read over the person's own
data: `get_projects`, `get_beats`, `get_productivity_score`, `get_patterns`,
`search_beats`, `get_week` (the project page's week, a day job's contract and
balance), `get_today` (the running timer and today's sessions) and
`get_nudges` (what Pete would raise now). Each answers in the words and units
the app uses (`fmt_minutes`, the ledger's rounding). The person's own hours on
an organisation's project are theirs and are included, as Pete reads them.

Not reachable through it: billing and clients (no tool reads them), an
organisation's record, biometrics, calendar events and coach memory.

## Connecting an assistant

Checked against the clients' documentation on 2026-12-15. Settings shows the
URL, with the person's timezone, and the Claude Code command with the token
filled in.

- **Claude Code**:
  `claude mcp add --transport http lifepete "https://api.lifepete.com/api/mcp?tz=Europe/Berlin" --header "Authorization: Bearer lpm_…"`.
  A token Claude Code sends in its own header is never swapped for OAuth: a
  rejected one shows as a failed connection.
- **claude.ai, and Claude Desktop with it**: Customize → Connectors → Add
  custom connector, the URL, sign-in **API key** sent as
  **Authorization: Bearer**, and the token. Connectors added there appear in
  Claude Desktop. Claude calls the server from Anthropic's cloud, so it must be
  public on 443, which `api.lifepete.com` is. A self-hosted instance on a
  private network is reachable from Claude Code only.
- **Added for oneself, never for a Team or Enterprise organisation**: an
  organisation's connector shares its one credential with every member, and a
  LifePete token reads one person's hours.

## Privacy

What an outside assistant reads leaves LifePete for that assistant's provider,
under the person's account and terms there. PRIVACY.md, *Outside assistants*,
says so and lists what the tools return; the Settings section says it in a
sentence.

## Tests

`api/src/test_api_mcp.py`, against real Mongo:

- the token routes: shown once, stored hashed, ten at most, revoked at once,
  someone else's token not found;
- the wall, both ways, suspension included;
- the protocol over HTTP: the handshake, the registry's tools as reads, the
  person's own data and no one else's, the URL's timezone deciding the day,
  the two kinds of error, and GET refused.

What the tools say is `src/beats/test_coach_tools.py`'s, through the same
`execute_tool`. `ui/client/pages/settings/assistantSetup.test.ts` pins the
URL's encoding (`Etc/GMT+1` would otherwise arrive as `Etc/GMT 1`).
