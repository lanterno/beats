# Billing an organisation's projects

**Not built, and not started.** Nothing here is built before a firm asks for it or the owner says so. The decisions
are **proposed**: the owner has not read them yet.

## What it is for

A small firm that sells its hours has a few clients and an agreed rate for each. At the end of a month it has to know
what each client owes, what was done, and which hours are not approved yet. LifePete has the hours and the approvals,
but not whom a project is for or what an hour costs. This plan adds a client and a rate on an organisation's project,
and the organisation's month for each client, on the screen and on paper. The firm still writes the invoice.

No firm has been asked: that one would ask for this first is read from other tools' reviews
([marketing.md](marketing.md), *Selling to organisations*). This is the design
[#340](organisations.md#340--money-behind-the-organisations-own-roles) waits for.

## What is there today

- **An organisation's project is billed by nobody.** `BillingService.set_project_billing` refuses it (409
  `ORGANISATION_PROJECT`, `api/src/beats/domain/billing_service.py`), and connecting a project its owner bills is
  refused too (409 `PROJECT_HAS_BILLING`, `domain/organisations.py`).
- **The way round is a spreadsheet.** The firm pastes `record.csv` into
  [month-to-bill.xlsx](../docs/files/month-to-bill.xlsx) and types a rate for each project there.
- **Personal billing is one person's.** Its stores put `user_id` on every query and document (`MongoStore`), and erasing
  an account deletes all of them (`infrastructure/erasure.py`).
- **The arithmetic does not care whose an hour is.** `assemble_client` (`domain/billing.py`) groups finished entries by
  project and local day, and rounds once for each line. It reads no name and no note.
- **One reader sees the organisation's hours**: `MongoOrganisationRecords`, finished entries with its stamp on its own
  projects, each with whose it is (`beats_between`).
- **Roles have three capabilities** (`domain/models_organisations.py`), and none is about money.

## Decisions

Settled by the owner, and not argued here: owners and admins alone read money, as one capability on the role (#340); no
monitoring; LifePete writes no invoice; money is integer minor units; an approved month is locked; no typing that can be
avoided; the price of a seat. Everything below is **proposed**. Where a decision's number stands in brackets, it is one
of [docs/organisations.md](../docs/organisations.md), and so are the four rules.

1. **One door.** `OrgRole.reads_money` is true for owner and admin, and covers writing too: whoever sets a rate has to
   see what it does. It is read in one dependency, which finds the caller's membership through
   `OrganisationService._member`, asks the capability, and returns the billing service bound to that organisation.
   Nothing else builds that service or its stores, and the dependency hangs on the router, so no route can forget it.
   *Rejected:* a check in each route, where one forgotten line shows a rate; money in existing answers, blanked.
2. **Collections of the organisation's own**, `org_clients` and `org_project_billing`, with no `user_id`. A firm's
   client has to outlive the admin who typed it, and no personal route, assistant or report link can find a row without
   a user. `MongoStore`, which keeps people apart, is left alone.
   *Rejected:* an `organisation_id` on the personal collections, where one missed condition shows one party's money to
   the other; fields on the project, which reaches every member's devices, or on the assignment, which is the member's.
3. **The same arithmetic, and a small service beside the personal one.** `assemble_client`, the rate's order (the
   project's own, else the client's), the currency's lock and the closed past are the rules of
   [docs/billing.md](../docs/billing.md), used as functions. A line is one project at one rate over everybody. **The
   lines are the figures**, and every total is a sum of lines. The hours of a person or of one entry are rounded on
   their own, so they can add up to some hundredths more or less than their line. The assembler is given no name and no
   note, which keeps them out of a report link: the organisation's service joins both afterwards, by `beat_id`.
4. **Hours come from the record's reader alone.** So what a member kept back at a connect is never billed, and nobody is
   told that there is any. A running timer is in no figure and no flag. Days off are never billed. Time entered for a
   member counts, and so do the entries of people who have left or whose account was erased.
5. **Days are the organisation's**, in its own timezone, as in the record and the approved month, so no `tz`. In the
   caller's zone, two admins would get two bills for one October.
6. **A project of any kind can have a client.** Kind says where a contract lives. A firm's people can have their
   contract on a client's project, a day job, which is billed all the same.
