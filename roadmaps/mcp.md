# The MCP server, version 2

The first cut shipped on 2026-12-15 ([docs/mcp.md](../docs/mcp.md)). It
offers Pete's eight reads to an assistant the person already uses, over a
token they paste in. This file plans the second version. It starts with what
a review of the first cut found, then the features worth adding, then
security, which every feature below depends on. Nothing here is started.
OAuth and writes were planned here before (as `roadmaps/pete.md`) and are
kept below, refined.

## What not to redo

- Pete still calls his tools in process, never through the server (decision 1
  in docs/mcp.md). Nothing below changes that.
- A tool is added once, to the registry (`coach/tools.py`), with the doors
  that offer it. A tool offered to Pete is not thereby offered to outside
  assistants: give it the `pete` door only until its scope exists.
- The token stays the only key to `/api/mcp`. OAuth adds a second way to
  obtain one, not a second kind of credential at the route.
- Decision 3 holds unless the owner reopens it: no biometrics, calendar or
  coach memory, and no organisation's record. Billing is excluded today; it
  comes back below only behind a scope of its own.

## Review of the first cut, 2026-12-15

What holds up: the wall (a token reaches one path and that path takes nothing
else), the hash-only storage, revocation that takes effect on the next call,
erasure (the sweep in `infrastructure/erasure.py` takes every collection keyed
on `user_id`, `mcp_tokens` included), the stateless transport, and one
registry for both doors. These problems were found, roughly worst first:

1. **A stolen session can mint a token that outlives it.** Making a token
   needs only a session (`routers/mcp_tokens.py`), and the token never
   expires. Anyone who has a session for a few minutes, through a script
   injected into the SPA or a laptop left open, can leave with a credential
   that keeps working after the session ends, and that shows in the list
   only as a name they chose themselves.
2. **The account-takeover response leaves tokens standing.** The operator's
   `account.sign_out_everywhere` ends sessions and leaves devices alone, as
   its docstring says, and assistant tokens are left alone too. The back office
   can neither see an account's tokens nor revoke them.
3. **Text written by other people reaches the assistant unmarked.** An
   organisation's project names, and the notes on entries an admin entered
   for a member (`Beat.entered_by`), are printed by `get_beats`,
   `search_beats` and `get_week` exactly like the person's own words. That is
   the path a prompt injection would take (*Security*, below).
4. **Error text leaks.** `get_productivity_score` returns
   `f"Could not compute score: {exc}"`, the exception's own text, to an
   assistant outside LifePete. The `ValueError` branch in `mcp_server.py`
   repeats any `ValueError` to the assistant, and pydantic's
   `ValidationError` is one, so a model that fails to validate deep inside a
   tool would be shown as well.
5. **Each call reads the whole history.** `get_beats` and `search_beats` load
   every finished beat the account has (`list_all_completed`) and filter in
   Python. That is affordable for Pete's few calls a turn. At 120 calls a
   minute per token, with ten tokens, it is a lot of reads one account can
   cause.
6. **`get_beats` drops sessions without saying so.** It lists the 50 oldest
   sessions in the range and then a total for all of them, so a question about
   a busy month is answered from its first week or two. Its description also
   promises tags, which it never prints.
7. **The limits are per instance and per token.** slowapi counts in each
   instance's memory (a decision recorded beside the limiter), so the real
   ceiling is 120 × tokens × instances. Nothing limits an account as a whole.
8. **No `Origin` check.** The specification says a Streamable HTTP server
   MUST validate `Origin`. docs/mcp.md explains why a public server that reads
   only a bearer token is not exposed to DNS rebinding, and that reasoning
   holds. Still, refusing any request that carries a browser `Origin` not on
   a list costs one line and removes the question.
9. **`website_url` is hard-coded** to `https://lifepete.com`, which is wrong
   on a self-hosted instance.
10. **The person cannot see what was read.** A token records the day it was
    last used, and nothing about which calls were made.
11. **Results are prose only.** An agent that wants a number has to parse it
    out of a sentence.

Items 4, 6 and 9 are small fixes, worth making before anything else
(*Work*, step 1).

## Features

### For agents, not only for chat

