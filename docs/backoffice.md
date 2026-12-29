# The control plane

The operator's UI for **running the platform** (#424). Designed 2026-10-31 to
2026-11-04 in a roadmap that went when it shipped; built 2026-11-04. The file
now at [roadmaps/backoffice.md](../roadmaps/backoffice.md) plans its second
version, with a marketing and sales center in it. What the public API
enforces about an account — suspension, sign-out everywhere, the day last
seen, per-account limits — is its own file,
[account-controls.md](account-controls.md): a control plane can only control
what the API enforces, and those enforcement points were built first.

**A control plane, not a Django admin and not a dashboard**: pages organised
around what the operator is trying to do — find the account a support mail
came from and act on it, fix an organisation whose owner is gone, see who is
burning the coach budget, see whether storage growth is about to cost money —
never one CRUD form per collection, where the dangerous act is the easiest
thing on the page.

## The line: operational metadata, never user content

The operator's job never requires reading what someone tracked.

| Sees | Never sees |
|---|---|
| Account id, email, created, the day last seen, state | Sessions, their times, their notes |
| How many came, came back and stayed, and with which kind of project or app of ours, from five people up | Who they are, or on which day anybody worked |
| Counts: projects, sessions, devices, organisations | Project names, tags, absence notes |
| Which integrations are connected | Any integration's token or fetched content |
| Assistants that get in, by a token or by signing in, and API keys: when each was made, last used and expires | Which of the three it is, what it is called, the site it comes from, its hashes, what it may do, or what it changed, asked to change or wrote down |
| Webhook destinations, by domain | A webhook's full URL, or what was sent to it |
| Coach spend, tokens, model | Any coach conversation or memory |
| Organisation name, settings, roles and how many hold each, months approved, how many requests for days off wait and since when, the day of the last act there | Clients, rates, amounts, report contents |
| An organisation's audit events: what, by whom, to whom, when | Their details: a reopen's reason, a project's or a team's name |
| Biometric *row counts* | Any biometric value |

The operator can still read any document in Mongo — PRIVACY.md says so rather
than pretending otherwise — and that is why the line is worth drawing: every
question the control plane answers is a `mongosh` session against production
that doesn't happen. **The wall test** (`api/src/test_operator.py`,
`TestOperatorWall`) is how "never user content" is something CI refuses: a
sentinel is planted in every right-column thing — a session's note and its day
decades back, a project's and a team's name, a tag, an absence note, a client's
name and rate, a webhook URL's path, a coach message and a memory, an
integration's token, an assistant token's name and hash, the address, the time
zone, the code and the tokens of an assistant that signed in, the record of what
an assistant changed, what one asked the person to approve, the note one left, a
biometric value, an audit entry's reason — and every operator response is
searched for it, and for the words of that token's scopes, that change, that
request's kind and that note's status, which cannot carry a sentinel.

What must not happen, held by construction or by that test: no "view as this
user", ever (PRIVACY.md's "we don't watch you" depends on it); no free-text
search over content, and no address in a URL (Cloud Run logs every URL for 30
days — the account lookup takes its address in a POST body); no destructive
act in a request handler; no rule in a command or the runner; no mutation
outside the runner; reads through the named cross-tenant classes, never a
widened `MongoStore._q`; and it does not become customer support with a
deeper tier of access — that would be a new decision with a new PRIVACY.md
sentence, not a patch.

## Architecture: one codebase, two composition roots

One API codebase, one domain layer — *rules implemented more than once are
the ones that drift*, and a control plane is mostly the API's own rules
exercised by a different person — deployed separately, so the isolation a
separate service would have bought is kept:

```
api/src/server.py            the public API        → uvicorn server:app
api/src/operator_server.py   the operator API      → uvicorn operator_server:app
api/src/beats/               the library both compose
```

Not a mode switch, because a switch does not survive contact with `lifespan`:

- **`Database.connect()` builds nothing.** `server.py`'s lifespan calls
  `ensure_indexes` after connecting — the public API is the one deployment
  with the index grant, the operator's collections included — and
  `database.py` no longer imports `beats.settings`, so the whole
  `beats.infrastructure` package imports without `JWT_SECRET` in reach.
- **The operator root never holds `JWT_SECRET`.** `OperatorSettings`
  (`beats/operator/settings.py`) has no field for it, and `operator_server`
  imports none of the public routers, nothing in `beats.auth`, and never
  `beats.settings`. A test imports it in a fresh interpreter and finds
  `beats.settings` out of `sys.modules`; another pins that `server.py`
  imports no operator route — not reachable by construction, not by flag.
- **Its lifespan is honest**: its own `AsyncMongoClient` into `app.state`
  (never the `Database` class attribute, which two apps in one process — the
  test suite — would share and tear down under each other), and nothing
  else: no migrations, no index building.
- **`request.state.user_id` is never set.** The middleware sets
  `request.state.operator`, so a user-scoped dependency imported by mistake
  fails loudly on a missing attribute rather than quietly scoping to the
  operator — the same instinct as `MongoStore._q` stamping a filter nobody
  can forget.

Same image, same `pyproject.toml`, same tests; the Cloud Run service's
command picks the module.

**Queries and commands are different shapes.** Queries — "accounts created
per day", "organisations with no owner" — are aggregation pipelines with no
rule to enforce, so they have no service layer: `MongoOperatorReads`
(`infrastructure/operator_reads.py`, the named cross-tenant class in the
shape of `MongoOrganisationRecords`) behind the `OperatorReads` Protocol
(`beats/operator/reads.py`), frozen dataclasses out. The landing page's
thresholds are named constants there: they decide only what the operator is
shown, never what a user is allowed. No pre-computed aggregates: a pipeline
per request is fine at one operator's scale, and a nightly roll-up would be
the first thing to widen the database user — decided deliberately when it
comes, not slipped in with the page that wants it. It came once, for
Capacity's pace (decided 2026-11-14): the job runner keeps the database's
size once a UTC day in `database_sizes`, because a pace needs two sizes and
no source keeps one over time. Sizes and counts only — each collection's
name, documents, and its size on disk, uncompressed and in indexes — and it
widened the job's user by one action, `collStats`, since that user already
writes every collection. Likewise deliberately absent: a message broker, a separate analytics store, GraphQL, tracing, event
sourcing.

## Commands: objects, through one runner

An audit each handler must remember to write will be missing from the one
action anybody cares about, so a mutation is a command object
(`beats/operator/commands.py`, the organisation acts beside it in
`organisation_commands.py`) — name, role, window, confirmation, describe,
execute — and the runner (`beats/operator/runner.py`) is the only path:

1. check the role (`viewer` runs no command — two roles from day one, so a
   second person can look without acting);
2. check the typed confirmation — the account's email (its id, where another
   account answers to that address), the organisation's name; always from the left column of the line, never content; compared,
   never stored; and no defence against cross-site requests, which the
   Origin check holds;
3. `describe()` the subject;
4. run — inline, or enqueue when the command has a window;
5. write `operator_audit` with before and after.

An argument that does not hold — a box left empty, a value of the wrong
shape, an id that names nothing — is 422 `INVALID_COMMAND_ARGS` with each
one in the envelope's `fields` (`path`, `message`, `type`, the public API's
shape), in the preview as in the act, so the review can say which box.

**No rule lives in a command or the runner**: each delegates to whatever
already owns the rule — the account service, the device repository, the
organisation service. There is deliberately no `OperatorService`: a service
in front of the runner would be a second coordinator, and a rule appearing in
either is the signal it was put in the wrong place.

| Command | Runs | Confirmation | Delegates to |
|---|---|---|---|
| `account.suspend` / `unsuspend` | inline | as for `account.erase` / — | `AccountService` (docs/account-controls.md) |
| `account.sign_out_everywhere` | inline | — | the same: `sessions_valid_after`, and `assistants_valid_after`, which ends every assistant's access, by a token or by signing in, and every API key, with no option to keep them; the preview counts them, and nothing writes `mcp_tokens` or `oauth_tokens` |
| `account.set_limits` / `clear_limits` | inline | — | the same: `account_limits`, the whole document at once |
| `device.revoke` | inline | — | the device repository |
| `control.set` / `control.clear` | inline | — | `MongoPlatformControlsStore` (§ Controls) |
| `erasure_request.log` / `close` | inline | — | `MongoErasureRequests` (*Privacy and compliance*) |
| `deploy.freeze` / `unfreeze` | inline | — | the freeze flag's bucket (§ Deploy freeze) |
| `account.erase` | job, **7 days** | the email, or the id where another account answers to it | `erasure.erase_account` |
| `organisation.grant_owner` | inline | the name | the operator twin of `set_role` |
| `organisation.begin_closing` / `cancel_closing` | inline | the name / — | the twins (start or move / cancel) |
| `organisation.delete` | job, 1 day | the name | the twin of `delete_organisation` |
| `retention.purge` | job, 1 day | the name, or `all` | `purge_expired_records(organisation_id=…)` |
| `plan.answer` | inline, where it stands | — | the answers' bucket (§ The plan) |
| `job.cancel` | inline | — | the job store; lifts a suspension only when it was the erasure's |