7. **No rate for a person.** A client has dated rates, a project may have its own, and two rates on one job are two
   projects of one client. A rate beside a name is personal data, close to pay, and by the settled rule the person could
   not read it. The plan accepts what this costs: where everybody on a job has a rate of their own, the firm needs a
   project for each person, whose rate is then in effect the person's. People have to pick the right one of several like
   projects, and a rise is typed on each. For such a firm this is no better than the spreadsheet (question 2 below).
8. **Nobody is told which projects are billed.** Everybody reads one sentence, before joining, when connecting and on
   *What Acme can see*, the same whether or not anything is billed: Acme may bill the hours on its projects to its
   clients, or leave some off a bill; it may show a client your name and your notes; its owners and admins alone read
   what it charges. No pill, field or refusal says more.
9. **The month is never held back. It says what is missing**, for each client:
   - **hours not approved yet**, of the billable ones, by project and person, with where each month stands: not handed
     in, waiting for a decision, or back with the person (sent back or reopened). Somebody who was taken off the project
     or has left can hand in nothing, so they are listed only where a sheet exists: that one can still be approved.
     Where nobody in the organisation has handed in that month, one quiet sentence stands in place of the list, because
     some firms approve nothing. While the month runs, it says only that it does;
   - **hours with no rate**, such as those before the client's first rate: they are on a line with no amount;
   - **hours not billed on a billed project**, such as those before the day its billing starts.
   *Rejected:* refusing the month until all is approved, since a bill often goes out while somebody is on holiday;
   pricing at the approval, which a manager gives, who reads no money.
10. **The past is closed as for a person, and the server asks.** A write that changes figures before the 1st of this
    month, in the organisation's zone, needs `rewrite_past`, else 409 `RETROACTIVE_CHANGE`. So does a merge into a
    project billed since before then, and a new timezone once any project is: it moves entries near midnight to another
    month, or across the day a rate began. A project's first billing does not, as today. A rate is not refused for an
    approved month, which holds hours and no money.
11. **No figure of money is stored**, so an ended month can still move: an entry changes before the approval, an
    approved month is reopened, mended and approved again, a rate is rewritten. The page shows what the sheets' history
    already knows: whose month was reopened, and when it was approved again. What is printed carries the day it was
    made, so that two prints of one month can be told apart.
12. **A client is a name, a currency and rates.** No contact: nothing uses one, and it is a third person's data.
13. **The client gets a page, never a login.** The firm's name, the client, the month, the lines and the total. Three
    boxes: amounts (on), who worked (off), what was done (off). What was done is the day, the project, the hours and the
    note the person wrote already, so nobody types anything for it. No start or end, break, day off or balance: those
    are between the firm and its people. It is no invoice: no number, no tax.
    Notes were written for colleagues, and nobody can mend one in an approved month or after its writer left. So a click
    leaves one row's note off this print, which the browser keeps, as it does the boxes. Somebody whose account was
    erased keeps their hours on the line and is printed as "a former member", with no note, whatever is ticked: their
    record stays for the working-time law, not for the firm's clients.
14. **The words change first, and no note from before them is printed.** Beside an entry's note on any of an
    organisation's projects it says "Acme can read this note and may show it to a client", a release before the page
    that can print one. It says so on every project, billed or not. Each server stores the day it first ran with that
    line, and the page leaves out the note of every entry up to that day: those were written beside "Acme can read this
    note" and nothing more (rule 4, *nothing is retroactive without consent*). A companion not updated keeps the old
    line.
15. **The audit log says who changed what, and no amount**: the client's or the project's name in the details, and the
    first month touched where the past was rewritten. It carries no `project_id`, which the operator would see, and no
    subject, so no such entry is in a member's own log (decision 36).
16. **An owner or admin can take one entry off the bill.** Work done twice, or given away, would otherwise have to move
    to a project with no client. Only its writer can move it, and nobody once they have left; an approved month has to
    be reopened first; and where their contract is on the client's project, the hours leave their balance, so a choice
    about the bill changes what the employer owes them. The mark changes no hour, record or balance. It goes to
    `assemble_client` as an override, one way only, and setting it is its own consent to change the past, as today.
    Against it: the person is not shown it (question 3 below).

## Who sees what

