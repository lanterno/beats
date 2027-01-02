# Data handling

The full inventory of what Beats stores, where it stores it, and how to get it back out. For a plain-English overview, see [PRIVACY.md](./PRIVACY.md).

## Where data lives

LifePete runs at **lifepete.com** on Google Cloud. Anyone can also run it
themselves with `compose.selfhost.yml`, and that copy keeps its own database. See
Infrastructure in [CLAUDE.md](./CLAUDE.md).

| Layer    | lifepete.com                                                               | Self-hosted (`compose.selfhost.yml`)                                     | What it holds                                        |
|----------|----------------------------------------------------------------------------|--------------------------------------------------------------------------|------------------------------------------------------|
| API      | Google Cloud Run                                                           | A container in the stack                                                 | Stateless — request handling only                    |
| Database | External MongoDB cluster, reached by the connection string Terraform takes | MongoDB container, `beats-mongo-data` volume, not published outside the stack | Every collection listed below                   |
| Web app  | Firebase Hosting, behind Cloudflare's proxy                                | nginx in the same stack, one origin with the API                         | Static assets only                                   |
| Secrets  | GCP Secret Manager                                                         | `.env` beside the compose file                                           | OAuth client secrets, Anthropic API key, infra creds |
| Logs     | Google Cloud Logging                                                       | Container logs (`just logs`)                                             | Request logs (no request bodies)                     |
| Mail     | Cloudflare Email Sending | The server `MAIL_SMTP_URL` names; without one no mail is sent | Each mail's address, subject, time and whether it arrived, for 31 days; the addresses it no longer writes to, for a day, a week or until the operator takes them off |
| Status   | A public JSON file in Google Cloud Storage (`<project>-status/status.json`) | None: the route and the banner only exist where `VITE_STATUS_URL` is set | The current state, a message, what is affected, the last twenty posts; nothing about a person |
| Backups  | None configured in this repo                                               | `just backup <dir>`: a gzipped mongodump archive, taken on demand        | The database                                         |

## What's stored, by domain

### Account and auth

- User document: id, email, display name, created-at; the addresses you have
  proved are yours, with a code sent by mail or by signing in with Google where it is
  Google's own, each with when and, if you let it sign you in, since when (`emails`); the day (UTC, never a
  time) a request last carried the account's credential (`last_seen_on`,
  written at most once a day); and, when the operator has acted on the
  account, its suspension (`suspended_at`, `suspended_kind`, who suspended it
  and the operator's reason — shown to nobody); the moment you or the operator
  last signed the account out everywhere (`sessions_valid_after`, and
  `assistants_valid_after` for its assistants and API keys); and the
  sign-ins a logout ended in about the last month (`ended_sessions`: a random
  id per sign-in and the day the entry lapses, nothing about the browser)
- **Addresses taken off your account** (`former_addresses`): your account id, the address,
  when you had confirmed it if you had, and when it was taken off, or, for a main one you
  never confirmed, another took its place. If a stranger did that, I still find your account by the address you write
  from and, if you had confirmed it, the API still tells it when a way to sign in is to be
  removed or an authenticator app turned off (the three you confirmed first, if there are more). Deleted 30 days after, or with
  the account
- **Account limits** (`account_limits`): one document per account, only when
  the operator has overridden something — a coach budget, write ceilings, an
  import ceiling, webhooks off — with when and by whom. Keyed on the account
  so deletion takes it with the rest
- **The operator's audit** (`operator_audit`): every act through the control
  plane — the command, which operator ran it, the subject as an id (never a
  name or address, so it can outlive the account it names), and the
  subject's state before and after; for a sign-up slow-down, whether it
  covered one network, never which. Editable by nobody; kept four years, the
  platform's default retention, then purged
- **The operator's job queue** (`operator_jobs`): the irreversible work
  waiting out its window — an erasure (seven days), an organisation's
  deletion or a retention purge (one day) — as the serialised command, who
  queued it, when it runs, and its state. The subject is an id here too, so
  an erasure cannot sweep the record of itself
- **The database's size a day** (`database_sizes`): one document per UTC
  day, kept by the job runner for the control plane's pace — per collection
  its name, how many documents it holds and its size on disk, uncompressed
  and in indexes, with when it was taken. Sizes and counts only: no account,
  no content. Kept 400 days, then deleted by a TTL index
- **Where people heard of LifePete** (`heard_of`): one document per week and
  place on a fixed list, with how many people tapped it. No account, no time
  of an answer. Kept 400 days from the week's Monday, then deleted by a TTL
  index
- **Links pressed on the month sheet** (`sheet_presses`): one document per week, link
  and language, with how often it was pressed. Nothing about who pressed it. Kept as
  long, the same way
- **Erasure requests** (`erasure_requests`): one per request to delete an
  account that arrived by mail, logged by the operator the day it arrives so
  the legal month shows before anything is queued — the day it arrived, the
  operator's reference (a ticket number or the mail's date, never a name or
  an address), the account it names as an id or none, which operator logged
  it and when, and once closed, when, which operator (none when the erasure
  closed it) and why (`erased`, `no_account`, `withdrawn`). The account's
  erasure closes the requests naming it, as `erased`, when it runs. Kept
  while open, then a year after it is closed, as the record that the request
  was answered, and deleted by a TTL index. The account is named as
  `subject_id`, so the erasure it asked for cannot sweep the record of it