**The operator API's schema names what each command takes**: `x-command-args`
in its OpenAPI document maps every command to its arguments model
(`OperatorAPI.openapi` in `operator_server.py`), and the back office's
generated `openapi.json` carries it. The review's tests send every spec in
`client/shared/commands.ts`, every box filled, against that model, so a box
the model lacks — which pydantic drops without a word — or one of the wrong
kind fails there rather than when the operator presses the button.

### The operator's organisation acts

The member methods cannot be called as they stand — `_member` refuses any
caller who isn't one, and in the case these exist for there is no owner at
all — so each has an **operator twin** beside it in `OrganisationService`,
sharing everything after the membership check. The rule is one rule, amending
organisations decisions 10, 29 and 31
([organisations.md](organisations.md)): **the operator acts only for an
organisation with no owner, and only when asked.** While an owner exists —
and a suspended owner counts, or suspending an owner would hand the operator
their organisation — every act is 409 `ORGANISATION_HAS_OWNER`. The request
comes by mail to the PRIVACY.md address, and counts for the requester's account
by the rule in [account-controls.md](account-controls.md), *Addresses*; the owner role goes to the requester and nobody else, and only to
one holding the highest role any active member holds (409
`REQUESTER_NOT_HIGHEST`) — picking among members is taking a side. Its
preview says both, the requester's role (none, when they are not an active
member) and the highest any active member holds, so the review shows the
refusal coming; the back office serves no roster, only counts by role. A
closing notice may always move **later** (the 30-day minimum protects
members; a later day only gives them more), for owner and operator alike.
Deletion needs no second request — the notice was the request.

Every operator act on an organisation lands in its own audit log under
`actor_kind: operator` (`OrgAuditEvent.actor_kind`: member | system |
operator, derived for rows that predate it; erasure's tombstoning and the
purge write through the one raw writer, `record_org_audit`). Only an admin
reads that log, and the SPA says "by LifePete"; the operator's id is never in
it — the kind is enough. Deletion is the exception that `operator_audit`
alone keeps, since `delete_organisation` deletes the organisation's log with
the rest.

## Jobs: the irreversible work behind a window

`operator_jobs` holds queued commands; a Cloud Run Job
(`python -m beats.operator.jobs`) drains it on Cloud Scheduler's
15-minute tick, finding nothing due and exiting on almost every run. A queued
job is a serialised command — one abstraction, not two mechanisms — and the
job runner is trivial: load the command, run the same runner, which executes
instead of queueing. The role and the typed confirmation were checked once,
by the request that queued it; the job sees no request and holds no allowlist
(it reads settings of its own — its DSN and database name, nothing else — and
is **not** an app in a costume: no `OperatorSettings`, which refuses to load
unless exactly one of the IAP audience and the dev stand-in is set, and a job
has neither). The audit is written under the operator the command carries.

- **Claiming** is one `find_one_and_update`: `queued` past its `run_after`,
  or `running` with a claim over an hour old — a run that died. Three such
  runs and the entry is given up: `failed`, and logged at ERROR like any other
  failure, or a command that ends its run would be taken up every hour for
  good. An entry that throws is claimed again at once, so its three attempts
  are one run's. Overlapping
  runs cannot take the same entry, and re-runs are safe command by command:
  erasure tombstones before it deletes, the purge is idempotent by decision
  30, and a deletion's hand-back takes the assignment with it (#414).
  **A job running past the hour is reclaimed and run a second time,
  concurrently** — `claim()` cannot tell a dead run from a slow one, and the
  re-run safety above is sequential: two concurrent deletions could both read
  a project's holders before either deletes the assignments. Accepted
  (2026-11-14): no command comes within two orders of magnitude of an hour
  at this platform's scale. If a purge or deletion ever approaches it, the
  runner needs a claim heartbeat (refresh `claimed_at` while executing)
  before the window is widened.
- **Rules run at run time, not queue time**: a deletion whose organisation
  gained an owner while it waited is refused then.
- **The database's size** is kept after the queue is drained, on every run
  (`keep_todays_size`, `infrastructure/database_sizes.py`): the first run of a
  UTC day reads `$collStats` and keeps it under the day's id, and the day's
  other runs find it there and read nothing. An upsert that only sets on
  insert, so two overlapping runs keep one size, never a later one over the
  first. A size that cannot be kept is logged at `WARNING`, which pages
  nobody, and never fails the run: the queue it follows has already run, and
  a missed day is a gap in a line, which the pace reads in days rather than
  sizes kept. Kept 400 days (`SIZE_KEEP_DAYS`) by a TTL index that the public
  API's `ensure_indexes` builds, since the job's user creates none.
- **Failure**: after three attempts an entry is `failed`, shown on the
  landing page and logged at `ERROR`, which a log-based alert
  (`terraform/operator.tf`) sends to `var.alert_email` — a silently failing
  erasure must page somebody.
- **The window** is for the operator's second thoughts and the person's. An
  erasure's is 7 days, and **queueing one suspends the account** with the
  erasure's own wording, which names the day the window ends — so an account
  holder whose address was impersonated in a deletion mail finds out the
  moment they next open the app, inside the week there is to stop it.
  `job.cancel` lifts that suspension, and only that kind — an account already
  suspended for abuse keeps its kind when an erasure is queued on top, so
  cancelling the erasure never opens the abuse door. Three rules keep the
  window one visible, cancellable thing: **one queued job per command and
  subject** (409 `JOB_ALREADY_QUEUED` — two erasures behind one suspension
  would let a cancel lift it while the other ran on schedule);
  **`account.unsuspend` refuses while an erasure is queued** (409
  `ERASURE_QUEUED` — unsuspending around it would leave the account working
  normally, warned of nothing, and still erased on schedule; `job.cancel` is
  the one way out, and it lifts the suspension itself), and after its window
  too, once it has started: one whose run died is taken up again by the next;
  and **a failed
  queueing side effect cancels the job it queued** — a job standing with no
  suspension would wait out an invisible window while the operator, who got
  an error, believes nothing was queued. A subject that doesn't resolve is a
  404 at queue time, never a waived confirmation: the typed confirmation
  exists precisely for the mistyped id.
- **Erasure must not take the control plane's records with it.**
  `erase_account` ends by sweeping `{"user_id": …}` over every collection, so
  `operator_audit` and `operator_jobs` name their subject as `subject_id`,
  never `user_id`; `account_limits` is keyed on `user_id` on purpose, so the
  sweep takes it. A test pins all three. `operator_audit` stores ids, never
  addresses — it outlives the account it names — and is kept four years, the
  platform's default retention, trimmed by a whole-platform purge.
- **The erasure script stays** as the break-glass path
  (`api/scripts/erase_account.py`): it takes an account id, or lists every
  account an address matches and stops.

## Controls: the switches and the global limits