| Who | Clients, rates, amounts | What they are told |
|---|---|---|
| Owner, admin | read and write | the whole month for each client |
| Manager, viewer, member, somebody who has left | nothing: no tab, 403 or 404 | decision 8's sentence, and the line beside a note |
| The firm's client | the page the firm hands them | the lines; amounts, names and notes as ticked |
| Paired devices, Pete, assistants, API keys, webhooks, a personal backup, `record`, `visible` | nothing, an owner's own included | nothing |
| The operator | nothing | that an act was made and when: the audit log without its details |

A viewer, often the accountant, reads no money by the settled rule: an owner or admin hands them the page.

## Data model

```
org_clients             organisation_id, name, currency, rates: [{effective_from, rate_minor}], archived, created_at
org_project_billing     organisation_id, project_id, client_id, terms: [{effective_from, billable, rate_minor | null}]
org_entries_not_billed  organisation_id, beat_id                                                     (step 7 only)
organisations           + entries_purged_before: a day, or null
```

Indexes: `organisation_id` on the first; `(organisation_id, project_id)`, unique, and `(organisation_id, client_id)` on
the second; `(organisation_id, beat_id)`, unique, on the third. The month's read has its index already. Saving the
organisation's settings must not write the new day, as it does not write `read_only_since`. The models are today's
`Client` and `ProjectBilling`, which name no owner: the store writes it.

The code goes into files of its own, `domain/organisation_billing.py`, `infrastructure/organisation_billing.py` and a
router with its schemas: `billing_service.py`, `employment.py`, `ports.py` and `exceptions.py` are close to the 1,000
lines of `CLAUDE.md`. `_locked` and `_check_move`, private to `billing_service.py` and pure, move to
`domain/billing.py`. There the assemblers ask for a small protocol (`name`, `kind`) in place of `Project`, which
`OrgProject` is not, and `assemble_billing`, which lists hours without a client for freelance projects only, takes a
parameter.

## HTTP contract

Under `/api/organisations/{id}/billing`, in a router with the read-only gate (`refuse_read_only`) and the one dependency
of decision 1 above. `/api/organisations` is on no list for devices, assistants or keys, and stays off them.

| Route | What |
|---|---|
| `GET /clients?archived=`, `POST /clients` | List with each one's rates; add one: name, currency, rates |
| `PUT`, `DELETE /clients/{cid}`, `POST …/archive`, `…/unarchive` | As for a person's client; the `PUT` with `rewrite_past` |
| `GET /projects`, `PUT`, `DELETE /projects/{pid}` | Each billed project with its client and terms; set them; stop billing. Both writes with `rewrite_past` |
| `GET /month?month=` | Totals for each currency; each client's month; the projects with hours and no client |
| `GET /clients/{cid}/month?month=` | One client's month, and its entries (day, project, person, hours, `billable`, note) |
| `PUT`, `DELETE /entries/{beat_id}/not-billed` | Take an entry off the bill, and put it back (step 7) |

A client's month is its lines, each with its people and their hours; `billable_hours`, `unpriced_hours` and
`non_billable_hours`; `unapproved`, by project and person with hours and state; and `reopened`, by project and person
with the days. Two reads and not one: the overview does not need thirty people's entries, and the page for one client
never holds another's. Amounts go with `currency` and `minor_units`, and no person and no entry has one. Whether a name
or a note may be printed (decisions 13 and 14 above) is the server's answer, not the page's.

Refusals: 404 `ORGANISATION_NOT_FOUND` for an outsider, 403 `ORGANISATION_ROLE_REQUIRED` below admin, the same on every
route and whether or not anything is billed; `UNKNOWN_CURRENCY`, `CURRENCY_IN_USE`, `CURRENCY_MISMATCH`,
`CLIENT_HAS_PROJECTS`, `RETROACTIVE_CHANGE`, `MONTH_NOT_STARTED` as today; one new, 409 `MONTH_PURGED`.

Changed elsewhere: `POST …/projects/{pid}/merge` and `PUT /api/organisations/{id}` take an optional `rewrite_past`,
false when left out, so the web app already deployed goes on working.

## The UI

- **A *Clients* tab** on `/organisations/:id`, after *Projects*, for owners and admins (`readsMoney` in
  `entities/organisation/model/roles.ts`). It opens on the last month that ended, the one to bill.
