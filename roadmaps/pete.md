# Pete: the MCP server

Pete, the assistant and mascot, is built: his name, voice, drawings and
nudges are in [docs/pete.md](../docs/pete.md). What the owner decided on
2026-12-08 and left for after the rest is **an MCP server for LifePete that
Pete talks to** (decision 5). This file is its design, drafted 2026-12-13
for the owner's review; nothing below is built, and nothing is until the
questions at the end are answered.

## What it is for

The Model Context Protocol is how an assistant reaches a service's tools
and data through one standard door. A LifePete MCP server lets an assistant
the person already uses (Claude Desktop, claude.ai, Claude Code, an editor's
assistant) ask "how is my week against the contract?" or "what did I work on
for Acme last Tuesday?" and get LifePete's own figures, and lets Pete's tools
be written once.

## The recommendation: one set of tools, two doors

Pete keeps running his tools **inside the API**, as he does now
(`coach/chat.py` calls `coach/tools.py` in process), and the MCP server is a
second door onto **the same tool code**, for assistants outside LifePete.
"Pete talks to it" then means Pete and the server share one registry of
tools: a tool added for one is there for the other, and both answer with the
same figures.

Pete does **not** reach his own API through the MCP connector, though the
Messages API can (beta `mcp-client-2025-11-20`: `mcp_servers` with a URL and
an `authorization_token`, plus an `mcp_toolset` entry in `tools`). That route
would have Anthropic's servers call `api.lifepete.com` back for every tool
call Pete makes: a round trip out and back per tool, a public URL and a
per-user token handed to a third party on every chat turn, and a beta in the
path of a feature that works today. The connector earns its place for a
server LifePete does not run, not for its own.

## What it exposes

**First cut: reads only, the person's own data, the figures LifePete already
shows.** The tools are the coach's five (`get_projects`, `get_beats`,
`get_productivity_score`, `get_patterns`, `search_beats`) plus:

- **the week against the goal or contract**: the project page's ledger week
  (hours, goal, a day job's expected hours and balance, by-Sunday);
- **today**: what is running now and today's totals;
- **Pete's nudges**: what `GET /api/coach/nudges` would say now.

Each answers in the words and units the apps use (`fmt_minutes`, the
ledger's rounding), so an outside assistant quotes the same figure the
project page shows.

**Not in the first cut:**

- **Writes.** Starting and stopping the timer, logging a session, editing a
  note. MCP lets a client ask the person before a call runs, but whether it
  does is the client's choice, not LifePete's; a write is safe to expose
  only once the server itself can refuse what the person did not mean. A
  later step, behind its own scope.
- **Billing and clients**: rates and amounts, which no device token
  reaches today either (`DEVICE_ALLOWED_PREFIXES`).
- **An organisation's record**: anything of other members, and the
  employer's side of employment. The person's own hours on an organisation's
  project are theirs and are included, as the coach reads them.
- **Biometrics, calendar, coach memory**: off unless a later decision turns
  them on, since they are the most personal data LifePete holds and an
  outside assistant sends what it reads to its own model.

## How it authenticates

A **token of its own**, never a session and never a device token. The
person creates it in Settings, names it ("Claude Desktop"), sees when it was
last used and revokes it; it is stored hashed, as device tokens are, and the
middleware gives it one prefix, `/api/mcp`, and nothing else. A device token
reaches routes the MCP server should not (`/api/timer` writes), and a
session reaches everything.

Two ways an assistant can present it:

1. **A pasted bearer token**, which Claude Code and most editors' clients
   take in their config. Enough for the first cut, and nothing more to run.
2. **OAuth 2.1**, which claude.ai's and Claude Desktop's remote connectors
   expect: the person signs in to LifePete in a browser and approves the
   assistant, and the token is minted by that flow. More to build (an
   authorization server, dynamic client registration, consent), and the
   step that makes "Add LifePete" a click. Whether the current clients take
   a pasted token is to be checked against their docs before the build.

## Where it runs

**In the API, mounted at `/api/mcp`** on `api.lifepete.com`, as the
protocol's Streamable HTTP transport, with the official Python SDK (`mcp`,
a new dependency). Not on the operator deployment, which never holds user
content. Rate-limited per token like the other public reads. It is stateless
over HTTP, so Cloud Run's scaling needs nothing new.

## Privacy

What an outside assistant reads leaves LifePete for that assistant's
provider, under the person's own account and terms there, not LifePete's.
PRIVACY.md gains a section saying so, and what the tools return, before the
server ships; the token page in Settings says it too, in a sentence.

## Questions for the owner

1. **One set of tools, two doors** (Pete in process, the MCP server for
   outside assistants), rather than Pete reaching LifePete through the
   connector?
2. **Reads only** in the first cut, writes later behind their own scope?
3. **Which data**: the list above, without biometrics, calendar and memory?
4. **Pasted token first, OAuth second**, or OAuth from the start so
   claude.ai and Claude Desktop work on day one?
5. **For whom**: every account, or behind a plan once pricing
   (docs/pricing.md) has one?

## Work

1. **The owner answers the questions above.** Then this design is cut into
   steps here: the shared tool registry, the token, the server, PRIVACY.md,
   and OAuth if chosen.
