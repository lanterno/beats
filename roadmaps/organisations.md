# Organisations — what is left to build

The epic is GitHub issue #353. Four stages of it have shipped, and so have
all sixteen bugs the 2026-10-31 audit found. What is left here is **five
items that wait on something outside the code** — each written out in full
below — and what was found since, which stands at the end (*Found since the
last sync*). All but its last two entries can be built now, and the four
before those two come before the first pilot team
([marketing.md](marketing.md), *Selling to organisations*).

| # | What | Blocked by | Start when |
|---|------|-----------|------------|
| 340 | Money behind the organisation's own roles | No organisation-side money exists to guard | Organisation-side money is designed |
| 341 | Verified email domains for joining | Nothing any more: lifepete.com sends mail since 2026-12-17, so an address can be proved there | Somebody asks for it |
| 345 | Per-seat billing | No payment machinery anywhere ([subscriptions.md](subscriptions.md)) | Now, unless the owner would rather hear from a pilot team first ([marketing.md](marketing.md), *Selling to organisations*): payment has to work by 2027-06-30, when the beta ends at the latest |
| 351 | Telling people what is missing or waiting | No channel: server push is #298 ([server-push.md](server-push.md)) | #298 ships |
| 352 | DPA, works-council sheet, DPIA template | Counsel review | The owner takes it up — **they have said it matters** |

Five things that used to live here now have roadmaps of their own, because
none is an organisations feature: SSO per organisation and SCIM
([organisation_sso.md](organisation_sso.md)), the operator's back office
([docs/backoffice.md](../docs/backoffice.md)), several verified addresses on an account
([account-emails.md](account-emails.md)), server push
([server-push.md](server-push.md)) and taking the money
([subscriptions.md](subscriptions.md)).

**This file is meant to be enough on its own.** Whoever picks it up may have
no access to GitHub. So unlike the other roadmaps, which link to issues and
never restate them, this one carries each open issue's whole content: what
is wrong, where, what to do, and what to test. Each item keeps its GitHub
number so the two can be synced by whoever has access. If this file and an
issue disagree, this file was written later (2026-10-31), but say so to the
owner rather than picking one silently.

What is already built — the four rules, decisions 1–36, the data model, the
HTTP contract and the rules the UI keeps — is
[docs/organisations.md](../docs/organisations.md). **Read it first.** Items
below cite its decisions by number.

---

## How to work from this file

1. **Read** [docs/organisations.md](../docs/organisations.md) and the
   repo-root `CLAUDE.md` (commands, conventions, and *What to test, and what
   not to*). For the API, also `api/CLAUDE.md`.
2. **Pick** from the table at the top. Items marked **Ask the owner
   first** contain a choice that is the owner's to make. Ask in the session,
   then write the answer into `docs/organisations.md` as a decision before
   building. An item that records a decision already taken says so and
   dates it — build to it rather than reopening it.
3. **Work on one branch in the worktree**, and **do not push and do not
   open a pull request**: the owner merges and syncs GitHub themselves
   (2026-10-31). Several items in one session share that branch; the
   commits are what keep them apart, so split them as rule 4 says.
4. **Commit** by the owner's rules:
   - the code commit first, then its test commit, separately;
   - frontend and backend never share a commit;
   - one goal per commit;
   - no issue number in a commit subject (`fix(api): …`). Put `Fixes #n` (or
     `Part of #n`) in the commit body instead, so the issue can be closed
     from it.
5. **Test.** Work out which tests are worth writing from the item's *Test*
   line and `CLAUDE.md`. Commands:
   - API: `cd api && uv run --group dev pytest src/test_organisations.py -q`,
     then the full `pytest src/` (about 30 s, needs Docker or
     `BEATS_TEST_ENV=1`).
   - UI: `cd ui && pnpm test`, then `pnpm typecheck`.
   - Companion: `cd companion && flutter test`.
   - A change to a route's signature or docstring changes the generated
     types: run `cd ui && pnpm gen:types` and commit the result on its own.