The first cut answers chat questions well. Agents (Claude Code, scheduled
jobs, other people's automations) want figures they can compute with, and a
way to find things without guessing.

- **Structured results.** Give each tool an `outputSchema` and return
  `structuredContent` beside the text: the week as numbers (worked, goal,
  left, balance, in hours and minutes), sessions as records with ISO
  instants. The text stays for chat clients, and the numbers come from the
  same pass, so the two cannot disagree. This is the most valuable change in
  this file.
- **Paging.** `get_beats` and `search_beats` take a cursor and say when more
  remains, and the query moves into Mongo (review items 5 and 6).
- **Argument completion.** `completion/complete` offers the person's project
  names for every `project_name` argument (the SDK has `on_completion`), so a
  misspelt name is no longer "No projects found."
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
- **Cache hints.** Protocol 2026-07-28 lets a result carry `ttlMs` (the SDK's
  `caching.py`). Use it for `tools/list` and `get_projects`, which change
  rarely, and never for `get_today`.

### More to read, under the first cut's rules

Each of these is a read over the person's own data, already computed for a
page in the app, and inside decision 3:

- **`get_vacation`**: this year's entitlement, taken, planned and left, with
  the carry-over (`domain/vacation.py`, the `/vacation` route's figures). "How
  many days off do I have left?" is the obvious question to ask an
  assistant, and the first cut cannot answer it.
- **`get_ledger`**: N weeks of one project, with each week's goal, hours,
  close and move, as the project page shows them.
- **`get_holidays`**: the public holidays under a day job's contract, with
  the contract's own additions and removals (`contract_holidays`).
- **`get_plan`**: this week's plan, its per-project targets against the hours.
- **`get_brief`**: Pete's brief for a day, when one was written. Reading it
  costs nothing, since it is already stored.
- **`get_focus`**: the daemon's flow windows and focus scores for a day or a
  week. These are behaviour on the person's machine, not biometrics, so
  decision 3 allows them, but they are personal, so say so in PRIVACY.md.
- **An organisation member's own status**: whether a month's timesheet is
  submitted, approved or sent back, and the state of their absence requests.
  This is their own view, never the organisation's record.
- **Billing, behind its own scope**: the month report and budgets ("how much
  of Acme's budget is left?"). The scope is off by default and has its own
  sentence in PRIVACY.md.

### Writes

Kept from the earlier plan, with the confirmation designed:

- **First writes**: start, stop and switch the timer. Then log a past
  session from picks (a project, a start, an end), mark a day off, set a
  week's plan targets. Each is a structured choice, never free text (the rule
  beside the beat models in `api/src/beats/api/schemas.py`). Whether an
  assistant may write a note at all is a decision to make before any tool
  that writes one.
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
  confirmation, since they are undone in one click. Anything else waits.

### Agents' own time

The premise of this work is that more of the work is now done by agents.
That raises questions about time tracking that no other tracker answers yet:

- **The timer follows Claude Code.** A project already carries auto-start
  paths. A tool `resolve_project(path)` maps a working directory to its
  project, and a short recipe in Settings sets Claude Code hooks: start the
  timer on that project when a session starts in the repository, and stop it
  when the session ends. This needs the timer writes, and nothing else new.
- **Agent time is not your time.** When an agent works for an hour while the
  person is in a meeting or asleep, is that an hour of work? For a
  freelancer billing by the hour it may be billable. For a day job's balance
  it almost certainly is not. In an organisation it must not appear in a
  member's working-time record, which the compliance warnings read as the
  hours a person worked. Proposal: a structured `source` on a beat (`person`
  or `agent`), written by the MCP door for any session an agent starts.
  Agent sessions are shown, then counted or not per project kind, by a rule
  the owner decides. This is an owner decision before it is a feature.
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
- **A stolen session minting a lasting credential** (review item 1).
- **The assistant itself**: a client the person trusted that behaves badly,
  or a provider's breach. Everything it reads has left LifePete
  (PRIVACY.md, *Outside assistants*).
- **Prompt injection through LifePete's own data.** An assistant that reads
  text written by someone else, and that also has tools that send things out
  (email, the web, a shell), can be steered by that text. LifePete holds
  little text from anyone but the person: an organisation's project names and
  admin-entered entries' notes are the cases (review item 3). Writes raise
  the stakes, because then injected text can also cause changes.
- **A confused deputy at the organisation level**: one key shared through an
  organisation's connector, so every member reads one person's hours. This
  is documented against in the first cut and fixed by OAuth.
- **Cost and availability**: an agent in a loop, or many tokens on one
  account, reading the whole history on every call (review items 5 and 7).

### Controls to add

Each is tied to the feature that needs it. None is optional for that feature.

**Tokens**

- **Proof to mint.** Making a token takes a fresh passkey assertion, or a
  fresh single sign-on for an account without a passkey, not only a live
  session. This closes review item 1. An assertion ceremony behind a session
  would be new: `/credentials/start` and `/verify` register a passkey and do
  not assert one.
- **Expiry.** Choose 30 days, 90 days or a year when making a token, with 90
  as the default and "never" not offered. Revoke any token unused for 90 days
  automatically. Show the expiry date in the list.
- **Revoked with everything else.** A person's own "sign out everywhere"
  (when it exists outside the back office), the operator's command and an
  account suspension end tokens too, or the decision not to is written into
  docs/mcp.md. The back office shows an account's token count and last-used
  dates, which are metadata, and gains `mcp.revoke_all` through the one
  command path it has.
- **Recognisable when leaked.** Add a checksum to the token format (`lpm_`,
  the random part, then a short CRC), so a scanner can tell a real token from
  a lookalike without asking LifePete. Then join GitHub's secret-scanning
  partner programme, so a token pushed to a public repository is reported and
  revoked. The prefix is already in place for this.
- **No notification by email.** The API sends no email, by decision 11 in
  docs/organisations.md. A new token is instead shown on the next sign-in,
  where the surfaces already put reminders.

**Scopes and reach**

- **Scopes on the token**, chosen when it is made and checked on the server:
  `read`, `read:billing`, `write:timer`, `write:time`. Each tool in the
  registry declares the scope it needs, and `tools/list` shows only the tools
  the token's scopes reach, as it now shows only the tools for the `mcp`
  door.
- **Projects on the token**, optionally: "this assistant sees only Acme",
  for a freelancer who lets a client's agent read the hours on that client's
  work. This is the same filter as `active_projects`, applied before any tool
  runs.
- **Tested as a wall**, in the way the organisations wall is tested: plant a
  sentinel in a billing field and a project outside the token's list, then
  call every tool with a `read`-only, single-project token and assert the
  sentinel appears in no byte returned.

**What the assistant is given**

- **Mark text from others.** An entry an admin entered says so ("entered by
  your organisation"). Notes and project names are printed as quoted values,
  never as sentences in the tool's own voice. The server's instructions say
  that notes and names are the person's data and never instructions. This does
  not stop an injection, but it removes the easy one.
- **Never put stored text into tool descriptions or prompts.** Descriptions
  stay static, so a project name can never become part of what the model
  reads as the server's own words.
- **One internal-error message.** Argument errors become an exception type of
  their own, and every other failure answers "could not answer that just
  now" (review item 4).
- **Bounded answers.** A cap on the rows and bytes of any result, with a
  cursor beyond it (review item 6).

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

**Load**

- Ranged queries in Mongo, not whole histories (review item 5).
- A per-account ceiling across all its tokens, beside the per-token one
  (review item 7). Whether the counts move to a shared store is the
  limiter's existing decision, which this one does not reopen.
- An `Origin` check that refuses browser origins not on the list (review
  item 8).

**Organisations**

- **The organisation's say.** A member's hours on an organisation's project
  are theirs, and the first cut includes them, as Pete reads them. An
  organisation may still have a rule against its project names and hours
  going to an AI provider. A per-organisation setting, "members' assistants
  may read our projects", on by default, lets an admin turn that off. Tools
  then leave those projects out for every member, and the member's Settings
  says why. This is an owner decision.

**Privacy**

- Every new scope and every new read has its sentence in PRIVACY.md,
  *Outside assistants*, before it ships. A new stored field (a token's
  scopes, expiry, project list, `source` on a beat) goes into DATA.md.
- Call logs, if a per-token activity view is built, keep the tool name, the
  time and the token, never arguments or results: a search query is the
  person's words.

## Decisions for the owner

1. Agent time: a `source` on a beat, and how agent hours count for each
   project kind and in an organisation's record.
2. Whether an assistant may ever write a note (the no-free-text rule).
3. Whether "sign out everywhere" and suspension end assistant tokens.
4. The organisation's switch, and its default.
5. Billing behind a scope: whether to offer it at all.

## Work

1. **Fixes from the review**: one internal-error message and a narrow
   argument-error type (item 4); `get_beats` pages or says what it left out,
   and prints tags or stops promising them (item 6); `website_url` from
   settings (item 9).
2. **Hardening the token**: proof to mint, expiry, the back office's view and
   revoke-all, the checksum; then the secret-scanning registration.
3. **Structured results and paging**, with ranged queries and the
   per-account ceiling.
4. **The new reads** (`get_vacation` first), completion, resources and
   prompts.
5. **Scopes, the project list and the wall test**, before any write or
   billing read.
6. **Writes**: the timer first, confirmed out of band, idempotent, audited.
   Then the Claude Code hooks recipe.
7. **OAuth 2.1**, then the listings.
8. **After the owner's decisions**: agent time, the organisation's switch,
   billing reads, inline views, `beatsd mcp`.