Shipped 2026-11-14 (stage 2 of the first version's roadmap). In an
incident or a cost spike the operator can stop one kind of work for everyone,
and set the three write limits and the coach's monthly ceiling, without a deploy — from *Access and
controls*, each through its own review and the runner like every mutation.

- **One collection, `platform_controls`**, one document per control keyed on
  its name and `network`: four pauses (`coach`, `webhooks`, `imports`,
  `signups`) and four limits (`writes_per_minute_beats`,
  `writes_per_minute_signals`, `imports_per_hour`, `coach_usd_per_month`), each with `network`
  null, for everyone; and beside the `signups` one, a document per network
  slowed on its own (see *Limits and abuse* under § The pages), carrying the
  network's key and an `expires_at` equal to its `until`, which a TTL index
  deletes, so a key lives no longer than its slow-down. The two kinds never
  overwrite each other: `control.clear` with a `network` lifts that network's
  and nothing else, and without one lifts everyone's. Written only by
  `control.set` and `control.clear` (`MongoPlatformControlsStore`,
  `infrastructure/operator_store.py`). No `user_id`: it is the platform's,
  and erasure's sweep never sees it. It is on the `beatsOperator` Atlas
  role's write list (terraform/README.md).
- **Every pause expires.** `control.set` requires an `until`, at most
  `MAX_PAUSE` (7 days) ahead, and a `reason` for the operator's own page.
  An expired document reads as open, so no job clears it. `signups` has a
  third state: with a `value`, sign-ups are *slowed* to that many an hour
  (counted off `users.created_at` for the last hour, cached a bound) until
  `until`. A network's slow-down is only ever that, never a pause, and ends
  by the next UTC midnight. Both apply at once: a visitor is refused by
  whichever of everyone's control and their network's refuses first. The
  limits are settings and do not expire.
- **The public API reads through a cache** (`beats/platform_controls.py`, the
  shape of `auth/account_access.py`, the same 30-second bound, refreshed by
  the auth middleware on every authenticated request): a pause lands within
  30 seconds, and the page says so. **An absent document means open**, which
  is what makes a self-hosted install work with no operator at all. **A
  failed read keeps the last value**, and open if there is none: the switches
  are not a way for a database blip to turn the product off. The module
  imports no settings and nothing under `beats.auth`, because the operator's
  root loads it too.
- **Where each is enforced:** `coach` in `UsageTracker.enforce_budget`, which
  the gateway calls before every model call (inside the chat stream the
  refusal rides as an error event, status gone); `imports` in a dependency of
  `POST /api/export/import` and of both routes under `/api/time-import`, the
  preview's too, which FastAPI resolves before slowapi counts the request, so a paused import spends none of the account's imports for the
  hour; `webhooks` beside the per-account switch in `dispatch_webhook_event`,
  where it **drops** — there is no outbox — with one
  `WEBHOOKS_PAUSED_DROPPED` line, and its `deliveries`, per event that had a
  webhook to go to, so the line counts what was lost and nothing else;
  `signups` at `POST /register/start`, at `/register/verify` for everyone's
  pause and slow-down (a start makes no account, so a wave of them passes a
  ceiling that counts accounts; a network's slow-down counted this visitor at
  start, where trying the same address again counts only once the earlier start
  has lapsed or been refused, and checked again would refuse them against their
  own start) and, for an account through a provider or by email, wherever `closed_by`
  (`api/sso_sign_ups.py`) is asked: as the person is asked what they want, before
  a provider's sign-up is mailed a code, and in full as the account is made — never a
  sign-in, a link or an added passkey, nor the code somebody signs in with, since only
  the right one shows whether it is a sign-up. An account made so counts as both a start
  and a finish for its network once it is made, so a network's slow-down holds it as it
  holds a passkey's. The three write limits sit in `_ceiling`
  (`api/rate_limits.py`): the account's override, then the control, then the
  setting, which stays for self-hosted.
- **One monthly ceiling for the coach over all accounts together**
  (`coach_usd_per_month`, whole dollars), beside the one each account has. It is a
  control and not a setting, so it is raised from a phone while deploys are frozen;
  none set means none, as on a copy somebody runs. `enforce_budget` asks it before
  the account's own limit, so it holds for an account without one, and sums the UTC
  month at most once a bound: what is asked for meanwhile may go a little past. The
  person reads 409 `COACH_MONTH_SPENT`, a sentence without figures. At 80% it is a
  row on the queue (`coach_near_ceiling`), and Capacity draws it. The amount is in
  no file.
- **Refusals are 409** with `COACH_PAUSED`, `COACH_MONTH_SPENT`, `IMPORTS_PAUSED` or
  `SIGNUPS_PAUSED` and fixed text, never the operator's reason. Not 503,
  which would page the owner the moment they pause something on purpose; not
  403 or 429, which `api_rejections` counts. Every client already shows the
  API's `detail` for a code it does not know (docs/account-controls.md § What
  each client does with a refusal), so an old SPA against this API reads the
  sentence.
- **Attention counts anything paused** (`controls_paused`), the queue has a
  row for it due when it ends, by what it does and to whom (`control_paused`;
  `control_slowed` for sign-ups slowed for everyone; one
  `control_slowed_network` row counting every network slowed, due when the
  first ends), and *Limits and abuse* shows the switches. The allowlist is read-only on
  *Who can get in*: it is an environment value, and changing it is a deploy.
  The page of the switches gives each network's slow-down a row of its own under
  sign-ups, never showing its key, with its own Change and Clear. `GET
  /controls` is the one read that carries a key (`ControlState.network`), so
  the page can hand it back; `control.set` and `control.clear` record in
  `operator_audit` only that a control covered one network (`one_network`),
  never which.
- **The limit values** are not in code. The owner's guidance, on the page:
  120 beat writes and 60 signal writes a minute and 10 imports an hour, as
  `api/src/beats/settings.py` recommends — set only after reading the
  per-account rate those routes see in the request log, because the SPA's
  sync engine retries a 429 and a default that refuses a real client is a
  storm.

## Deploy freeze

