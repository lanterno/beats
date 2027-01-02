# Beats API

FastAPI + PyMongo (async MongoDB) — Python 3.15, managed by uv.

## Architecture

```
src/beats/
├── api/          Route handlers + Pydantic schemas
│   ├── routers/  One file per resource — see CLAUDE.md (root) for the full route table
│   ├── errors.py     Unified error envelope: {detail, code, fields?}
│   ├── middleware/   IdempotencyMiddleware (the auth middleware lives in
│   │                  src/server.py; rate limits are decorator-based via
│   │                  slowapi on the routes themselves)
│   ├── schemas.py    Request/response Pydantic models — one name for the wire
│   │                  vocabulary; the billing and organisation sections live in
│   │                  schemas_billing.py and schemas_organisations.py and are
│   │                  re-exported from here
│   ├── mail.py       Whether this deployment sends mail, and the sender if it does (`MailDep`); whether an address signs anybody in (`EmailDoorDep`)
│   ├── email_codes.py The codes it sends, for the routes (`EmailCodesDep`, None where no mail is sent), what each refusal says, and what is put off where none can be sent to an address today
│   ├── notices.py    The mail that tells a person something changed on their account, to their proved addresses, and to a Google account's own when it is linked to an account that hasn't proved it, after the change and never failing it, but for a removal that waits, which begins only once it is told (`NoticesDep`)
│   ├── sso_sign_ups.py   The question put to somebody a provider vouched for and no account knows, and whether an account can be made for them (`ask`, `closed_by`, `SignUpsDep`)
│   ├── instants.py   The instants a request may send: to keep (`Instant`) and to read by (`Bound`)
│   ├── read_only.py  The one gate on an organisation that is not paid for: every write under `/api/organisations` refused, but for those it lists (`ALWAYS_OPEN`)
│   ├── params.py     Query parameters more than one router takes (`MonthQuery`)
│   ├── second_factor.py  The authenticator app for the routes: `signed_in`, where every sign-in but a passkey's ends, what each refusal says, and the app turned off or kept by a way in (`SecondFactorDep`)
│   ├── ways_in.py        The configured providers, and a way in removed or kept once it is signed for, with each refusal: for the passkey's route and the provider's return
│   ├── timer_actions.py The timer started, stopped or switched and its webhooks sent: the one path, for the routes, an assistant and a departure
│   └── dependencies.py
├── domain/       Business logic + models (no framework deps)
│   ├── models.py        Pydantic domain models (Beat, Project, WeeklyPlan, …) — the
│   │                    one name every import site uses; the contract, billing and
│   │                    organisation sections live in models_contracts.py,
│   │                    models_billing.py and models_organisations.py, an assistant's
│   │                    tokens (pasted or signed in for), changes, requests and notes in
│   │                    models_assistants.py, and are
│   │                    re-exported from here
│   ├── addresses.py     What may be an account's email address, when two are one, and whose an invitation to one is
│   ├── ways_in.py       The ways into an account, its passkeys, linked identities and the addresses let sign in: what is left without one, and what it takes to remove one (the older wins, else seven days)
│   ├── second_factor.py The authenticator app on an account, and when it is off if a way in asks for that: the same rule, but a provider's or an address's is at once only in its first week
│   ├── sso_sign_ups.py  Who came through a provider with no account, and how long they are asked what they want
│   ├── mails.py         What is written to people by mail
│   ├── exceptions.py    DomainException hierarchy → unified envelope
│   ├── services.py      TimerService, ProjectService, BeatService, and the project
│   │                    guards the rest share
│   ├── contract_service.py ContractService: a day job read against its contract, its
│   │                    absences and its balance adjustments
│   ├── contract_reach.py Whose contract an hour counts for, where an employer's counts all of the organisation's projects: the one rule (`holder_of`) the member's pages, the record, the lock and a contract write ask
│   ├── reach_guards.py  What the organisation is refused where a contract counts all of its projects (a second one, a purged day, a day off, taking somebody off, a connect), a reach written and taken back if another was given one at the same moment, the approvals such a change marks, and what a choice of hours would do to the balance (`balances_under`)
│   ├── contract_rules.py What a contract write must satisfy, the member's and the employer's alike: the checks, the fields kept when left out, what it does to the balance adjustments
│   ├── contracts.py     Work-contract arithmetic: worked hours by local day, term in force, expected hours, balance adjustments, and one running pass for the balance, its terms and the closes
│   ├── ledger.py        Pure assembly of the project page's weeks (goal, expectation, closing balance and its move, adjustments)
│   ├── vacation.py      Vacation arithmetic: a year of the entitlement from its dated opening, the carry-over, what a day off costs
│   ├── timesheet.py     Pure assembly of a day job's month: a row per finished day, brought and carried forward, off the ledger's one pass; and its CSV, for the route and the MCP resource
│   ├── billing.py       Pure billing arithmetic: rate and flag resolution, lines as runs of days, Decimal half-up per line, the closed-past check (`past_change`)
│   ├── billing_budgets.py Pure billing budget arithmetic: the current period, spend summed month by month over `assemble_client`, the integer state, a running timer's crossing instants, the guarded projection
│   ├── billing_service.py BillingService: clients, project billing, billable overrides, billing budgets and report links, their write-time rules, the month report, one client's range for a link (`client_period`), the budgets' reading, the backup's dry run
│   ├── csv_cells.py     Typed text in a CSV file the API writes, kept from starting a formula
│   ├── currencies.py    The ISO 4217 table: the one source of a currency's minor units
│   ├── organisations.py OrganisationService: membership, roles, invites and requests, the organisation's projects and assignments, connecting a project, leaving, and who may read the record
│   ├── project_merge.py One of an organisation's projects folded into another: each member's assignment, and the order rows and documents go in
│   ├── seats.py         Pure: an organisation's seats at an instant and by month, over the times its members were in
│   ├── hand_back.py     What a deleted organisation hands each member: a copy of each project, and first the balance of a contract that counted several
│   ├── organisation_record.py The record and archive shapes, and the two assemblies that fill them — given the store and the record reader, not a service, and their CSVs
│   ├── employment.py    EmploymentService (extends OrganisationService): managed contracts, absence requests, timesheets and the approved month's lock, admin-entered time, teams and manager scope, the audit read (the admin's, and the member's own `/audit/me`), the scoped record and the compliance CSV
│   ├── approval.py      What approving a timesheet freezes: the month's figures as the organisation reads them, worked out again once the lock is on
│   ├── company_holidays.py The company holidays everybody on an organisation's project has in common, and what a change to them does to one contract
│   ├── member_audit.py  What a member reads of an organisation's audit log: `MEMBER_AUDIT_DETAILS`, the details allowed per event
│   ├── holidays.py      The only importer of the `holidays` package: calendars, regions, and a contract's holiday set (`contract_calendar`, `contract_holidays`)
│   ├── analytics.py     Heatmap, daily rhythm, untracked gaps
│   ├── flow.py          Pure aggregation over the daemon's flow windows: the Insights page's average (the summary route and `get_focus`) and the coach's headline
│   ├── intelligence/    Productivity score, digests, patterns, planning, focus,
│   │                    health — one module each, plus a thin IntelligenceService
│   ├── ports.py         Protocols the domain asks persistence for (narrow by design)
│   ├── assistant_notes.py Leaving an assistant's note: what it may be on, the same one sent twice, the day's ceiling
│   ├── assistant_requests.py What an assistant asks the person to approve (a past session, days off, a week's plan): asked and found again, approved once, each kind checked and written through the app's own services
│   ├── assistant_changes.py Writes down what an assistant changed, for the tools and for an approval
│   ├── project_places.py Pure: the projects a directory or a GitHub repository belongs to, for the daemon's suggestion and `resolve_project`
│   ├── calendar.py      Google Calendar OAuth + event fetching
│   ├── google_health.py Sleep, HRV and resting heart rate from Google Health: the connection, a read when somebody looks, what its answers say (docs/body-data.md)
│   ├── github.py        GitHub OAuth + commit correlation; signing in with GitHub is `auth/github.py`
│   └── utils.py         Date helpers (week-of, ISO conversion)
├── coach/        AI coach — streaming chat, brief generation, memory
│   ├── chat.py, gateway.py, context.py, tools.py, memory.py, …
│   ├── reads/           The tools' handlers, by what they read, each answering with a Pydantic
│   │                    model and the text worded from it; `tools.py` is the registry. Billing
│   │                    (`billing.py`) is an outside assistant's alone, never Pete's
│   ├── writes/          The tools by which an outside assistant changes something (the
│   │                    timer, a note left for the next one) or asks the person to approve a
│   │                    change (`requests.py`), and the writer that records each change;
│   │                    never Pete's
│   ├── reach.py         The repositories of an MCP token limited to some projects, each field of
│   │                    `CoachRepos` named so that a new one needs its limited reader; and what
│   │                    an assistant reads of billing (`build_billing`), limited or not
│   ├── resources.py     What an outside assistant attaches by address: the week, a ledger, a
│   │                    month's timesheet, each repeating a tool or a route
│   ├── timesheets.py    The timesheet among them, with the types every resource is made of:
│   │                    apart because `get_ledger` links to it and `resources.py` reads `get_ledger`
│   ├── views/           What an outside assistant's client may draw the week, today and a ledger
│   │                    with: a page each, put together from one frame and one drawing, given
│   │                    the answer's figures by the client and calling nothing
│   ├── assistant_prompts.py The MCP server's prompts; Pete's own are in `prompts.py`
│   ├── pricing.py       The models' price table and what the cache saved; imports no settings, so the operator reads it
├── infrastructure/
│   ├── database.py      PyMongo async client singleton (Database.connect/disconnect)
│   ├── public_internet.py Whether an address is on the public internet, and a request pinned to one checked: for a webhook and an assistant's document
│   ├── migrations.py    Startup passes: a project without `kind` gets one (a day job its
│   │                    contract too); a day job whose term governs loses `weekly_goal`;
│   │                    an assignment made by a connect gets the `private_before` that says
│   │                    what the member kept back; a pairing code stored with string dates
│   │                    gets BSON dates, or goes if expired; a balance adjustment gets
│   │                    `entered_by`, the employer's read off the audit log; an assistant
│   │                    token made before lifetimes gets the default one; the address
│   │                    invented for an account a provider made stops naming the provider;
│   │                    an organisation's audit log stops naming who was erased; what
│   │                    features taken out had stored is dropped
│   ├── plan_migration.py Startup pass: weekly plans stored under a Sunday move to their Monday
│   ├── organisations.py MongoOrganisationStore — the organisation's own collections, scoped by organisation, never by user_id
│   ├── employment_rows.py MongoEmploymentRows — its absence requests and timesheets, the part of that store employment added
│   ├── organisation_closing.py MongoClosingRows — what a deletion hands back, by person and project, the part of that store that reads a member's rows whatever their stamp
│   ├── organisation_documents.py How those documents are read and written, and the collections that hold a member's own rows
│   ├── organisation_audit.py The audit rows no member's act writes: the erasure's and the retention purge's
│   ├── organisation_records.py MongoOrganisationRecords — its read of beats and absences by its stamp, the other class not scoped by user_id
│   ├── own_approvals.py MongoOwnApprovals — one person's own timesheets and absence requests over that store, the user bound where it is built, for the coach's tools
│   ├── project_references.py Moves where a person names a project outside their rows (a plan's budgets, flow windows, an assistant token's list, the record of its changes, its notes) when it gives way to another
│   ├── account_addresses.py Every account an address may mean, for the operator's lookup, typed confirmation and scripts
│   ├── ways_in.py       MongoWaysIn — an account's passkeys, linked identities and addresses that sign in read as its ways in, from their two collections, and the removal that waits
│   ├── second_factors.py MongoSecondFactors — the authenticator app of an account and the sign-ins that wait for its code, each step one write
│   ├── mail.py          The sender: SMTP over TLS with the standard library, and no settings read
│   ├── email_codes.py   The codes sent by mail and how many were, each step one write; the rules are `auth/email_codes.py`'s
│   ├── sso_sign_ups.py  MongoProviderSignUps — those questions, each under its ticket's hash
│   ├── addresses.py     MongoAddresses — the addresses an account has proved: added, made the main one or removed, each one write
│   ├── leaving.py       The mark on a passkey or a linked identity being removed, so that two removals at once leave a way in
│   ├── erased_names.py  Somebody erased taken out of the invitations nobody took and the audit log, for the erasure and the startup pass, which must not import it
│   ├── erasure.py       Erase an account, keeping each organisation's working-time record under a tombstone
│   ├── repositories.py  MongoStore, the serializers and the one-model repositories
│   ├── project_repositories.py Beats, projects and the approved month's lock; MongoProjectRepository merges a member's assignments in
│   ├── contract_repositories.py Absences and balance adjustments
│   ├── billing_repositories.py Clients, project billing, overrides, budgets, report links
│   ├── assistant_notes.py The notes assistants leave, which follow their session
│   ├── assistant_requests.py What they ask the person to approve, gone some days after
│   ├── oauth.py         The codes and tokens of an assistant that signed in, each under its hash, each step one write
│   ├── signal_repositories.py Flow windows, pending suggestions, biometrics
│   └── database_sizes.py The database's size, kept once a UTC day by the operator's job runner
├── settings.py   pydantic-settings (reads .env / env vars)
├── mail_trial.py `python -m beats.mail_trial ADDRESS …`: one plain mail each, to try a mail server from where it will be used
├── auth/         WebAuthn + JWT sessions; codes sent by mail, with their tries and ceilings (email_codes.py); an authenticator app's (second_factor.py), its secret encrypted (sealed.py); OpenID Connect sign-in (oidc.py, sso_accounts.py), Microsoft's, whose issuer is a template (microsoft.py), and GitHub's, which has no ID token (github.py);
│                 an outside assistant's way in: its tokens (mcp_tokens.py), and signing in —
│                 the request's checks and the documents (oauth.py), the client's own document
│                 fetched (client_metadata.py), the code, the pair and the refresh (oauth_grants.py)
└── server.py     FastAPI app + lifespan (in src/, not src/beats/)
```