- **At the top** the totals, one for each currency, and what is missing (decision 9 above). A month that was handed in
  links to *Approvals*; for one that was not, which *Approvals* does not list, the line names the person.
- **A panel for each client**: lines of project, hours, rate and amount, its hours with no rate and not billed, and the
  months reopened. A line opens to its people, with hours.
- **Last, the projects with hours and no client**, in one quiet line, each with *Bill it*, since one may be forgotten.
- **To set up**: a client is a name, a currency and a rate; billing a project is picking the client and the first day. A
  change to a past month asks in the API's words (`withPastConsent`).
- **The page to print**, `/organisations/:id/clients/:clientId/month?month=`, stands outside the app's frame, like the
  month sheet. Its bar, which is not printed, holds the boxes, what is missing, and how many billed entries have no
  note, so that the firm can ask before it approves. Under people or days, one printed sentence says that each is
  rounded on its own and the lines are what counts. Its fixed words stand in one place, for a second language.

## At the edges

- **Connect**: a project its owner bills stays refused. The refusal names the way out: keep that project for the months
  it billed, and connect a new one.
- **Merge**: refused while the source has a client (409 `PROJECT_HAS_BILLING`), since two lists of dated rates have no
  right union: stop billing it, or merge the other way round. **Archive** keeps the terms, and past months still read.
- **Retention**: a purge that takes entries first writes its cutoff on the organisation (`entries_purged_before`, never
  moved back), and a month that starts before that day is refused with `MONTH_PURGED`: it would come out smaller and
  look like a correct bill. The period set today does not say this, since it can be lengthened after a purge, and a
  purge is run by hand or, for some countries, not at all. Until one has run, old months read as the record does.
  Clients and rates stay, and a mark (decision 16 above) goes with its entry.
- **Read-only** (decision 40): months can be read and printed, and nothing is written.
- **Close and delete**: the new collections go with the rest, and no member is handed them. The counts a deletion
  returns, which the operator's own audit keeps, leave them out. The closing panel says to print the months first.

## What PRIVACY.md and DATA.md have to say first

[PRIVACY.md](../PRIVACY.md), with step 1, before there is anything to show: in *An organisation you join*, the sentence
of decision 8 above; that no note from before the new line is printed, and after an erasure neither your name nor a
note; and what you are not shown, where it says that you see "exactly what it holds about you". Also that no client,
rate or amount reaches a device, Pete, an assistant, a key, your backup or the control plane.

[DATA.md](../DATA.md), with the step that makes the first document: the collections, the new field and the audit log's
new events. That no amount is stored stays true. The drafts in [legal/](legal/) are read again (#352).

## Work

In this order, the API before the web app, since the two deploy apart. A step's *sign* is what it waits for; 2 to 6 have
that of 1. **The first release that answers a firm is steps 1 to 6**, with 7 if question 3 is a yes: after 5 there is
nothing yet to hand to a client.

- [ ] **1. The words** (S). *Sign: a firm asks for a client and a rate, or the owner says so, and questions 1 and 3 are
  answered.* The line beside an entry's note (`SessionEditForm`, `TodayFeed`, `WeekDays`, the companion's
  `popover_app.dart`; the one in `ContractTermFields` is about a contract and stays), and the stored day it began.
  Decision 8's sentence in `JoinPage`, `ConnectProjectDialog` and *What Acme can see*. `JoinPage` now says "Nothing else
  crosses" and "you can always read exactly what it holds", and both have to be true again. PRIVACY.md, and decision 1
  of docs/organisations.md. The companion needs a release.
- [ ] **2. The door, and clients** (M). `reads_money`, the dependency, both collections with their indexes and in
  `delete_organisation_rows`, the routes for clients, the audit events, the day a purge writes, DATA.md. Tests: every
  route under `/billing`, off the API's own list as `test_organisations_read_only.py` does it, called as each role; a
  planted client's name and rate in no byte that anybody below admin, a device, an assistant, a key, a backup or the
  operator reads; every `org_*` collection on the list that a deletion walks.
- [ ] **3. A project's client and terms** (M). The routes, the closed past with the timezone's, the currency's rules and
  the merge's refusals, in one release: a billing must not outlive its project.
