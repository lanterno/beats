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

Decided by the owner for version 2, 2026-12-15:

9. **Sign out everywhere includes assistants.** It ends every session and
   revokes every token, unless the person ticks *Keep my assistants
   connected* as they sign out. The operator's sign-out, the answer to a
   taken-over account, has no such choice.

Decided while hardening the token, 2026-12-15:

10. **A fresh sign-in guards every lasting credential, not only this one.**
    Making a token asks for a sign-in from the last ten minutes, and so do
    adding a passkey and linking a single sign-on identity: if those were
    easier, a stale session would add its own passkey and use it to make a
    token.
11. **No token without an end.** 30 days, 90 or a year, and 90 days unused
    ends any of them; "never" is not offered, since a pasted token leaks. A
    token made before lifetimes existed gets the default, counted from the day
    it was made.
12. **The checksum is for scanners only.** The API finds a token by its hash
    and never checks its shape, so tokens made before the checksum keep
    working.
13. **The back office sees a token's dates, never its name.** The name is
    something the person wrote.

## The token

Made, listed and revoked in Settings → Integrations → *Assistants*
(`ui/client/pages/settings/AssistantsSection.tsx`), through
`/api/account/mcp-tokens` (`api/src/beats/api/routers/mcp_tokens.py`), which
only a signed-in browser reaches.

- **Opaque**: `lpm_`, 256 random bits and a six-character checksum
  (`auth/mcp_tokens.py`). The prefix tells the middleware what it holds before
  it reads anything, and tells a person or a secret scanner what a pasted
  string is; the checksum (the CRC32 of the random part in base62, GitHub's
  format) lets a scanner drop a lookalike without asking the API. A scanner
  finds candidates with
  `lpm_[A-Za-z0-9_-]{43}[0-9A-Za-z]{6}(?![A-Za-z0-9_-])` and keeps those whose
  checksum matches (`is_well_formed`). A token made before the checksum
  (2026-12-15) does not match the pattern and still works: the middleware
  finds every token by its hash, never its shape.
- **Stored as its SHA-256 only**, in `mcp_tokens`, with its name, when it was
  made, when its lifetime ends and the day it was last used. A fast hash is
  enough for a value with that much entropy. The token is in the POST's
  response and nowhere else.
- **Made only from a fresh sign-in**: a session that signed in more than ten
  minutes ago is refused with 403 `REAUTH_REQUIRED`. Settings then asks for
  the person's passkey, which renews the session without signing out, and
  makes the token straight after. An account with no passkey signs in again
  through its provider. The ceremony is in
  [account-controls.md](account-controls.md), § *Fresh sign-in*.
- **Never forever.** The person picks a lifetime of 30 days, 90 (the
  default) or a year; `expires_at` is stored as a BSON date, so a TTL index
  removes the token after it. A token no assistant has presented for 90 days
  stops sooner: its idle deadline is the start of the UTC day 90 days after it
  was last used, or made. Whichever comes first is `McpToken.ends_at`, the one
  rule the middleware (401 `INVALID_TOKEN`, deleting it), the Settings list
  (`expires_on`, deleting what has lapsed so it counts against nothing) and
  the back office read. Tokens made before lifetimes were given the default,
  counted from the day they were made (`migrations.date_mcp_tokens`).
- **At most ten per account** (409 `MCP_TOKEN_LIMIT`), and ten made a minute.
- **Revoking deletes it.** Nothing caches a token's verdict, so the next call
  is refused: one indexed read per call, which an assistant's handful of calls
  a question can afford.
- **Signing out everywhere ends every one.** The person does it in
  Settings → Security, where *Keep my assistants connected*, unticked by
  default, leaves them working; the operator's `account.sign_out_everywhere`
  never keeps them. It is a cut on the account
  (`User.assistants_valid_after`), written with the sessions' in one write: a
  token made at or before it is refused and then deleted. The person's
  sign-out also deletes the tokens there and then, so they stop at once; the
  operator's, which writes the account and never `mcp_tokens`, holds within
  the account lookup's 30 seconds, as its cut on the sessions does
  ([account-controls.md](account-controls.md), § *Sign-out everywhere*).
- **The back office shows the tokens that still work**, as three dates each:
  made, last used, lifetime's end. The sign-out's review page says how many it
  will end ([backoffice.md](backoffice.md)).
- **Erasing the account deletes them** with every other collection keyed on
  `user_id` (`infrastructure/erasure.py`).

## The wall

`AuthenticationMiddleware` in `api/src/server.py` has a third branch beside
sessions and device tokens:

- An MCP token is found by its hash, and one not found, revoked included, is
  refused (401 `INVALID_TOKEN`). One that has lapsed, its lifetime over or 90
  days unused, is deleted and refused with the same code and a sentence saying
  to make a new one in Settings. The TTL index alone would not do: it runs
  about once a minute and knows nothing of idleness.
- A token that still works is refused for an erased account (401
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
  someone else's token not found; the fresh sign-in, the passkey that renews
  it and the sign-out another instance took; lifetimes, the idle deadline and
  the checksum;
- the wall, both ways, suspension included;
- the protocol over HTTP: the handshake, the registry's tools as reads, the
  person's own data and no one else's, the URL's timezone deciding the day,
  the two kinds of error, and GET refused.

What ends a token from outside these routes is tested where it lives: the
person's sign-out in `test_account_controls.py`, the operator's in
`test_operator_commands.py`, and the back office's dates without a name in
`test_operator.py`'s wall.

What the tools say is `src/beats/test_coach_tools.py`'s, through the same
`execute_tool`. `ui/client/pages/settings/assistantSetup.test.ts` pins the
URL's encoding (`Etc/GMT+1` would otherwise arrive as `Etc/GMT 1`) and the
day a new token's panel names, the list's UTC day.