## Running

```bash
just run-locally        # uvicorn --reload on :7999
uv run --group dev pytest src/ -v   # Tests (auto-starts MongoDB via testcontainers)
```

## Testing

One hundred and twenty-nine test files cover different layers; the full run takes about 40
seconds, and the root CLAUDE.md carries the count. Four of them were carved
into the rest on 2026-11-06 at the size ceiling (root CLAUDE.md § Conventions)
(`test_api.py`, `test_domain.py`, `test_coach.py`, `test_organisations.py`),
and what suites share is in modules that are deliberately **not**
`test_`-prefixed, so pytest does not collect them and no suite imports
another: `src/api_helpers.py`, `src/organisation_helpers.py`, `src/mcp_helpers.py`,
`src/beats/domain_fakes.py`, `src/beats/coach_fakes.py` and
`src/beats/auth_fakes.py`. Add a shared fixture there, never to a sibling
suite.

- **`src/test_api.py` and `src/test_api_*.py`** — HTTP integration tests against real MongoDB (testcontainers), one file per router area: projects, contracts, the ledger and what the project page reads off it, billing, report links (`test_api_reports.py` — the public read with no Authorization header, the four assertions that a link cannot reach another client, a personal project, an internal id or a running timer, and the made-up freelancer's file imported whole, held to the home page's figures), beats and the timer, the coach, analytics, intelligence, export and backup, accounts and auth, devices, signals, the daemon's suggestions, integrations, SSO, and the MCP server with its tokens (`test_api_mcp.py`: the wall both ways, the protocol over HTTP, every tool's figures against its schema on both protocol revisions, the session lists' pages and days, the account's ceiling and the `Origin` check; `test_api_mcp_reads.py`: single tools against the page's own route, the wall round a member's approvals, and billing with how each currency is written; `test_api_mcp_resources.py`: the resources against the tool or route each repeats, addresses of nothing, and the prompts, on both revisions; `test_api_mcp_reach.py`: the wall round a token limited to some projects, over every tool, resource and repository, and round what it may change; `test_api_mcp_writes.py`: a token's scopes, the timer's tools with each refusal's sentence, `resolve_project`, and the record of changes; `test_api_mcp_notes.py`: the notes assistants leave, from the tool to the app's list, what each follows and the backup; `test_api_mcp_requests.py`: what an assistant asks the person to approve, each kind from the call to the app's own route after the approval, who may decide and when it is too late, and the link opened in the client; `test_api_oauth.py`: an assistant that signs in, from the 401 to the refresh, each refusal, everything that ends it, and the SDK's own client through the whole of it; `mcp_helpers.py` is what they share). `test_api.py` itself keeps what belongs to no one router: the error envelope, what a stop names, the idempotency replay, two accounts' isolation.
- **`src/test_account_controls.py`** — account controls over HTTP (docs/account-controls.md): suspension on both credential branches and at the pairing and report-link doors, sign-out everywhere against `auth_time`, the two last-seen stamps, and the per-account limits; then the platform's controls at the doors they guard, each pause and its expiry (`TestPlatformControlsAPI`), and the sign-up network signal with its slow-downs (`TestSignupNetworks`). Shares `test_api.py`'s harness and billing helpers; the SSO door's suspension test stays with `TestSSOAPI`.
- **`src/test_operator.py`** — the operator deployment's contract (docs/backoffice.md): the fresh-interpreter isolation pins (no `beats.settings` in the operator root; no operator router in `server`), the allowlist and Origin lines, **the wall** (a sentinel in every right-column thing, grepped out of every page), the IAP verifier with a test that fails each of Google's checks on purpose, and Capacity's coach cost kept to recent days, newest first, with what the cache saved at each model's rates. The operator env and the `operator_client` fixture are `conftest.py`'s.
- **`src/test_operator_commands.py`** — the commands and the job queue: the runner's gates (confirmation, role, 404 at queue time for a mistyped subject), the organisation acts behind `ORGANISATION_HAS_OWNER`, and the erasure window's consistency rules (one queued job per subject, no unsuspend around it, a failed queueing leaves nothing standing, the sweep spares the operator's own records, the erasure closes the request that asked for it).
- **`src/test_operator_controls.py`** — the platform switches and limits (`control.set`/`clear`: a pause's end and reason, a limit's value, a network's midnight cap) and the erasure request log: its state read off the job queue, what a reference may be, an id as the audit's subject, and an unknown account id refused on its box.
- **`src/test_operator_capacity.py`** — Capacity's stored half: the daily size kept once a day and once when two runs overlap, figures and names only; a refused keep that logs a warning, pages nobody and leaves the queued job run; the pace and each collection's growth over HTTP; and the cluster's connections, with a refused `serverStatus` that leaves the rest of the page. The pace's arithmetic is `src/beats/test_operator_growth.py`'s, on its interesting inputs, without Mongo.
- **`src/test_operator_reviews.py`** — what a review is told and what an act that changed nothing answers: the day of a job that waits already, and a cancel or a revocation refused when there was nothing to cancel or revoke.
- **`src/test_operator_queue.py`** — which jobs are on the work queue: a failure until its command is queued again, a deletion refused for an owner, and a job whose run died, given up after its third.
- **`src/test_operator_usage.py`** — People and Hours logged: who is counted and what a sign-up nobody finished is, which doors shut out whom, and the hours in each bucket and in the last 30 days.
- **`src/test_operator_headers.py`** — what the back office tells the browser: the content policy's hash of a script written into the page, and the headers on a refusal and a crash as on an answer.
- **`src/test_deploy_freeze.py`** — the deploy freeze: the flag's format, the two commands, a bucket that does not answer, and `decide` in `api/scripts/deploy_lock.sh` run against a stub `gcloud`.
- **`src/test_status_page.py`** — the public status file: a failed write leaving the old file, the generation conflict and a post made between the review and the act, a file that cannot be read refused and a bucket that does not answer said, the commands.
- **`src/beats/test_platform_controls.py`**, **`test_signup_networks.py`**, **`test_operator_health.py`**, **`test_operator_releases.py`** — the pure halves: what control documents mean and the cache's safety, address truncation and the day's key, Monitoring's answers read side by side, the instances counted per revision, and the health cache; release sources merged, read side by side and failing alone, one live build, and the held build to re-run.
- **`src/test_organisations.py`** — the organisations contract (docs/organisations.md), same harness: the lifecycle, an organisation's project on a member's own routes, the record and the member's view of it, and the wall (`TestOrganisationWall`).
- **`src/test_organisations_projects.py`** — an organisation's projects over their life: connecting from a day, leaving and removal with the archive, and what a backup carries.
- **`src/test_organisations_merge.py`** — one of an organisation's projects folded into another: what moves, which side's contract stays, and what refuses it.
- **`src/test_organisations_erasure.py`** — an account erased: what an organisation's record keeps under a tombstone, what goes, and whose an address in an invitation or the audit log is.
- **`src/test_organisations_read_only.py`** — an organisation that is not paid for: every write refused off the API's own list of routes, the few that stay open, a member's own hours; and the times somebody was in, kept as they come back. `src/beats/test_seats.py` counts seats over those on fixed dates.
- **`src/test_organisations_closing.py`** — closing and deleting an organisation (#347), the retention purge, and the project index's plan.
- **`src/test_employment.py`** — employment (stages 3–4): managed contracts and the member's refused writes, absence requests end to end, timesheets (submit, approve-and-freeze, the lock on every write path, changes requested, reopen, the running-timer refusal), teams with manager scope, the viewer, the compliance CSV's breaks, the audit read and admin-entered time.
- **`src/test_contract_reach.py`** — a contract that counts the hours on all of the organisation's projects, on the member's pages: one balance on every page with a project archived and one left, the reads it costs, a reader given only some of the projects, and what it refuses on the others.
- **`src/test_contract_reach_reads.py`** — what Pete, an assistant, an API key and the Insights page say of that contract: 20 h on each of two projects under 40 h meet the week for every one of them, in words about the contract, with no project given the other's hours; and which limited token is told an approved month, by what the month held when it was approved. The wall round a reader without the other project is `test_api_mcp_reach.py`'s and `test_api_public.py`'s.
- **`src/test_contract_reach_organisation.py`** — the same contract on the organisation's side: the record's balance against the member's own page whatever became of the projects, an approved month that is marked or refused on every write path and stays closed on the other projects when the contract changes afterwards, what a retention purge took and the member then edits or moves, a contract left on a project that is no day job, two reaches written at the same moment, the other project's paper that names the contract, and each refusal with its way out.
- **`src/test_contract_reach_closing.py`** — the balance such a contract is handed back with when the organisation is deleted: after a reset, after its end, for somebody who left months before, for a member whose day is not the organisation's, and by a deletion stopped at each step and run again.
- **`src/test_employment_holidays.py`** — one list of company holidays for everybody on a project: whose contracts it writes, what stays as it was, a refusal that writes none, a change landing while it writes, the marks on approved months, a manager's scope.
- **`src/test_employment_close.py`** — the balance an approved month stores, against the member's own timesheet of it, over a year of month ends: weekdays, weekends, a holiday, a day off and half of one, and a payout on the 1st. A session or a timer that lands while the month is being approved. And the balance of somebody taken off a project, which stops on that day.
- **`src/test_employment_audit.py`** — the member's own audit read (`/audit/me`): only entries about the caller, no ids, details through `MEMBER_AUDIT_DETAILS`, former members included.
- **`src/beats/test_models.py`, `test_analytics.py`, `test_intelligence.py`, `test_planning.py`, `test_focus.py`, `test_services.py`, `test_project_service.py`, `test_project_aggregations.py`, `test_health_integrations.py`, `test_dev_integrations.py`** — pure-Python domain tests, one file per domain module under test, over the in-memory fakes in `domain_fakes.py`. `test_services.py` also holds the one timer stop against the real beat repository, for a write that lands while the stop reads the flow windows.
- **`src/beats/test_contracts.py`** — the work-contract arithmetic on its interesting inputs, balance adjustments among them, plus one round trip through the absence repository.
- **`src/beats/test_contract_reach.py`** — whose contract an hour counts for on fixed dates: another contract that comes and goes, an assignment that ended, a term that owes nothing, two at once, what was kept back, and which contracts a write moves.
- **`src/beats/test_ledger.py`** — the ledger assembly on fixed dates: a term change, a vacation week, `ended_on`, balance adjustments and a settlement, the row-to-row balance proof.
- **`src/beats/test_compliance.py`** — the compliance warnings on their boundaries, over synthetic records: exactly ten hours or eleven hours' rest is lawful, the day and the night between are the person's across projects, the first day read has no rest to judge, a day can carry both warnings. The CSV's shape stays in `test_organisations.py`.
- **`src/beats/test_timesheet.py`** — the monthly timesheet on fixed dates: four months worked out by hand (a mid-month start and term change, weekend work, a vacation week, a half day, a payout, Easter), the month-to-month and row-to-row proofs, the range's clipping, the null rule under an objective term.
- **`src/beats/test_billing.py`** — the billing arithmetic on fixed dates: rate and flag resolution at both levels, lines as runs of days, bucketing by the local start day across midnight, month ends and DST, the running timer and a beat that ends before it starts, half-up rounding in JPY, EUR and KWD, totals that are sums of lines, who a report lists, the closed-past check, and the term lists' validators.
- **`src/beats/test_billing_budgets.py`** — the billing budget arithmetic on fixed dates: a run across a month boundary summed month by month (2.02 h, not 2.01), the monthly reading equal to the month report, project beside client scope, overrides, a late beat in Berlin, the integer thresholds and the floored percent, unpriced hours under a money budget, an upcoming total, a running timer's crossing instants (a rate change at midnight, an override of false, two timers, a DST night), every projection guard and the 28-day window, and the model's unit, period and warning rules.
- **`src/beats/test_project_places.py`** — which project a directory or a GitHub repository belongs to: the nearest listed path, a path written another way, every form of a repository's address.
- **`src/beats/test_vacation.py`** — the vacation arithmetic on fixed dates: the opening on a contract started years before it, each carry-over rule, the end year's pro-rating and rounding, which days cost leave.
- **`src/beats/test_migration.py`** — the startup passes: the one that gives every project a `kind` and derives a day job's contract from its goal history, the one that then clears the personal goal the contract replaced, the one that moves weekly plans stored under a Sunday to their Monday, and the one that gives pairing codes stored with string dates the BSON dates their TTL index expires.
- **`src/beats/test_coach*.py`** — the coach against scripted Anthropic responses, by surface: usage and cost (`test_coach.py`), the gateway in the round, briefs, memory, the chat loop, the tool dispatch (`test_coach_tools.py`) and the tools over weeks, days off, focus and approvals (`test_coach_reads.py`), the context builders and the day context — over `coach_fakes.py`; and `test_coach_nudges.py`, the nudges' rules at their boundaries (Wednesday, the last day, each threshold, DST, the timezone deciding today, 21:59 against 22:00) and the gather step over in-memory reads.
- **`src/beats/test_auth.py`** — the session manager (`auth_time` included), and token revocation.
- **`src/beats/test_webauthn.py`** — `WebAuthnManager`'s options and refusals, the Mongo credential storage, and the `JWT_SECRET` and `FORWARDED_ALLOW_IPS` validators. Both over `auth_fakes.py`.
- **`src/test_api_addresses.py`** — whose an address is (docs/account-controls.md § Addresses): an invitation to one that somebody has proved, and the operator's lookup and typed confirmation where two accounts carry one. `src/beats/test_addresses.py` is the normal form on its interesting inputs, and what a mail can be sent to.
- **`src/test_api_own_addresses.py`** — the addresses on an account: one added by its code, made the main one, removed, each refusal, who is told by mail, and two changes at once.
- **`src/test_api_account_notices.py`** — what is told by mail as a passkey, linked sign-in, assistant or device is added and as a way in goes or stays, to whom, with no name anybody chose in it; and that a removal that waits begins only once told.
- **`src/test_email_codes.py`** — codes sent by mail against real Mongo: the tries, whose a code is, the day's ceilings, each with many requests at once, and that nothing kept says a code or an address.
- **`src/test_api_email_sign_in.py`** — signing in by a code sent by email, over HTTP: the same answer whoever has the address, one session of one code, the app's code after it, an address on no account (an account made once, or it is let open one they have), and what is put off once the day's codes are spent.
- **`src/test_api_sign_up_codes.py`** — a passkey sign-up where mail is sent, over HTTP: no account before the code, the same answer whoever has the address, one account of two tries, an older web app, and what is refused without mail.
- **`src/test_api_passkeys.py`** — whole passkey ceremonies over HTTP with a passkey held in software (`beats/soft_passkey.py`, which really signs): what signing up leaves, who may finish which ceremony, and an account with no passkey that is still somebody's.
- **`src/beats/test_ways_in.py`** — what it takes to remove a way into an account: who removes whom, the 90 days, what is left, two removals at once, and the store's marks against Mongo. **`src/test_api_ways_in.py`** is the same over HTTP, with passkeys that sign and a provider that answers: at once, in a week, kept, and each way to confirm it's you with what it refuses.
- **`src/test_api_second_factor.py`** — the authenticator app over HTTP, with real codes: no session from a provider without one, who makes a session at all, a code and a ticket used twice at once, the day's tries, what confirms it's you, turning it on, and who turns it off and when.
- **`src/beats/test_accounts.py`** — the account auth-state cache's safety properties and the account service's rules, the erasure wording among them.
- **`src/beats/test_sso.py`** — OpenID Connect sign-in against `src/fake_idp.py` (a scripted provider, real RS256 tokens) and the account rules.
- **`src/beats/test_microsoft_sign_in.py`** — signing in with Microsoft against `fake_idp.py`: which issuer a directory's token may name, which keys sign for it, whose account is a company's, and which class each configured provider gets.
- **`src/beats/test_github_sign_in.py`** — signing in with GitHub against `src/fake_github.py`, which refuses with a 200 as the real one does: the account's number and never its username, and what each refusal is taken for.
- **`src/test_api_sso_sign_ups.py`** — a first sign-in through a provider, over HTTP: the question and what it says of nobody, an account made once with an address shown to be theirs, the same identity linked to an account they had, how long the question waits, and the operator's pause and slow-down at that door.
- **`src/beats/test_client_metadata.py`** — the fetch of a client's document: which addresses are public, which a client may have, that the address checked is the one called, and the answers it does not take.
- **`src/beats/test_webhook_delivery.py`** — a webhook's delivery: the address checked is the one called, by the host's name; a name pointed inward since it was registered is not called; no redirect is followed; and a self-hosted instance's private addresses. Registering one is `TestWebhooksAPI`'s.
- **`src/beats/test_mail.py`** — the mail sender against a scripted server on this machine: one recipient, no certificate nobody vouches for, and neither address nor text in a log. `conftest.py` blanks the two mail settings and refuses any other server.
- **`src/beats/test_middleware.py`** — idempotency middleware, no DB.
- **`src/beats/test_device_access.py`** — the device-verdict cache.

Harness:

- `conftest.py` starts a `MongoDbContainer` via testcontainers, sets `DB_DSN`/`DB_NAME` env vars
- The `test_client` fixture creates `TestClient(app)` inside a `with` block (triggers lifespan)
- The `mongo` fixture is one session-scoped `MongoClient` shared by every fixture below it
- `_indexes` builds the index set once per session by calling the production
  `ensure_indexes()` directly, so the harness cannot drift from what the app creates
- `clean_db` empties collections between test classes with `delete_many({})` rather than
  dropping them — a drop takes the collection's indexes with it, and rebuilding the full
  index set per class is what used to exhaust mongod's file descriptors and crash it
  mid-run. Per-test cleanup goes in autouse fixtures inside each test class (see
  `TestAccountAPI._reset_account_state` for the pattern)
- An autouse `_reset_rate_limiter` fixture clears the slowapi store before every test so rate-limit-exhausting tests don't bleed into the rest of the suite
- Coverage threshold: 65% (`--cov-fail-under=65`)
- Set `BEATS_TEST_ENV=1` to skip testcontainers (uses whatever `DB_DSN` is configured)

Before adding a test, see **What to test, and what not to** in the repo-root
`CLAUDE.md` — in particular that configuration, framework behaviour, and
whatever a mock was told to return are not worth pinning.

## Key Patterns

- `Database` is a singleton; `connect()` is called in the FastAPI lifespan, not at import time
- Settings use pydantic-settings: env vars override `.env` file values
- Auth: All endpoints require JWT Bearer token (WebAuthn sessions). Public paths: `/api/auth/*`, `/health`, `/api/device/pair/exchange` (the daemon's pairing-code redemption — unauthenticated by design, rate-limited at 10/min), `/api/reports` (a report link, read by a client with no account — the token, sent in `X-Report-Token` and never in the URL that Cloud Run logs, is the whole authorisation, rate-limited at 30/min; it is the only public path that serves a user's data, and `routers/reports.py` opens with the rules that let it), and five whole paths an assistant signs in through (`PUBLIC_PATHS` in `auth/oauth.py`: the `/.well-known/oauth-*` documents, `/api/oauth/token` and `/api/oauth/revoke`)
- Rate limits (slowapi, `limiter` in `routers/auth.py`) key on `request.client.host`, which `ProxyHeadersMiddleware` (outermost in `src/server.py`) sets to the right-most `X-Forwarded-For` entry not written by a proxy `FORWARDED_ALLOW_IPS` names — required, no `*`, checked in `settings.py`. Every launch command passes `--no-proxy-headers`, so uvicorn's own copy stays out of it. In tests, `TestClient(app, client=("169.254.169.126", 443))` stands behind Cloud Run's front end (`TestRateLimiting`). The counts are per instance, which is a decision recorded beside the limiter, not an oversight.
- MCP tokens (docs/mcp.md) are opaque (`lpm_…`, stored as a SHA-256 in `mcp_tokens`, behind `limited:` when the token is limited to some projects, so that a release without the limit refuses it) and a third branch in the middleware: one reaches `/api/mcp` and nothing else, and `/api/mcp` takes nothing but one. They are made and revoked under `/api/account/mcp-tokens`, which only a session reaches, and making one takes a sign-in from the last ten minutes, as adding a passkey, linking an identity and pairing a device do (`beats/api/fresh_sign_in.py`, docs/account-controls.md § Fresh sign-in); each lapses at its chosen lifetime or after 90 days unused (`McpToken.ends_at`). One with `project_ids` reads those projects only, through `coach/reach.py`'s repositories (a condition in `MongoStore._q`), and is not offered a tool whose `by_project` is False. Billing (`get_billing`, `get_billing_budgets`, scope `read`) is on the `mcp` door only and read through `ToolContext.billing`, which the MCP server builds and no coach path has, since PRIVACY.md promises that Pete is sent no money; a limited token is told a client's own budget only when every project billed to that client is given. A token's `scopes` are set when it is made: `read`, always, and `write:timer`, `write:notes` and `write:time`, each without the others; a tool declares its `scope` with no default, and one the token does not reach is neither listed nor known. A change goes through `timer_actions.py` like the app's own, over `reach.py`'s timer service, and leaves one row in `assistant_changes` (90 days, read at `/api/account/assistant-changes` by the person alone). A note (`leave_note`, `assistant_notes`) is kept beside the person's own and never in a `Beat`, is read back quoted as a record of what an assistant said (`coach/reads/notes.py`), goes and moves with its session (`BeatService`), and is listed and deleted at `/api/assistant-notes`, which no device and no MCP token reaches. A change to the figures (`log_session`, `mark_day_off`, `set_plan_targets`, scope `write:time`) is never written by the tool: it makes a row in `assistant_requests` (24 hours, then gone within days), and the person's session approves or declines it at `/api/assistant-requests/{id}`, which writes it through `BeatService`, `ContractService` or the plan over the token's projects (`reach.py`'s `build_asked_changes`, which also checked it when it was asked); the same call again answers what they decided for as long as the row is kept, and asks anew only with `ask_again`, and a client that said it can open links is given the page once, on the 2026-07-28 revision only. An account has one running timer by a unique partial index (`one_running_timer`), which is what two starts at once meet. The server itself is `beats/api/mcp_server.py`, the `mcp` SDK's stateless Streamable HTTP transport run from the lifespan, serving `coach/tools.py`'s `mcp` door: each answer as text and as `structuredContent` matching the tool's schema (a day job's ledger with a link to its timesheet besides, `Answer.links`, on revisions from 2025-06-18), `coach/resources.py`'s resources (the week, a project's ledger, a month's timesheet) and `coach/assistant_prompts.py`'s prompts, 120 calls a minute per token and 300 per account, and 403 `ORIGIN_FORBIDDEN` for a web origin outside `origins`.
- An assistant that signs in (docs/mcp.md § Signing in) gets a row in `mcp_tokens` like a pasted token's, its grant, so everything above holds for it; `client_id` and `tz` are what it has besides, and its `token_hash` is no token's. What it presents is an access token (`lpa_`, an hour) found in `oauth_tokens`, and `find_presented` (`auth/oauth_grants.py`) is where the middleware turns either kind into the row. A refresh token (`lpr_`) is used once and the next is derived from it under `JWT_SECRET`, so a repeat gives the same one; reuse ends the grant once the first answer was used and a minute has passed. Deleting a grant goes through `MongoMcpTokenRepository`, which deletes its tokens too. The consent routes take the page's raw query string and read it from scratch each time; a new check on a request goes in `AuthorizationRequest.check` (told to the client) or `read_request` (told to the person, sent nowhere). `/api/oauth/token` and `/revoke` answer RFC 6749's JSON, the one exception to the error envelope. The API's address is `settings.api_origin`, never the `Host`. A client's document is at an address a stranger chose: fetch one only through `auth/client_metadata.py`, which checks that it is public and connects to the address it checked.
- Device tokens (daemon, wall-clock) are a separate JWT type; the auth middleware allows them only on paths in `DEVICE_ALLOWED_PREFIXES`, plus GET/HEAD on `DEVICE_READ_ONLY_PREFIXES` (see `device_may_reach` in `src/server.py`). Adding a new daemon-reachable path means appending to one of those tuples — the read-only one when the prefix also carries writes a device shouldn't make (as `/api/coach/memory` carries delete and rewrite). `DEVICE_REFUSED` names what no device may do under a prefix it otherwise may use: deleting what the daemon sent, or a phone.
- Error envelope: every non-2xx response carries `{detail, code, fields?}`, but for `/api/oauth/token` and `/revoke`. Routers can override the auto-mapped code by raising `HTTPException(detail={"code": "X", "message": "..."})` — see `coach.py` and `auth.py` for examples.
- Multi-user: Each user's data is scoped via `user_id` field on all collections. Repos accept `user_id` in constructor. The exceptions are named: `MongoProjectRepository` also reads the organisation projects the user is assigned to (`project_repository_for`), and `infrastructure/organisations.py` is scoped by organisation, never by user — every route under `/api/organisations` resolves the caller's membership first.
- Passkeys: `/api/auth/register/*` is the sign-up door, and never signs in to an
  existing account: matching one by email is how it would be taken over. With mail on
  (`EmailCodesDep` is not None) a code proves the address first and the account is made
  with it in `emails`; without, an address an account was made with is 409
  (docs/account-controls.md § Signing up with a code). An account that wants a second passkey uses `POST /api/account/credentials/start`
  and `/verify` instead: the same ceremony behind a session, so the account is the
  token's, and no second token is issued. A ceremony is finished by whom it was started
  for (`auth/challenges.py`), and a sign-up makes no account until its passkey checks
  out. Removing one, a linked identity or an address's say is signed for by
  another and goes through `domain/ways_in.py` alone, which every sign-in asks too
  (docs/account-controls.md § The ways into an account).
- A log line that names an account's id, but for the URL of the request it is about, is on a rare event that PRIVACY.md lists (§ Logs, *never in ordinary use*): a new one is added there, or says what happened and not to whom.
- `auth_info` fixture in conftest.py creates a test user + JWT for integration tests
- The `date` type from `datetime` is imported as `date_type` to avoid Pydantic field-name clashes

## Linting

```bash
uv run --group dev ruff check       # Lint
uv run --group dev ruff format      # Format
uv run --group dev ty check         # Type check (ty has suppressed warnings for PyMongo/Pydantic)
```