- **The platform's controls** (`platform_controls`): the switches and limits
  the operator sets through the control plane — per control its name, when a
  pause ends (`until`), the value of a limit or a slow-down, the operator's
  reason (shown to no user), and who set it and when. No account, no
  address. A pause stays, read as open once it has ended, until it is
  cleared or set again; a limit stays until it is cleared. A slow-down on
  one network is a document of its own holding that network's hash (the one
  under *Sign-up network counts* below) and is deleted by a TTL index when
  it ends, at midnight UTC that day at the latest
- WebAuthn credentials: public key, credential id, sign counter, device label, when it
  was added
- **Single sign-on identities** (`identities[]` on the user): per linked
  OpenID Connect provider, its configured id, the `issuer` and `subject`
  the account is keyed on, the `name` and `email` the provider asserts
  (refreshed on each sign-in, shown and never matched on) and `linked_at`;
  and `sso_provisioned` on the user when a provider created the account,
  whose display name then follows the `name` that provider asserts, until you
  set one of your own
- On a credential, an identity or an address whose removal waits its seven days (`going`):
  when it goes, or stops signing in, and when each one it was confirmed with was added. Cleared if you keep it;
  left there, and counting for nothing, if what it was confirmed with goes first
- **An authenticator app** (`second_factors`), where you have turned one on: your account id,
  when you did, its secret (encrypted, see *Encryption*), the 30 seconds that the last code
  you used belongs to, the SHA-256 of each recovery code you haven't used, and, where it is to
  be turned off in seven days, the same two dates as above. If codes by mail ran out in its
  first week, also until when that week lasts (`new_until`). Deleted as it is turned off.
  Where somebody signing in turned it off at once, for want of a code, your account keeps the
  moment, a day later, from which another can be turned on
- Refresh-token records for JWT rotation

No passwords are stored — Beats does not have a password login path.

### Work data

- **Projects**: name, description, colour, category, archive flag, GitHub repo, the local
  folders in which the daemon offers a timer for it (`autostart_repos`), the personal weekly goal (`weekly_goal`,
  `goal_type`, `goal_overrides`), and a `kind` — `day_job`, `freelance` or
  `side_project`. A day job may also carry a **contract**: `terms[]`, each with
  `effective_from`, `schedule_type`, `full_time_hours`, `percentage`, `weekly_hours` and
  a `note`; `holiday_country` and `holiday_subdivision` (ISO codes — the holidays are
  derived from them on request, no calendar is stored); `company_holidays[]`, the
  employer's own days off, each a `date` and the `name` you gave it;
  `holidays_not_given[]`, the dates of region holidays the employer does not give;
  `opening_balance_hours`; `ended_on`; and an optional `vacation` entitlement —
  `days_per_year`, `carry_over` (`all`, `capped`, `none`), `carry_over_max_days`,
  `opening_on` and `opening_days`, the days left on that date as you typed them. The
  vacation figures are derived from it and your absences on request; none is stored.
  On a day job whose contract governs the week,
  `weekly_goal` is cleared at startup: the contract is the goal. An **organisation's**
  project (docs/organisations.md) has `organisation_id` instead of `user_id` and only
  the organisation's fields — name, description, colour, archive flag, kind, GitHub repo,
  category; the goal, those folders and the contract live on each member's
  assignment, below.
- **Absences**: one document per day off on a day-job project — `user_id`, `project_id`,
  `date`, `half_day`, `type` (`vacation`, `sick`, `other`), `note`, and on an
  organisation's project `organisation_id`, the stamp that makes it that organisation's
  record (its note is never read through it). Unique on
  `(user_id, project_id, date)`, so a second absence on a day replaces the first.
