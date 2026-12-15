# The MCP server, version 2

The first cut shipped on 2026-12-15 ([docs/mcp.md](../docs/mcp.md)). It offers
Pete's reads to an assistant the person already uses, over a token they paste
in. This file plans the second version. It starts with what a review of the
first cut found, then the features worth adding, then security, which every
feature below depends on. Built so far are the fixes, the token's hardening,
structured results with paging, the new reads (billing included, Pete's brief
not), resources and prompts, a token limited to some projects, the timer, with
the scopes a token is given, the notes assistants leave, the changes to figures
that the person approves, and connecting by signing in (*Work*, steps 1 to 8);
the other features are not started. The listings wait on the owner (*Listings*,
below). The owner settled every question the first draft raised on 2026-12-15,
and the plan follows them.

## What not to redo

- Pete still calls his tools in process, never through the server (decision 1
  in docs/mcp.md). Nothing below changes that.
- A tool is added once, to the registry (`coach/tools.py`), with the doors
  that offer it and the scope a token needs for it. A tool that changes
  something is never on Pete's door (decision 46 in docs/mcp.md).
- An assistant's token stays the only key to `/api/mcp`, pasted or signed in
  for, and both are one kind of row (decision 86 in docs/mcp.md).
- Decision 3 in docs/mcp.md still holds for biometrics, calendar, coach
  memory and an organisation's record. Billing is an assistant's to read and
  never Pete's (decisions 100 and 101 there).

## Decided by the owner, 2026-12-15

1. *The assistant never starts or stops the timer by itself: built 2026-12-15
   (decision 44 in docs/mcp.md).*
2. *Assistants write notes, for agents to read later as well as people: built
   2026-12-15 (decision 56 in docs/mcp.md).*
3. *Sign out everywhere includes assistants: built 2026-12-15 (decision 9 in
   docs/mcp.md).*
4. *An organisation cannot keep its projects from assistants: built
   2026-12-15 (decision 37 in docs/organisations.md).*
5. **Billing goes to assistants**, as a read under the same rules as the
   rest. *The figures billing has now: built 2026-12-15 (decision 100 in
   docs/mcp.md).* Invoices follow once they are built (roadmaps/billing.md).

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
   2026-12-15 (docs/mcp.md, Text somebody wrote).*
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
    last used, and nothing about which reads were made. What an assistant
    changed is listed in Settings (docs/mcp.md, The record).
11. *Results were prose only: fixed 2026-12-15 (docs/mcp.md, Two forms of one
    answer).*

## Features

### For agents, not only for chat

*Figures an agent can compute with, resources and prompts: built 2026-12-15
(docs/mcp.md).* Two small things are left:

- **A tool's answer does not link to a resource.** `get_ledger` could point at
  the month's timesheet (`ResourceLink`) without inlining it.
- **Claude Code's `@` menu has to be looked at by hand, once.** Its
  documentation does not say whether a resource's title is shown. If only the
  address and the description are, one project's ledger cannot be told from
  another's, and the title has to go into `name` too (`Listed` in
  `coach/resources.py`).

### More to read, under the first cut's rules

The reads of vacation, days off, past weeks, the week's plan, focus, a
member's own approvals, and billing's month and budgets are built (docs/mcp.md,
What it reads). What is left:

- **`get_brief`**, Pete's stored brief for a day: **waits for the owner.** It
  was listed here as inside decision 3 of docs/mcp.md, and it is not. A brief
  is written from a prompt that holds the day's calendar events, last night's
  biometrics and coach memory, and `BRIEF_PROMPT` asks for a meeting and a
  line on recovery by name, so its text repeats what decision 3 keeps from
  assistants, for every past day asked about. A calendar title can also be a
  stranger's words, from an invitation. The question is whether the exception
  is worth it; and if it is, whether a token made before it, under a
  PRIVACY.md that promised none of this, may read a brief too.
- **Invoices** (decision 5), once [billing.md](billing.md) has built them: a
  read like the others, with its own sentence in PRIVACY.md, and never Pete's.

### Writes

*Starting, switching and stopping the timer, leaving a note, and asking for a
past session, a day off or a week's plan: built 2026-12-15 (docs/mcp.md, What
it changes).* The last three were to wait on clients that can open a link the
server sends. They wait on none: the person approves on LifePete either way,
and a link given in words leads to the same page (decision 69 in docs/mcp.md).

No other write is planned, and none that deletes belongs in version 2. One
added later keeps to what those have: what it must bring is under *Security*.

### Notes that agents read

*Built 2026-12-15 (docs/mcp.md, Notes for the next assistant).*

### Working with agents

More of the work is now done alongside agents. LifePete tracks the person,
never the agent, and gives the agent what it needs to work with them. *The
timer on the person's word, and `resolve_project` to find the project of a
directory: built 2026-12-15 (docs/mcp.md, When the timer runs).* What is left:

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

