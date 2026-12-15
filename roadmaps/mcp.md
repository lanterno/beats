# The MCP server, version 2

The first cut shipped on 2026-12-15 ([docs/mcp.md](../docs/mcp.md)). It
offers Pete's reads to an assistant the person already uses, over a token
they paste in. This file plans the second version. It starts with what a
review of the first cut found, then the features worth adding, then security,
which every feature below depends on. Built so far are the fixes, the token's
hardening, structured results with paging, and the new reads but for Pete's
brief and billing (*Work*, steps 1 to 4); the other features are not started.
OAuth and writes were planned here before (as `roadmaps/pete.md`) and are
kept below, refined. The owner settled every question the first draft raised on
2026-12-15, and the plan follows them.

## What not to redo

- Pete still calls his tools in process, never through the server (decision 1
  in docs/mcp.md). Nothing below changes that.
- A tool is added once, to the registry (`coach/tools.py`), with the doors
  that offer it. A tool offered to Pete is not thereby offered to outside
  assistants: give it the `pete` door only until its scope exists.
- The token stays the only key to `/api/mcp`. OAuth adds a second way to
  obtain one, not a second kind of credential at the route.
- Decision 3 in docs/mcp.md still holds for biometrics, calendar, coach
  memory and an organisation's record. Billing is no longer excluded
  (decision 5 below).

## Decided by the owner, 2026-12-15