Shipped 2026-11-14 (stage 6 of the first version's roadmap). During an
incident, the operator stops a merge from shipping on top of it, from
*Releases*, through `deploy.freeze` (a required `until`, at most 7 days, and
a reason) and `deploy.unfreeze` — the runner and the audit like every act.

- **The flag is one object**, `freeze`, in its own small private bucket,
  `<project>-deploy-freeze` (`terraform/operator.tf`, gated on
  `operator_enabled`; `roles/storage.objectUser` for the operator on that
  bucket alone, `objectViewer` for Cloud Build's account). **Never the
  Terraform state bucket**, which holds `JWT_SECRET`. Lines of `key=value`
  (`operator/deploy_freeze.py`): `until_epoch` is what the build compares,
  and the reason is kept to one line so it cannot forge a key. An expired
  flag reads as no freeze, so nothing clears it.
- **The build's check** is the first thing `decide` does in
  `api/scripts/deploy_lock.sh`, holding the mutex, when
  `DEPLOY_FREEZE_OBJECT` is set (`api/cloudbuild.yaml` sets it). In force: the
  decision is `frozen`, the apply is skipped, the lock is released as always,
  and **the build goes red** — green reads as "deployed", and this commit was
  not — in a step of its own, `deploy-frozen`, the build's last. That step is
  how *Releases* tells a held build from a failed deploy (`parse_builds` in
  `operator/releases.py`), and it shows it as held, with no runbook to revert
  it; a build held before the step existed (2026-11-14) still reads as
  failed. A missing bucket or object is no freeze, so a deployment without
  the operator builds as before; a flag that cannot be read for any other
  reason fails the build rather than deploy blind into what may be an
  incident.
- **After a lift, the frozen commit does not deploy by itself**: re-run the
  build *Releases* names, during the freeze and after it. It is the newest
  commit the freeze held back (by when its first build started), and only
  while nothing has shipped it or anything after it (`to_rerun`): re-running
  a held build once a newer commit is live would take the API backwards.
- **The web app is not held.** It ships from the `deploy` job in
  `.github/workflows/ui.yml`, with credentials that cannot see the bucket; the
  page and the review both say "the web app can still ship". Holding it too
  would need `firebase-deployer` read on the bucket and a check in that job.
- Off Google Cloud, or with no bucket (`OPERATOR_FREEZE_BUCKET`, set by
  Terraform), the commands answer 409 `FREEZE_UNAVAILABLE` and the panel says
  the builds cannot be held back from here. A bucket that does not answer is
  different: the read says whether deploys are frozen is unknown (`frozen:
  null`, `problem: "unreachable"`), and an act answers 503
  `FREEZE_UNREACHABLE` in the error envelope.

## The plan

What is tried to bring people in, and who does what next, is one page, `/plan`, over one
file (2026-12-25). Claude writes the file and the owner reads it, so the center where
marketing and selling are planned is a page of the back office and not a tool beside it.
The plan is changed in the chat. On the page the owner answers the steps that wait for them,
and Claude reads the answers with the next `pull`.

**What it holds** is four kinds of thing (`operator/plan.py` has the fields):

- A **bet**: what is tried and for whom, one count and the day it counts from, the number at
  which we go on, the number under which we stop and how many must have come before that
  can be said, and the day it is decided.
- A **step**: one thing one person does, held by the owner, Claude or somebody else, with
  its minutes, its week, what it waits for, the words to copy or the facts to write from,
  and two to four answers with one recommended.
- A **place** with rules of its own, who writes there, and the day its rules were read.
- **The words**: what we say, approved once, each with the file here that proves it.

A decision is a step whose answers are its options, a post is a step with a place, and the
weekly review is the file's note. A score, a calendar, a pipeline or a list of contacts
would be upkeep for one person and change no decision.

**What it refuses.** `api/scripts/plan.py check` and `push` hold a file to these, and the
page does not, since time alone breaks some and a plan is worth reading then too:

- a fourth thing waiting for the owner, a fourth running bet, or a week over the minutes the
  owner gave;
- a bet's count, lines or days changed from its first reading on, compared with the version
  that was pulled, so that a figure never draws its own line;
- a step handed over for a place whose rules were read more than 14 days ago, and a draft
  for a place that wants a person's own words;
- an address outside lifepete.com. There is no field for a person either;
- markup. This site can erase accounts, so the plan is a stranger's text: it is drawn as
  plain text, and a link is https or no plan at all.

A file that cannot be read is said to be unreadable, and one that cannot be reached to be
unreachable, neither shown as an empty plan. After three weeks without a new version the
page says that the plan rests, and nothing turns red.

**Where it is kept.** `plan.json` in a private bucket (`terraform/plans.tf`) that keeps old
versions and that the operator's account may only read; `GET /api/operator/plan` reads it
at each request. `scripts/plan.py` (`pull`, `check`, `push`) writes it from the owner's
computer with the owner's own sign-in to Google Cloud, and only over the version it pulled.
This repository is public and the plan is not: the script refuses a folder in a checkout with a
remote, and the pre-commit hook refuses a file called `plan.json`. How Claude goes about it is
`.claude/skills/marketing/SKILL.md`. Locally `OPERATOR_PLAN_FILE` names a file on disk, which
the settings refuse outside the development stand-in.

**Where an answer is kept.** `answers.json`, in a second private bucket that the operator's
account may write (`operator/plan_answers.py`), so that it can never write the plan it draws.
A press runs `plan.answer {step, answer or none, seen}` through the runner, and pressing *Take it
back* sends none. The audit gets the step and the answer's key, never text.

- `seen` is a hash of the step that the read gives out. A step that changed since the page was
  opened is 409 `PLAN_MOVED`, and an answer to an older wording counts no more.
- *Not this week* (`later`) is the one key with a meaning of its own: it counts until the week is
  over, and then the step waits again. Any other answer takes the step off the owner's list and
  leaves it to Claude.
- `plan.py pull` prints the answers, and `push` refuses to go over one that no `pull` has shown.
- Where no bucket is named, or it does not answer, the page says so and a press copies the answer
  for the chat.

| Instead of the bucket | Why not |
|---|---|
| Files in this repository, like the runbooks | It is public, and each change would redeploy the API |
| Mongo, through a role for Claude | A role is looked at when a command runs (`operator/runner.py`), so whoever is on the allowlist can read every address |
| An MCP server for the operator | A second door onto that same role |
| A private GitHub repository | A token that expires, held by the one site that can erase accounts |
| A model called by the job runner | That process can write every collection |

## Postponed: rolling a release back

Postponed by the owner on 2026-11-08. A rollback stays what it is: revert on
`main`. A build never rolls back, because `deploy_lock.sh` skips a commit the
live one already contains. It would take `run.services.update` on the
operator's account, which holds nothing like it, and a way to square a moved
traffic split with Terraform, whose next apply owns the service and would move
it straight back. Reopen it only if a real incident shows that reverting on
`main` was too slow, measured from the merge to the live revision.

## What it does not keep

The redesign's mock first drew five records that the control plane does not
keep. **Decided 2026-12-08: none of them is kept.** The owner left the five
open on 2026-11-08 and on 2026-12-08 handed the call to Claude, to review
later; this is that call, and a reversal of any one is a new decision. The
reason is the same for all five: each is a record for a *second* reader —
another operator taking over, or checking the first — and the control plane
has one operator. Each would cost a retention figure, a line in PRIVACY.md
where it is about a person, and an Atlas grant where it is a new
collection, with nobody to read it. **Look again when a second person is put
on the allowlist** (§ Authentication), starting with the audit of each
lookup, the one of the five that protects users rather than the operator.
Until then no screen assumes one, and each says what it does instead, so a
screen that offered one would be the same bug as a control the API cannot
serve.

- **A reason and reference on every command.** The record is you, the
  command, the subject and the two sides. The one command whose reason
  matters to its subject (suspension) asks for it, and the deploy freeze, a
  pause and a status post carry theirs because somebody else reads them.
- **Incidents and write-ups.** The status page tells customers and stands
  without them; Today opens on what is wrong while it is.
- **A list of restrictions in force across accounts.** Each account's page
  shows its own suspension and limits; nothing lists them across accounts, or
  records why, or when to look again.
- **An audit of each lookup.** Opening an account is a read, and reads are
  not recorded. The recent list is ids in `localStorage`, visible to nobody
  else.
- **Snoozing or finishing a queue item.** A row is the condition, and it
  leaves when the condition does; nothing is stored per row.

## Authentication

Google IAP is in front, on the Cloud Run service; the app verifies the signed
assertion itself (`beats/operator/iap.py`, built the way `auth/oidc.py` is —
an async httpx fetch of Google's key set with a TTL cache, `jwt.PyJWK` per
key, never the synchronous `PyJWKClient`): ES256 and no other, a published
`kid` (one refetch on an unknown one, for rotations), `iss`
`https://cloud.google.com/iap`, the service's audience with the project
number, 30 seconds of leeway. An unreachable key set is a 503, never a 401.

The assertion's `sub` — stable; the email is shown, never matched, the same
reason an SSO identity is keyed on issuer + subject — is matched against the
allowlist in `OperatorSettings`, `viewer` or `operator` beside each. **IAP's
IAM binding says who reaches the app; the allowlist says what they may do**,
so an IAM grant made by mistake reaches a 403. Locally
`BACKOFFICE_DEV_OPERATOR=<sub>` stands in for the assertion, the way
`BEATS_TEST_ENV` stands in for testcontainers: exactly one of it and the
audience may be set, or the settings refuse to load — a stand-in left in a
deployment stops the deploy instead of replacing the wall.

**Before a second person goes on the allowlist**, even as a `viewer`,
PRIVACY.md's "I … am the only operator" sentence names them, and so does the
confidentiality term of any processing agreement given to an organisation
(roadmaps/legal/dpa.md). The allowlist is read-only on the Access page for the
same reason: adding someone is a deploy, and the privacy text goes first.

The browser's credential is IAP's cookie, which a request another site's page
starts would carry too. So every command is a POST with a JSON body, no GET
changes anything, and the app refuses a write — the account lookup included,
though it reads — whose `Origin` is missing or not its own, or whose
`Sec-Fetch-Site` isn't `same-origin` where the browser sends one. The typed
confirmation is no defence here; a forging page sends it as easily as the
operator types it.

## Deployment

**One service, behind Cloud Run's own IAP; no load balancer** — a global
forwarding rule costs about $18 a month standing, which at one operator buys
nothing a person would notice. The separation is in the repo and the build;
revisit if the back office ever needs to deploy apart from the API.

- `beats-operator` runs the API's image with the `operator_server:app`
  command, at zero minimum instances, `iap_enabled`, IAP's service agent its
  only invoker, a service account of its own (`terraform/operator.tf` — never
  the Compute Engine default, which holds `roles/editor` and reads the whole
  state bucket, `JWT_SECRET` included). Its DSN is the narrow Atlas user's,
  from `beats-operator-dsn`; the job's is its own user, from `beats-jobs-dsn`
  — each credential rotates alone. The secret containers and bindings are
  Terraform's; the values are added by hand and never pass through it.
- **The hostname is `backoffice.lifepete.com`**: a Cloud Run domain mapping and
  a DNS-only CNAME, the shape of `api.lifepete.com`, with no load balancer.
  Google's IAP pages name only `run.app` URLs and load balancers, so IAP
  covering a mapped hostname is something we observed rather than something
  Google promises: on 2026-11-08 an anonymous request there went to Google's
  sign-in. The `run.app` URL stays up behind the same IAP, but `OPERATOR_ORIGIN`
  is the hostname, so a write from it answers 403.
- **The UI** (`backoffice/`) is its own pnpm workspace on the toolchain `ui/`
  runs — React 19, TypeScript 7, Vite, Tailwind, TanStack Query, Biome, its
  own `tools/openapi-types` on a TypeScript below 7 — generated from
  `dump_openapi_operator.py` with a drift check in pre-push and CI
  (`.github/workflows/backoffice.yml`, no deploy job). It **wears the app's
  look**: the sky, the panels and the two hours, with the tokens copied into
  `client/tokens.css`. Until 2026-11-08 it was plain grey on purpose, so an
  operator could never be unsure which surface they were on; that job now
  falls to a "Back office" mark on every page at every width, and to the
  tab's title. Its tables are tighter than the app's, being lists to scan.
  The two typefaces are files of its own (`client/fonts.css`), so these pages
  load nothing from another origin. Vite builds into
  `api/src/beats/operator/static/` (gitignored), which Cloud Build fills in a
  step before the image build, so the Dockerfile's existing `COPY src/`
  carries it and `operator_server` serves it: one origin, one IAP session. A
  back-office-only change rebuilds and redeploys `beats-api` with the same
  code, under the same deploy lock — accepted: one more revision, not a
  second pipeline. Locally, `just run-operator-locally` serves :7998 and the
  Vite dev server on :8081 proxies `/api/operator` to it.
- **Every answer tells the browser what the page may do** (`operator/headers.py`,
  2026-12-22): a content policy under which only this page's own script runs, nothing
  is fetched but from here and nobody frames it, with
  `X-Frame-Options: DENY` and `X-Content-Type-Options: nosniff` beside it. A script that
  got onto one of these pages, or a page of them under somebody else's button, would act
  as the operator. The public web app's headers come from its host; this app serves its
  own page, so it sends them itself, round the whole of the app: a refusal has them, and
  a crash's bare 500. The one script written
  into the page, which sets the stored hour before the first paint, is allowed by its
  hash, worked out from the built page at start, so that an edit to it cannot stop it.
- **Every page is opened in a browser in CI** (`backoffice/e2e`, since 2026-12-22), beside
  the deploy and not in front of it: each route on a quiet day, a busy one and one with
  the database away, at 360 px at dusk and 1,440 px in the afternoon, served by
  `operator_server` with those headers and drawn in its own typefaces. It fails on a page
  that slides sideways, or on the phone holds anything that does, has no title or two, logs an error, has a fault axe finds, its
  contrasts included, or says that it could not be read on a day when everything can. The days are made up and typed by the API's schema, so it needs
  neither the API nor a database.
- **Not in the self-hosted bundle.** IAP doesn't exist outside GCP, and
  shipping a privileged surface with a weaker auth story is how one ends up
  with a default credential on the internet. If it is ever wanted there, that
  is a separate decision with its own authentication design.

The hand-made prerequisites — the Atlas users and roles, IAP's custom OAuth
client (the project sits in no Google Cloud organisation, so no API creates
one), the secrets' first versions, and the `operator_enabled` flip — are
terraform/README.md's *Operator Deployment* section; production's was turned
on by them on 2026-11-08.

## The pages, by the job they serve

The pages were reorganised around the work on 2026-11-14 (the mock they were
drawn from is in [backoffice-mock/](backoffice-mock/)). A page appears in the sidebar only once it is
built: a nav entry to a screen that does not exist is a promise the API
cannot keep.

- **Today**, the landing page: how both halves stand, running the product and
  growing it (2026-12-25). Its title is a sentence. Below it is *Yours to do*, every
  row only the operator can settle, with why, its runbook and the way to it, and
  after them the plan's next step; then *Worth knowing* beside *Growing it*;
  whether the product is up, and what customers are told; storage and this month's
  coach spend; what shipped; the back office's last few commands; and one link —
  the accounts a per-account write limit refused, which is a log query because
  nothing stores a refusal (see *Limits and abuse* below).

  *Yours to do* is five kinds of row: a failed job, an open erasure request, an
  account near its coach cap, the coach near the month's ceiling, and the database
  near its limit; and a queued job past its time, whose runner has stopped. The rest
  is *Worth knowing*: an organisation without an owner is acted on only when somebody
  there writes in, a slowed control lifts itself, and a job in its window runs by
  itself and can still be stopped. The sentence, the list and the menu's count
  read one function, `yours` (`client/shared/lib/queue.ts`), so they cannot disagree.

  With nothing wrong and nothing of the operator's due, the title says a second
  thing, off the marketing plan (`client/shared/lib/growing.ts`): a step with a place
  that went out today or yesterday, else how many steps wait for the owner. With no
  plan read it says nothing. *Growing it* has the sign-ups of the last seven days
  against the seven before, the people who logged time last week against the week
  before, how many of a group came back, and how far the plan is, with when that was
  read. They are the reads *Results* and *Limits and abuse* make already.

  The first sentence (`client/shared/lib/today.ts`) is read off five checks: live health, the API's deploy state, its
  builds, the public status file and the queue. Until 2026-12-22 it was read off the queue
  alone, so with half of the API's requests failing it said that nothing needed
  anybody. It says the first of these that is true: what is wrong, in its figures;
  a check that did not answer, by name; what is the operator's to do, the
  overdue first; and only then "The product is running fine." Wrong is, at the alerts' own lines
  in `terraform/alerts.tf` though over an hour here: a host failing its uptime
  check from two places or more, on each place's last try; more than 2% of
  requests failing and at least three of them; a p95 over 5 s; mail the server did
  not take. And, with no alert behind them: the last day under the availability
  target, a newest revision that did not become ready, a newest build that failed and
  so left none (or one the deploy freeze held back, once there is no freeze), a status
  file that cannot be read, and customers being told anything but *operational*. The day's
  availability is one figure over both hosts, so a web app that went down ten
  minutes ago hardly moves it; that is why each host is asked after by itself.

  "Fine" is said only while each of the five has answered in the last two
  minutes, so each is read again every minute while the page is in view. What an
  older answer said is followed by when that was. A panel shows its last answer,
  dated the same way once a later try has failed, and says that it failed only
  when there never was one (`client/shared/ui/Answer.tsx`). With something wrong,
  health and the way to tell customers stand above what is due.

  *Shipped* says what each half runs and whether the API's
  newest revision became ready (shipped 2026-11-15;
  `GET /api/operator/deploy-state`, `operator/deploy_state.py`): serving, and
  since when; still starting, with the revision serving meanwhile; or failed,
  in Cloud Run's own words, with the revision left serving and its logs a
  console link away. It reads what `decide` in `api/scripts/deploy_lock.sh`
  reads, less the lock: the API's service, the serving revision when it is
  not the newest, and the registry's tags on that revision's digest, whose one
  commit tag is its commit (none, or several, is unknown, never a guess). The
  grants are `roles/run.viewer` on the API's service alone
  (`operator_api_viewer` in `terraform/operator.tf`) and the image reader the
  operator holds already; `beats/deploy.lock` stays unread, since the
  operator holds nothing on the Terraform state bucket (*Deploy freeze*).
  Reading a revision became safe on 2026-11-15, when the API's secrets moved
  into Secret Manager and the revisions whose spec carried them were deleted
  ([terraform/README.md](../terraform/README.md) § *The API's Secrets*).
  Cached a minute like health: a failure keeps the last answer, dated, and
  with none the panel links the Cloud Run console. Every panel fails on its
  own, the queue's too, and *What customers see* says when the status file
  cannot be read or reached rather than offer a publish. A file put right by hand
  in a state the public page does not know counts as unreadable, since that page
  shows it as no status at all.
- **The queue's rows** (`GET /api/operator/queue`), which had a page of their own until
  2026-12-25 and stand on Today since (`/queue` leads there): the rows behind the Attention
  counts (`GET /api/operator/attention`): ids and dates, an organisation's name and a job's
  command, so that a row says what it is about and never whose account; each with a due date from the constants in
  `operator/reads.py` (`queue_due`). The conditions are organisations with no
  owner, and those whose every owner is suspended (the operator doesn't act
  for the latter — they have an owner — but somebody should know); failed
  jobs, and queued jobs, due when their window ends (one more than half an hour
  past it, or whose run died, needs somebody as a failed one does: the runner has
  stopped); approvals superseded and
  never reopened, due 30 days after; absence requests pending, due 14 days
  after; accounts at 80% of their coach cap; the coach at 80% of the month's
  ceiling over everybody (§ Controls); and the database at 80% of its
  storage limit (below, *Capacity and cost*), due now. The absence requests
  and the coach caps are one row
  per organisation, with a count and no member named, and are listed before
  they are due. A row with no stored date is due when it is read and shows as
  today, never overdue. **Nothing is stored**: there is no snooze and no
  "done"; a row is the condition, and leaves when it clears. A failed job's does
  when its command is queued for that subject again or the subject is gone, and a
  failed deletion's when the organisation has an owner, since it was refused rightly
  (`MongoOperatorJobs.failures`). An erasure
  request the operator logged (see *Privacy and compliance*) is a row too,
  due 14 days after the mail arrived, until an erasure is queued for the
  account it names or it is closed (one that names none waits to be closed); a paused or slowed control is a row due when it
  ends. Today's count in
  the menu is the operator's own rows alone, so one that nobody can act on does not
  keep it lit.
- **The palette** (⌘K, in the top bar): goes to a page, opens a command's
  review for an account named by its whole id, and finds one account by its
  whole address through the same `POST /accounts/lookup`. Pages are filtered
  by what is typed; people never are — a fragment finds no one. A command
  never runs from it, and an address is forgotten when the dialog closes.
- **Review** (`/review/{command}/{subject}`): every command but one is
  carried out from a page of its own, and every other page offers an act only
  as a link there. The one is `plan.answer`, which acts where it stands: it
  touches no person, reaches nothing outside, and another press undoes it. A
  review shows what the act would change (`POST /commands/{name}/preview`,
  which writes nothing and refuses a `viewer` as the act does), who notices
  and whether it can be undone (fixed text per command,
  `client/shared/commands.ts`), and the typed confirmation, which the page never
  prints: where an account's id is what is asked, it shows the last six characters. A refused
  argument is said beside its box in the API's words, read off the 422's
  `fields`; "fill in the boxes" is said only for a required box that is
  empty. A preview that fails otherwise keeps the form, with the failure and
  a retry beside the button, and nothing is said of "now", of when the act would run
  or of what follows from how the subject stands, until a preview has answered; of a
  job that waits already, the day is that job's. The page says "Done" of what is
  answered, so a cancel once the job has started is refused (409 `JOB_NOT_WAITING`),
  and so is the revocation of a device that is not the account's (404
  `DEVICE_NOT_FOUND`). An act that found everything as it was to make it is on the
  record too, and the page says that nothing changed. When no answer comes back at
  all, it says that the act may have happened, and reads "now" again. On a narrow window the changes stand above the button that makes them.
  An end, a day and one of a few words are pressed, never typed: a pause opens
  with four hours and its likeliest reason chosen, so that sign-ups are slowed from
  a phone in three presses (`e2e/brake.spec.ts`), and what has no safe default is
  asked, the act waiting for it: a ceiling left out would be a pause.
  The link a page opens it with fills only
  the boxes that name what is acted on (a device: `linked` on the field),
  never what is said or decided, so a crafted link cannot open a status post
  already written. A network's key is no box and is in no link: it reaches
  the review in navigation state, and the URL names only what was handed
  over (`?carried=network`, `client/shared/lib/handover.ts`), because a URL
  is kept in the browser's history and in the request log when the page is
  opened afresh. A reload keeps the state; a new tab or a copied link loses
  it, and the page then says to start again from where the network was
  chosen, rather than offering the act for everyone.
- **Who can get in** (`/access`, *Access and controls* until 2026-12-25): the
  allowlist as it was read; what each role can do; and the access review as a list to
  read down, since nothing records that it was done.
- **Runbooks**: static pages in the bundle (`client/shared/runbooks.ts`), each
  with a `reviewed_on` and marked stale after six months, linked from the
  queue rows they fit. The alert runbooks restate the `documentation` blocks
  in `terraform/alerts.tf`, and change with them. A bad release's says to
  revert on `main`. Nothing records when one was last used.
- **People** (`GET /api/operator/accounts`; one page with *Accounts* since 2026-12-25,
  and `/accounts` leads to it). On top is the lookup, by exact email (compared in its
  normal form, over the main address, every proved one and those taken off in the last
  30 days) or by id. An address can mean several accounts, so each match says when it
  proved it or that it was taken off, and an account's page lists every address with both
  days, which a request by mail is judged on
  ([account-controls.md](account-controls.md), *Addresses*); no prefix search, which
  would serve fishing, and no search over anything anyone wrote. The lookup stays the way
  in from a support mail: it finds an address that is not an account's main one, or was
  taken off lately, which the list does not show.

  Under it is every account, 50 at a time, cut down by a press: new this week, no session
  yet, suspended. What is chosen is kept in the address, which names nobody. There is no
  *came back* and no *went quiet*: those would read each person's working days, and
  *Results* says how many, in groups. More on the list is under *People and Results*.
- **An account** (`/accounts/{id}`). One account shows its states, counts, a storage estimate
  (`$bsonSize` summed per user-keyed collection, computed for one account on
  this page only, never for a list), coach spend against its cap, connected
  integrations, its paired devices and its assistants (when each was made, last
  used and its lifetime ends — never whether it has a token or signed in, its
  name, the site it comes from, a hash, what it may do, or what it changed,
  asked to change or wrote down; only those that still get in,
  `McpToken.ends_at`, so one past its idle deadline or ended by a sign-out,
  which nothing has deleted yet, is no way in here) — and its actions. Which
  identities it holds per provider is a fact the account stores and fair to
  show; which door a sign-in used is deliberately not kept, and must not grow out of this page. **No
  subject-access export**: a person exports everything themselves, and an
  export the operator generates would carry someone's content through the one
  surface built never to.
- **Organisations**: each one's state — needs you (no owner, and nothing
  under way), watching (every owner suspended), closing or deleting, active —
  with its seats against the free five ([pricing.md](pricing.md): everybody who has
  joined) and how many it had at the end of each of the last twelve months, how many months are approved and the day of the last event in its audit log that
  was not the operator's, which say whether anybody there relies on it (2026-12-25);
  counts by role, timesheet counts, its retention, and its audit
  without each event's `details`. **Never a roster**: the API answers how
  many hold each role, not who, so the page says how to find the requester
  (by the address the mail came from) and the grant's review says where
  they stand. The acts — make the requester owner, start, move or cancel the
  closing, purge its expired records, and delete it once a deletion queued
  now would find its closing day come — are links into their reviews,
  offered only while no owner is left. A queued deletion is read off the job
  queue and shown on the list and the page, with the review that cancels it.
- **The menu** has nine entries (2026-12-25; it had fourteen): *Today*; *Marketing and sales*,
  which is Plan and Results; *Customers*, which is People and Organisations; *Run*, which is
  Releases, Capacity and cost, and Limits and abuse; and last *Records*, one entry that opens
  onto the five pages that are seldom needed: Jobs and windows, Privacy and compliance, Audit
  log, Runbooks and Who can get in. It stands open while one of them is shown, and carries the
  count of failed jobs while it is closed. The menu and the palette read one
  list (`client/shared/lib/menu.ts`), and it fits 1,280 by 800 without sliding.
- **On a phone** (2026-12-27) the menu is folded behind a *Menu* button in a bar that stays,
  with the count of what waits for the owner on it, and holds the hour and who you are too;
  picking a page folds it. A table of three columns or more is a card per row under 640 px,
  in the one shared `Table`: its name, then each column beside its heading, then its acts.
  Nothing has to be slid sideways to be read or pressed, which `e2e/pages.spec.ts` holds
  every page to at 360 px. A tab is named by the kind of page and never by whose it is
  (*An account*), because its title is kept in the browser's history, and the first thing
  the keyboard reaches is a link past the menu.
- **Plan** (`GET /api/operator/plan`; § The plan): how many things wait for the owner and how
  long they take, each opening in place with why, the words to copy, the place's rules
  and its answers, and below them what the owner answered, to be taken back; the bets, each with its count on a line that shows where we stop and go on;
  what Claude and others are on; the week's note. Closed below stand the whole roadmap by week,
  the words and the places. The menu's count is what waits for the owner.
- **People and Results** (shipped 2026-11-16 as a group called *Growth*; Results was
  *Hours logged* until 2026-12-25, and `/hours` still leads to it):
  what the people who run and market the product need, beside what its operator does:
  to know who the users are, whether they come back,
  and how much the product is used — a reading the operator alone never
  needed, which is why the back office had no list of accounts until now.
  The owner decided to serve them from here, as `viewer`s on the
  allowlist, rather than from a second surface or a `mongosh` session.
  The line holds unchanged: both pages show the left-hand column only.
  *People* (`GET /api/operator/accounts`) is every account newest first —
  address, created, the day last seen (stamped at most once a day, so it is
  the day of the last sign-in or later), state, and how many projects and
  sessions it holds — under four counts (accounts, new in 30 days, seen in
  7 and in 30), sorted by the column the reader picks, each row opening the
  account's page; the API answers at most the `limit` asked for (500 by
  default, 2000 at most) beside the whole count. The page asks for 2000, and
  says when it shows fewer. Its title says how many have an account and how many
  of them logged time last week. Not how many were seen, which a daemon or an
  assistant left running is, and which after a good month is mostly everybody who
  signed up in it. A sign-up nobody finished is in the list, marked, and in no
  count: starting one used to leave a row before its passkey was made. It is one
  by the sign-up door's own rule (`was_abandoned` in `routers/auth.py`: no way in,
  and never used) and with nothing in it. Under them it says how many accounts have **only one way in**, per
  door (2026-12-16): passkeys, the addresses that sign in, and each provider. That is
  whom switching the door off would shut out, so it is read before anybody does. A
  total alone: no row says it, and an account's page says only how many passkeys,
  identities and addresses that sign in it has. An organisation's project, which has no
  `user_id`, is in nobody's count. *Results* says who came and who stayed, and is described
  under this list. Its *Hours logged* (`GET /api/operator/hours?unit=&periods=`)
  is what the product has tracked across everyone: hours all told, this UTC
  month and in the last 30 UTC days, which are the 30 its chart opens on;
  sessions all told; accounts that ever logged any and in those 30 days, an
  erased member's hours counted and the member not; and
  hours in buckets of a day, an ISO week (Monday) or a month
  ending on today's, as many as asked for within the unit's bound
  (`HOURS_MAX_PERIODS` in `operator/reads.py`: 400 days, 110 weeks, 120
  months), each bucket with its sessions and the accounts that logged any.
  A session counts on the UTC day it started, once it has ended — the API's
  own rule for which day a session belongs to — and a running timer is in
  no figure. The pipelines are `infrastructure/operator_usage.py`, carved
  beside `operator_reads.py` at the size ceiling, and the wall test reads
  both pages. Deliberately not here: who logged the hours in a bucket (the
  bucket says how many accounts, never which), a per-account hours column
  on *People* (sessions are a count of rows, hours would be a reading of
  what is in them — the account page has the same count and no more), and
  a timezone other than UTC.
