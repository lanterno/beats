# Organisations

> LifePete is a personal tracker: one person, their projects, their time. An
> **organisation** is a party that owns projects and reads the hours on them
> — an employer, a team, a client big enough to want its own view. A person
> has **one account and one timeline**; joining an organisation adds its
> projects to that timeline, marked, and shows the organisation the hours on
> them and nothing else.

This is what the organisations epic (#353) has built: the foundations (stage
2, decisions 1–20), employment (stage 3) and scale (stage 4, decisions 21–30),
three settled after (31–33), three more on 2026-12-08 (34–36), and one on
2026-12-15 (37). It records the decisions the build rests on, so later work
does not re-litigate them. Stage 1, clients and billing, is in
[billing.md](billing.md). What is not built yet, and why each piece waits, is
in [roadmaps/organisations.md](../roadmaps/organisations.md).

---

## The four rules

Everything below keeps these, and they are the reason the architecture has
the shape it has.

1. **One person, one account, one timeline.** Joining never creates a second
   account, never moves data, never needs another login. Leaving every
   organisation leaves the account as it was.
2. **Every project has exactly one owner** — the person, or an organisation.
   What anyone else sees follows from that.
3. **Hours, not the person.** On its own projects an organisation sees start,
   end, duration, the entry's note, absences (date, type, half day), and the
   contract on the project — its terms and its balance (decision 32). Flow
   scores, apps, repos, idle time, biometrics, the coach and its memory, what a
   member's assistants noted or asked for, calendar, insights, tags and
   personal projects — including their existence — never cross. No setting
   changes this.
4. **Nothing is retroactive without consent.** Connecting a project the
   person already tracks shares history only from a day they choose.

And one that follows: **the person can always see what the organisation
sees**, on the "What Acme can see" page, which is the organisation's own read
narrowed to them — not a description of it.

---

## Decisions

The roadmap left three open and gated the stage on them. They were settled
first, then the model was built on them.

1. **The note crosses; tags do not.** Rule 3 names the entry's note, and the
   organisation reads it. The marker the epic asked for goes wherever a
   note is *shown* on an organisation's project — beside it, "Acme can read
   this note" (`TodayFeed`, `WeekDays`) — and, since #348, on the inputs
   that write one: the web app's session editor, where the marker describes
   the input itself and follows the project picked, so nobody writes
   something personal without seeing who reads it. (The companion's
   "How did it go?" sheet went; the one line its Mac shortcut opens, to add to
   the note, carries the marker since 2026-11-16. The API's wire rule —
   a string sets, an empty string clears, omitted keeps — means a client
   without the input cannot erase a note.) Any other surface that brings a
   note input back ships the marker the same way.
   The contract's free text carries it too, since a decider reads the whole
   contract on an organisation's project (decision 32): a term's note says
   "Acme can read this note" and the company holidays "Acme can read these
   names". A request for time off says who reads its note: whoever decides
   it, an owner, an admin or the member's team's manager.
   Tags are derived from the daemon's flow windows — how someone worked, not
   what on — and stay on the far side with the flow scores. An absence's
   note never crosses either; an absence is its date, type and half day, as
   the timesheet already had it.
2. **No live presence, in this stage or any other.** The organisation's read
   takes finished entries only and carries no `running` flag, as 1c's report
   link does, so an employer cannot learn from its working-time record
   whether someone is at their desk now. The roadmap weighed "off by default,
   on with consent" and found it the one feature most likely to read as
   surveillance to the works councils this sells to. Not built, not planned.
3. **Erasure keeps the working-time record, and only that.** Deleting an
   account was total; now the rows an employer may be bound to keep survive:
   entries and absences stamped as an organisation's (start, end, project,
   note; date, type, half day), the balance adjustments and the contract behind
   a balance it read, and the name and address it knew the person by on their
   membership. Their `user_id` becomes a tombstone no account ever has,
   `erased:<membership id>`, one per organisation, so the record still groups
   one former member's rows and nothing in the system can be scoped to them.
   Tags, absence notes, what the person's assistants noted or asked for, the
   personal goal and local repo paths go with the account. So do the invitation
   they took, and any that nobody took to an address of theirs, from any
   organisation; the audit log's line on each stays, without the address. Where
   another account has that address too and it may be that one's, the invitation
   nobody took stays, and the address stays in the log. An organisation they
   asked to join and never did has no membership to name a tombstone after: its
   log says `erased` where it said who
   (`infrastructure/erasure.py`, `scripts/erase_account.py`). This is why
   "this row is an organisation's record" is a **property of the row**
   (`organisation_id` on the beat and the absence) and not a join through a
   project that is itself being deleted.
   "Behind a balance it read" is meant exactly. On a project connected with
   history kept back (decision 7) the record withholds the balance, so no
   adjustment there is kept. Erasure asks the record's own question before it
   deletes anything and marks such an assignment `balance_withheld`: the
   kept-back rows that withheld the balance go with the account, and until
   2026-11-15 their going made a balance appear that the organisation had never
   been shown, its expected hours counted from the contract's start and its
   worked hours only from the share day.

Then the model's own:

4. **Only `projects` gets a second owner.** `MongoStore._q` stamps `user_id`
   on every query of the repositories built on it (twenty-one now); stage 2
   widened exactly one. `MongoProjectRepository` reads a person's own
   documents plus the organisation projects they hold an active assignment
   to, and the others are untouched: a beat on an organisation's project is
   still the member's own document, user-scoped.
5. **An organisation's project document carries the organisation's fields and
   nothing personal.** `ORGANISATION_FIELDS` — name, description, colour,
   archived, kind, GitHub repo, category — live on the document, with
   `organisation_id` and no `user_id`. `PERSONAL_FIELDS` — the weekly goal
   and its overrides, the local folders in which the daemon offers a timer, and
   the contract (which stage 3 let the employer write without moving it,
   decision 21) — live on the member's **assignment**, so two
   members of one project each keep their own, and so a document that
   reaches every paired device of every assigned member carries no one's
   repo paths. The repository merges the two on read into one `Project` and
   splits them on write; a member's write that changes an organisation field
   is a 409 `ORGANISATION_PROJECT` naming the field, and an admin writes
   those fields through the organisation's own routes.
6. **The contract lives on the member's assignment.** Stage 2 left the member
   its only writer, and stage 3 let the employer take the pen (decision 21).
   The grain was already per person, which is the grain a contract has, so
   stage 3 changed who may write and not where it lives.
   `docs/work-contracts.md` decision 1 — the day-job project *is* the contract
   — stands for a personal day job and is read through the assignment for an
   organisation's. By itself it counts the hours on that one project. An
   employer who manages it can have it count the member's hours on all of the
   organisation's projects (decision 39); the managed-contract dialog asks
   which, and the member's page says which it is.
7. **The organisation's read is keyed on its own stamp.** A beat or absence
   written against an organisation's project is stamped `organisation_id` by
   the service that writes it (`TimerService.start_timer`,
   `BeatService.create_beat` / `update_beat`,
   `ContractService.record_absence`, and from stage 3 the employer's
   `EmploymentService.enter_time` and an approved absence request), and moving
   a beat to a personal project clears the stamp. `MongoOrganisationRecords`
   reads `{organisation_id, project_id ∈ its projects, end ≠ null}` — the one
   unscoped reader, in the shape of 1c's `MongoReportLinkLookup`. Beside the
   record it answers only two yes-or-no questions over the same stamp (whether
   a stamped timer still runs inside a month being approved, decision 23;
   whether a member has unshared rows on the project, decision 16) and reads
   the balance adjustments on an assigned member's project, which carry no
   stamp and make up the balance it is shown. A flow score, a tag, a biometric
   or another member's personal project is unreachable because the query for
   it is never made (`TestOrganisationWall`), not because a filter removed it.
   A beat on the organisation's project *without* the stamp — moved there by
   hand in the database, or before a connected project's `shared_from` — is
   not read.
   What a connect kept back is written down, as `private_before` on the
   assignment (and the day beside it, since an absence is dated and not
   timed): `shared_from` could not do it, because an ordinary assignment sets
   it to its own instant and a reassignment moves it forward, so it cannot
   tell a day somebody held back from a day the organisation has always
   owned. `organisation_stamp` is the one place the rule lives, and every
   write goes through it — an edit to a pre-share entry stamps nothing, and
   one that moves a shared entry back out of the range clears the stamp it
   had. On a project the organisation has owned all along `private_before` is
   null and a back-dated entry is its record like any other: the member could
   not have tracked on it before they were assigned, so a date before the
   assignment is late work and not history. Both sides are told in those
   words: the dialog that assigns members and the member's project page say
   that earlier days are included, and a day is named on the page only where a
   connect kept something back, with the time where that was the middle of a
   day. After a merge (decision 28) that line stands beside rows from before it
   that were the record already, and the page says so, going by their stamps. A startup pass
   (`mark_connected_assignments`) gives the field to the connects made before
   it existed, read out of the audit log.