1. **The assistant never starts or stops the timer by itself.** Many people
   run Claude Code on several projects at once, so a session starting or
   ending says nothing about what the person is working on. The assistant
   starts and stops the timer when the person tells it to, each time or as a
   standing instruction that suits how they work ("start Acme's timer when I
   open that repository, stop it when I say I'm done"). LifePete does not
   track agents. The agent and its person set their own rules for when the
   timer starts and stops, and LifePete records the timer they run, as it
   records one started by hand.
2. **Assistants write notes, for agents to read later as well as people.** A
   note says what was done, where it stands and what comes next, in a shape a
   later agent can pick up. The no-free-text rule is about what the person
   types into LifePete, and it stands: the app still offers no note box.
3. *Sign out everywhere includes assistants: built 2026-12-15 (decision 9 in
   docs/mcp.md).*
4. **An organisation cannot keep its projects from assistants.** A project on
   which a member works belongs to the organisation and the member equally,
   so the member has a say, and the member decides what their own assistant
   reads.
5. **Billing goes to assistants**, as a read under the same rules as the
   rest: the figures billing has now (docs/billing.md) and invoices once they
   are built (roadmaps/billing.md).

## Review of the first cut, 2026-12-15

What holds up: the wall (a token reaches one path and that path takes nothing
else), the hash-only storage, revocation that takes effect on the next call,
erasure (the sweep in `infrastructure/erasure.py` takes every collection keyed
on `user_id`, `mcp_tokens` included), the stateless transport, and one
registry for both doors. These problems were found, roughly worst first:

1. *A stolen session could mint a token that outlived it: fixed 2026-12-15
   (docs/mcp.md, The token).*
2. *The account-takeover response left tokens standing: fixed 2026-12-15
   (docs/account-controls.md).*
3. *Text written by other people reached the assistant unmarked: fixed
   2026-12-15 (docs/mcp.md, Text somebody wrote).* Once assistants write
   notes (decision 2), an assistant's words join them.
4. *Error text leaked to the assistant: fixed 2026-12-15 (docs/mcp.md).*
5. *Each call read the whole history: fixed 2026-12-15 (docs/mcp.md, Lists
   and pages).*
6. *`get_beats` could not page: fixed 2026-12-15 (docs/mcp.md, Lists and
   pages).*
7. *Nothing limited an account as a whole: fixed 2026-12-15 (docs/mcp.md,
   The server).*
8. *No `Origin` check: fixed 2026-12-15 (docs/mcp.md, The server).*
9. *`website_url` was hard-coded to lifepete.com: fixed 2026-12-15.*
10. **The person cannot see what was read.** A token records the day it was
    last used, and nothing about which calls were made.
11. *Results were prose only: fixed 2026-12-15 (docs/mcp.md, Two forms of one
    answer).*

## Features

### For agents, not only for chat

Agents (Claude Code, scheduled jobs, other people's automations) already get
figures they can compute with (docs/mcp.md, Two forms of one answer). Argument
completion is not planned: no Claude client asks for it.

- **Resources.** Expose what already exists as resources the person can
  attach to a conversation: `lifepete://timesheet/{project}/{month}` (the
  CSV `/timesheet.csv` already writes), `lifepete://ledger/{project}` (N
  weeks), `lifepete://week/current`. A tool's answer can link to them
  (`ResourceLink`) and does not have to inline the whole month.
- **Prompts.** Ready-made conversations that clients show as slash commands:
  *weekly review* (the week against each goal, what moved the balance),
  *stand-up* (yesterday's and today's sessions, per project), *contract
  check* (am I on track this week, and what does Sunday need), *month end*
  (the timesheet, read back before it is submitted). Each is a fixed
  template over the tools. None takes free text.

### More to read, under the first cut's rules

The reads of vacation, days off, past weeks, the week's plan, focus and a
member's own approvals are built (docs/mcp.md, What it reads). What is left:

- **`get_brief`**, Pete's stored brief for a day: **waits for the owner.** It
  was listed here as inside decision 3 of docs/mcp.md, and it is not. A brief
  is written from a prompt that holds the day's calendar events, last night's
  biometrics and coach memory, and `BRIEF_PROMPT` asks for a meeting and a
  line on recovery by name, so its text repeats what decision 3 keeps from
  assistants, for every past day asked about. A calendar title can also be a
  stranger's words, from an invitation. The question is whether the exception
  is worth it; and if it is, whether a token made before it, under a
  PRIVACY.md that promised none of this, may read a brief too.
- **Billing** (decision 5): the month report and budgets ("how much of Acme's
  budget is left?"), and invoices once they exist. It is a read like the
  others, with its own sentence in PRIVACY.md.

### Writes

Kept from the earlier plan, with the confirmation designed:

- **First writes**: start, stop and switch the timer, when the person asks
  (decision 1). Then notes (below), then log a past session from picks (a
  project, a start, an end), mark a day off, set a week's plan targets. Apart
  from a note, each is a structured choice.
- **Marked** `readOnlyHint: false`, with `destructiveHint` on anything that
  removes. No deletes in version 2.
- **Every refusal the HTTP route gives is kept**: the approved month's lock,
  an organisation's fields, a contract an employer manages, a running timer.
  A write tool calls the same service the route calls, never a repository
  directly.
- **Confirmed on LifePete, not in the client** (*Security*). A client may or
  may not ask the person before a call runs. The server can ask itself, with
  a URL elicitation: the call answers that it needs confirmation at a link on
  lifepete.com, the person approves there while signed in, and the call is
  made again. Check which clients support URL elicitation before relying on
  it. Where one does not, the timer's start and stop can go without
  confirmation, since they are undone in one click, and so can a note, which
  changes no figure and overwrites nothing. Anything else waits.

### Notes that agents read

Decision 2 makes notes something new: a record one agent leaves for the
next, and for the person. Claude Code finishes an afternoon on a repository
and says what it did. Tomorrow's session, in another tool perhaps, reads
that first and carries on.

- **Kept apart from the person's own note.** An assistant's note is stored
  beside a session's note, never over it, with the assistant that wrote it
  (the token's name) and when. The person's words and an assistant's are
  never mixed, on the timeline or in what a later agent reads.
- **A shape an agent can read back**: a summary, and optionally a status
  (done, in progress, blocked), the next step, and references (a commit, a
  pull request, a file path). These are text fields with length caps. The
  shape is what makes the notes useful to the next agent and not only a log.
- **On a session or on a project.** A note on a session says what that
  stretch of time was. A note on a project, not tied to any session, says
  where the work stands, and is what an agent reads first.
- **Read back** through `get_beats` and `search_beats`, which print the
  author, and through a new `get_notes(project, since)`, newest first, which
  is how an agent starting work catches up.
- **Exported and erased** with everything else of the account, and listed in
  DATA.md. A note on an organisation's project is the member's and stays out
  of the organisation's record, as the person's own note on an absence does.

### Working with agents

More of the work is now done alongside agents. LifePete tracks the person,
never the agent, and gives the agent what it needs to work with them:

- **The timer on the person's word** (decision 1). Saying "start my timer"
  in a repository should be enough, so `resolve_project(path)` maps a working
  directory to its project through the auto-start paths a project already
  carries. Nothing starts because a session did. The person who wants a
  routine writes it into their own instructions to their assistant, and
  Settings can show an example.
- **Don't interrupt me.** `get_focus_now`: whether the person is in a flow
  window right now, from the daemon's latest signal. An agent that wants to
  ask a question can wait until the person comes up for air. It is a small
  read that makes LifePete useful to agents and not only about them.

### Inline views

MCP Apps (`io.modelcontextprotocol/ui`, in the SDK as `mcp.server.apps`)
lets a tool point to an HTML view that the client draws in a sandboxed frame.
The week's bars, the day ring and a ledger chart could appear in the
conversation, drawn in the app's own two hours of sky. Every such tool still
returns its text, for clients that draw nothing. Check client support first,
and keep the views static: no script that calls the API from inside the
frame.

### Reaching more people

- **OAuth 2.1.** This is what lets an organisation offer LifePete to every
  member: an API-key connector added for a whole organisation gives every
  member one person's key, while with OAuth each member signs in as
  themselves. It also means no token to copy. LifePete becomes its own
  authorization server (authorization code with PKCE, a consent page in the
  SPA, protected-resource metadata on the 401). The SDK's
  `mcp.server.auth` has the protocol's half. Claude can bring its own client
  (CIMD), register one (DCR) or use one the server issues, and CIMD alone may
  be enough. Check the clients' documentation again before choosing. Tokens
  minted this way appear in the same Settings list and are revoked the same
  way.
- **Listings.** Publish a `server.json` to the MCP Registry. Apply to
  Anthropic's connectors directory once OAuth exists, after checking its
  current requirements.
- **A local server in the daemon.** `beatsd mcp` over stdio would serve the
  flow score and the current repository's project from the person's own
  machine, for Claude Code on that machine, with nothing sent anywhere. This
  fits the daemon's local-first design, and it is the safest home for
  `get_focus_now`.

## Security

### What is protected, and from whom

The asset is one person's working life: where they were and when, for whom,
what their notes say, how their balance stands with an employer, and, with
billing, what they earn. The ways it could be taken or misused:

- **A leaked token**: from a config file, a dotfiles repository, a shared
  screen, a client's logs. Pasted tokens leak; that is the main argument for
  OAuth.
- **The assistant itself**: a client the person trusted that behaves badly,
  or a provider's breach. Everything it reads has left LifePete
  (PRIVACY.md, *Outside assistants*).
- **Prompt injection through LifePete's own data.** An assistant that reads
  text written by someone else, and that also has tools that send things out
  (email, the web, a shell), can be steered by that text. LifePete holds
  little text from anyone but the person: an organisation's name, its project
  names, admin-entered entries' notes and the reason given with a decision are
  the cases. All are kept to their line and the entries are marked
  (docs/mcp.md, Text somebody wrote). Writes raise the stakes, because then
  injected text can also cause changes.
- **A confused deputy at the organisation level**: one key shared through an
  organisation's connector, so every member reads one person's hours. This
  is documented against in the first cut and fixed by OAuth.
- **Cost and availability**: an agent in a loop, or many tokens on one
  account. Reads are ranged and the account has a ceiling (docs/mcp.md);
  every new read has to stay bounded the same way.

### Controls to add

Each is tied to the feature that needs it. None is optional for that feature.

**Tokens**

The fresh sign-in to make one, the lifetimes, the sign-out and the checksum
are built (docs/mcp.md). What remains:

- **Reported when leaked.** Join GitHub's secret-scanning partner programme,
  so a token pushed to a public repository is reported and revoked. The
  format is ready for it: docs/mcp.md has the pattern and the checksum. The
  programme sends its reports to an endpoint of ours, which is not built.
- **No notification by email.** The API sends no email, by decision 11 in
  docs/organisations.md. A new token is instead shown on the next sign-in,
  where the surfaces already put reminders.

**Scopes and reach**

- **Scopes on the token**, chosen when it is made and checked on the server:
  `read`, `write:timer`, `write:notes`, `write:time`. Each tool in the
  registry declares the scope it needs, and `tools/list` shows only the tools
  the token's scopes reach, as it now shows only the tools for the `mcp`
  door. The list's cache hint then turns from `public` to `private`
  (`cache_hints` in `mcp_server.py`), since it is no longer the same for
  everyone.
- **Projects on the token**, optionally: "this assistant sees only Acme",
  for a freelancer who lets a client's agent read the hours on that client's
  work. This is the same filter as `active_projects`, applied before any tool
  runs.
- **Tested as a wall**, in the way the organisations wall is tested: plant a
  sentinel on a project outside the token's list, then call every tool with
  a `read`-only, single-project token, assert the sentinel appears in no
  byte returned, and assert every write tool is refused.

**What the assistant is given**

- **Notes can carry an injection forward.** An assistant steered by injected
  text could write a note that steers the next agent that reads it. A note is
  therefore always read back with its author, and quoted and capped as a
  session's note is now (`one_line` and `quoted` in `coach/reads/base.py`).
  The server's instructions already call notes records and never
  instructions; they have to name an assistant's notes too. The person can
  see and delete every assistant's note on their timeline.
- **Never put stored text into prompts or resource descriptions**, as none is
  in a tool's: a project name must never become part of what the model reads
  as the server's own words.

**Writes**

- **Confirmed out of band** on lifepete.com, as under *Writes*: injected
  text can make an assistant ask, but only the signed-in person can approve.
- **Idempotent.** Each write takes a key, so that a client retrying after a
  timeout does not start two timers. The HTTP routes' idempotency middleware
  does not see inside a JSON-RPC body, so this is the write tools' own job.
- **Audited.** A write records "by assistant *name*" where an admin's
  records `entered_by`, so the person's timeline and an organisation's record
  both show it.

**OAuth**

- PKCE with S256 only, and redirect URIs matched exactly.
- Access tokens bound to `/api/mcp` as their audience (RFC 8707 resource
  indicators), short-lived and stored hashed. Refresh tokens rotate, and the
  reuse of an old one revokes the whole grant.
- No token passthrough: a token LifePete minted for an assistant is never
  sent on to another service, and no token from another service is accepted.
- The consent page names the client and the domain its metadata came from,
  which matters with CIMD, where any site can describe itself as any client.
  Registration (DCR, if it is offered) is rate-limited like sign-up.

**Organisations**

- **No switch for the organisation** (decision 4). A member's assistant
  reads their own hours on an organisation's project, as Pete does, and the
  member can limit it with the token's project list. docs/organisations.md
  should say so, so that an organisation knows before it invites anyone.

**Privacy**

- Every new scope and every new read has its sentence in PRIVACY.md,
  *Outside assistants*, before it ships. A new stored field (a token's
  scopes, project list, `source` on a beat) goes into DATA.md.
- Call logs, if a per-token activity view is built, keep the tool name, the
  time and the token, never arguments or results: a search query is the
  person's words.

## Work

1. *Fixes from the review, done 2026-12-15.*
2. *Hardening the token, done 2026-12-15 (docs/mcp.md).* What it leaves:
   - **The GitHub secret-scanning partner registration.** It needs the owner,
     who applies to GitHub with the token's pattern; then the endpoint that
     takes its reports and revokes what they name.
   - **The notice of a new token** at the next sign-in (*Tokens*, above).
3. *Structured results and paging, with ranged queries and the per-account
   ceiling, done 2026-12-15 (docs/mcp.md).*
4. **Resources and prompts.** The new reads are done, 2026-12-15
   (docs/mcp.md). What they leave:
   - **`get_brief`**, which the owner has to decide (*More to read*, above).
   - **Two averages of one day's flow.** Pete's context leaves distractions
     out (`summarize_flow` in `domain/flow.py`), while the Insights page and
     `get_focus` count them as 0 (`flow_figures`), so Pete can name another
     figure than the page for the same day. Pick one.
   - **Flow windows are selected by comparing times as text.**
     `MongoFlowWindowRepository.list_by_range` compares ISO strings, so a
     `start` or `end` with an offset other than UTC, which
     `GET /api/signals/flow-windows` and its `/summary` accept, selects the
     wrong windows. Turn both into UTC first.
5. **Scopes, the project list and the wall test**, before any write.
6. **Writes**: the timer first, on the person's word, with
   `resolve_project`; then assistants' notes and `get_notes`; each
   idempotent and audited, confirmed out of band where it changes figures.
7. **OAuth 2.1**, then the listings.
8. **Billing reads**, then invoices when roadmaps/billing.md builds them.
9. **Later**: inline views and `beatsd mcp`.