6. **When an item ships:**
   - delete its section here, and its row in the table at the top;
   - if behaviour changed, write it into `docs/organisations.md` (amend the
     decision it touches, or add one) and into `DATA.md` / `PRIVACY.md` if
     they describe it;
   - list the issue number in your final summary, so someone with GitHub can
     close it and tick its box in #353.
7. **Something new you find** that is out of scope goes in
   [Found since the last sync](#found-since-the-last-sync) at the bottom,
   in the shape given there, not in a TODO comment.

---

## Before you build any of this

**The four rules are in [docs/organisations.md](../docs/organisations.md)
§ The four rules, and they are not negotiable.** They were deliberately not
copied here: there was a second copy of them in this file until 2026-10-31,
the two had already drifted, and a rule that exists twice is a rule nobody
can trust. Read them there.

Three consequences of those rules bind every item below, and each is a
mistake already avoided once:

- **Widen a collection boundary, never a serialiser.** `MongoStore._q`
  (`api/src/beats/infrastructure/project_repositories.py`) stamps
  `{"user_id": self.user_id}` onto every query, and that one line is what
  enforces rule 3 mechanically across every repository built on it
  (decision 4). Stage 2 widened it for exactly one collection (`projects`)
  and left the rest alone. A read that crosses users gets its own narrow
  class that does nothing else — as `MongoOrganisationRecords` and
  `MongoReportLinkLookup` do — not a filter applied after the fact, and not
  a field allowlist somebody has to remember.
- **The coach never reaches past the member.** It reads projects through
  the member's own merged repository (`project_repository_for`, called in
  `api/src/beats/coach/repos.py`), so it sees the organisation projects the
  member is assigned to, with their own half — that is how it names their
  day job. Its own collections it queries directly, with its own `user_id`
  filters, in six modules (`brief.py`, `chat.py`, `context.py`,
  `feedback.py`, `memory.py`, `usage.py`). It holds no `OrganisationStore`
  and no `OrganisationRecords`: give it neither, nor any other port that
  reads another member. It is safe today *because* it cannot reach another
  member, not because it chooses not to.
- **Nothing an organisation considers private may live on a project
  document.** `DEVICE_ALLOWED_PREFIXES` in `api/src/server.py` matches
  `/api/projects`, and the timer's status hands a paired device the project
  document whole — correctly, since a member tracks on organisation projects
  from their Mac app and wall clock. So an organisation-owned project
  document reaches every paired device of every assigned member. This is the
  reasoning that kept money off `Project`, and it applies to anything added
  there next.

Two more facts that trip up fixes here:

- **The SPA and the API deploy separately** (`CLAUDE.md` § Infrastructure),
  so an old SPA can run against a new API. Changing a route's parameters
  must not break the SPA already deployed. FastAPI ignores unknown query
  parameters, so dropping one is safe; making a new one required is not.
- **Only the person deletes their own rows** (decision 32). An organisation
  taking a project off someone ends the assignment; merging two of its
  projects (decision 28) and deleting the organisation (decision 29)
  repoint rows. The one exception is rows kept under an `erased:`
  tombstone, which go when the organisation is deleted or its retention
  expires. Keep it that way in every fix below.

---

## Waiting on something outside the code

None of these should be started until its blocker clears. Each section says
what blocks it, when to start, and what it must not do. Three of them — #341,
#345 and #351 — wait on a roadmap split out of this file (see the top), and
say what stays this epic's when it lands.

### #340 — Money behind the organisation's own roles

There is no organisation-side money at all: billing stayed personal, and an
organisation's project is billed by nobody (`ORGANISATION_PROJECT`, raised
in `domain/billing_service.py`). So there is nothing to guard yet, and this
waits on a design that does not exist rather than on a dependency.

**Decided 2026-10-31 by the owner: money is read by owners and admins.**
The epic had carried "seeing money is its own permission, independent of
role" since stage 4; it is not that. It is the organisation's existing role
ladder, which means it fits the shape decision 25 already set — what the
roles below admin may do is read off **capabilities on the role**
(`decides`, `reads_record`), not off rungs, and administering is the ladder
from admin up. So this is one more capability, true for owner and admin and
false below:

```
reads_money: owner yes, admin yes, manager no, viewer no, member no
```

A manager decides timesheets and reads their teams' hours and still sees no
money; a viewer — an accountant, a works-council seat — reads the whole
working-time record and still sees no money, which is the case that proves
the capability is not the record's.

**It must not be bolted on.** Every other item here is additive, but for
#345's read-only state, which must be one gate on every write under
`/api/organisations` ([subscriptions.md](subscriptions.md)). This one is a
cross-cutting read rule, and the cheapest version — a flag checked in each
billing route — is the version that leaks the first time somebody adds a
route and forgets. The seam already exists: clients, project billing,
billable overrides and billing budgets are their own collections, outside
every device prefix, with no coach port. Attach to that boundary, the way
#342 attaches its check in one place — `OrganisationService._member`, which
both routers under `/api/organisations` go through
([organisation_sso.md](organisation_sso.md)).

### #341 — Verified email domains

People with an `@acme.com` address ask to join, or join automatically.

**Nothing blocks it since 2026-12-17.** The rule the owner set
(2026-10-31) is to match the domain against one of the account's **verified**
addresses — never a typed string. An account can have several since 2026-12-16
([docs/account-controls.md](../docs/account-controls.md), *Addresses*), and
lifepete.com sends the mail that proves one since 2026-12-17.

What stays this epic's is small: a
domain rule is a property of the organisation, it makes a **join request**
or a membership by exactly the paths an invite link already does
(`requires_approval`), and it must never be a way in that skips decision
11's reasoning — whoever registers an address must not be handed the
organisation because of it.

### #345 — Per-seat billing

**The price is decided** ([docs/pricing.md](../docs/pricing.md), 2026-10-28)
and **collecting it has a roadmap of its own**:
[subscriptions.md](subscriptions.md). A payment provider, EU VAT, invoices
and dunning are not an organisations feature. The beta ends by 2027-06-30
(decided 2026-12-08), and collecting has to work by then.

What is this epic's, and is written into that file rather than built here:
a seat today is counted off `org_members` and `org_assignments`, but a past
period is not — a rejoin or a reassignment reopens the same document, a
membership keeps only its current role, and `org_audit` can lose an event —
so billing a period needs seat history of its own; an organisation that
does not pay goes **read-only, never deleted**, because its working-time
record is a legal one; and no billing state may ever refuse a person their
own data (rule 1).

### #351 — Telling people what is missing or waiting

Today this shows where people already look: a member's timesheet list offers
the ended months still to submit and marks the ones sent back, and a
decider's Approvals tab counts and groups what waits (decision 27).

**Decided 2026-10-31 by the owner: the channel is server push, and the
person controls what they get.** Push is a platform capability rather than
an organisations one, so it has its own roadmap —
[server-push.md](server-push.md), issue #298 — and it carries the
constraints that decide its shape, Cloud Run's among them.

What is this epic's, once a channel exists: which moments are worth a push
at all. The candidates are the three the surfaces already show — a month
ended and still to submit, a request waiting on my decision, a request of
mine decided — and the rule the owner set holds over all of them: an
employer must not be able to turn on a notification its members cannot turn
off. Decision 11's no-email rule is untouched; push is not email.

### #352 — Sales and legal material

Three drafts in [legal/](legal/), unreviewed by counsel:

- `dpa.md`, the processing agreement;
- `works-council-sheet.md`, the one-page "what LifePete records" sheet;
- `dpia-template.md`, the DPIA template.

[legal/README.md](legal/README.md) says whose document each is and that
**counsel review is the whole blocker**. Two facts in the works-council
sheet go stale on their own — Spain's fine amounts and Germany's reform
status, both last checked in October 2026 — and are re-checked before
anyone relies on them. Nothing there reaches a customer first.

