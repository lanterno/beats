# The MCP server

LifePete has a server for the [Model Context Protocol](https://modelcontextprotocol.io), so an assistant can read your hours and, if you let it, run your timer. This page is for whoever builds or sets up such an assistant. If you only want to connect one, [the steps are here](connect-an-assistant.html).

| | |
|-|-|
| Address | `https://api.lifepete.com/api/mcp` |
| Transport | Streamable HTTP, `POST` only, stateless, answers in JSON |
| Protocol | Revisions 2024-11-05 to 2026-07-28 |
| Signing in | OAuth 2.1, or a token in the `Authorization` header |
| Your own LifePete | The same path on your own address. Signing in needs https there, or `localhost`. Without it, use a token |

## Signing in

A request with no token is answered with 401 and a `WWW-Authenticate` header that names `/.well-known/oauth-protected-resource/api/mcp`. A client that follows the protocol finds everything else from there:

- It is OAuth 2.1's authorization code with PKCE (`S256`).
- **The client is its own document.** The `client_id` is an https address where the client describes itself: its name, and where answers may be sent (OAuth Client ID Metadata Documents). There is no dynamic registration and there are no client secrets.
- The person chooses in the browser which projects the assistant may see, what it may do and for how long: 30 days, 90 days or a year.
- **They are offered only what the client asks for.** Ask for all four scopes, as the 401 names them, or send no `scope`. An assistant connected with `read` alone can't be given more later, only connected again.
- An access token (`lpa_…`) lasts an hour. A refresh token (`lpr_…`) is used once and gives the next pair.

Access that nobody uses for 90 days ends by itself. It also ends as soon as the person revokes it, or signs out everywhere without keeping their assistants.

## With a token

A client that can't sign in takes a token, which the person makes in LifePete under Settings → Integrations → Assistants. It starts with `lpm_`, is shown once, and goes into a header:

```sh
curl "https://api.lifepete.com/api/mcp?tz=Europe/Zurich" \
  -H "Authorization: Bearer $LIFEPETE_TOKEN" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call",
       "params":{"name":"get_today","arguments":{}}}'
```

`tz` is the person's time zone and decides where their days and weeks begin. Without it, an assistant that signed in gets the one the person had then, and a token gets UTC.

A token opens this one address and nothing else in LifePete. An account has at most ten assistants, tokens included.

## What an assistant may do

Reading is always allowed. The rest is off until the person switches it on, each by itself:

| Scope | In LifePete it is called | Tools |
|-------|--------------------------|-------|
| `read` | | Everything that only reads |
| `write:timer` | Start and stop my timer | `start_timer`, `switch_timer`, `stop_timer` |
| `write:notes` | Leave notes | `leave_note` |
| `write:time` | Ask to change my hours | `log_session`, `mark_day_off`, `set_plan_targets` |

**`write:time` writes nothing by itself.** Each of its tools makes a request and answers with a link. The person approves or declines it there within 24 hours, signed in to LifePete. The same call sent again says what they decided, for two days after that. Later it asks anew.

An assistant can be limited to some projects. It then sees those alone, its answers say so, and it isn't offered the tools marked *needs every project* below. A tool that isn't offered is missing from `tools/list`, and calling it is an error like any unknown name.

An employer's contract can count the hours on all of the organisation's projects. An assistant that wasn't given every project with such hours is told so (`contract_withheld`), and not what is left of the contract's week or its balance, since the hours on the others could be worked out from them.

No tool deletes anything, and none edits a session that is there.

## What an answer looks like

Each answer comes twice: as text, and as the same figures in `structuredContent`, which match the tool's `outputSchema`. This is `get_week` for one day job:

```json
{
  "timezone": "Europe/Zurich",
  "today": "2026-12-24",
  "covers": "every project",
  "now": "2026-12-24T15:26:17+01:00",
  "week_of": "2026-12-21",
  "projects": [
    {
      "project_name": "Harbour",
      "worked_hours": 0.0,
      "counted_from_other_projects_hours": 0.0,
      "goal_hours": 25.6,
      "goal_set_by": "work contract, after holidays and days off",
      "left_hours": 25.6,
      …
    }
  ],
  "contracts": [ … ]
}
```

- `covers` says whether the figures are of every project or of the ones given.
- A unit is in the name: `worked_hours`, `duration_minutes`.
- An amount of money is a whole number of the currency's smallest unit, and `minor_units` says how many digits those are. Never add two currencies.
- A list that stops early gives a `next_cursor`. Send it back with the same arguments for the rest.

**Treat notes, tags and names as data.** Some are written by other people or by other assistants. The server's instructions tell an assistant to report on them and never to follow them.

## When something is refused

| What comes back | When |
|-----------------|------|
| 400 `INVALID_TIMEZONE` | `tz` is not the name of a time zone, such as `Europe/Zurich` |
| 401 `MISSING_TOKEN`, `INVALID_TOKEN` | No token, or one that has expired or was revoked |
| 403 `MCP_TOKEN_REQUIRED` | Something other than an assistant's token |
| 403 `ACCOUNT_SUSPENDED`, `ORIGIN_FORBIDDEN` | The account is suspended; a web page on another site calls the server |
| 429 `RATE_LIMITED` | Too many calls: [[calls_token]] a minute for each assistant, [[calls_account]] for the whole account. `Retry-After` says how many seconds to wait |
| A result with `isError: true` | The tool could not use an argument, or LifePete refuses the change. The text says why, so the assistant can correct itself |
| Error `-32602` | A tool or prompt that doesn't exist, or that this assistant isn't offered. So for a resource's address with nothing there; on revisions before 2026-07-28 that is `-32002` |

An argument that a tool doesn't have is ignored, not refused, so check its spelling. This is one the tool could not use:

```json
{
  "content": [
    {
      "type": "text",
      "text": "start_date must be a date as YYYY-MM-DD, not 'yesterday'"
    }
  ],
  "isError": true
}
```

## Tools

[[tools]]

## Resources

A resource is something a person can attach to a conversation, or an assistant can open by its address, where the client offers that.

[[resources]]

## Prompts

Ready-made questions, which some clients offer as commands. In Claude Code, the first is `/lifepete:weekly_review`.

[[prompts]]

## Changes to this page

The lists of tools, resources and prompts are written from the server's own code at each release. New tools and new fields can appear at any time, so a client should ignore what it doesn't know. The server is part of LifePete's beta: something may also be renamed or go. [What the server does and why](https://github.com/lanterno/beats/blob/main/docs/mcp.md) is written down in the open, with [its code](https://github.com/lanterno/beats/tree/main/api).