- **What Results counts** (`GET /api/operator/growth?since=`, `infrastructure/operator_cohorts.py`,
  2026-12-25). One number to steer by, the **regulars**: people who logged time in three different
  weeks, the last within 14 days, over everybody and over those who came since a day the reader
  picks. Under it the people of each week of sign-up: how many logged time, logged it on a second
  day in their first week, in days 7 to 13, and in days 28 to 34.
  - Left out, and the page says how many: the owner's own accounts (`OPERATOR_OWN_ACCOUNTS`, whose
    ids are in the tfvars secret and never here) and everybody who is or was a member of an
    organisation. They were asked to come, and their entries are their employer's record.
    *Hours logged* leaves out nobody, and says so.
  - Only finished sessions the person logged themselves count, begun after the account was made. The
    browser extension brings in weeks of older time, which would make everybody look active on
    arrival. The day last seen is never use: a paired daemon keeps it fresh with nobody there.
  - **No group is under five people.** Weeks are joined until they hold five, and the API, not the
    page, leaves out what is less. The regulars are no group and are shown from one up, but for those
    since a day, which need five to have come. A window that is still open shows the day it closes,
    never a zero, and it is "18 of 41", never a percentage.
  - Then, each only where there is something to show: **where they heard of it**
    (`GET /api/operator/heard-of`), one tap after a first finished session, by place from five up and the
    smaller places as one figure (one place, `report`, is a report or a sheet somebody sent: the only
    count of anybody the "Made with" line under one brought, since a report's link to the site carries
    no referrer, a printed month names the site without a link, and a report link counts no reader);
    how many paired each app of ours, and how many who logged time in
    the last four weeks have a day job or do freelance work, from five up; and the presses on the
    **month sheet's three links** (`GET /api/operator/sheet-presses`), from one up, since they come from
    visitors. The first and the last are kept as numbers alone (`infrastructure/weekly_counts.py`). So
    a sign-up is never tied to where it came from, and the page says so.
  - *Copy for Claude* puts these counts on the clipboard as plain text, with no group under five,
    for the chat the marketing plan is made in.