**The owner has said this one matters (2026-10-31)** and will take it up
themselves; it is not waiting on a customer to ask. Re-read the three
against `docs/organisations.md` whenever a decision changes what an
organisation sees — they were last aligned for decision 32, and the fixes
of 2026-10-31 moved what a connect keeps back (#404) and what retention
reaches (#408), both of which the works-council sheet speaks to. Its whole
point is that every sentence in it can be checked.

## Related, outside the epic

- **A note input in the companion** (#316, "Writing Tools on the post-stop
  note", macOS). The companion has no note input. If one comes back, it
  ships with the marker the web's input carries ("Acme can read this note"
  on an organisation's project, following the project picked), because the
  organisation reads an entry's note (decision 1).
- **Server push** (#298): the channel #351 waits on, and now the only one
  it will use — no reminder goes by email (decision 11, and the owner again
  on 2026-10-31).

---

## Settled — do not reopen

A fresh reader tends to re-ask these. Each is decided where its line
points — a numbered decision in `docs/organisations.md`, or else the file
or section it names; reopening one is a new decision for the owner, not a
fix.

- No live presence, ever: the record carries no `running` flag (decision 2).
- The API mails no invitation, and the invitations list carries no token
  (decision 11). What it does mail is [sign-in.md](sign-in.md)'s, asked for by
  the owner on 2026-12-15: sign-in codes, address checks and security
  notices, and never an invitation or a reminder.
- An approved month refuses edits until a recorded reopen (decision 23).
- A merge never changes a stamp (decision 28). Closing is notice, and
  deletion hands back before it wipes (decision 29). Retention has a
  statutory floor, and expiry unstamps rather than deletes a living
  member's rows (decision 30).
- An organisation left without an owner stays as it is (decision 31).
- A decider reads the contract's terms on any assignment it decides for,
  managed or not, and sharing is not control (decision 32).
- A decider may approve their own timesheet and absence request, for now
  (decision 33).
- A former member's entries are frozen; an employer's balance adjustment
  never replaces the member's own; a member reads the audit entries about
  them (decisions 34–36, 2026-12-08).
- The price (`docs/pricing.md`), and the SSO shape
  ([organisation_sso.md](organisation_sso.md)).
- A contract write is never refused for an approved month; it marks the
  approval instead (decision 23, built 2026-10-31).
- Money in an organisation is read by owners and admins, as a capability on
  the role — not a permission of its own (#340 above, decided 2026-10-31).
- What the epic will never build — work-only accounts, workspaces inside an
  organisation, payroll, and above all any monitoring for employers — is in
  [docs/organisations.md § Out of scope, by decision](../docs/organisations.md#out-of-scope-by-decision).

---

## Found since the last sync

Problems found while working from this file. They are built from here, since
new work is not filed as an issue ([README.md](README.md)). Use this shape,
one per problem, and delete the entry when it ships:

```
### <title stating the problem in plain words>
Labels: <surface: api, ui, companion, daemon, docs, …>, <bug | enhancement | decision>
Where: path/to/file.py:~line (function)
What is wrong, why it matters, and what you would do about it.
```

### The rest-period warning misses the night across a month's end
Labels: api, bug
Where: api/src/beats/domain/employment.py:877 (the compliance rows; `previous_end` starts at None)
The compliance export judges the eleven hours' rest within the month it is
asked for, so the first worked day of each month has no previous end to
measure from. A short rest from the last day of one month into the first
day of the next is flagged in neither month's export. Read the last worked
end before the month starts (one query, on the same stamp) and judge the
first day against it; test the boundary in `src/beats/test_compliance.py`.
Found 2026-12-08 (#352).

### Retention floors are missing for Switzerland, Portugal and Denmark
Labels: api, bug
Where: api/src/beats/domain/retention.py:32 (`RETENTION_FLOOR_YEARS`)
The three fall to the default of four years, and each asks for five: Switzerland's ArGV 1
art. 73(2), Portugal's Código do Trabalho art. 202, Denmark's working-time act § 4 b(3). The
Swiss years begin when a record stops being valid, and the Danish ones when the period for
averaging the week (four months) has ended. Both are later than the entry's own day, which is what
the product counts from, so a floor of six is the simple safe value there. For a country the table
does not know, the purge should refuse to run rather than assume four. No purge is run for an
organisation in one of the three before this. Correct the docstring, decision 30 and
legal/dpia-template.md § 3, which list the floors and say what an unknown country gets, and test all
three. Found 2026-12-22.

### Whether a month that owes no hours stores a balance
Labels: api, decision
Where: api/src/beats/domain/employment.py:670 (`_freeze`), api/src/beats/domain/models_organisations.py:367 (`FrozenMonth`)
Decide whether a month approved under an objective or a 0-hour term stores a balance or none, hold
the record and the member's own pages to the same answer, and make `FrozenMonth`'s docstring say it.
Found 2026-12-22.

### The retention purge carries each balance over the cutoff
Labels: api, decision
Where: api/src/beats/infrastructure/retention.py:64 (`purge_expired_records`),
api/src/beats/domain/organisation_record.py:140 (`_member_running`)
Where a contract began before the cutoff, the purge leaves on the assignment the balance at the
close of the last day that expires, and the record and an approval count on from there. Decide with
it what a later change to the contract, or to an adjustment dated before the cutoff, does to that
figure, and write the rule into decision 16. Test a purge with a contract older than the rows that
expire. No purge is run for an organisation with such a contract before this. Found 2026-12-22.

### The compliance file warns at one country's limits
Labels: api, bug
Where: api/src/beats/domain/employment.py:842 (`MAX_DAILY_HOURS`, `MIN_REST_HOURS`)
Every organisation is judged at ten hours a day and eleven hours' rest. Take the limits from its
holiday country and name the rule in each warning: Germany 10 h a day and 11 h rest; Austria 12 h
a day, 60 h a week and 11 h; Switzerland 45 h a week, the limit for office staff, saying that others
have 50, and 11 h; Spain 12 h rest and "over 9 ordinary hours, check for overtime or an agreement",
since more can be lawful; a country not listed, the 11 hours' rest alone. The comment calling
Germany's ten hours the strictest is wrong. List every break with its start and end, which
Switzerland asks for from 30 minutes, and a weekly total per person. Decision 26 changes with it.
Needed before a pilot's first month ends. Found 2026-12-22.

### Say where Germany's plans for recording hours stand
Labels: docs
Where: api/src/beats/domain/retention.py:20, api/src/beats/domain/employment.py:846,
docs/organisations.md (decision 26), roadmaps/legal/works-council-sheet.md (*BAG 1 ABR 22/21*)
All four cite a draft of June 2026 that is known only through law firms; the cabinet's bill of 18
November 2026 holds no duty to record. Say instead that Germany plans an electronic duty in this
parliament and has set no date. The sheet is corrected before a pilot gets it. Found 2026-12-22
(#352).

### The record sends what its page shows
Labels: api, ui, enhancement
Where: api/src/beats/api/schemas_organisations.py:190 (`RecordEntryResponse`),
ui/client/pages/organisations/EntriesTable.tsx:51
An organisation reads an entry's day, start, end, hours and note. Send those and nothing else, and
key the table on day and start. Added 2026-12-22.

### Show when an organisation's entry was written and changed
Labels: api, ui, decision
Where: api/src/beats/domain/models.py:267 (`Beat`), decision 19
If it is built: only on entries stamped as an organisation's, never on personal projects, shown to
the member first and then to whoever reads the record. It touches the timer, the editor, imports,
approved requests and offline changes, so the plan comes before the code, and it waits for an
organisation that asks for it. Added 2026-12-22.

### Show the processing agreement when an organisation is created
Labels: api, ui, enhancement
Where: ui/client/pages/organisations/OrganisationForm.tsx, api/src/beats/api/routers/organisations.py (`create_organisation`)
One step with the organisation's legal name, the whole text and one tick; the organisation keeps the
version, the time and who accepted. An older web app must still be able to create one while the two
halves deploy apart. Waits for the owner's word on whose name the interim agreement carries
([marketing.md](marketing.md), *Still the owner's*). Added 2026-12-22 (#352).