8. **Connecting hands the document over and stamps the chosen history.** The
   personal fields move to a new assignment with `shared_from` = local
   midnight of the chosen day (or now, to start fresh); the document loses
   `user_id` and its personal fields and gains `organisation_id`, keeping its
   id, so every beat, absence and adjustment stays where it is (rule 1);
   then the member's own beats from that instant and absences from that day
   are stamped. A project billed to a client stays personal (409
   `PROJECT_HAS_BILLING`): billing is the person's, and an organisation's
   project is billed by nobody here (409 `ORGANISATION_PROJECT` on the
   billing route). Connecting creates a project the organisation did not
   make, named as it was; folding it into one the organisation already
   has is a second, deliberate act — the merge, decision 28 — never the
   connect's own.
9. **Leaving and removal end the assignments and move nothing.** The
   membership and every active assignment get an end instant; the project
   is then not found through the member's routes — which is how tracking
   stops, on every surface, with no new rule — and leaves their list. The
   stamped rows stay: the organisation keeps its record under `/record`, and
   the person keeps their own rows, read through their own user-scoped
   repository, as the read-only "Acme (left)" archive with a CSV. Rejoining
   reopens the membership; assignments are made again by an admin, and so
   are places in teams: leaving and removal take the person out of every
   team, since a team is a manager's scope (decision 25) and a former
   manager re-invited as one would otherwise get their old scope back
   unasked. A manager's narrowed record then no longer lists them, past
   months included; the whole record, which owners, admins and viewers
   read, still does.
10. **Roles are owner, admin, member, each including the ones below.**
    Admins run members, invites, requests, projects, assignments, settings
    and read the record. (Stage 4 put manager and viewer between admin and
    member, with rights read off capabilities rather than the ladder, and
    shared the record with them: decision 25.) The owner role is given and
    taken by owners only, no invite carries it, and the last owner can
    neither leave, be removed
    nor be demoted (409 `LAST_OWNER`). A non-member and an unknown
    organisation read the same, 404 `ORGANISATION_NOT_FOUND`; a member
    without the role is 403 `ORGANISATION_ROLE_REQUIRED`. (Amended with the
    control plane, 2026-11-04: for an organisation with **no** owner, and
    only then, the platform's operator can grant the owner role — to the
    requester who asked by mail, and only one holding the highest role any
    active member holds (409 `REQUESTER_NOT_HIGHEST`). While an owner
    exists, suspended or not, every operator act answers 409
    `ORGANISATION_HAS_OWNER`: the organisation can act for itself.)
11. **The API mails no invitation, and hands out no token.** An invitation to an
    address is a token the inviter passes on, and only the account holding
    that address can take it (anyone else gets 404): the one that has proved
    it, as any of its addresses, or while nobody has, one whose main address
    it is ([account-controls.md](account-controls.md), *Addresses*). The invitee also finds
    at sign-in, under `/invitations`, *who* has invited them and as what —
    but not the token: without mail an address is not verified at sign-up, so
    whoever registered it first must not be handed the way in. Joining takes
    both the link and the address. (2026-12-16) Where a deployment sends mail,
    `/invitations` lists only those to an address the person has **proved**:
    who invited an address is for whoever reads its mail. One only typed still
    joins with the link, and the organisation is told so: `email_confirmed` on
    a member and a join request is false until they prove that address, and
    null where nobody can say. It is stored and never taken back, since that
    somebody later took an address off their account is not the
    organisation's to know. What the organisation knows somebody by is **the
    address it invited**, and where it invited none, their main one: an
    invitation to the address at work must not show it the one at home. An invite link has no address, is reusable
    until it expires or is revoked, and with `requires_approval` makes a
    join request for an admin instead of a member. Every token is 32
    URL-safe bytes, stored as read, as 1c's are.
12. **The audit log is written from the start, before anything reads it.**
    `org_audit` records every membership, role, invite, request, project,
    assignment and connection event, and an account's erasure; the later
    stages add their own (contracts, absence requests, timesheets, entered
    time, teams, merges, closing, retention). Stage 4 reads it
    (`GET /{id}/audit`); it cannot be backfilled, so it was cheaper to have
    from stage 2. Every membership change, contract edit and approval made
    before it existed would be unrecorded, and those are exactly the events
    a works council asks about.
13. **A backup carries the member's view and restores only their half.** The
    full export lists an organisation's project as the member sees it, with
    `organisation` set, and their entries on it with their stamps. On import,
    a project the account still holds through an assignment gets its
    personal fields back and its organisation fields left to the
    organisation (a rename since the backup is not undone); one it does not
    hold is left out with everything on it, reported under `skipped` as
    `ORGANISATION_PROJECT`. A backup never writes over an organisation's
    document. A project that was personal in the file and was connected since
    is an organisation's here too, by what it is now and not by what the file
    says: otherwise it would come in as a new project and take its sessions
    out of the record. Billing on an organisation's project, and a billing
    budget on one, are left out of the import, whether the account still
    holds the project or not; the rest of the file comes in.
14. **No device reaches `/api/organisations`.** A paired device tracks on an
    organisation's project through `/api/projects` like any other — the
    project document it is handed carries the organisation's name and logo,
    nothing private — and cannot invite, assign, read the record or connect a
    project. That is why connecting lives under the organisation's prefix
    and not under `/api/projects/{id}`, which devices match by prefix.
15. **The coach stays the member's.** It reads the member's merged projects
    (so it names their day job), and of an organisation it is given only
    their own timesheets and requests, through a reader bound to them
    (`MongoOwnApprovals`), whatever their role. It has no port that could
    read another member.
16. **A balance is shown only when the record is whole.** A balance sums
    every hour since the contract began, so on a connected project with
    entries or absences before the day the member chose to share from it
    would carry what rule 4 keeps back. The record withholds it
    (`has_unshared`, a yes-or-no read that shows nothing) and shows it only
    when every entry and absence on the project is the organisation's —
    where it equals the member's own figure to the hundredth. Where theirs is
    none, since the term in force owes no hours
    ([work-contracts.md](work-contracts.md), *The null rule*), so is the
    organisation's, in the record and in an approved month (decided
    2026-12-26); `balance_withheld` says which of the two it is. After a
    retention purge it counts on from what the purge left (decision 38).
    A contract ends for the record on the day its assignment ended, in the
    organisation's timezone, if it was not over before: the balance of
    somebody taken off a project, or gone, stops at that day's close, and so
    do the printed month and a timesheet approved afterwards (2026-12-27;
    until then the record went on charging them every working day). The
    contract itself is not written, so an assignment made again counts as if
    it had never ended.
17. **Reassigning keeps the member's half; only a connect replaces it.** An
    ended assignment reopened by an admin keeps the goal, repo paths and
    contract it had, since the contract is behind a balance the
    organisation already read.
18. **The stamp on a restored beat is never the file's.** A beat the account
    already holds keeps the stamp it has; one new to the account takes the
    one the project as it stands gives — an organisation's, and started on
    or after the member's `shared_from`. A backup from before a connect
    cannot strip the record, and an edited one cannot plant it. One that moves
    a stored beat to a project that organisation does not own takes the stamp
    off it, as that edit does in the app.
19. **The rows stay the person's to edit, until a month is approved.** A
    member can still delete or move an entry that is an organisation's
    record while they are a member: rule 1 says the data is theirs. After
    leaving, the project is no longer found on their routes, so those rows
    are a read-only archive (decision 9), and nobody can change them
    (decision 34). Stage
    3's approved months are where an employer's guarantee begins: inside one,
    the write answers 409 `PERIOD_APPROVED` until the month is reopened
    (decision 23). The erasure pass keeps the record against the account
    going, not against the person's own edits.
20. **The last-owner check is made twice.** The count before a demotion,
    leave or removal is not atomic with the write, so after the write the
    count is read again and the write undone (409 `LAST_OWNER`) if it left
    no owner. Two owners leaving at once are both refused.

---

## Data model

New collections, none scoped by `user_id`:

- **`organisations`**: `name`, `logo_url`, `week_start` (`monday`,
  `saturday`, `sunday`), `holiday_country` / `holiday_subdivision` (checked
  against the calendar library at write time, as a contract's are),
  `timezone` (checked against the tz database), `retention_years` (decision
  30), `created_at`, `created_by`, `closes_on` while it is closing
  (decision 29), and `read_only_since` while its seats are not paid for (decision 40).
- **`org_members`**: one per person per organisation, reopened on rejoining
  — `organisation_id`, `user_id` (a tombstone after erasure), `role`,
  `name`, `email` (what the organisation knows them by: the address it
  invited, else the account's main one, as of joining; a member who changes
  their name in Settings changes it here, until they leave), `email_proved`
  (decision 11), `joined_at`, `left_at`, `left_reason` (`left`,
  `removed`, `erased`), and `earlier`, the times they were in before
  (`joined_at`, `left_at`), for the seats of a past period
  ([pricing.md](pricing.md)). Unique on `(organisation_id, user_id)`.
- **`org_invites`**: `organisation_id`, `token` (unique), `email` or null,
  `role`, `requires_approval`, `created_by`, `created_at`, `expires_at`
  (1–90 days), `accepted_at` / `accepted_by` (an addressed invite is taken
  once), `revoked_at`.
- **`org_join_requests`**: `organisation_id`, `user_id`, `invite_id`,
  `name`, `email`, `email_proved`, `requested_at`, `decided_at`, `decision`,
  `decided_by`.
- **`org_assignments`**: one per member per project, reopened on
  reassigning — `organisation_id`, `project_id`, `user_id`, `shared_from`
  (an instant), `private_before` and `private_before_day` (what a connect
  kept back, written by a connect alone and never moved after, decision 7),
  `assigned_at`, `assigned_by`, `ended_at`, and the personal
  half of the project: `weekly_goal`, `goal_type`, `goal_overrides`,
  `autostart_repos`, `contract`, and `contract_managed` (decision 21);
  after an erasure, `balance_withheld` where the record withheld the
  balance (decision 3). Unique on `(project_id, user_id)`.
- **`org_audit`**: `organisation_id`, `at`, `actor_user_id`, `event`,
  `subject_user_id`, `project_id`, `details`.
- **`org_teams`** (stage 4): `organisation_id`, `name`, `member_ids`,
  `created_at`.
- **`org_absence_requests`** (stage 3): `organisation_id`, `project_id`,
  `user_id`, `date`, `type`, `half_day`, `note` (to the decider), `status`,
  `requested_at`, `decided_at`, `decided_by`, `comment`.
- **`org_timesheets`** (stage 3): `organisation_id`, `project_id`,
  `user_id`, `month` (its 1st, in the organisation's timezone), `status`,
  `submitted_at`, `decided_at`, `decided_by`, `comment`, `frozen` (the
  `FrozenMonth`: `worked`, `expected`, `balance_end`, `entries`,
  `absence_days`), `superseded_at` and `superseded_by` (set while the
  contract behind an approved month has moved since, decision 23) and
  `history` (each submit, decision, reopen and terms change: when, by whom,
  the comment). Unique on `(project_id, user_id, month)`.

Changed:

- **`projects`**: an organisation's document has `organisation_id` and no
  `user_id`, and only the organisation's fields. Indexed `(user_id,
  archived)` — added before any organisation code, since the read was about
  to become "mine, plus every organisation project I am assigned to" across
  every tenant, and measured in `TestProjectsIndex` — and `organisation_id`.
- **`timeLogs`** and **`absences`**: `organisation_id`, sparse, set when
  written against an organisation's project; indexed with `project_id` for
  the organisation's read. A beat a decider logged for the member also
  carries `entered_by` (decision 24).

The domain models are in `domain/models.py` under *Organisations*; the
rules in `domain/organisations.py` (`OrganisationService`) and, for stages
3–4, `domain/employment.py` (`EmploymentService`, which extends it and is
what every route is given); retention in `domain/retention.py` and
`infrastructure/retention.py`; the persistence in
`infrastructure/organisations.py` (`MongoOrganisationStore`,
`MongoOrganisationRecords`) and the approved-month lock in
`infrastructure/project_repositories.py` (`MongoPeriodLocks`); the ports in
`domain/ports.py`; the routes in `api/routers/organisations.py` and
`api/routers/employment.py`, both under `/api/organisations`.

---

## HTTP contract

Every route under `/api/organisations` is behind a session and refused to a
device token. "Admins" means owner or admin; "deciders" owners, admins and
managers for the members of their teams; "record readers" owners, admins
and viewers, and managers narrowed to their teams (decision 25).

| Route | Who | What |
|---|---|---|
| `GET /` | anyone | My memberships, ended ones included |
| `POST /` | anyone | Create; I am its owner |
| `GET /invitations` | anyone | Who has invited an address that is mine, and proved where mail is sent (decision 11), and as what — no token |
| `GET /join`, `POST /join` (`X-Invite-Token`) | anyone | Preview, then join (`joined`) or request (`pending`). The token is in a header, not the path Cloud Run logs for 30 days |
| `GET /{id}`, `PUT /{id}` | members / admins | The organisation and my standing; its settings |
| `POST`, `DELETE /{id}/close` | owners | Start the notice period (or move its day); call it off (decision 29) |
| `DELETE /{id}` | owners | From the closing day on: hand members their projects back, then delete the organisation (decision 29) |
| `GET /{id}/members` | members | Active members, by the name and address they joined under, and whether that address is confirmed (decision 11) |
| `PATCH /{id}/members/{uid}`, `DELETE …` | admins | Role; removal |
| `POST /{id}/leave` | members | Leave |
| `GET`, `POST /{id}/invites`, `DELETE /{id}/invites/{iid}` | admins | Open invites; a new one; revoke. The token is in these admins' answers and nowhere else |
| `GET /{id}/requests`, `POST /{id}/requests/{rid}` | admins | Waiting requests; approve or decline |
| `GET`, `POST /{id}/projects`, `PUT /{id}/projects/{pid}` | admins | The organisation's projects with who is on each (`?archived=`); create; the organisation's fields |
| `POST /{id}/projects/{pid}/merge` | admins | Fold `pid` into another of the organisation's projects (decision 28) |
| `PUT`, `DELETE /{id}/projects/{pid}/members/{uid}` | admins | Assign; unassign |
| `POST /{id}/connect` (`tz` required) | members | Connect one of my own projects from `share_from`, or null for now |
| `GET /{id}/record?month=&tz=` | record readers | What the organisation sees; a manager's narrowed to their teams |
| `GET /{id}/visible`, `/visible.csv` (`month=&tz=`), `/visible/sheets` (`month=`) | members, former members | What it sees of me — the same read; the month as CSV; my sheets as it can print them |
| `GET /{id}/archive`, `/archive.csv` | members, former members | My own entries and absences that are its record |
| `GET`, `POST /{id}/teams`, `PUT`, `DELETE /{id}/teams/{tid}` | readers / admins | Teams: a manager's scope |
| `GET`, `PUT /{id}/projects/{pid}/members/{uid}/contract` | deciders | The contract on an assignment, managed or not (decision 32); `managed` takes or returns the pen |
| `GET /{id}/projects/{pid}/members/{uid}/contract/balances?all_projects=&from_day=` | deciders | Today's balance as the contract counts and as it would with another choice of hours, stored nowhere (decision 39) |
| `GET` (`?year=`), `PUT /{id}/projects/{pid}/company-holidays` | deciders | One year's company holidays for everybody on a day job whose contract is managed: what they all have, how many they are and who is left out; add, rename and take away |
| `POST /{id}/projects/{pid}/members/{uid}/adjustments` | deciders | A payout, reset or cap on a managed assignment |
| `POST /{id}/projects/{pid}/members/{uid}/entries` | deciders | Enter a finished session for a member, marked `entered_by` |
| `POST`, `GET /{id}/absence-requests` (`?pending=`), `POST …/{rid}/decision`, `DELETE /{rid}` | members / deciders | Ask; list (my own, or a decider's scope); decide (approve books the absence); withdraw |
| `POST`, `GET /{id}/timesheets` (`?month=`), `GET …/{tid}/figures`, `POST …/{tid}/decision`, `POST …/{tid}/reopen` | members / deciders | Submit a month; list (my own; a decider's scope; every sheet for a viewer); the figures an approval would freeze, stored nowhere, for a decider; approve (freeze) or send back; reopen with a reason |
| `GET /{id}/audit?before=&limit=` | admins | The audit log, newest first (100 a page by default, at most 500) |
| `GET /{id}/record.csv`, `/compliance.csv` (`month=&tz=`) | record readers | The month flat, entries and days off, and per day with breaks and warnings |
| `GET /{id}/record/sheets` (`month=`) | record readers | The month to print: per project and person, each day's clock, breaks, hours owed and worked, and balance at its end (work-contracts.md, *The month, printed*) |

The record's shape is written field by field (`RecordResponse`), as the
public report's is, so what crosses cannot grow by inheritance: the
`organisation` (`id`, `name`, `logo_url`), the `month` with its `first` and
`last` day, and per project (the organisation's own fields), per member,
`user_id`, `name`, `shared_from`, `active`, the month's `hours`, `entries`
(`id`, `day`, `start`, `end`, `hours`, `note`), `absences` (`date`, `type`,
`half_day`), `totals` (all-time entries and hours, first and last),
`has_contract` and `balance` (as of today, with its four terms). The
project and the totals are domain models embedded whole; neither carries
anything of the member's. Codes: `ORGANISATION_NOT_FOUND`
404, `ORGANISATION_ROLE_REQUIRED` 403, `ORGANISATION_PROJECT` 409,
`INVITE_NOT_FOUND` 404, `INVITE_EXPIRED` 410, `ALREADY_A_MEMBER` 409,
`JOIN_REQUEST_PENDING` 409, `JOIN_REQUEST_NOT_FOUND` 404, `MEMBER_NOT_FOUND`
404, `LAST_OWNER` 409, `OWNER_ROLE_RESERVED` 403, `NOT_ASSIGNED` 404,
`SHARE_FROM_IN_FUTURE` 409; stage 3 adds `CONTRACT_MANAGED` 409,
`NOT_MANAGED` 409, `PERIOD_APPROVED` 409, `MONTH_NOT_ENDED` 409,
`TIMESHEET_NOT_FOUND` 404, `TIMESHEET_APPROVED` 409,
`ABSENCE_REQUEST_NOT_FOUND` 404, `REQUEST_DECIDED` 409, `TEAM_NOT_FOUND`
404, `OUTSIDE_MANAGER_SCOPE` 403; the later stage-4 work adds
`MERGE_INTO_ITSELF` 409, `CLOSE_NOTICE_TOO_SHORT` 409,
`ORGANISATION_NOT_CLOSING` 409, `ORGANISATION_STILL_CLOSING` 409,
`RETENTION_BELOW_FLOOR` 409 and `PROJECT_HAS_CONTRACTS` 409, for a day job made
another kind while somebody, a former member too, has a contract on it; a contract
that counts other projects' hours (decision 39) adds `DAY_OFF_ON_CONTRACT` 409,
`CONTRACT_REACH_TAKEN` 409, `REACH_BEFORE_KEPT` 409, `CONTRACT_COUNTS_OTHERS` 409 and
`CONTRACT_COUNTS_OTHER_PROJECTS` 409. Shared codes answer here too:
`PROJECT_HAS_BILLING` 409 on connect, `UNKNOWN_HOLIDAY_REGION` 400 and
`INVALID_TIMEZONE` 400 on the settings and the employer's contract, and the
contract's own 409s (`ADJUSTMENT_OUTSIDE_BALANCE`,
`VACATION_OPENING_OUTSIDE_CONTRACT`) on the employer's writes, with
`COMPANY_HOLIDAY_LIMIT` 409 where a project's list would take a contract
past the 400 days it holds. Every write to an organisation that is not paid for is
409 `ORGANISATION_READ_ONLY`, but for those decision 40 leaves open, and joining
one 409 `ORGANISATION_NOT_JOINABLE`.

On the member's own routes, a `Project` gains `organisation` (`id`, `name`,
`logo_url`, `shared_from`, `private_before`, `contract_managed`), a beat and an absence
`organisation_id`, a beat a decider logged `entered_by`, and
`PUT /api/projects/` answers 409 `ORGANISATION_PROJECT` for a change to an
organisation field, as do `/archive` and `/unarchive`. Starting a timer or
logging an entry on a project whose assignment has ended is a 404, as for a
project that does not exist.

---

## The UI's rules

- An organisation's project is **marked** where projects are listed, with
  `OrganisationMark`: the logo or a lettered tile, with the name on the
  projects index and the tile alone in the picker. The sidebar names the
  organisation on hover ("Project · Acme"), since a tile there cost the
  project's name its width. The companion puts the name under the kind
  ("Day job · Acme").
- The timeline offers **Everything · Personal · Acme** as pills over one
  feed (`?owner=`), never a workspace to switch into.
- On the project page the header carries the organisation (which hours it
  sees is said in plain words in the rail's Organisation panel, with
  the timesheets to submit and the links to *What Acme can see* and to the
  organisation); the colour dot and the name are not controls; the settings
  drawer disables the organisation's fields and says whose they are, keeps
  the goal and repo paths editable, and the contract unless the organisation
  manages it, and replaces Archive with a line that leaving the
  organisation is how the project leaves the list. On a managed assignment,
  time off becomes **Ask for time off**, with the requests and Withdraw. A
  personal project of a member offers **Connect to an organisation…** (not
  on a billed or archived one): the organisation, and start fresh or share
  from a day.
- Wherever a note is shown on an organisation's project, and on the session
  editor's note input: "Acme can read this note". A session a decider
  logged is marked "entered for you" in the web app's timeline and on the
  companion's "Your day" strip on Today. The notes a member's assistants left
  on such a project say the opposite, on its page: "Acme can't read these".
- `/organisations` lists the invitations waiting for me (who, and as what;
  joining takes the link I was sent, decision 11), my organisations with my
  role, and the ones I left ("Acme (left)" → the archive), and creates one.
  Each card counts what waits on my decision there. The sidebar's
  Organisations item counts the invitations waiting and those decisions
  (decision 27), and says in words what they are.
- `/organisations/:id` is the organisation, as tabs kept in `?tab=`, each
  role seeing only its own: admins *People* (members, teams, invites with
  the URL to copy, requests, and for the owner on lifepete.com the seats and
  their price, [pricing.md](pricing.md)), *Projects* (assignments, a member's managed
  contract, entering time, Merge…), *Approvals*, *Timesheets*, *Audit* and
  *Settings* (with Closing for the owner); managers and viewers *Approvals*
  and *Timesheets*; members *Timesheets*. Everyone has *What Acme can see*
  in plain sentences with a link to the actual data (`/visible`), their own
  timesheets, their hours (the archive) and *Leave* (disabled, and saying
  why, for the last owner). Record readers have the month's record
  (`/record`, a manager's narrowed to their teams) with its two CSVs. A
  closing organisation says so on this page, to everyone.
- `/organisations/join#<token>` is where an invite URL lands (`/organisations/join/<token>`,
  the shape until 2026-12-24, still opens).