- **Limits and abuse** (`/trust`, *Trust and safety* until 2026-12-25): the switches and the
  global limits (§ Controls), each thrown from its review page, under outliers rather than guessed thresholds — coach spend, flow
  windows today, sessions created, report links minted (the only public path
  serving a user's data), webhook destinations by domain (outbound HTTP from
  our servers is ours to answer for), devices per account, signups per day.
  Abuse that shows in requests rather than accounts is already counted and
  alerted on in Cloud Monitoring. The page opens on a sentence read off the
  sign-up signal, then the signal with its one act, then the six axes in a
  single table with a tab each, each its highest 20. The mock's "against the
  median" and "already restricted" columns are not there: nothing about the
  rest of the accounts is read, and the second would be a list of
  restrictions across accounts, a record the control plane does not keep
  (§ What it does not keep). Its chart is by day, because sign-ups are read
  by day.

  **Sign-ups from one network** (shipped 2026-11-14, stage 3 of the first
  version's roadmap): the hour's finished sign-ups against the median of
  the same hour of the week over the last eight weeks, and the largest
  network's share of the hour, shown only at or above
  `SIGNUP_NETWORK_MIN_GROUP` (5). The API, not the page, says whether the
  hour is above usual (`above_usual`, `signups_above_usual` in
  `operator/reads.py`): from `SIGNUP_WAVE_MIN` (5) sign-ups and at twice the
  usual or more, since against a usual of none a single sign-up is "more"
  and the headline said so. The network is the visitor's address cut to
  its /24 (IPv4) or /48 (IPv6) and HMAC-hashed under a key derived for the UTC
  day — from `JWT_SECRET`, which the public API already holds and the operator
  deployment never does, so the operator can never compute a key and never
  test a guess, and **no new secret or setting is needed**: a deployment that
  can sign a session runs the signal (`auth/signup_networks.py`). Only a
  counter is stored (`signup_network_counts`: hour, key, `started`,
  `completed`, 48-hour TTL), written best-effort from the two passkey doors
  and, once either made an account, `/api/auth/sso/create` and `/api/auth/email/create`
  (as both a start and a finish).
  Below the minimum nothing is said, not even how many networks there were:
  beside the hour's count, a count of networks would tell small groups apart.
  The page says "Network A", never the key, and says in words that offices,
  universities, carrier networks and an organisation onboarding its staff all
  look like this. The action is the `signups` control with the key as its
  `network`, a record beside the control for everyone (§ Controls): a ceiling
  an hour for that network alone, read off the signal's own counter, that
  slows and never blocks and ends at the next UTC midnight at the latest, when
  the key stops matching. The key goes to the review in navigation state,
  never in a URL. Why stored, when the two signals below are "logged and
  counted, never stored": those are facts about one account's request; this
  holds no account at all, and logging it would show the operator raw
  addresses or need a metric label per network. PRIVACY.md and DATA.md say
  what is kept, for how long and why. A self-hosted install sees each
  visitor's own network: its nginx forwards the address (`ui/nginx.conf`) and
  the API believes nginx alone (`FORWARDED_ALLOW_IPS` in
  `compose.selfhost.yml`). Only a proxy in front of that nginx, unnamed, would
  make every visitor one network, which would hold everyone to one network's
  slow-down.

  Two of its signals are **logged and counted, never stored** (decided
  2026-11-07). A per-account write limit's refusal
  (`WRITE_LIMIT_REFUSED`, emitted from the one 429 handler in
  `api/src/beats/api/errors.py`) and a restore's size (`IMPORT_RECEIVED`,
  `api/src/beats/api/routers/export.py`) are facts about a request, not
  about what an account holds; a stored count of a person's refusals would
  be a history of what they did, which is the same thing the account page
  refuses when it declines to keep which door a sign-in used. So each is a
  line in the API's own log, a log-based metric in
  `terraform/monitoring.tf` (`write_limit_refusals` by route,
  `import_bytes` as a distribution), and a link from the page rather than a
  row — the shape Capacity already uses for latency. The account is in the
  line and in no metric label: per-account labels are unbounded
  cardinality, and "which accounts, this week" is the log query the
  Today page links to. The address-keyed doors in `routers/auth.py` are
  deliberately out of both: scanners exhaust them all day, and
  `api_rejections` already counts them. Until a write ceiling is in force —
  a control set on *Limits and abuse*, an account's own limit, or a
  `WRITES_PER_MINUTE_*` setting — the refusal signal counts nothing, which
  the page says.
