# Coach

The AI-driven layer of Beats — streaming chat, daily briefs, productivity-context tools, and per-user memory that compacts weekly. Single entry point for every Anthropic call.

To people the coach is **Pete**, LifePete's AI assistant: the name is brand data (`ASSISTANT_NAME` in `beats/brand.py`, stamped from `shared/brand.json`), and the persona in `prompts.py` speaks as Pete. The code, routes, collections and tags still say coach.

The coach is mounted under `/api/coach/*`; this directory is the implementation underneath. See [`api/CLAUDE.md`](../../../CLAUDE.md) for the broader API conventions.

## Modules

```
coach/
├── prompts.py          COACH_PERSONA + per-purpose prompt templates
├── repos.py            CoachRepos dataclass + collection-name constants + fmt_minutes
│                        (`contracts` is a ContractService, behind CoachContractReader)
├── gateway.py          THE single entry point for client.messages.* — caching,
│                        cost math, retries, budget gate
├── usage.py            UsageTracker — records every LLM call, enforces the
│                        monthly cap (raises BudgetExceeded)
├── memory.py           MemoryStore — per-user Markdown coach memory (versioned)
├── memory_rewrite.py   Weekly compaction: 7-day data → new memory doc via LLM
├── context.py          build_system_block / build_user_context /
│                        build_day_context / build_coach_messages
├── contract_section.py The day context's day-job lines: the week after holidays
│                        and days off, the balance, its by-Sunday projection, and
│                        describe_balance (the SPA's describeBalance, in Python)
├── nudges.py           What Pete would say now (GET /nudges): pure rules over the
│                        project page's figures, and the gather step over NudgeRepos
├── brief.py            generate_brief / get_brief / list_briefs
├── chat.py             handle_chat_turn — the streaming tool-use loop
├── tools.py            the tool registry (one Tool each, with its doors) + execute_tool
├── reads/              the tools' handlers: projects.py (and the week),
│                        sessions.py (and today), insights.py, weeks.py (the
│                        ledger and the plan), days_off.py (and vacation),
│                        focus.py, approvals.py, places.py (an assistant's own:
│                        whose directory this is); base.py is what every tool
│                        is made of
├── writes/             what an outside assistant may change: timer.py, the
│                        timer's three tools; notes.py, the note it leaves;
│                        requests.py, what it asks the person to approve;
│                        base.py runs and records each change; not Pete's
├── reach.py            the repositories of an outside assistant limited to some
│                        projects: each reads those and no others; not Pete's
├── resources.py        what an outside assistant attaches over MCP (docs/mcp.md):
│                        the week, a ledger, a month's timesheet; not Pete's
├── assistant_prompts.py the MCP server's prompts; not Pete's
└── README.md           ← you are here
```

## The day job's week

`build_day_context` carries a "Day-job contracts" section for each day job with a contract: what this week expects after holidays and days off, the hours worked and what is left, the days that made the week shorter, today's expected hours, the running balance, and where it would stand by Sunday (or, in the contract's first seven days, that it is the first week under the contract). The figures come from `ContractService.current_weeks`, the project page's own read; `contract_section.py` picks what may leave (`ContractStanding`) and words it, and `get_week` answers with the same object.