- *OAuth 2.1: built 2026-12-15 (docs/mcp.md, Signing in).*
- **Listings**, in the MCP Registry and in Anthropic's directory. `server.json`
  is written; the rest is the owner's (*Listings*, below).
- **A local server in the daemon.** `beatsd mcp` over stdio would serve the
  flow score and the current repository's project from the person's own
  machine, for Claude Code on that machine, with nothing sent anywhere. This
  fits the daemon's local-first design, and it is the safest home for
  `get_focus_now`.

## Listings

Both are done by the owner, from accounts of theirs, and both only once signing
in is live: `https://api.lifepete.com/.well-known/oauth-protected-resource/api/mcp`
answers 200. Requirements checked on 2026-12-15.

### The MCP Registry

`server.json`, at the root of the repository, is valid against the registry's
schema of 2025-12-11. It is named `io.github.lanterno/lifepete`, because a name
under a GitHub account is proved by signing in to GitHub and by nothing else: no
DNS record, no file to serve and no key to keep. `com.lifepete/…` would need one
of those. Choose before publishing, since a published name is not changed later.

1. Install `mcp-publisher` (Homebrew, or the registry's releases on GitHub).
2. Prove the namespace: `mcp-publisher login github`, as `lanterno`.
3. Publish, from the root of the repository: `mcp-publisher publish`.

Each publication needs a version of its own and none can be edited. The version
is the API's (`api/pyproject.toml`). A change to the entry alone, while the API
is still 0.3.0, is published as `0.3.1-1`: later than `0.3.0`, and earlier than
the API's own `0.3.1`.

### Anthropic's directory

From the developer portal, [claude.ai/directory/manage](https://claude.ai/directory/manage),
*Submit new*, *MCP connector*. It takes a paid Claude plan; on Team or Enterprise
an owner submits. The listing is checked by a scan and appears as a *Community*
connector. A *Verified* review is Anthropic's to start.

1. **Test it first**: add `https://api.lifepete.com/api/mcp` to Claude as a
   custom connector, sign in, and call every tool once. The form asks for a
   confirmation that this was done.
2. **Fill in the form**:

   | It asks for | LifePete has |
   |-------------|--------------|
   | Server URL | Yes |
   | Name, one line (200 characters), description (2,000), categories (one to five), the listing's permanent short name | To write |
   | Privacy policy URL | Yes: [PRIVACY.md on GitHub](https://github.com/lanterno/beats/blob/main/PRIVACY.md), which the landing page links to. Not on lifepete.com itself |
   | Documentation URL | In part: [docs/mcp.md on GitHub](https://github.com/lanterno/beats/blob/main/docs/mcp.md#connecting-an-assistant) is public and has the steps, inside a design document. A short page for users is lacking |
   | Support contact | Yes: the address in `shared/brand.json`, and [SUPPORT.md](https://github.com/lanterno/beats/blob/main/.github/SUPPORT.md) |
   | Icon | Yes: `https://lifepete.com/apple-touch-icon.png` (180 px) and `https://lifepete.com/pwa-512.svg`. The form does not publish a size; a larger PNG would have to be rendered |
   | Company name and website, and a contact for the review | The website, yes; the name is the owner's to give |
   | Use cases, what a person needs first, whether it reads, writes or both | To write: a LifePete account; both |
   | How users sign in | OAuth, required. Claude brings its own client, so there is no client id or secret to enter |
   | Whose API it is, and whether it handles health data | Our own. Answer the second with care: a sick day is a day off's type, sent when the person asks for one to be marked |
   | Seven acknowledgements of policy | The owner's to read and give |

3. **Have an account ready for a reviewer**, with made-up projects and sessions,
   in case of a Verified review. LifePete has no password to hand over, so the
   reviewer signs up with a passkey of their own, and needs a backup to import
   that was made up for them: one taken from another account is refused (409
   `BACKUP_OF_ANOTHER_ACCOUNT`).

Two things the scan or a reviewer may stop at:

- The portal flags tools without hints. The seven that change something say
  `readOnlyHint: false` and `destructiveHint: false`, which is what they do; the
  directory's checklist words it as `destructiveHint: true` for a tool that
  modifies data.
- Descriptions that tell Claude how to behave are refused. Those of the seven say
  to use them only when the person asks, which is about the tool itself (decision
  44 in docs/mcp.md), and are the first to reword if it is read otherwise.

## Security

### What is protected, and from whom

The asset is one person's working life: where they were and when, for whom,
what their notes say, how their balance stands with an employer, and, with
billing, what they earn. The ways it could be taken or misused:

- **A leaked token**: from a config file, a dotfiles repository, a shared
  screen, a client's logs. Pasted tokens leak, which is why signing in comes
  first in Settings.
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
  injected text can also cause changes: to the timer, in a note the next agent
  reads, and in what the person is asked to approve.
- **A confused deputy at the organisation level**: one key shared through an
  organisation's connector, so every member reads one person's hours. A
  connector added by signing in does not have it; one added with a token still
  would, and Settings says so beside the token.
- **A client that is not what it says**: any site can call itself Claude, so the
  page names the site (docs/mcp.md, Who is asking).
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
  format is ready for it: docs/mcp.md has the pattern, for a pasted token and
  for what an assistant that signed in holds, and the checksum. The
  programme sends its reports to an endpoint of ours, which is not built.
- **No notification by email.** The API sends no email, by decision 11 in
  docs/organisations.md. A new assistant, by a token or by signing in, is
  instead shown on the next sign-in, where the surfaces already put reminders.

**Scopes and reach**

*Projects on the token, scopes on the token, and the wall test round both:
built 2026-12-15 (docs/mcp.md, The token; A token limited to some projects).*
What any further write has to bring:

- **A scope**, its own unless one there is covers it, added with the first tool
  that needs it and not before. A token made earlier does not gain it; the
  person makes another.
- **Every refusal the app's route gives.** A write tool calls the service the
  route calls, through `AssistantWriter` (`coach/writes/base.py`), never a
  repository directly, and is marked `destructiveHint` if it removes anything.
- **Its limited store in `coach/reach.py`**, as the others have, so that a
  write on a project outside the token's list is refused where it would be
  written, as one on a project that does not exist.
- **Its place in the wall test** (`test_api_mcp_reach.py`), which goes through
  every write tool in the registry and needs an argument to send for each.

**What the assistant is given**

*A note that could carry an injection to the next agent is read back with its
author, quoted and capped, as a record: built 2026-12-15 (docs/mcp.md, Text
somebody wrote).*

**Writes**

*Confirmation on LifePete, and a repeated request that is not asked twice:
built 2026-12-15 (docs/mcp.md, Changes the person approves).* A further write
keeps to the same:

- **Approved on LifePete if it changes figures**, as another kind of request
  (`ChangeAsked` in `domain/models_assistants.py`): injected text can make an
  assistant ask, but only the signed-in person can approve.
- **Idempotent.** The HTTP routes' idempotency middleware does not see inside a
  JSON-RPC body, so a call retried after a timeout is the write tool's own job.
- **Recorded** in the person's own record of what assistants changed
  (`assistant_changes`, docs/mcp.md, The record), under an action of its own.

**OAuth**

*PKCE, tokens bound to the server, rotation, and a page that names the client's
site: built 2026-12-15 (docs/mcp.md, Signing in).* What has to stay so: a token
LifePete gave an assistant is never sent on to another service, and no token
from another service is accepted.

**Privacy**

- Every new scope and every new read has its sentence in PRIVACY.md,
  *Outside assistants*, before it ships. A new stored field goes into DATA.md.
- Call logs, if a per-token activity view is built, keep the tool name, the
  time and the token, never arguments or results: a search query is the
  person's words.

## Work

1. *Fixes from the review, done 2026-12-15.*
2. *Hardening the token, done 2026-12-15 (docs/mcp.md).* What it leaves:
   - **The GitHub secret-scanning partner registration.** It needs the owner,
     who applies to GitHub with the token's pattern; then the endpoint that
     takes its reports and revokes what they name.
   - **The notice of a new assistant** at the next sign-in (*Tokens*, above).
3. *Structured results and paging, with ranged queries and the per-account
   ceiling, done 2026-12-15 (docs/mcp.md).*
4. *The new reads, resources and prompts, done 2026-12-15 (docs/mcp.md).* What
   they leave is `get_brief`, for the owner to decide (*More to read*, above).
5. *A token limited to some projects, and the wall test, done 2026-12-15
   (docs/mcp.md).*
6. *The timer on the person's word, the token's scopes, `resolve_project`, the
   person's record of changes, assistants' notes with `get_notes`, and the
   changes to figures the person approves, done 2026-12-15 (docs/mcp.md).* What
   it leaves is a look at **the link in a real client**, once and by hand: that
   Claude Code offers to open it and calls again has been tried with the SDK's
   client only.
7. *OAuth 2.1, and the registry's `server.json`, done 2026-12-15 (docs/mcp.md,
   Signing in).* What it leaves is the owner's: publishing the two
   **listings** (*Listings*, above).
8. *Billing reads, done 2026-12-15 (docs/mcp.md, What it reads).* What they
   leave is **invoices**, which do not exist yet and wait on
   [billing.md](billing.md).
9. **Later**: inline views and `beatsd mcp`.