- **Capacity and cost** (rebuilt to the mock 2026-11-14, from what the API
  serves): how fast the database grows, as the page's sentence — the pace a
  month between the newest size the job runner kept (§ Jobs) and the oldest
  within 30 days before it (`GROWTH_PACE_DAYS`, `beats/operator/growth.py`),
  over the days between them, so a missed run is a gap and not a shorter
  month; the collection adding the most to it; and, before two sizes are
  kept, what the database takes up now and the day the pace will show,
  never a line it has not measured. Four tiles — the database's storage,
  with the sizes kept as a sparkline, what it moved since the pace's first
  day and what its indexes take besides; the coach's spend this UTC month
  with its running total and where the month is heading at the pace so far;
  the busiest revision's active instances against the ceiling, from live
  health; and the cluster's connections against what it allows, from
  `serverStatus` (`current` plus `available`, 500 on Atlas's free tier, which
  keeps that section of the command for any user granted the
  `serverStatus` action), saying which grant it needs when the cluster
  refuses. The database's size a day, with the pace carried on dashed from
  the newest size as far ahead as the history goes back, a month at least
  and a year at most; the coach's platform cost a day over the last 7 or 30
  days, stacked by model family, with the cache's share of the input, what
  it saved at each model's own rates — reads net of the premium its writes
  cost, from the price table in `coach/pricing.py` — and the model most of
  the bill went to; each collection's size, documents, indexes and growth a
  month, as a share of its size (a collection made inside the span is
  "New"), largest first; refused writes per route, from live health; and
  links to the restores in the log, the Monitoring dashboard, Cloud Run,
  billing and the Atlas cluster. The API sends the coach's cost a day and
  model for the last 31 UTC days, newest first (`COACH_COST_DAYS`, enough for
  any month to date): every day since launch grew without bound. Not drawn,
  though the mock has them: the peak of instances today, since live health
  reads instances now and a peak is one more Monitoring query that Today
  would wait on too; the restores this month and the largest, which are
  counted in Monitoring and never stored (above), and the link stands in;
  and the mock's sentence that the cluster has no ceiling, which is false on
  the free tier.

  **The storage limit** (decided 2026-12-08: set, not asked of Atlas, so the
  operator deployment holds no Atlas key). Atlas's free tier allows 0.5 GB of
  documents measured uncompressed with their indexes, which its tier picker
  calls 512 MB. The operator deployment is told the limit in
  `OPERATOR_DATABASE_STORAGE_LIMIT_MB` (MB of 1,048,576 bytes), fed from
  Terraform's `database_storage_limit_mb`, default 512, changed by hand in
  the same edit as the tier, and null on a tier with no fixed ceiling, when
  the page reads as it did before. The database tile measures `dbStats`'
  `dataSize` plus `indexSize` — what Atlas counts — against it, rounded down
  so it never reads 80% before the queue does; the headline says when that
  figure's own pace, read off the `data_bytes` and `index_bytes` the job
  runner keeps, reaches the limit. At 80% (`DATABASE_LIMIT_ATTENTION_FRACTION`
  in `operator/reads.py`) the database is a row on the work queue, due now,
  with the `database-limit` runbook: move the cluster to a larger tier and
  change the variable in the same edit. Nothing pages. What Atlas does to a
  free cluster past the limit is not on its limits page, which is why the
  row comes at 80% rather than at the limit. A refused `dbStats` is said as
  such and raises no row.