- **Today only, by the service's clock.** `current_weeks` answers nothing unless the day asked for is today in the request timezone by `ContractService`'s clock, so a backdated brief carries no section, and a test that fixes that clock fixes both the gate and the figures.
- **The request's timezone, on every path.** The brief, the chat and the memory rewrite each take the request's `tz` and pass it to `build_coach_messages`; without it the day context is UTC's, and the week, the days off and the balance's as-of date are another day's than the project page's. Every other day and week the coach reads is that timezone's too: in the day context the calendar's day, asked of Google with its offset, and each event's time; in the cached user context the goal line's week (so it and the week's label name one term between UTC's Monday and the user's), the weekly totals and the productivity score; in the tools `get_projects`' week, the dates `get_beats` takes and prints, and the score and the patterns; and the memory rewrite's last seven days of sessions, each under the local date it started on.
- **Uncached.** The section is in the day context, never in `build_user_context`: the figures move with every session and are the request timezone's, and putting them in message 0 would break the prompt cache on every turn.
- **Labelled as the goal line is.** The week's line names the term in force on its Monday, as `goal_term` does, so a mid-week term change does not put a second percentage beside the goal line's. On a week the contract starts inside it names the term of the contract's first day instead, where the goal line, which reads Monday only, does not yet carry the contract. Both print the percentage with `fmt_percent` (`repos.py`), the twin of the SPA's `toPercent`: to the hundredth, as the page shows it, so 87.5% is never "88%". The goal line and `get_projects` print the term's weekly hours with `fmt_hours` beside it, the twin of `termHoursPerWeek` and `formatHours`, so 68.75% of 42 h is 28.88h, never 28.875h. A change to either side of a twin is made in both.
- **Projection, not the bare balance.** The balance counts today's hours but charges today's expected hours only tomorrow, so it reads high all day. `_by_sunday` is the twin of `projection()` in the SPA's `standing.ts`, and `COACH_PERSONA` tells the coach to plan from "to go" and "by Sunday". In the contract's first seven days the page shows "First week under the contract." and no projection, and so does the section (`_is_first_week`, the twin of `isFirstWeek`), but for the contract's last day, when both give the projection: it is where the contract closes. A change to any twin is made in both.
- **What leaves Beats** is what `PRIVACY.md` lists. A public holiday goes by its name (which can name the region: "Augsburg Peace Festival"), a company holiday only as "company holiday", and a day off only as "day off" or "half day off". The end date is sent when it falls in this week. The running balance is sent, and with it the opening balance and the balance adjustments it sums, though neither as a figure of its own: on a contract's first day the balance is the opening balance. No country code is sent, though for some subdivisions (for example Augsburg or Yap) the code is the place name and the holiday's name contains it. The adjustments' dates, kinds and notes, other weeks' days and a contract that ended before this week are not sent by the section; `get_ledger`, `get_days_off` and `get_vacation` give them when asked, an adjustment's note apart. Another week can come back another way: `build_user_context` carries the last 14 rated briefs (`feedback.py`), each with its opening sentence, and a brief that opened on a day off or a balance repeats it in every later prompt. `PRIVACY.md` lists that too.
- **The page's figures, as the page shows them.** Expected, worked and what is left are the API's own `expected`, `worked` and `remaining`, each printed as the page's `hours1` prints it (`_hours`: one decimal, `toFixed` on the binary value), never read back off the other two. The page rounds each on its own, so 8.545 h of 40 reads 8.5 worked and 31.4 to go there, and the coach says the same rather than something that adds up; a brute-force test over whole seconds holds the two to the same tenth. Worked is the page's, the whole week's; on a week the contract starts or ends inside, what is left counts only the contract's days, and the line says "(the contract counts only its own days this week)".
- **An ended contract is not live.** Once `ended_on` is before today nothing more counts, so a contract that ended earlier this week sends only "final balance: … (contract ended …)": no "to go", no today line, no projection, as the project page shows it. The last day stays live, here as on the page, since its hours still count and its expectation is charged the next morning; its projection is where the contract closes. The page reads the end with `balanceIsFinal`, the twin of the section's `ended_on < today`.
- Best-effort, like the calendar and biometric sections: a failing read drops the section, not the brief. Within the calendar's, an event whose time does not parse drops that event alone, and the five events shown are the first five that read.

## Pete speaks first: nudges

`GET /api/coach/nudges?tz=` answers what Pete would tell the person right now, as a list of `{key, kind, mood, title, body, project_id}`. The devices poll it and raise each nudge once per `key`, which carries the kind, the subject's id and the period (`goal_slipping:<project>:2026-W50`, `late_timer:2026-12-10`), so it is new exactly when the nudge is. A paired device's token reaches it (`DEVICE_ALLOWED_PREFIXES`).

- **Rules, never a model.** `nudges.py` decides every nudge from figures the API already has, and the words are templates in Pete's voice: first person, the real figures, no emoji. It spends no coach budget and works without `ANTHROPIC_API_KEY`.
- **The project page's figures.** A week's goal is what the page sets the week's hours against (`weekGoalView` in the SPA): on a day job the contract governs, its expectation after holidays and days off (the ledger's `contract_expected`), else the goal resolved for the Monday. Only a target is a goal; a cap says nothing here. The hours are the ledger's `worked`, a running timer included. The pace is, under a contract, the sum of what it expects of each day before today, so nothing is due for the days before it began, a holiday or a day off; elsewhere it is a seventh of the goal a day, and there is no slipping nudge in the week the project was made, or on an organisation's project the week the person was assigned to it. A day job's projection is `_by_sunday`, under the contract section's rules: nothing in the contract's first week, nothing once it has ended.
- **The kinds**, each once per subject and period:

  | Kind | Mood | When |
  |------|------|------|
  | `goal_slipping` | worried | Wednesday to Saturday, the week's hours behind the pace (what the week asked of the days before today) by more than max(1 h, 15% of the goal) |
  | `goal_met` | joy | the week's hours reach its goal, any day |
  | `balance_high` | worried | stopping now would still close the week more than 10 h over |
  | `balance_owed` | worried | meeting the rest of the week would still close it more than 10 h owed |
  | `late_timer` | sleepy | a timer running from 22:00 until 05:00 that started at least an hour ago; keyed on the evening, so one a night |

  Each balance kind reads the projection's figure that holds whatever the person does next; the other swings with the week still to work. The thresholds are named constants at the top of `nudges.py`, each with its reason.