- **Balance adjustments**: one document per dated change to a day job's balance —
  `user_id`, `project_id`, `date`, `kind` (`delta`, `reset`, `cap`), `hours` (signed for a
  delta, the target for a reset or a cap), `note`, `entered_by` (the decider's id when an
  organisation managing the contract entered it, null when it is your own; an erased
  decider's becomes a tombstone). Unique on `(user_id, project_id, date)`, so a second
  adjustment on a day replaces the first, except that an organisation's never replaces
  your own. Deleted with the contract.
- **Clients**: one document per client you bill — `user_id`, `name`, `contact_name`,
  `contact_email`, `currency` (an ISO 4217 code), `rates[]`, each an `effective_from` and a
  `rate_minor` (the hourly rate in the currency's minor units: cents for EUR), `archived`
  and `created_at`. The contact's name and email address are a third party's: shown to
  you, sent nowhere. A client is deleted only while no project is billed to it, and its
  billing budget goes with it.
- **Project billing**: one document per billed freelance project — `user_id`,
  `project_id`, `client_id`, and `terms[]`, each an `effective_from`, `billable` and an
  optional `rate_minor` of the project's own. Unique on `(user_id, project_id)`, so a
  second billing on a project replaces the first. Kept apart from the project document,
  which paired devices read. A month's billable hours and amounts are derived from it,
  the client and the sessions on request; none is stored. An outside assistant you
  connected can read those figures through `/api/mcp`, with each client's name and the
  rates, and never a contact, and so can a script with an API key, through `/api/v1`. Pete is
  sent none of it.
- **Billing budgets**: one document per client or billed project you set a limit on —
  `user_id`, `scope` (`client` or `project`), `scope_id`, `unit` (`hours` or `money`),
  `period` (`monthly` or `total`), `limit_hours` or `limit_minor` (the one its unit takes;
  money in the minor units of the client's currency, which is not stored again), a
  `starts_on` on a total, and `warn_at_percent`. Unique on `(user_id, scope, scope_id)`, so
  a second budget on a scope replaces the first. Only the limit is stored: what is spent,
  what is left, the warning and the projection are derived from it, the billing and the
  sessions on request, and no alert is stored or sent. An outside assistant, or a script
  with an API key, can read the limit and those figures; one limited to some projects reads a client's own budget only
  if it was given every project billed to that client. Deleted with its project's billing
  when you stop billing it and say the budget goes too, or with its client.
- **Billable marks**: one document per session you marked billable or not, against its
  project's terms — `user_id`, `beat_id`, `billable`. Unique on `(user_id, beat_id)`.
  Deleted with the session. An assistant is told the hours they come to, not which
  sessions have one.
- **Report links**: one document per link you make for a client to read its own hours
  without an account — `user_id`, `client_id`, `token` (32 random bytes, URL-safe),
  `first`, `last`, `tz` (the zone its days are bucketed in, frozen when the link is
  made), `show_amounts`, `show_entries`, `made_with` (whether the report says which
  app made it) and `created_at`. Unique on `token`, which is
  the one index in the database not led by `user_id`: the reader has no session, so the
  token is what resolves the account. The token is stored as it is read, not hashed —
  whoever can read this collection can read the hours it serves out of the same
  database, and you have to be able to re-open a link you already sent. No figure is
  stored: every hour and amount is derived on each read, from that client's projects
  and sessions alone. Nothing about a reader is recorded — no visit count, no time, no
  address. Deleted when you revoke it or delete its client, and left out of the backup
  on purpose, so an export file carries no live URL to your hours.
- **Beats (sessions)**: start, end, project id, tags, a note, `entered_by` when an
  organisation's decider logged the time for the member (stage 3), and on an organisation's
  project `organisation_id` — the stamp that says the entry is that organisation's
  working-time record, set when it is tracked there (or shared with it when a project is
  connected, from the day chosen) and cleared when the entry is moved to a personal
  project. The organisation's read asks for the stamp and nothing else. Where a retention
  purge took the stamp off, `expired_from` has that organisation's id instead: the entry is
  yours alone and in none of its reads, and the mark says only that it had been on the
  record, so that a contract which counts the hours on several projects goes on counting it
  on your own pages. It is in no answer, export or assistant's read, it goes when the entry
  moves to a project that isn't that organisation's, when the organisation is deleted, and
  with the entry.
  The tags are derived from the daemon's flow windows when a session is logged, stopped
  or its times are edited; an edit over no windows keeps the tags it had. The note is
  written by an import, by the web app's session editor, and by a decider entering time
  for the member. An edit writes the project, start and end it carries, the tags, and the
  note only when it sends one (a string sets it, an empty one clears it); a stop writes the
  end and the tags; neither touches anything else stored.
  Nothing records where a session came from (the timer, a manual entry, the daemon or the
  editor extension).
- **Timer state**: the currently-running beat per user
- **Plans**: weekly plans — a per-project hour target for a given week
- **Webhooks**: target URLs and which timer events they subscribe to. Deliveries
  are fire-and-forget; no delivery log is kept.

### Organisations

None of these is scoped by `user_id` (docs/organisations.md):

- **Organisations**: `name`, `logo_url`, `week_start`, `holiday_country`,
  `holiday_subdivision`, `timezone`, `retention_years` (see *Retention*, below),
  `created_at`, `created_by`, `closes_on` while an owner is closing it, and `read_only_since`,
  which nothing sets yet: since when it can't be changed because its seats are not paid for.
- **Memberships** (`org_members`): one per person per organisation — `organisation_id`,
  `user_id`, `role` (`owner`, `admin`, `manager`, `viewer`, `member`), the `name` and
  `email` the person joined under (the invited address, where one was), `email_proved`
  (whether they had confirmed that address, or have since), `joined_at`, `left_at`, `left_reason` (`left`,
  `removed`, `erased`), and `earlier`: the times they were in before, each a `joined_at` and a `left_at`. After an account is erased, `user_id` is a tombstone
  (`erased:<membership id>`) and the name, the email and `email_proved` stay, as the employer's record.
- **Invites** (`org_invites`): `organisation_id`, `token` (32 random bytes, stored as
  read), `email` or null for a link, `role`, `requires_approval`, `created_by`,
  `created_at`, `expires_at`, `accepted_at`, `accepted_by`, `revoked_at`. The API sends
  no email for them: the inviter passes the token on, and the invitee finds it at sign-in by
  the address on their account, which where mail is sent they must have proved. Deleted with
  the account that accepted it; one nobody took, with the account whose address it names,
  unless another account has that address too and it may be theirs.
- **Join requests** (`org_join_requests`): who used a link with an approval step —
  `organisation_id`, `user_id`, `invite_id`, `name`, `email`, `email_proved`,
  `requested_at`, `decided_at`, `decision`, `decided_by`.
- **Assignments** (`org_assignments`): one per member per project — `organisation_id`,
  `project_id`, `user_id`, `shared_from` (the instant from which the member's hours on the
  project are the organisation's), `assigned_at`, `assigned_by`, `ended_at`, and the
  member's personal half of the project: `weekly_goal`, `goal_type`, `goal_overrides`,
  `autostart_repos`, `contract`, and `contract_managed` while the organisation holds the
  contract's pen, and `reach` where that contract counts the member's hours on all of the
  organisation's projects, with the day it does so from; after an erasure, `balance_withheld` where the organisation's record
  never showed the balance; after a retention purge, `carried`: the first day still kept,
  the instant it began, the balance at the close of the day before it, and whether hours on
  the organisation's other projects may be in that (`counts_others`; see *Retention*, below).
- **Teams** (`org_teams`): a name and `member_ids` — the scope a manager decides and
  reads for (docs/organisations.md, decision 25).
- **Absence requests** (`org_absence_requests`): a day off asked for on a managed
  assignment — project, member, `date`, `type`, `half_day`, a `note` addressed to the
  decider (never in the record), `status` and who decided it with what comment. Deleted
  with the account; the approved absence itself is the record and stays.
- **Timesheets** (`org_timesheets`): one per project · member · month — the `status`, who
  decided and when, the comment or reopen reason, a `history` of every step, and while
  approved the `frozen` figures (worked, with how much of it was on other projects and
  whether the contract counted those, expected, entries, absence days, the balance at the
  close) and, where the contract counted the hours on other projects, `counted_days`: the
  first and last day of each run of days it counted, per project, whether or not anything
  was logged on them, so that they stay locked with the month, and `counted_projects`: the
  ids of the other projects with a session in the figures, earlier months in the balance
  included, and whether a balance kept from before a retention purge may have such hours in it,
  which decide whether an assistant limited to some projects is told them. Both name the member's other
  projects and are in no answer or export, nor told to an assistant; a reopening deletes them
  with the figures. `frozen` is the one place a derived working-time figure is stored,
  deliberately, so an approved month cannot drift silently (decision 23). Kept at erasure under the tombstone,
  as the employer's record of the approval.
- **Audit log** (`org_audit`): `organisation_id`, `at`, `actor_user_id`, `event`,
  `subject_user_id`, `project_id`, `details` — every membership, role, invite, request,
  project, assignment and connection event, every managed contract, absence request,
  timesheet step, entered time, team, merge, closing and retention purge, and an
  erasure. The `details` of an invitation hold the address it names, which goes when the
  account with that address is erased, on the same condition as an invitation nobody took.
  Read by the organisation's owners and admins.

### Intelligence and coach

- **Signals**: what the daemon sent. Its readings, one a minute, and the distractions it
  reported (`flow_windows`), and the timers it offered you (`pending_suggestions`). *Delete
  all signals* in Settings → Daemon deletes all of it. The folder names and languages your
  sessions took from the readings as tags stay on the sessions, and what the coach wrote from
  them stays until you delete the coach's data on its page
- **Focus scores**: per-session scores derived from sessions, computed on request and not stored
- **Inbox items**: surfaced patterns and suggestions
- **Weekly digests**: the generated summary of a week — hours, session count,
  top project, and the observation written alongside them
- **Coach memory**: long-running facts the coach has been told to remember
- **Daily briefs** (`daily_briefs`): each day's brief, with your rating if you gave one
- **Coach chat history**: every prompt and reply, with timestamps
- **Coach usage** (`llm_usage`): each call to the AI, with its model, tokens, cost, what it
  was for and when, never its words. When you delete the coach's data, this month's stays
  until the month is over, because the monthly budget is counted from it

Coach prompts are sent to the [Anthropic Claude API](https://www.anthropic.com/) at the time of the request. Replies and the prompts that produced them are stored in the database.

### Integrations (only if you connect them)

- **Google Calendar**: OAuth tokens and which calendars. Its events are read when they are
  needed and not stored
- **GitHub**: an OAuth token and your username there. Commits are read when they are needed
  and not stored
- **Fitbit**, **Oura**: neither can be connected any more. If you connected one before, its
  tokens and your id there, until you remove them in Settings. Nothing was ever fetched
- **Google Health** (`google_health_connections`): the OAuth tokens, encrypted; which figures you
  allowed; whether Pete may have them; when you connected, when it was last asked and last read,
  and when the access ended. No id or name of yours at Google
- **Biometrics** (`biometric_days`): a row a day. From Google Health: minutes asleep, the share of
  the time in bed, HRV, resting heart rate, and when they were read. A client may also send steps,
  a readiness score and workouts; no app of ours does

### Devices

- **Paired devices** (`device_registrations`): device id, the name given at
  pairing, which app it is (the daemon, the companion, the browser extension or the
  wall clock, as it says when it pairs), created-at, whether it is revoked, and when it last authenticated
  (`last_seen`, written at most once a day)
- **Wall clock**: a paired device like any other. Its last heartbeat (battery, signal, how
  long it has been on) is in the API's memory alone and gone with a restart; its favorites
  and weekly bars are worked out from your projects and sessions when it asks
- **Connected assistants** (`mcp_tokens`): for each token you make in Settings → Integrations for an
  outside assistant, the name you gave it, the SHA-256 of the token (never the token itself),
  when it was made, when the lifetime you chose for it ends (30 days, 90 or a year), the day it
  was last used (a date, written at most once a day), what it may do (`scopes`: `read`,
  `write:timer` if you let it start and stop your timer, `write:notes` if you let it leave
  notes, and `write:time` if you let it ask to change your hours; absent, it only reads) and, if
  you limited it to some projects, their ids (`project_ids`; absent, it reads every project).
  Revoking one deletes it, and so does signing out everywhere unless you keep your assistants;
  one the operator's sign-out ended is deleted the next time it is presented or your list is
  read. A TTL index deletes it once its lifetime ends; one no assistant has used for 90 days
  stops working then, and is deleted the next time it is presented or your token list is read.
  An assistant that signed in has a document here too, with the same fields, but for the hash,
  which is no token's: its name is the one it gives itself, and beside it are `client_id`, the
  https address where it describes itself, and `tz`, your timezone when you connected it, if
  your browser sent one. Which assistants, passkeys, addresses, linked sign-ins and authenticator apps the web
  app has told you of is not in the database: it keeps the assistants' ids, and when each of the others was added,
  in your browser (`localStorage`), for each account apart.
- **API keys** (`mcp_tokens` too): a key you make in Settings → Integrations for a script of your
  own is a document of the same shape, told apart by `kind` (`key`; absent or `assistant`
  otherwise), with the SHA-256 of the key, `scopes` that are always `read`, and `tz`, the
  timezone your browser was in when you made it, which your days are read in unless the script
  names another. It ends and is deleted as a token is. Which keys the web app has told you of is
  kept in your browser too, by their ids.
- **What an assistant that signed in holds** (`oauth_tokens`): one document for each access
  token (an hour) and each refresh token (until the access you gave ends), the SHA-256 of the
  token as its id and never the token itself, with which of the two it is, the document above it
  belongs to, your account id, what an access token may do, when it ends, for a refresh token
  when it was used (`used_at`) and whether what it gave was presented since (`answered`), and the
  hash of the refresh token it was given for (`given_for`). A TTL index deletes each at its end,
  and all of them go with the document above.
- **What assistants changed** (`assistant_changes`): one document for each time an outside
  assistant started, stopped or switched your timer or left a note, and for each change it asked
  for that you approved: the token's id and the name it had then, the site it comes from if it
  signed in (`client_domain`), what was done (`timer.start`, `timer.stop`, `timer.switch`,
  `note.leave`, `session.log`, `day_off.mark` or `plan.set`), the ids of the session and its
  project (of the project alone for a note on one, for days off and for a plan, which has one
  document for each project it set), on a switch those of the session it stopped too, and when;
  never what a note says. You read the latest 50 in Settings, and nobody else is shown them: the
  session itself, an organisation's record and its audit log say nothing of an assistant. Revoking
  the token leaves them. 90 days, then deleted by a TTL index.
- **What assistants ask you to approve** (`assistant_requests`): one document for each change to
  your hours an outside assistant asked for, if you let it ask: the token's id and the name it
  had then, the site it comes from if it signed in (`client_domain`), the project's id with the
  session's start and end, or the days off with their type (vacation, sick or other) and whether
  they are half days, or the week with the hours planned for each project, whether you approved
  or declined it and when, the ids of what your approval wrote, when it was asked and when it
  lapses. It holds no text from the assistant. Only you are shown it, in the app, and the
  assistant that asked is told what you decided. Once its token is revoked or lapses, one still
  waiting is neither shown nor approved. It waits 24 hours, and a TTL index deletes it two days
  after that, approved, declined or neither: three days in all.
- **Assistants' notes** (`assistant_notes`): one document for each note an outside assistant
  left, if you let it: the token's id and the name it had then, the project's id, the
  session's if it is on one, `summary` (1,000 characters at most), `status` (`done`,
  `in_progress` or `blocked`, if given), `next_step` (500), up to ten `references` (300
  each: a commit, a pull request, a file's path) and when. Every assistant of yours that can
  open the project reads them, and so does Pete when asked; no organisation's route and no
  page of the operator's does. Once you have left the project only you read them, in
  Settings. Kept until you delete the note, or the session it is on; they
  follow a session to another project, and a project that is merged or handed back. Revoking
  the token leaves them.

A folder's path or a repository's address that an assistant sends to ask which project it
belongs to is compared with your projects' own and not stored. The document an assistant that
signs in publishes about itself, which LifePete fetches to show you who is asking, is kept in
the API's memory for five minutes and not stored; only its name and address are, as above.

### Short-lived records

Kept only as long as it takes to finish one request, then deleted by a TTL index
(MongoDB's monitor runs about once a minute, so within a minute or so of the time given):

- **Idempotency records** (`mutation_log`): a write's client id under your account, and the
  response the API sent for it, timer start and stop included, so a write retried over a bad
  connection is answered from the record instead of applied twice. 72 hours.
- **Passkey ceremonies** (`webauthn_challenges`): for each time a passkey is asked for, the
  random value it has to sign and what for; when you are signed in, your account id and which
  sign-in asked; when you are signing up, the id your account will have and the address and
  name you typed, with when you confirmed the address if a code was sent to it, since the
  account itself is made only once the passkey is. Taken when the
  browser answers; otherwise five minutes.
- **Single sign-on flows** (`sso_flows`): for each sign-in through a provider, a hash of its
  `state`, the provider, which of our addresses it sends you back to, the nonce, the PKCE
  verifier and, when linking or confirming it's you, the account and the sign-in that asked,
  and what is to be removed or kept if that is what it's for. Taken when the browser comes back; otherwise ten minutes.
- **First sign-ins through a provider** (`sso_sign_ups`): when no account knows who came, what
  the provider said of you, kept while you choose to make an account or to link this to the one
  you have: the SHA-256 of the ticket your browser holds, the provider, its id for you, the
  name and address it gave, whether that address is taken as yours without a code, the id the
  account would have and when you came. Deleted once the account is made; otherwise ten
  minutes, or as long as a code sent for it works, and never more than 30.
- **An assistant's sign-in codes** (`oauth_codes`): when you say yes to an assistant that signs
  in, the SHA-256 of the code it is sent, your account id, the assistant's name and the address
  where it describes itself, the address the code was sent to, its PKCE challenge, what you
  chose (what it may do, the projects, how long), your timezone, when you said yes and, once
  it is used, when, which connected assistant it became and whether it was presented again. The
  code works for 60 seconds; the document goes ten minutes after that. A no, or a page left
  without an answer, writes nothing.
- **Pairing codes** (`pairing_codes`): the hash of a code shown once to pair a device, your
  account id and when you had signed in to the browser that asked for it. Taken when used;
  otherwise five minutes.
- **Codes sent by mail** (`email_codes`), where mail is sent: the
  SHA-256 of the ticket your browser holds, a keyed hash of the code, what it is for, the
  address it went to, when you asked, the tries left and, if you were signed in, your account id and that
  sign-in; when you are signing up, with a passkey or through a provider, the id your account
  will have and the address and name you typed; when you are signing in by email, the address
  as you typed it and an id that is nobody's unless you make an account. Ten minutes; a passkey sign-up's, once the code was right, until 15 minutes after that.
  One you sign in with is deleted as it is used or, where no account has the address, 15
  minutes after it was right, while you say what you want.
- **Sign-ins that wait for a code** (`second_factor_tickets`), where an authenticator app is
  on: the SHA-256 of the ticket your browser holds, your account id, when the sign-in began,
  when the way in you used was added to your account, and the tries left. Deleted once the
  code is right; otherwise ten minutes.
- **How many mails were sent** (`email_code_counts`): a number per UTC day, of codes for each
  mailbox, each network and for all of them, and of changes an account was told of for each
  account, for each address told that it, or its Google account, signs in to one, and for all
  of them; of codes that confirm it's you, for each network, sign-in and account and for all
  of them; and how many codes from an authenticator app were tried, for each account and each
  sign-in, under a keyed hash (HMAC-SHA256 under a key made from
  `JWT_SECRET`) that is new each day. No address and no account id; whoever holds the secret
  can test a guess, as for the sign-up network counts below. 48 hours.
- **Sign-up network counts** (`signup_network_counts`): per hour, per network — the
  visitor's address cut to its /24 (IPv4) or /48 (IPv6), and HMAC-SHA256 of the UTC day
  and that network under the API's signing secret (`JWT_SECRET`) — how many sign-ups
  were started and how many finished. No address, no account id, and nothing that joins
  an account to a network. The hash is one-way only to those without the secret: the
  secret does not rotate, and whoever holds it can match a hash to its network by
  hashing candidates (every IPv4 /24 in seconds, any IPv6 /48 they can guess), on any
  day. The operator's deployment never holds it; the API and whoever runs its
  infrastructure do. 48 hours.

## Encryption

- **In transit**: on lifepete.com, HTTPS to the API and TLS to the MongoDB cluster. Self-hosted, the API reaches MongoDB over the stack's internal Docker network without TLS; the database is not published outside the stack.
- **At rest**: on lifepete.com, the MongoDB cluster's encryption at rest and GCP's for Secret Manager. Self-hosted, only what the host's disk provides: LifePete does not encrypt the Mongo volume or `.env`.
- **Application-level encryption**: the secret of an authenticator app is encrypted a second time (AES-GCM) under a key that is not in the database (`SECOND_FACTOR_KEY`). Nothing else is: Beats does not currently apply a second encryption layer to integration tokens beyond what MongoDB provides. If you need that, do not connect integrations.

## Retention

Beats deletes none of your own records on its own. Beats, notes, the notes assistants left, coach history, and biometrics persist until you delete them or delete your account. The only things that expire are the short-lived records above, which exist to finish a request, a connected assistant and what it holds, and an API key, at the end of the lifetime you chose, what an assistant asked you to approve, three days after it asked, the record of what assistants changed, after 90 days, an address taken off your account, after 30 days, and, once you delete the coach's data, that month's coach usage, when the month is over.

**One bounded exception, for an organisation's working-time record.** An
organisation keeps the hours on its own projects for a retention period —
its own setting, never below the statutory floor of its country (Spain
four years, Germany two; the table and the default of four are
`api/src/beats/domain/retention.py`). When the operator runs the retention
purge (`api/scripts/retention_purge.py` — dry by default, audited per
organisation, scheduled by nothing), rows older than the period stop being
the organisation's record: **your own entries and absences lose the
organisation's stamp and stay yours** (an entry keeps a mark that it once
had it, `expired_from`, which nobody is shown); only a deleted account's tombstoned
rows — and, once the last of them has expired, the membership's name and
email and the assignment's contract that erasure kept beside them —
expired timesheets, decided absence requests and old audit entries are
actually removed. One figure stays: on a day job with a contract, the
balance your expired hours came to, so that the organisation's balance
still adds up. Your timeline never shrinks because an employer's
retention ended.

## Export

`/api/export` returns the authenticated user's data. Nothing is held back behind a tier.

- **`/full`**, a JSON backup (version `1.5`), holds everything a day job's balance and a
  client's bill are made of: every project, archived ones too, with its contract; every
  session; every absence, including one kept from when its project was a day job; every
  balance adjustment; every client, archived ones too; every project's billing; every
  billable mark; every billing budget whose client, or billed project, is still there. With
  them goes every note an assistant left.
- **`/csv/sessions`** is a CSV of the completed sessions alone, with days and times in the
  timezone asked for (`tz`, else UTC).

A day job with a contract also has a monthly timesheet,
`GET /api/projects/{id}/timesheet.csv?month=`, for handing to the employer. Per day it
holds the hours worked and expected, the balance adjustment's kind and what it moved,
the public holiday's name (a company holiday reads `company holiday`, not the name typed
for it), the absence type and half-day flag (never the absence's note), the balance, and how
many of the hours worked were on the organisation's other projects, where the contract counts
those too.
An outside assistant you connected can read the same sheet through `/api/mcp`, and a script
with an API key through `/api/v1`, both with `day off` in place of the absence type.

The same month as a sheet to print comes from `GET /api/projects/{id}/month-sheet?month=`:
those figures, with each day's first start, last end and breaks. An organisation reads such a
sheet for each member and project of its record (`GET /api/organisations/{id}/record/sheets`),
and a member the ones about them (`/visible/sheets`). Nothing of it is stored: it is worked
out from the sessions, absences, adjustments and contract each time.

The JSON backup also has the biometric days, which an import leaves out. Plans, webhooks,
signals and coach history are in neither export; they stay in the
database until deleted. Nor are an authenticator app and its recovery codes, which would be
somebody's way past it in a file, connected assistants, API keys, what assistants asked you to approve and
what they changed, which expire as above.

`POST /api/export/import` takes a `/full` file back, a `1.4` one from before the biometric
days were exported, a `1.3` one from before assistants' notes were, a `1.2` one from before
billing budgets were, a `1.1` one from before billing was or a `1.0` one from before absences
and adjustments were, into the account that sends it.
Re-importing is safe: projects, sessions, clients and assistants' notes are
matched by id, a billing by its project, a billing budget by its client or project, a
billable mark by its session, an absence or an adjustment by its project and date. An import
never deletes, so the account's own billing budgets survive a file without them. The file is
checked whole first, and a file that fails writes nothing: a malformed record, a malformed
id included, is a 422; a billing whose project or client, a billing
budget whose client or project, or a mark whose session, is in neither the file nor the
account is a 422 naming it, but for billing on a project that is an organisation's now,
which is left out first; and a client, a billing or a billing budget that its own route
would refuse, against the file laid on the account (an unknown currency, billing on a
project that is not freelance, a budget on a project billed nowhere, and the rest in
[docs/billing.md](docs/billing.md)), is that route's error, naming the record. A restore is
not asked to confirm a change to a past month. Projects, sessions, clients and notes that
are another account's come in as copies under new ids, and that account's own stay as they are.

The rest goes through the same rules as the app's own writes, in this order: the clients;
the projects, each as a project write; each project's billing; the billing budgets; the
sessions; the billable marks; then absences and adjustments, against the projects as
restored and the `tz` sent; and last the assistants' notes. A project write those rules
refuse (a contract that would strand an adjustment, say) stops the import with that write's
error: the clients and the projects before it in the file are already restored, and nothing
after it is written, no billing, budgets, sessions, marks, absences, adjustments or notes.
Fixing the conflict and importing the file again is safe. A refused absence or adjustment
does not stop it (time off on a project that is no longer a day job, an adjustment outside
its contract): it is left out, and the response lists it under `skipped`. So is a session
that was still running when the file was made, if another timer runs now: an account has one
at a time. So is an assistant's note whose session or project the account does not have.

An API older than the file drops what it does not know without a word: a `1.4` file imported
into an API from before assistants' notes restores everything but the notes, a `1.3` file
into an API from before billing budgets restores everything but the budgets, as a `1.2` file
does into one from before billing.

`POST /api/time-import` writes the sessions in another time tracker's CSV file, with the
projects, clients and billable marks chosen for them, as this app's own records
([docs/time-import.md](docs/time-import.md)). The file is held for as long as a request
that reads it runs: to be shown, after each question about it, and to be imported. Where
the file names more than one person, only the rows of the one the person says they are are
written.

## Deletion

Email <hello@lifepete.com> from the address on your account. I will:

1. Log the request the day it arrives (*Erasure requests*, above), and check that it
   came from an address on the account. Where two accounts have that address and neither
   has proved it, I ask for the account's id, which Settings → Security shows. An address
   confirmed in the last seven days, or taken off the account, is not enough by itself:
   I write to the account's other ones first
2. Queue the erasure from the control plane (`account.erase`, docs/backoffice.md § Jobs).
   It runs seven days later. For that week the account is suspended, so whoever opens it
   is refused with the day it will be erased and how to stop it; writing to the same
   address inside the window, from yours or from any other with the account's id, cancels
   the erasure and lifts the suspension
3. When it runs, the erasure drops every document keyed to your user id across every
   collection above, your credentials, sessions and paired devices among them — except
   the rows that are an organisation's working-time record (docs/organisations.md,
   decision 3): entries and absences stamped with an organisation, your timesheets on
   its projects, the balance adjustments and contract behind a balance it read, and your
   membership's name and email, with whether you had confirmed it, all kept under a tombstone id no account has. It closes the logged request as
   erased
4. Reply to confirm

`api/scripts/erase_account.py` is the break-glass path, for when the control plane
cannot be used: given the account's id, it runs the same erasure at once, with no window.

Backups (if any operational backup exists at the time) roll off on the provider's standard window.

## Changes

This file is versioned in the repo. Material changes show up in `git log DATA.md`.