- **Live health** (shipped 2026-11-14, stage 4 of the first
  version's roadmap), on Today, and in Capacity's instances and refused
  writes, through `GET /api/operator/health`: availability over the last day
  (the uptime checks)
  against the **99.5% a month target** (decided 2026-11-14: one region,
  30-second cold starts and one operator make 99.9% a budget the first bad
  deploy would spend), the share of 5xx and p95 latency over the last hour,
  active instances against their ceiling, and refused writes per route. The
  ceiling is per revision, so the instances are the busiest revision's
  active ones, read the way the instances-at-max alert reads them
  (`terraform/alerts.tf`): summed across revisions and states, a rollover's
  idle instances on the old revision read "3 of 2". Read by
  `GoogleMonitoring` (`operator/health.py`) over plain `httpx`, behind the
  `MonitoringSource` port, with `roles/monitoring.viewer` on the operator's
  account (gated on `operator_enabled`); the eight queries are made side by
  side over one client, so a read waits for the slowest rather than the sum.
  **Nothing to configure**: the project and the token come from the metadata
  server, and the service name and ceiling (`OPERATOR_API_SERVICE`,
  `OPERATOR_API_MAX_INSTANCES`) are set by Terraform, with defaults. `GET
  /api/operator/deployment` serves the same project and the API's service
  name, and the pages build every console link from them
  (`backoffice/client/shared/lib/console.ts`); off Google Cloud there is no
  project, and no link. Cached a minute in the process; a Google failure
  answers the last figures and their age, a failure is cached too, and off
  Google Cloud the panel says "unavailable" — never an invented number,
  never a broken page. Nothing is stored. Not
  shown, on purpose: Google's open-alert list (`alerts.list`, in preview on
  2026-11-08; the console link stands in) and the job runner's last run (a
  run that finds nothing writes nothing but the day's size, so the nearest
  any source holds is the day; Capacity says when the last size kept is
  older than yesterday).
- **Releases** (shipped 2026-11-14, stage 5 of the first
  version's roadmap; `GET /api/operator/releases`): when something
  breaks, what shipped just before it. The API's last ten builds from Cloud
  Build's `builds.list` (`roles/cloudbuild.builds.viewer`, gated on
  `operator_enabled`), each with its commit and GitHub subject; the commit
  the API's serving revision runs, from the deploy state Today reads (until
  2026-11-15 it was the operator's own image tag, labelled "as deployed",
  which named the newest revision's commit even when that revision failed and
  left the one before it serving); and the web app's
  live commit, from the `version.json` its build writes (`ui/vite.config.ts`,
  only when `VITE_GIT_SHA` is set), fetched from `OPERATOR_WEB_ORIGIN`. A
  web app on another commit than the API is normal and said so. One build is
  live, the newest green build of the serving commit, and a serving commit
  the deploy state cannot name reads as unknown. Each source answers on
  its own, cached a minute (`ReleasesCache`), and they are read side by side
  over one client: one that fails keeps its last answer and is named, and
  subjects are cached for good. GitHub's 404 and 422 both mean a commit it
  does not have; a rate limit quiets GitHub until it resets; and one subject
  that fails holds up none of the others. Nothing moves traffic; a bad build
  links to the runbook for reverting on `main`, and a build the freeze held
  reads as held, beside the build to re-run (*Deploy freeze* above). A build viewer can read every
  step's arguments, so `api/cloudbuild.yaml` must never put a secret in one.
  Firebase's own release list is deliberately not read: `version.json`
  already says what is live, without another grant or a site id. Today says
  what each half is running.
- **Jobs and windows**: the job queue, each queued job cancelled from its
  review (`job.cancel`, whose preview names the job's subject and when it
  would run). A failed job has no re-run: three attempts is terminal, and
  the way back is to queue the command again.
- **Privacy and compliance**: the platform-wide retention purge behind the
  typed word `all`, and **the erasure request log** (shipped 2026-11-14,
  stage 8 of the first version's roadmap). A request that arrives by
  email gets a date the day it arrives (`erasure_request.log`: the day; a
  reference the operator chose, which is a ticket number or the mail's date
  — a few capital letters at most, then digits — so neither a name nor an
  address fits, and "Jane-1" is refused; and the account's whole id as `subject_id`, never `user_id`, or
  erasure's sweep would take the record that it was asked for), so the legal
  month is visible before anything is queued. That month is a calendar
  month (GDPR Art. 12(3)): due on the same day of the next month, or on its
  last day when it has none, so mail received on 31 January is due on 28
  February (`deadlineOf`, `client/shared/lib/deadline.ts`). The log's audit
  row names the account by id, or the request by its own id when there is
  no account — never the reference. An account id that names no account is
  a 422 on that box, in the preview as in the act. Its state is read off the
  job queue, never stored: open, erasure queued, erasure ran, closed. **The
  erasure closes the request**: `erase_account` ends by closing every open
  request naming the account as erased, so the job and the break-glass
  script both answer it and its year starts the day it ran; `erasure ran` is
  a request its erasure did not close, from before it closed them, and is
  closed by hand. A request open with nothing queued for
  `ERASURE_REQUEST_ATTENTION_DAYS` (14) counts on Attention and sits on the
  queue — those 14 days and the window's 7 are 21, inside the shortest
  month; `erasure_request.close` ends the rest with a reason (erased, no
  account, withdrawn), and a closed row goes a year later by TTL
  (`MongoErasureRequests`, `erasure_requests` on the Atlas grant). The
  earlier reason for not counting requests — that it would take an in-app
  request — does not hold for a log the operator keeps.
- **Audit log**: the operator audit — readable, filtered on the page by a
  subject's whole id (a fragment would browse the subjects) or any part of a
  command's name, editable by nobody, kept four years. It holds what ran: the runner writes the row after
  a command succeeds, so a refused or failed command is not in it.