- **What it reads.** `NudgeRepos` (`repos.py`): the project list (an organisation's project the member is assigned to among them, archived ones not), `ContractService.ledger` and `current_weeks`, and the open beat, all through the narrow ports, so nothing on this path writes. A project with no goal and no contract is not read at all.
- **Best-effort.** A read that fails costs its own nudge, logged, never the response, as the brief's sections do.
- **The request's timezone** decides today, the week (Monday to Sunday) and the evening. Nothing new leaves the server: the nudges go to the person's own devices.

## Streaming protocol (UI-facing)

`POST /api/coach/chat` returns Server-Sent Events. Each event is a JSON line, prefixed `data: `, terminated by `data: [DONE]\n\n`.

```
data: {"type": "text", "text": "let me check…"}
data: {"type": "tool_use", "name": "get_score", "input": {}}
data: {"type": "tool_result", "name": "get_score", "result": "Score: 67/100\n…"}
data: {"type": "text", "text": "your score is 67…"}
data: {"type": "done", "conversation_id": "c-abc123"}
data: [DONE]
```

Two failure shapes (matched by the `useCoachChat` hook in the UI):

```
data: {"type": "error", "error": "<message>", "code": <int>}
data: {"type": "done", "conversation_id": "c-abc123"}
```

| Code | When | Source |
|------|------|--------|
| 409 | The coach is paused for everyone | `CoachPaused` |
| 422 | A question over `MAX_QUESTION_LENGTH`, or a call over `MAX_REQUEST_BYTES` | `CoachQuestionTooLong`, `CoachTooMuchToRead` |
| 425 | The account has `MAX_AT_ONCE` calls under way | `CoachBusy` |
| 429 | User over monthly LLM budget | `BudgetExceeded` raised inside the stream |
| 502 | Tool-loop exhausted (MAX_TOOL_TURNS rounds without text) | `chat.py` cap |
| 502 | Generic LLM/network failure inside the stream | catch-all |
| 503 | No `ANTHROPIC_API_KEY` | `CoachNotConfigured` |

The refusals, all but the budget's, are one kind, `CoachRefusal` (`domain/exceptions.py`): each has a sentence of its own, which the chat shows as it is.

The router-level (non-streaming) endpoints use the same shapes via the unified `{detail, code, fields?}` envelope. `BUDGET_EXCEEDED` appears as a string code there; in the streaming path it's the int 429 on the SSE event.

### Tool-use loop

`chat.py:handle_chat_turn` is bounded by `MAX_TOOL_TURNS = 8`. Each round is a full LLM call; legitimate research-style turns chain 4-5 tools (e.g. `get_projects` → `get_beats` → `get_patterns` → text), and the cap leaves headroom for a clarifying follow-up before bailing out.

`TOOL_RESULT_DISPLAY_LIMIT = 500` truncates the SSE event for the UI's tool-result chip but the LLM sees the full output in the next round's messages — a long `search_beats` result over a multi-month workspace shows the user a snippet but feeds the model the complete context.

`MAX_QUESTION_LENGTH = 4000` caps one question, in characters. The web app and the companion say so beside the box and keep the text. One that comes all the same is refused before anything is stored or sent, as an event in the stream and not as a 422, for which the companion says that Pete can't be reached.

`MAX_HISTORY_TURNS = 20` caps how many prior messages we load into context per chat turn, a question from before it had a maximum cut to it. Older turns are persisted in `coach_conversations` but not re-fed to the model; the weekly memory rewrite is the long-term memory mechanism.

## Cache control

The most consequential cost lever in this layer.

The **system prompt** (~2k tokens of `COACH_PERSONA`) and the **30-day user-context block** (~3-5k tokens of recent activity + memory) are large and stable across many turns; the **today/day-context block** is small and changes daily; per-turn user messages are small and unique.

`gateway._apply_cache_control` injects `cache_control: {"type": "ephemeral"}` markers per the `CacheSpec`:

```python
CacheSpec(
    system_cached=True,  # system prompt → 1 marker
    cached_turn_indices=[0],  # message[0] (the user-context block) → 1 marker
)
```

`build_coach_messages` produces this default. Anthropic's API uses each marker as a cache read pointer. Writing a block to the cache costs 1.25 times its input price once, and reading it a tenth or less (`pricing.py`, by model).

A typical chat turn after the cache warms up sends ~5K input, of which ~4K are read from the cache and ~1K is fresh. **Cache disabled** would mean billing all 5K at the full input price — over three times the input's cost, silent (no crash).

The integration is end-to-end-tested: `TestApplyCacheControl` covers the helper directly; `TestGatewayCacheControlIntegration` pins the wiring between the helper, the Anthropic call, and the persisted `llm_usage` row.

## Budget enforcement

Per-user monthly cap (`settings.coach_monthly_budget_usd`, default `$10`).

Flow on every gateway call:

1. `CoachBusy` if the account has `MAX_AT_ONCE` calls under way in this process
2. `tracker = UsageTracker(user_id)`
3. `await tracker.enforce_budget()` — raises `BudgetExceeded` if `month_spend() >= limit`
4. `CoachTooMuchToRead` if the system prompt and the messages are over `MAX_REQUEST_BYTES`, whatever fills them
5. `await tracker.record(...)` at the most the call should cost, by its size and `max_tokens`
6. `await client.messages.create(...)`, then `tracker.correct` with what it did cost, or `tracker.drop` if it failed. A call whose caller goes away, as a closed browser does, keeps the row as it was written: the model bills it all the same

The **enforce-before-spend** order is invariant — `TestGatewayBudgetInvariant` pins this. A regression that swapped the two would silently overspend with no error to surface.

So a month can be passed by the calls already under way when it is spent, a few of a bounded size, each counted (`TestWhatIsOnItsWay`).

`coach_monthly_budget_usd <= 0` disables enforcement (the documented "no-cap" deploy mode for self-hosts that haven't configured the limit).

`UsageTracker.month_spend()` filters `ts >= month_start`, so the budget resets on the 1st automatically. Per-user filter scopes spending — A's spend never affects B.

`DELETE /api/coach/data` deletes a person's rows of earlier months at once, and this month's when it is over (`UsageTracker.forget`, a TTL on `expires_at`): the budget is counted from them until then.

## Per-purpose cost buckets

Every `gateway.complete()` / `stream()` call carries a `purpose` tag persisted on the `llm_usage` row:

| `purpose` | Module | Cadence |
|-----------|--------|---------|
| `chat` | `chat.py:handle_chat_turn` | per user message |
| `brief` | `brief.py:generate_brief` | once per day per user |
| `memory_rewrite` | `memory_rewrite.py:rewrite_coach_memory` | weekly |

`/api/coach/usage` aggregates by day and by purpose so a single weekly memory-rewrite cost (a few cents per user) doesn't hide inside the chat bucket.

## Tools

The chat coach can call these tools via Anthropic's tool-use API. Each is a small async function over the user's repos:

| Name | Purpose |
|------|---------|
| `get_projects` | Active project list with each one's kind, id and weekly goal — on a day job the contract governs, its hours and their origin (`contract, 80%`) — or the full list if `include_archived` |
| `get_beats` | Finished sessions in a date range (default last 7 days), optionally of one project by name or id, 50 a page |
| `get_productivity_score` | Score 0-100 with consistency / goals / quality components |
| `get_patterns` | Detected patterns (day patterns, peak hours, stale projects, session trends) |
| `search_beats` | Sessions whose notes or tags contain a query (case-insensitive), newest first, 20 a page |
| `get_week` | This week for each active project, optionally one by name: the ledger's hours (a running timer included) against the goal the project page uses — on a day job the contract's expectation after holidays and days off — then the day context's contract section for the day jobs |
| `get_today` | The running timer (project, start, how long), today's finished sessions by the local day each started on, and the totals per project and in all; a timer started yesterday is reported and left out of today's totals |
| `get_nudges` | What `gather_nudges` answers now (`nudges.py`): the same rules and words the devices raise as notifications |
| `get_ledger` | One project's last weeks (default 8, at most 26) as the project page's ledger has them, with the days off and adjustments behind each, and today's balance with its terms |
| `get_plan` | One week's plan, named by any date in it, against the hours worked, with the hours on projects not planned |
| `get_vacation` | A day job's vacation entitlement for a calendar year, in days: given, carried in, taken, planned, left |
| `get_days_off` | A day job's holidays and booked days off for a calendar year, and the public holidays the employer does not give |
| `get_focus` | The daemon's flow and the sessions' focus scores, for a day or a week by day; says so when the daemon sent nothing |
| `get_approvals` | The person's own timesheets and requests for days off in their organisations, the latest twelve of each |

An argument a tool cannot read becomes `"Error: <msg>"` in the `tool_result` SSE event, and any other exception a fixed sentence, its own text kept in the log — the LLM gets the error in the next round and can recover gracefully rather than 500'ing the whole stream. Every tool Pete has is read-only over the repos.

Each tool is one `Tool` (`reads/base.py`), defined beside its handler in `reads/` or `writes/` and listed in `tools.py`: name, title, description, input schema, the model of its figures, handler, and the **doors** that offer it — `pete`, the chat loop, and `mcp`, the MCP server (docs/mcp.md). `TOOLS` is the registry, in the order the model is shown them; `tool_schemas(door)` is what a door sends, and the chat loop's `TOOL_SCHEMAS` is `tool_schemas("pete")`, built once at module load. `execute_tool` takes the door and answers a tool the door does not offer as an unknown one, so naming a tool is never a way past its door. Every tool that reads is on both doors but `resolve_project`, which answers a program that knows its directory, `get_focus_now`, which tells one whether to interrupt, and the two that read billing; every tool that changes something is on `mcp` alone, since Pete is a reader. A `Tool` says, with no default, its `scope`: `read`, or what it changes (`write:timer`, `write:notes`, `write:time`), and a token is offered the tools its scopes reach. It also says, with no default either, whether its figures are a project's own (`by_project`): an MCP token limited to some projects is not offered one whose are not (the score, the patterns, the nudges and focus), and reads through `reach.py`'s repositories with the rest. `execute_tool` takes `now`, the instant the handlers read as today (the clock's unless given), so a test fixes it beside the contract service's clock.

A handler returns an `Answer`: the text, and the same answer as a Pydantic model, which the text is worded from. `execute_tool` gives the chat loop the text; `answer_tool` gives the MCP door both (docs/mcp.md, *Two forms of one answer*). Text somebody wrote goes through `one_line`, and a note through `quoted` besides. An argument a tool cannot read is a `ToolInputError`.

## Persistence

Every collection name is a constant in `repos.py`:

| Constant | Collection | Holds |
|----------|------------|-------|
| `COACH_MEMORY_COLLECTION` | `coach_memory` | Per-user Markdown memory + versioned `history` array |
| `DAILY_BRIEFS_COLLECTION` | `daily_briefs` | One `brief` doc per (user_id, date) |
| `COACH_CONVERSATIONS_COLLECTION` | `coach_conversations` | One row per chat turn (role, content, tool_calls, conversation_id, created_at) |
| `LLM_USAGE_COLLECTION` | `llm_usage` | One row per gateway call (model, tokens, cost, purpose, ts) |

`MemoryStore.write` `$push`es the previous content to a `history` array on every write so a bad memory rewrite is recoverable. `daily_briefs` upserts on (user_id, date) — re-generating overwrites that day's brief.

## Test layout

[api/CLAUDE.md](../../../CLAUDE.md) § *Testing* says what each file covers:

- **`src/beats/test_coach*.py`** — module-level tests against a scripted model, one file per surface: usage and cost, the gateway, briefs, memory, the chat's tool-use loop, the tools, the context builders and the nudges. What they share is in `coach_fakes.py`.
- **`src/test_api_coach.py`** — over HTTP: the auth wall, the `/chat/history` pagination, the `/usage` aggregation shape, the chat's event stream, and the `BUDGET_EXCEEDED` 429 envelope across `/brief` and `/memory/rewrite`.
- **`src/test_api_coach_deletion.py`** — over HTTP too: what `DELETE /memory` and `DELETE /data` take, whose, and what stays of the month.

No test ever spends real LLM tokens.

## Configuration

| Setting | Default | Effect |
|---------|---------|--------|
| `settings.coach_model` | `settings.py` | The Anthropic model id used for every call |
| `settings.coach_monthly_budget_usd` | `10.0` | Per-user monthly cap; `<= 0` disables enforcement |
| `settings.anthropic_api_key` | (env) | Required; `gateway._get_client` raises if missing |

Constants (in source):

| Module | Constant | Value | Why |
|--------|----------|-------|-----|
| `chat.py` | `MAX_QUESTION_LENGTH` | 4,000 | Characters one question may have |
| `chat.py` | `MAX_HISTORY_TURNS` | 20 | Recent-context window size per chat turn |
| `chat.py` | `TOOL_RESULT_DISPLAY_LIMIT` | 500 | UI-side truncation; LLM still sees full text |
| `chat.py` | `MAX_TOOL_TURNS` | 8 | Per-turn LLM-call ceiling |
| `gateway.py` | `MAX_REQUEST_BYTES` | 600,000 | What one call may carry |
| `gateway.py` | `MAX_AT_ONCE` | 3 | Calls one account may have under way in a process |
| `gateway.py` | `MAX_RETRIES` | 3 | Retry on 429/500/502/503/529 |
| `gateway.py` | `BASE_DELAY_S` | 1.0 | Exponential backoff base + jitter |
| `pricing.py` | `MODEL_PRICING` | by model | Anthropic's published prices |

## Conventions

- **No raw Anthropic calls outside `gateway.py`.** Every LLM call goes through `complete()` or `stream()` so caching, cost, retries, and budget enforcement are consistent. Adding a new coach feature means adding a `purpose` tag, not bypassing the gateway.
- **Pete changes nothing.** Every tool on the `pete` door is read-only over the repos. The tools that change the timer, leave a note or ask the person for a change are for outside assistants only: they are given an `AssistantWriter` (`writes/base.py`), which the MCP server builds and the chat loop never does, and it runs the same service and webhooks as the app's routes (`api/timer_actions.py`).
- **Markdown out, structured JSON for tool_use only.** Coach text replies are Markdown so the UI can render rich formatting. Tool inputs and outputs use the typed Anthropic tool-use protocol; the schemas in `TOOL_SCHEMAS` are the contract.
- **`purpose` tag on every call.** Distinguishes the cost buckets in the dashboard. New coach surfaces should pick a unique purpose value rather than reusing an existing one.