---

## Employment (stage 3) and scale (stage 4)

Stage 3 turns the contract into something two parties agree on; stage 4 adds
what only matters past a handful of people. Decisions 21–30:

21. **The contract stays on the assignment; management is a flag.** The
    employer takes an assignment's contract under its hand
    (`contract_managed`, written through `PUT …/members/{uid}/contract`),
    **starting from the terms the member recorded** — the answer to the
    contract-disagreement question the epic gated this stage on: the
    employer's terms arrive as an audited act, never as a silent recomputation
    of a balance the member relied on. While managed, the member's own
    contract, absence and adjustment writes answer 409 `CONTRACT_MANAGED`
    (but for changing or deleting their own adjustments, decision 35);
    their week, ledger, balance and vacation reads are untouched. Handing back
    (`managed: false`) returns the pen. Personal day jobs are exactly as they
    were — nothing forces anyone into an organisation
    (`docs/work-contracts.md` decision 1 stands, read through the assignment).
    In the SPA, the managed-contract dialog, while the contract is managed,
    lists the assignment's terms with the day each takes effect and which is
    in force, and edits, removes and adds them through the same term dialog
    the member's register uses, so one set of rules validates a term whoever
    writes it (#349). Editing is offered only where the organisation manages
    the contract: the API would take the write either way, but on an unmanaged
    assignment the terms are the member's, and writing them from the
    employer's side is the silent recomputation this decision refuses. Each
    write sends the whole contract beside `managed`. The first contract, where
    the member recorded none, and what is around the terms (region, opening
    balance, end, vacation) are written there too (`ContractDialog`), since the
    member's own writes are refused by then; the member's page says who sets it
    up and offers no form. A payout, credit, reset or cap is entered there as
    well, through `POST …/adjustments`.
    The contract's holidays are written there as well, in the member's own
    Holidays dialog. A company's days are the same for all of its people, so
    `PUT …/projects/{pid}/company-holidays` gives one list to everybody on a
    day job: it adds, renames and takes away the days sent, in one year, on
    each contract the organisation manages and the caller decides for, and
    `GET` says which days all of those have and who is left out, by name (an
    unmanaged contract is the member's, decision 32). Each is a contract write
    like any other: the same checks, the same marks on approved months
    (decision 23), an audit entry about each person changed
    (`contract.holidays`). They are all checked before the first is stored, so
    a refusal changes nobody, and somebody taken off the project or handed
    their contract back while it runs is passed over. A date a contract has among its holidays not
    given stays there: the company day wins while it is on it
    (`docs/work-contracts.md` decision 12), and taken away it leaves the
    working day the contract had.
22. **An absence on a managed assignment is a request.** The member asks
    (`org_absence_requests` — date, type, half day, and a note *addressed to
    the decider*, which the record never shows); an owner, admin or scoped
    manager approves — which books the absence, stamped, through the
    member's own repository — or declines with a comment. A pending request
    can be withdrawn; a decided one is decided once (409
    `REQUEST_DECIDED`), atomically, so two deciders cannot both book it.
    Unmanaged assignments book directly, as before (409 `NOT_MANAGED` on a
    request there).
    A request is one day, on the wire and in the store. The pages ask for a
    range and show, answer and withdraw it as one: requests that agree in all
    but the date, with nothing but a weekend between them (`requestRuns`).
23. **Approval freezes, and a frozen month refuses edits.** A member submits
    a month once it has ended in the organisation's timezone
    (`org_timesheets`, one per project · member · month, with a history). A
    decider approves — storing `FrozenMonth`: worked, expected, entries,
    absence days and the balance at the close of the month's last day, what
    that day owes included, **the first stored derived working-time
    figure** (the weekly digests store their own totals; no balance, ledger,
    billing or budget figure is stored) — or asks for changes with a
    comment. Storing it leaves two answers to one question,
    the frozen month and the live one, and every reader has to know which it
    wants. That was decided deliberately rather than discovered: an edit
    after approval must not silently move an approved figure, and a stored
    figure is very hard to migrate out of once approved periods exist. From
    approval on, every write dated inside the month answers 409
    `PERIOD_APPROVED`: beat create, edit (either end of the move), delete, a
    back-dated timer start, absences, adjustments, and the employer's own
    entries alike, and the removal of an absence or a balance adjustment,
    and a session arriving in a backup — which the import reports under
    `skipped` rather than writing (`MongoPeriodLocks`, checked in the
    member-side services, and the employer's own check in
    `EmploymentService`).
    **A contract write is not dated inside a month and is never refused**
    (decided 2026-10-31): it is a list of terms spanning all of them, and a
    term the employer got wrong has to stay fixable without reopening every
    approved month first. It **marks the approvals it moves** instead. The
    sheet gains `superseded_at` and `superseded_by`, its history a
    `terms_changed` step — so it reads submitted, approved, terms changed —
    and `status` stays `approved`: the month is still locked, `frozen` is
    still the record, and the lock keys on that status, so a status value
    would have unlocked it. Which sheets a write marks is
    `contract_diverges_from` (`domain/contracts.py`): the earliest day the
    two contracts can disagree on a figure, with an answer per field, so a
    term added for next year marks nothing already approved and a company
    holiday renamed but not moved marks nothing. Both writes go through it —
    the employer's through the store, the member's on an unmanaged
    assignment through the one-method `ApprovalMarks` port
    `MongoPeriodLocks` implements, so `ProjectService` gains that write and
    nothing wider. No recomputed figure is stored: the mark says *that* the
    terms moved, and the UI says so under the frozen figures with the way
    back. Any later move between states clears the mark; a reopen and
    re-approval is the recorded way back, and it already existed.
    Approval itself refuses while a stamped timer still runs inside the
    month — its hours are in no figure yet. A session can be written while the
    figures are being worked out, so they are worked out again once the lock is
    on, and replaced where they differ; a timer started in between takes the
    approval back, since nobody could stop it behind the lock (`approve_sheet`).
    An erasure or a merge marks the member's sheets while it moves their rows
    (`moving`), and the first figures then stay, since a second reading could
    find half of the rows or none; an approval given then says so in the write
    that gives it (`approved_moving`), and a merge marks it at its end. A write that had passed its check before the
    lock was on, and is stored after the second reading, can still be missed. Reopening needs a reason, is
    recorded in the sheet's history and the audit log, lifts the lock and
    drops the frozen figures; re-approval freezes afresh. Of the three
    options weighed (refused / flagged / amendment), this is "refused with a
    recorded way back", the only one a works council can sign.
24. **Admin-entered time is marked.** A decider logs a finished session for
    a member (`entered_by` on the beat): it lands on the member's own
    timeline marked "entered for you", is stamped as the organisation's,
    and is in the audit log — the notification the epic asked for is the
    member's own timeline showing it. Every surface shows the session; the
    web app's timeline (`TodayFeed`, `WeekDays`) and the companion's "Your
    day" strip (`sessionLabel` in `day_ribbon.dart`) mark it, in the same
    words.
25. **Teams are a manager's scope.** A team (`org_teams`) is a name and its
    members. The **manager** role decides requests and timesheets, writes
    managed contracts and enters time for the members of the teams the manager
    is in — and for nobody else (403 `OUTSIDE_MANAGER_SCOPE`) — and reads the
    record narrowed to them. The **viewer** role (an accountant, a works
    council seat) reads the whole record, the CSVs and the teams, and changes
    nothing. Deciding and reading the record are properties on the role
    (`decides`, `reads_record`), not rungs of the ladder, so a manager does
    not read the whole record a viewer does; administering is the ladder
    from admin up.
26. **The compliance record is a read, not a store.** `GET
    /{id}/compliance.csv?month=` derives, per member, project and day: first
    start, last end, the hours, every break with its start and end, the
    week's total, and the warnings a working-time authority would raise
    (`domain/compliance.py`). The limits are those of the organisation's
    holiday country, and each warning names its rule: Germany 10 hours a day
    (§3 ArbZG) and 11 hours' rest between working days (§5); Austria 12 a
    day, 60 a week (§9 AZG) and 11 of rest (§12); Switzerland 45 a week (ArG
    art. 9), the limit for office staff, saying that others have 50, and 11
    of rest (art. 15a); Spain 12 of rest and more than 9 ordinary hours a
    day (art. 34.3 ET), which asks to check for overtime or an agreement,
    since more can be lawful. Any other country, or none, is held to the 11
    hours' rest of Directive 2003/88/EC art. 3 alone.
    A warning is derived from the same rows on every read and never stored:
    an edit that repairs the day repairs the record. The law binds the
    employer per person, not per project, so days, breaks, rests and weeks
    are the person's over all the organisation's projects, and stand on each
    of the day's rows. Exactly at a limit is lawful. The days around the
    month are read too, by the same stamp and with no row of their own: the
    night into the 1st is judged, and a week the month cuts is whole in both
    months, its warning on the last day worked in it.
    `record.csv` is the same month as flat rows, its clock the organisation's too: a person's entries, then
    their days off with the type in `day_off` and the share of the day in `days`. The spreadsheet
    `docs/files/month-to-bill.xlsx` turns that file into lines for a bill, a rate per
    project typed into it and kept there (`scripts/gen_bill_sheet.py` writes it); a day off is on no line.
    A note or a name that a spreadsheet would run as a formula has an apostrophe in front, in every
    CSV file the API writes (`domain/csv_cells.py`).
27. **Reminders are the surfaces, not emails.** The API mails nobody about
    an organisation (decision 11); what is missing or waiting shows where people already
    look — the member's timesheet list offers the ended months still to
    submit and marks the ones sent back, and the decider's Approvals tab
    counts and groups what waits. The Organisations icon counts it too, on
    every page, since somebody who tracks nothing here has no other reason to
    look: requests for days off (a range once), submitted months and, for an
    admin, people asking to join. The icon, the cards on `/organisations` and
    the tabs share one count (`useWaitingDecisions`), read only for a role that
    decides. A push is later work (#351), over the server
    push of #298 ([roadmaps/server-push.md](../roadmaps/server-push.md)).

28. **A merge moves rows, never stamps.** `POST /{id}/projects/{pid}/merge`
    (admins) folds one of the organisation's projects into another — the
    way out of the duplicate a connect leaves when the organisation
    already had a project for the same work. Every row keyed by the
    source (the members' own entries, absences and adjustments, and the
    absence requests) now keys by the target with its stamp untouched, so
    rule 4 holds without being re-decided: what the member chose to share
    stays shared from that instant, and what was private stays private,
    under the surviving project on their own timeline. Each active
    assignment folds into the target's, which survives as it stands
    (decision 17's spirit): the earlier `shared_from`, and the source's
    contract only where the target's assignment has none, with the balance a
    purge left behind it (decision 38). Refused while
    an approved timesheet exists on either side (409 `PERIOD_APPROVED`
    naming the earliest frozen month): a stored close must not gain or
    lose rows silently — reopen first. It looks a second time before it writes
    anything. A month approved while the rows move is marked at the end, as by a
    contract write (decision 23), on the target or on a third project whose
    contract counts these hours (decision 39), and one over the source is dropped
    like any sheet of the source. Not seen is one both handed in and approved in
    that moment. Refused too where the source's contract
    would move to a project that is no day job (409 `NOT_A_DAY_JOB`), since no
    page would read it there. A sheet submitted over the source
    alone is dropped and resubmitted over the merged project; the source
    document is deleted; the audit log holds the whole act, with counts.
    A project holds one day off and one balance adjustment per person and
    date, so where somebody has one on both projects, that of the side whose
    contract stays is kept (the target's, where neither has one) and the
    other is deleted, and counted in the audit entry (`dropped_days`). The
    source's assignments go only after its rows, so a merge that fails half
    way leaves nobody's hours on a project they are not listed on, and can be
    made again. (Added 2026-12-27.)
    Where a member names the source outside those rows moves too: a plan's
    budget, a flow window, and, for a member still on the source, the list
    an assistant token is limited to ([mcp.md](mcp.md), decision 41). So do
    the notes members' assistants left on it and the record of what those
    assistants changed. The audit log leaves these three out. A change an
    assistant asked for and the member has not approved does not move, and is
    asked for again on the target (decision 83 in mcp.md).
    The repoint (`MongoOrganisationStore.repoint_project_rows`) is one of
    the four writes that cross user scopes, with erasure, an organisation's
    deletion (decision 29) and the retention purge (decision 30), and is
    made only after both projects are checked to be the same
    organisation's.

29. **Closing is notice; deletion is the connect run backwards.** An owner
    starts a clock (`POST /{id}/close`, at least 30 days out, 60 by
    default, judged in the organisation's timezone; posting again moves the
    day) that every member sees in-app, on the organisation's page — the
    notice decision 11 leaves us, with no mail about an organisation. Tracking carries on
    until the day, and the closing can be called off (`DELETE
    /{id}/close`). (Amended with the control plane, 2026-11-04: a notice may
    always be moved **later** — a day at least 30 days out, *or any day
    later than the one already set*. The minimum protects members from short
    notice, and a later day only gives them more; moving a notice earlier
    still needs the 30 days. The same rule for the owner and, on an
    ownerless organisation, the operator.)
    `DELETE /{id}` works only from the day on (409
    `ORGANISATION_STILL_CLOSING` / `ORGANISATION_NOT_CLOSING`): each
    member is handed a personal copy of every project they hold rows, a
    contract or an assistant's note on — the organisation's fields as they
    stood, their assignment's half, the contract theirs again whoever held
    the pen —
    their rows repointed to it and unstamped, archived where their
    assignment had ended. Then everything that was the organisation's
    goes, its working-time record included: the final `record.csv` and
    `compliance.csv` are the notice period's job and the copy that
    survives, said in the owner's UI in those words. Tombstoned rows go
    too — the record's keeper is destroying the record. Hand-backs run
    before the wipe, so a crash midway strands nothing of a member's. A contract
    that counted hours on several projects has its balance written down first,
    and that of somebody who had been taken off the project is handed back
    ending on their last day there, where the record had it end (decision 39).

30. **Retention has a statutory floor; expiry removes the record, not the
    person.** An organisation keeps its working-time record for
    `retention_years`, refused below the floor of its country (409
    `RETENTION_BELOW_FLOOR`: Spain's art. 34.9 ET gives 4, Germany 2,
    France, Austria and the Netherlands 1, Portugal 5, Poland 10. Switzerland
    and Denmark ask for 5 counted from later than the record's own day, so
    their floor is 6). An organisation without a country, or in one the table
    does not know, may set 4 or more; the purge leaves the second alone until
    its country's period is written down. The default is 4 years from the record's date —
    Spain's floor, inside the CNIL's 5-year ceiling for
    time-clock data. The period applies to the organisation's record — the
    stamped entries and absences, the frozen months, the contract and
    adjustments behind a balance it read, and tombstoned ex-member rows —
    with the audit log living as long as the records it explains. Expiry
    removes the organisation's record, not the person's data: a living
    member's rows lose the stamp and are purely their own again; only
    tombstoned rows are deleted. The balance the expired rows came to stays
    behind, so that later ones still add up (decision 38). The purge is an
    idempotent operator-run
    script in the shape of `scripts/erase_account.py`
    (`api/scripts/retention_purge.py`, dry by default), audited as
    `retention.purged` with counts, the cutoff and the years, and no data;
    nothing schedules it, so the beta auto-deletes nothing. DATA.md and
    PRIVACY.md changed in the same stage, since the setting is a promise
    they make.

### Settled after stage 4

Three questions the 2026-10-31 audit raised, answered the same day.

31. **An organisation left without an owner stays as it is.** Erasing the
    last owner's account is neither refused nor followed by a promotion: the
    membership ends like any other erasure, and the organisation runs on
    under its admins. Owner-only acts — granting the owner role, closing,
    deleting — wait until someone acts on it. Noticing an organisation with
    no owner is the operator's job, in the control plane (#424), not
    something the product decides on the organisation's behalf. (Amended
    2026-11-04: the operator acts for such an organisation **only when
    asked** — a mail to the PRIVACY.md address that counts for the
    requester's account ([account-controls.md](account-controls.md),
    *Addresses*) — and the acts are the owner's own, through the
    service's operator twins: granting the owner role to the requester,
    starting, moving or cancelling a closing notice, and queueing the
    deletion once a notice has run out. Each lands in the organisation's own
    audit log under `actor_kind: operator`, so its admins can tell an act of
    ours from an act of theirs; the operator's id is never in that log.) (The last-owner check of
    decisions 10 and 20 still guards leaving, removal and demotion: those
    are the organisation's own acts, an erasure is the person's.)
32. **Connecting shares the project, contract included — and sharing is not
    control.** A member who connects a project chooses to share what is on
    it with the organisation, the contract with the rest, and a contract on
    a project the organisation made is the terms its work is done under. So
    a decider (decision 25) reads the contract on any assignment it decides
    for, managed or not (`GET …/members/{uid}/contract`): its terms as well
    as the balance the record shows. Writing them stays the member's until
    the organisation manages the contract (decision 21). Sharing hands over
    no power to delete: an organisation removing a project from someone ends
    the assignment and nothing else, and an entry, absence or adjustment is
    deleted only by the person whose it is. The one exception is rows kept
    under a tombstone after an account's erasure (decision 3), which exist
    only as the organisation's record and go when it is deleted (decision
    29) or its retention expires (decision 30).
33. **A decider may approve their own timesheet and absence request, for
    now.** A manager's scope includes themselves, and owners and admins are
    unscoped; the approval is in the audit log like any other. Requiring a
    second person is a later decision, not an omission.

The audit log, written since stage 2, is now readable: `GET /{id}/audit`
(owners and admins), newest first, paged by instant.

### Settled 2026-12-08

Three questions found re-reading the legal drafts against the code
(roadmaps/legal/, #352), answered by the owner.

34. **A former member's entries are frozen.** Once someone leaves or is
    removed, nobody changes their entries and absences in the organisation's
    record: not they (the project is not found on their routes, decision 9,
    and a backup restore skips such a row with `ORGANISATION_PROJECT`), not
    the organisation (entered time, decision 24, and approving an absence
    request, decision 22, both need an active assignment: a request pending
    when they left can only be declined, approving it is 404
    `NOT_ASSIGNED`), and not the operator. A timer still running on one of
    the organisation's projects when the assignment ends is stopped at that
    instant — by whoever ended it, recorded as `timer.stopped_on_leave` with
    the member as subject — so the entry closes as they leave and then
    freezes with the rest; an erasure closes one the same way before it
    tombstones it. A correction after leaving is a statement the organisation keeps
    outside the record; the legal drafts say so. What still moves the rows
    is named elsewhere and is not an edit of their content: a re-assignment
    reopens them (decision 9), a merge repoints them with their stamps
    (decision 28), closing hands them back (decision 29), an erasure
    tombstones them (decision 3) and retention ends them (decision 30). An
    unstamped row on the project — one kept back from before the share-from
    day — is not the record, and stays the person's.
35. **An employer's balance adjustment never replaces the member's own.** A
    contract holds one balance adjustment a day, and a balance adjustment
    carries `entered_by`, as an entered session does (decision 24): the
    decider's id when the organisation that manages the contract entered
    it, null when it is the member's own. The employer's write on a day
    holding the member's own answers 409 `MEMBER_ADJUSTMENT`; over its own,
    or on an empty day, it writes as before. While the contract is managed
    the member still changes or deletes their own adjustments — rule 1 and
    decision 32, the person deletes their own rows — and a new adjustment,
    or touching the employer's, stays 409 `CONTRACT_MANAGED`. A startup pass
    (`mark_entered_adjustments`) marked the adjustments entered before the
    field existed from the audit log's `adjustment.entered`, and where in
    doubt left them the member's: they can change one wrongly called theirs,
    and could not change one wrongly called the employer's.
36. **A member reads the audit log's entries about them.** `GET
    /{id}/audit/me`, for every role and for a former member: the entries
    whose subject is the caller, newest first, paged as the admins' read is
    — who acted (a name, or the operator as LifePete, never an id), what,
    when, on which project, and only the details `MEMBER_AUDIT_DETAILS`
    allows for each event, so a detail added later shows a member nothing
    until it is allowed. "What Acme can see" ends with them. Rule 3's
    promise that a member can read exactly what the organisation holds
    about them now covers its log.

### Settled 2026-12-15

37. **A member's assistant reads the member's own hours, and the organisation
    has no switch for it.** A member can let an assistant outside LifePete
    (claude.ai, Claude Code) read their figures ([mcp.md](mcp.md)). On an
    organisation's project those are what Pete reads (decision 15), and the
    month day by day: the member's own entries with their notes and tags, the
    contract's hours and balance, days off, and their own timesheets and
    requests with the reason given for a decision. Never another member's,
    and never the record, whatever the member's role. The project is the
    organisation's and the member's alike, so the member decides what their
    own assistant reads, and can limit it to some projects and leave the
    organisation's out. A member can also let an assistant start and
    stop their timer, on these projects as on their own: the entry is the
    member's like any other, under the same refusals, and only the member's own
    settings say that an assistant made the change (decision 51 in mcp.md).
    The notes a member lets an assistant leave on these projects, and on the
    sessions in them, are the member's: no route of the organisation's shows
    them or says there are any, in the record, the archive, the timesheets or
    the audit log (decision 65 in mcp.md).
    An assistant can also ask for a past session or a day off on these
    projects. The member approves each in the app, and it is then theirs like
    one entered by hand, under the same refusals: an approved month, and a
    contract the employer manages, where a day off is asked of the employer.
    That an assistant asked is the member's to know as well (decision 82 in
    mcp.md).
    An organisation can offer LifePete to everyone in its own Claude plan: an
    owner there adds the connector once, and each member signs in to their own
    account and chooses what it may do, so no member reads another's hours.
    LifePete is not told that it was added so. Added with a token instead, the
    connector would give everyone the one person's hours (mcp.md, *Connecting an
    assistant*).
    What the assistant reads goes to its provider under the member's account
    there, the names of the project and the organisation included. An
    organisation has to know this before it invites anyone, because nothing in
    LifePete tells it afterwards: its settings do not mention assistants, and
    the audit log does not say who uses one.

### Settled 2026-12-26

38. **A purge leaves the balance it takes the rows of, and what is dated
    before it is settled.** A balance is summed from the contract's first
    day, so a retention purge (decision 30) that took the older rows would
    have moved it by every hour in them. Before it takes a row, the purge
    writes on the assignment the balance at the close of the last day that
    expires (`carried`: the first day still kept, the instant it began, and
    the figure), and the record, an approval and the printed month count on
    from there. It is one number with a day, and it goes with the assignment.
    What is dated before that day moves the organisation's figure no more:
    not the opening balance, not a term that was over by then, not an
    adjustment, not an entry made late. None of them marks an approval as
    moved (decision 23) or withholds the balance (decision 16). A term still in
    force on that day counts from that day on, whenever it began, so a change
    to it moves the figure and marks the approvals from there. The rows the
    balance would be worked out from are gone from the record, so the figure
    they came to is the one that stands. The member's own pages still count
    from the first day, so such a change can leave the two apart, and an
    adjustment dated on or after that day, a reset above all, brings them
    together. A contract that begins on that day or later counts from its own
    opening.
    Where the organisation could read no balance when its rows went, because
    the member had kept some back or there was no contract, none is written
    down, and a contract that reaches back before that day shows none
    afterwards. A merge (decision 28) keeps the figure of the side whose
    contract stays, unless rows on the other side expired later than it
    reaches or the member had kept some of them back: the balance is then
    withheld. Days are the organisation's own, in its timezone, in the purge as
    in the record; after a change of timezone, the instant the purge cut at
    still tells the entries it took from those it left.

### Settled 2026-12-27

39. **An employer's contract can count the hours on all of the organisation's
    projects.** Somebody employed for 40 h who works on three of the
    organisation's projects has one contract, on one of them, and its balance
    used to miss the hours on the other two. The assignment the contract is on
    can have a *reach* (`OrgAssignment.reach`): the contract then also counts
    the member's sessions on the organisation's other projects, from its first
    day, wherever that moves, or from a day chosen. Without one it counts its
    own project alone, as every contract did, so no figure moves until somebody
    gives it one. It is not part of the contract and not the member's to write;
    a backup and an import ignore it, and a contract that goes takes it along.

    *Whose an hour is* has one answer, `holder_of` in
    `domain/contract_reach.py`, asked by the member's pages and the
    organisation's record alike, over all of the member's assignments there,
    ended ones too. A day that a project's own contract covers stays with that
    contract, whoever manages it and whatever its term owes. Any other day goes
    to the contract with a reach, on a day it covers and counts hours on; a
    term that owes none takes nothing from another project. Of two, the one
    that began to last counts the day (then the greater project id), so a day is
    never counted twice, and a contract an assignment made again brings back
    takes nothing from the current one. A contract left on a project that is no
    day job any more counts nothing and takes no day, on either side
    (`of_day_jobs`). It is not deleted: should the project become a day job
    again it counts from then, and the approvals that moves are marked.

    *Which sessions*: the organisation's, on projects the member is or was
    assigned to, archived ones among them. What they kept back at a connect
    counts for no contract but its own project's. A session a purge took off the
    record still counts on the member's pages, so the purge leaves a mark on it
    as it takes the stamp (`Beat.expired_from`, the organisation's id): the
    session's date alone could not tell it from one that was kept back. The mark
    stays through an edit, goes when the session moves to a project that is not
    that organisation's, and is told to nobody: it is on no route, in no export
    and in no assistant's answer, and an import ignores one in the file. Only
    sessions are counted
    from elsewhere: days off, holidays, vacation and adjustments are the
    contract's own project's. So a new day off on a project whose hours another
    contract counts is refused (409 `DAY_OFF_ON_CONTRACT`), since it would leave
    the week expecting it to be worked; one that is there can be removed. Where
    the assignment to the contract's project has ended, the refusal says that the
    organisation has to make it again to record one.

    *Two figures, never one name.* What is about the contract has all it counts,
    with `worked_elsewhere` beside it: the week, the balance and its terms, the
    timesheet, the printed month, whose clock and breaks are over every session
    counted. The other project's printed month has its hours too, and names the
    contract that counts them (`counted_by`, with how many of the sheet's hours
    that is; both contracts in a month in which one followed the other), or an
    employer who pays by the sheets would pay them twice. What is about the
    project stays its own: a week's `worked` and `days` in the ledger, whose
    `contract_worked` and `contract_days` are what stands against the
    expectation, the totals and the goal's minutes. A sum over projects takes
    the second, or it counts hours twice.

    *The employer reads which project it was.* A member's page and an assistant
    may not know the organisation's other projects, but whoever reads the record
    does. So the record names the projects and hours in `month_elsewhere`
    (`month_elsewhere_on`), a timesheet the projects whose month has its hours
    too (`counted_by`, and `counted_whole` where that is all of them), and the
    409 to somebody who may reopen the approved month the project it is on. What
    was frozen at an approval keeps the total alone. A timesheet answers by the
    days with a session on it, and by an approved month as that was approved:
    whatever the contract counts since, its hours are in there or they are not.
    To the member, `counted_by` on a project begins on the day the contract
    counts from, and the page says beside it that what they kept back is not
    counted. The day they shared from would not do for the first: entries from
    before it can be the organisation's. It also says whether they are still on
    the contract's project (`assigned`), without which that has no page and
    takes no month.

    *An approved month* closes the sessions its contract counts on other
    projects as it does its own (409 `PERIOD_APPROVED`), without naming the
    project; what the member kept back stays theirs, and days off and
    adjustments on another project are not in it. The contract or its reach may
    change afterwards, by the employer or, once it is handed back, by the member,
    while the sheet stays approved. So an approval stores, beside its figures,
    the days on each other project the contract counted, worked on or not
    (`OrgTimesheet.counted_days`), and a session is refused where today's rule or
    an approved month's days cover it: in the member's writes and timers, entered
    time, a connect and an import. A merge takes those days to the target, and a
    reopening drops them with the figures. The member reads them on their own
    sheets, or their page would offer days on which every write is refused. Nobody
    else is told them, on no route and in no export, assistant's answer or key's,
    since they name projects a reader of the sheet may not know. A
    month approved before there was a reach has none. Beside the days, and as
    private, are the other projects with a session in the figures, the closing
    balance's earlier months included (`OrgTimesheet.counted_projects`), by which
    an assistant limited to some projects is told the month or not
    ([mcp.md](mcp.md), 116).

    *A contract of the member's own* on another project takes its days out of
    the one that counts the rest, so where the organisation manages that one the
    write is refused (409 `CONTRACT_MANAGED`, saying that those days count towards
    a contract the organisation manages), and otherwise the approvals it moves are
    marked (decision 23). A backup that holds such a contract restores everything else
    and lists the project under `skipped`.

    *The employer gives it*, with the contract
    (`PUT …/members/{uid}/contract`, `reach` beside `managed`; left out, it
    stays as it was), and the audit entry says so to the member, as it does a last
    day given to the contract or taken away. A contract
    handed back keeps its reach, so no figure moves by it, and nobody can
    change that reach until the contract is managed again (409 `NOT_MANAGED`).
    One contract of a person at a time may count everything (409
    `CONTRACT_REACH_TAKEN`, naming the other, which can be ended or set to its
    own project; `reach_taken_by` says it beforehand). Two written at the same
    moment do not see each other before they are stored, so each looks again
    afterwards, and one that finds the other is taken back and refused the same
    way. Both can be refused then; both never stand. None may from a day
    whose entries a purge has taken (409 `REACH_BEFORE_KEPT`, naming the first
    day that can be): it would owe those days without the hours. That holds for
    the member's own write of a contract handed back as well.

    Before it is saved the dialog says what the choice does to today's balance,
    from what to what (`GET …/contract/balances`): two readings of the record,
    one of them with a reach that is not stored. It is refused as the write
    would be, and says nothing where the record shows no balance.

    *The record* takes the same sessions, by their stamp and on the projects of
    the member's assignments, so its balance is the member's own to the
    hundredth. It is withheld for what was kept back on the contract's own
    project alone (decision 16). A person's `hours` on a project stay the
    project's, in the record, `record.csv` and `compliance.csv`, with
    `month_elsewhere` beside them.

    *An approval* freezes what the contract counts (`worked_elsewhere` in
    `FrozenMonth`, with `counts_other_projects` for the balance, which can
    hold hours of a month before) and waits for a timer in the month on any project it counts.
    The other project's own month is handed in and approved for itself. What
    then moves the figure is refused or marks it: entered time is refused like
    the member's own, and so is connecting a project from a day that puts a
    session into the month. A contract write marks every contract it gives
    days to or takes them from, and so does an assignment made again whose
    contract is back in force.

    *Taking somebody off the project of such a contract* is refused while it
    goes on and they stay on another project (409 `CONTRACT_COUNTS_OTHERS`):
    those hours would be in no balance, without a word. End the contract, let
    it count its own project alone, or merge the project into another. Leaving
    and removal are not refused.

    *A merge* (decision 28) takes the reach along with the contract. It is
    refused where that contract would give way to one on the target
    (`CONTRACT_COUNTS_OTHERS`; the other way round it stays, which the refusal
    advises only where no contract would be dropped by that either), and where it
    would move an approved month of a third project (`PERIOD_APPROVED`).

    *A purge* (decision 38) also leaves the balance on such a contract when only
    another project's rows expire. That balance says it may hold hours of other
    projects (`carried.counts_others`), as does every one that goes on from it,
    since the rows that would name them are off the record. Any other carried
    balance holds the contract's own hours alone, and keeps nothing from an
    assistant limited to that project.

    *A deletion* (decision 29) hands back copies that know nothing of each
    other, so before the first of them the member's balance is written on the
    contract's project as a reset, which nobody entered and whose note says why.
    It is the member's to delete. It is dated the organisation's yesterday, or
    the contract's last day if that is earlier, which is at the latest the day
    the assignment ended, and never before the contract's first day. So the final
    balance on the page of a contract that is over has it too. It holds the balance as that day began, an adjustment
    dated that day, whose place it takes, and every hour the contract counted on
    the other projects from that day on, which are on no copy of this one. What
    the member worked on the project itself that day and afterwards is counted
    after the reset, on their copy. Yesterday and not today, because the copy is
    read in the member's timezone, where the organisation's today may not have
    begun, and a reset dated tomorrow would be in no balance yet. What is left
    of the difference is at the edge of that one day: the member's timezone is
    not stored, so a session on the project itself within those few hours of its
    midnight can fall on the other side of the reset than the organisation's
    days would put it, and count twice or not at all. A reset or a cap dated
    later than that, up to the last day with hours on the other projects, would
    take those hours away again, so the closing reset then goes on its day
    instead. A deletion that stopped half way does not count an hour twice when
    it is run again. Where the balance has no hours from elsewhere in it, or the
    holiday calendar no longer knows the contract's region, none is written.

    The contract of an assignment that had ended is handed back with that last
    day as its end, if it had none or a later one, whenever a balance is written
    for it. The record had it end there (decision 16), and without it the copy
    would charge the member every working day since.

    *What Pete and the Insights page say* goes by the contract's count: the
    score, the pace, a project gone quiet, the health rail, the day's
    suggestion and the nudges, so that 20 h on each of two projects meet the
    40 h. The words are then about the contract ("under your contract on
    Dock") and not about hours on the project. The weekly plan, the digests,
    and hours by project anywhere stay each project's own.

    An assistant or a key limited to some projects is told no figure of a
    contract that counts hours on one it was not given: short of them it would
    be wrong, and whole it would give them away ([mcp.md](mcp.md), 116).
    Decided 2026-12-27.

### Stage 4 items that wait

Five, each an issue under
[#353](https://github.com/lanterno/beats/issues/353): money behind the
organisation's own roles (#340 — read by owners and admins, a capability on
the role rather than a permission of its own, decided 2026-10-31), verified
email domains (#341, which waits on an account holding verified addresses
beside its main one,
[roadmaps/account-emails.md](../roadmaps/account-emails.md)), SSO per
organisation (#342), SCIM (#343) and per-seat billing (#345, priced and on
hold for the beta). They are decisions rather than omissions, and what each
waits for is in [roadmaps/organisations.md](../roadmaps/organisations.md),
with the rest of what is not built — except #342 and #343, which have a
roadmap of their own in
[roadmaps/organisation_sso.md](../roadmaps/organisation_sso.md), the
attestation shape settled for #342 on 2026-10-28 included. The sales and
legal material of the epic's section 7
(#352) is drafted in [roadmaps/legal/](../roadmaps/legal/) and unreviewed by
counsel. It is put away for now (2026-12-26): the product shows none of it, and
an organisation that asks for a processing agreement is told that one is possible.

The operator's control plane of decision 31 is #424, built 2026-11-04: it is
not an organisations feature, and noticing an organisation with no owner is
only the first thing it does. What the operator may do to an organisation and
when — only one with no owner, only when asked, each act in its own audit log
under `actor_kind: operator` — is [backoffice.md](backoffice.md), and is not
repeated here. Decision 31 refuses to auto-promote; it still leaves somebody
having to act, and that is where they act.

40. **An organisation that is not paid for is read-only, and nobody is locked
    out.** What happens to one that does not pay was decided with the price
    ([pricing.md](pricing.md)): read-only, never deletion. The state is one field
    on it, `read_only_since`. Nothing sets it until money can be taken
    ([roadmaps/subscriptions.md](../roadmaps/subscriptions.md)), so no organisation
    is read-only today, and none ever is on a server that takes no payments.

    *One gate* reads it (`api/read_only.py`), on both routers under
    `/api/organisations`, and refuses every write there with 409
    `ORGANISATION_READ_ONLY`. A route added later is refused because of where the
    gate sits. Somebody who is not a member reads 404, as always. Joining names no
    organisation in its path, so `join` refuses it itself, with 409
    `ORGANISATION_NOT_JOINABLE` and without the reason: whoever holds a link is
    no member, and what an organisation pays is not theirs to know. Nor is it a
    former member's, whose list of organisations leaves it out.

    *What stays open* is listed beside the gate: leaving, closing, deleting,
    removing a member, changing a role, and taking back a day off one asked for,
    which needs no answer. An organisation can so end, get back
    within the free seats, and be handed on by its only owner, who could not
    leave otherwise. Everything can be read and downloaded.

    *A member's own hours are not its to hold back.* The timer, sessions, notes
    and exports go through the member's own routes, which know nothing of the
    gate, on the organisation's projects too. What waits is what the organisation
    has to answer: a month handed in, or reopened, and a day off on a contract it
    manages. (Added 2026-12-27.)

---

## Out of scope, by decision

Not oversights. If one of these is asked for, it is a new decision, not a
continuation of the epic.

- **Separate work-only accounts an employer controls.** Large customers will
  ask. It is a layer on top, later — never the default, which would undo
  rule 1.
- **Several workspaces inside one organisation**, for agencies.
- **Payroll integrations**, and invoicing beyond what clients need.
- **Screenshots, activity levels, app tracking for employers, idle detection
  reported to employers. Not later, not ever.** This is the line the whole
  product is built to sit on the right side of: a tracker that already knows
  your flow, sleep and heart rate becomes a surveillance tool the moment an
  employer can see any of it. What makes these records sellable to a works
  council is that they *cannot* be used to watch anyone.