- [ ] **4. The two reads of a month** (M). Tests: two people with 20 minutes each are 0.67 h on the line and 0.33 h
  each; a project billed from the 15th and a client whose rate starts late say what they leave out; an entry near
  midnight falls on the organisation's day; a leaver's and an erased account's hours count; a running timer, a day off
  and hours kept back do not; a leaver's sheet still waiting is listed; a longer period brings no purged month back.
- [ ] **5. The *Clients* tab** (M), its dialogs and the closing panel's words. Where a role is picked, the admin's hint
  says that an admin reads what clients are charged.
- [ ] **6. The page to print** (M), at the earliest a release after step 1. Its route goes into `pages.spec.ts`. Tests:
  no old note and no erased person's name is printed. What becomes untrue changes with it: lifepete.com's page about
  teams, [marketing.md](marketing.md), [billing.md](billing.md), #340 in [organisations.md](organisations.md),
  [docs/pricing.md](../docs/pricing.md), [docs/billing.md](../docs/billing.md) (decision 10 of *The month as a file*, 16
  of phase 1b) and docs/organisations.md (decision 8).
- [ ] **7. One entry off the bill** (S). *Sign: as 1, and a yes to question 3.* The collection, its two routes, the
  deletion and the purge, and an unprinted control on each row of the page to print.

**Ask the first firm, before step 2:** Do two people on one project cost your client different amounts? (If so, steps 3
and 4 wait for the owner's answer to question 2: a rate for a person changes what a line is.) Do you bill by the
calendar month? By the hour, or by the day or a fixed price too? (The last two are kinds of line this plan does not
have.) Do you ever leave an hour off a bill? Do you approve months? Do your people write down what they did, and where?
Does your client sign the month, on what, and in which language does it read it?

## The owner's to decide

1. **What of a member may go to the firm's client?** Each is off until ticked, and comes after step 1.
   - **(a) The name** of who worked. *Recommended: yes*, in earlier months too: a name is ordinary on such a page.
   - **(b) Notes written beside the new line.** *Recommended: yes.* What was done is half of what a firm is expected to
     ask for, and `record.csv` hands the firm every note already. After a **no**, step 6 has lines and hours by day.
   - **(c) Notes from before it.** *Recommended: no.* They were written with no word about a client, some by people who
     have left and will never see one. A **yes** would be an exception to rule 4.
2. **May LifePete hold a rate beside a person's name that the person is not shown?** *Recommended: no, and ask again
   when a firm needs it.* **Yes** is one more step (M): dated rates for a person on the project's billing, used before
   the project's own, with a line of their own. The person could then ask for that rate by law (art. 15 GDPR), so they
   are better shown it from the start, which the settled rule does not allow. And erasure gets a new row to clear.
3. **May an owner or admin take one entry off the bill, when its writer is not shown which?** *Recommended: yes*, with
   decision 8's sentence saying that it happens. After a **no**, such hours move to another project, with what decision
   16 above says that does to the person, or they stay on the bill.
4. **Is this built before a firm is asked to pay?** [marketing.md](marketing.md) leaves it open. *Recommended: no.* A
   firm on trial is told at the start that this is missing, and step 1 starts when it says that it needs it.

## Left out, and why

With a sign, each can be added without changing what is above:
- **The month as a file** (S). *Sign: a firm's bookkeeper asks for one.* The page has the lines to copy, and
  `record.csv` every entry. It follows `clientMonthFile.ts`, guards notes against formulas, and needs each entry's rate.
- **The page in German** (S). *Sign: a firm's client does not read English.*
- **A mark that a month was billed**, with its lines as they were (M). *Sign: a firm says a figure moved after its bill
  went out.* It would be the first amount stored: read [billing.md](billing.md), *Invoices*, first.
- **A link the client opens, or confirms the month on.** *Sign and size:* [add-ons.md](add-ons.md), *A proof of hours*.
- **Budgets** (M). *Sign: a firm sells hours in blocks.* Owners and admins alone would read one, in hours too:
  docs/billing.md (decision 16 of phase 1b) leaves open that lower roles see those, but they say what a client bought.

Without one: **invoices and handing over to bookkeeping** ([billing.md](billing.md), [add-ons.md](add-ons.md)); **cost
rates, margins, utilisation, an amount for a person**, which measure people; **a member's own billing of an
organisation's project**, since two sides billing the same hours is its own question; and **carrying a person's client
over at a connect**, which would show the organisation what the person charged.
