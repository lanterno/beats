# The back office, second version

**Blocks:** nothing. **Blocked by:** the owner's yes to a second private bucket for step 4.

Asked for by the owner on 2026-12-22: a much better back office, with a marketing and sales
center in it where Claude builds the plans. What is built is
[docs/backoffice.md](../docs/backoffice.md), and its line holds for everything here: operational
metadata, never user content. What the marketing itself does is [marketing.md](marketing.md).
What a stranger meets on the way in is [shop-window.md](shop-window.md).

**The short version.** The back office was built to run the platform. It is thorough about what
can go wrong and says little about who comes and who stays. So it gets a second half:

- **Today** says how both halves stand, running the product and growing it, and names one next
  step.
- **Plan** is the marketing and sales center: one page over one private file that Claude writes.
  It is built, for reading ([docs/backoffice.md](../docs/backoffice.md) § *The plan*). That the
  owner's answers are kept is step 4.
- **Results** says who came and who stayed. It is built
  ([docs/backoffice.md](../docs/backoffice.md) § *The pages*).
- The menu, which had fourteen entries, shrinks to nine.

Sizes below are Claude's work: S is one short session, M a long one, L several. Paths that begin with
`app/`, `pages/` or `shared/` are in `backoffice/client/`, and those with `operator/`, `infrastructure/`
or `coach/` in `api/src/beats/`.

---

## What is wrong with it today

Measured on 2026-12-22 on two copies with made-up data, a small one and one with 164 accounts. The
sentences that were not true and the pages that slid sideways on a phone were mended the same day
([docs/backoffice.md](../docs/backoffice.md) § *Deployment* and § *The pages*).

- **Nothing on it says whether anybody came.** After 131 sign-ups in a month it said "One thing
  needs you. First: Organisation e00b01 has no owner.", on which the operator may act only when
  somebody there writes in.
- **Rows show ids where a name is allowed and already served.** "Waiting out a window" shows a
  job's id, and never says that somebody's account is about to be erased.
- **It can hardly be used on a phone.** The menu is a strip 2,074 px long with three entries in
  view, and the link that cancels a job is off the screen. The phone design approved in
  [docs/backoffice-mock/](../docs/backoffice-mock/) was never built.
- **People and Accounts draw the same list.**

Worth keeping: the title that is a sentence, a review before every act, empty states that say what
fills them, the "Back office" mark on every page, and an accessible base (axe finds almost
nothing).

## What it becomes

```
Today
Marketing and sales     Plan · Results
Customers               People · Organisations
Run                     Releases · Capacity and cost · Limits and abuse
Records (opens)         Jobs and windows · Privacy and compliance · Audit log ·
                        Runbooks · Who can get in
```

| Entry | Takes in | Answers |
|---|---|---|
| Today | Work queue | Is it running, is it growing, what do I do next? |
| Plan | built 2026-12-25 | What are we trying, what waits for me, what is Claude on? |
| Results | built 2026-12-25 | Who came, and who stayed? |
| People | Accounts, its lookup on top | Who is this, and what can I do about it? |
| Organisations | gains seats, months approved, last act | Which teams rely on it, and who would pay? |
| Releases, Capacity and cost | | What shipped before it broke? Will the database and the money last? |
| Limits and abuse | Trust and safety, and the switches of Access and controls | Who uses far more than the rest, and where is the brake? |
| Records | five pages, unchanged | What was done, what was promised, what waits |

Sales has no page of its own: a list of organisations by how far they have got would be the list
on Organisations a second time. Old addresses redirect (`/queue`, `/accounts`). Merging
health with releases, tabs inside Records and a bar of four places on the phone are the better end
state, and wait until the owner uses it from a phone.

The names and figures in the drawings on this page are made up.

### What Today says

```
The product is running fine. One listing is ready to send.

YOUR NEXT STEP
  Send the timer to a browser's store                 about 35 minutes
  The build, the text and the pictures are ready.
  [Open the step]   Not this week

RUNNING IT                            GROWING IT
  Yours to do: nothing                  13 signed up in 7 days, 41 in the 7 before
  Worth knowing:                        75 people logged time last week, 85 before
    Northwind has no owner              29 of the 64 from the week of 7 December
    An account is erased in 5 days        came back
  Up 99.7% · errors 0.04% · 412 ms      The plan: step 4 of 11
```

**Running it** is the sentence Today opens on already ([docs/backoffice.md](../docs/backoffice.md)
§ *The pages*, Today), with only the operator's own rows counted as due and "The product is running
fine." at its end. **Growing it** is the first of these that is true: something went out in the last 48
hours, and what followed; a step waits for the owner; nothing waits, and what Claude is on.

Only four kinds of queue row are the operator's to act on: a failed job, an open erasure request,
an account near its coach cap, the database near its limit. A fifth is Pete's spending near
its ceiling. Those are *Yours to do* and the badge. The other kinds are *Worth knowing*, which ends
the row that reads "Today" for ever.

## The marketing and sales center

It answers two questions: what do I do next, and did the last thing work?

**Who does what.** Claude researches, writes the plan, drafts for our own pages and the stores,
prepares everything a step needs and writes a short note each week. The owner decides, writes by
hand what a community wants from a person, signs, and talks to people. The back office shows the
plan, keeps the answers and counts what followed. Claude gets no role, no allowlist entry and no
database user there.

### Sales

Selling is a bet like the others, with its steps. Organisations gains what the price is counted in:
seats (counted as [docs/pricing.md](../docs/pricing.md) defines one, everybody who has joined),
past the free ones or not, how many months are approved, and the day of the last act in its log.
Those are counts and days from `org_members`, `org_assignments`, `org_timesheets` and `org_audit`,
**never an entry**, and [legal/dpa.md](legal/dpa.md) § 2 names each read before it ships. Whom one
may write to, by country and by means, is a set of places. No prospect is stored anywhere. When
somebody writes in, the owner says so in the next sitting, and the note says what about, with no
name.

### Where the answers are kept

In a second private bucket, which the operator's account writes through the runner, while it may only read
the plan's own. Until then a press copies the answer, and the owner pastes it into the chat.

## Decisions this reopens

In [docs/backoffice.md](../docs/backoffice.md) § *The pages, by the job they serve*, each to be
changed there when its step ships:

| Under | Says today | Becomes |
|---|---|---|
| *Today* | One sentence, about running the product | Two, side by side. A launch makes "is it up?" and "did anyone come?" the first two questions |
| *Work queue* | It has a page | Its rows stand on Today. A second page only makes the counts disagree |
| *Work queue* | The badge counts every row the queue lists | It counts only the kinds that are the operator's to act on, so a row nobody can act on no longer keeps it lit |
| *Work queue* | "Nothing is stored" about a row | Holds for the platform's rows. A plan's step is a task, so it has a state |
| *Review* | Every command is carried out from a page of its own | `plan.answer` acts where it stands. It touches no person, reaches nothing outside, and another press undoes it |
| *People* and *Hours logged* | They are for the people who market the product, not for its operator | They are the owner's, so they sit in the owner's menu |

## What must not happen

- **The center must not become the reason marketing waits**, nor eat the time.
- "Fine", "clear" or "nothing needs you" printed on a guess. The rule for it is built, and holds for
  both halves ([docs/backoffice.md](../docs/backoffice.md) § *The pages*, Today).
- No address and nothing typed goes into a URL; Cloud Run keeps every URL for 30 days.
- No third value in `OperatorIdentity.role` without a gate in front of every read, and a test that
  asks each route as that role.
- Two pages never list the same people or organisations.
- A new count ships after the PRIVACY.md sentence that describes it, never before, and enters the
  *Sees* column of docs/backoffice.md in the same change. Before anybody signs,
  [legal/dpa.md](legal/dpa.md) § 2 and [legal/dpia-template.md](legal/dpia-template.md) § 3 also name
  what step 8 will add: seats, months approved, the last act.
- Every new route joins the wall test (`api/src/test_operator.py`), the center's included.
- The Terraform goes in a commit of its own, after checking that Cloud Build's account still holds
  its wide roles (terraform/README.md § *Operator Deployment*): a failed apply blocks every API
  deploy.
- A secret for an outside source is read as the job runs, never mounted on `beats-operator-jobs`: a
  mounted secret that cannot be read stops the job, and with it the erasures.
- Days, targets, drafts, places and figures of the plan stay out of this repository, its commit
  subjects and its Actions logs. It is public.

## Work

In order. Each step ships on its own. Steps 1 and 2, the test that opens every page in a browser and the
sentences that were not true, shipped on 2026-12-22, step 3, Plan and the *Records* entry of the menu, on 2026-12-25, step 5, the brake for a day with many people
([docs/backoffice.md](../docs/backoffice.md) § *Controls* and its runbook), on 2026-12-24, and step 6, Results, on 2026-12-25.

- [ ] **4. Answers are kept** (S). The second bucket, with `objectUser` for the operator on it
  alone, and `plan.answer {step, answer or none, seen}` through the runner, where `seen` is a hash the
  API gives with each step: 409 `PLAN_MOVED` if that step changed since the page loaded (the file's own
  generation moves with every push). The answer is kept with that hash and the day it was given. One
  given to an older wording of the step counts no more. `later` is the one key with a meaning of its
  own, *Not this week*: it counts until the week is over, and then the step waits again. Every other
  answer takes the step off the owner's list and leaves it to Claude. The step and the answer's key go
  in the audit, never text. `pages/Review.test.ts:478` fails for a command without an entry in
  `shared/commands.ts`; this one acts where it stands, so the test names it as its exception. Its own
  tests go in a new file: `test_operator_commands.py` has 21 lines left under its ceiling. *Done when*
  an answer pressed on a phone is in the next `plan.py pull`.
- [ ] **7. Today, both halves** (M). `shared/lib/today.ts` with three pure functions:
  what is running, what is growing, what is next. The queue's rows with their reasons, `/queue`
  redirecting. The figures' age is printed. *Done when* the badge, the sentence and the list agree on
  all three fixture days.
- [ ] **8. One list of people, names, seats, nine entries** (L, after 7). The lookup moves on top
  of People; pills instead of typing, from what a row already holds (new this week, no session yet,
  suspended), 50 rows at a time, kept in the URL. No *came back* and no *quiet* there: that would take
  each person's working days, and Results says how many, in groups. The queue and the job list carry an
  organisation's name and a command's own title instead of ids; a review never prints what it asks you
  to type. Organisations gains its columns, with the organisation reads carved out of
  `operator_reads.py`. *Limits and abuse* keeps `/trust` and gains the two switch panels of
  `pages/Access.tsx`; what is left of that page becomes *Who can get in* and keeps `/access`, and the
  links to the switches move along (`shared/lib/queue.ts:133`, `:141` and `:152`, `pages/Today.tsx:352`,
  `shared/commands.ts:126`). The menu, the phone and ⌘K read one list, where today two are kept by hand
  (`app/App.tsx:64`, `shared/lib/palette.ts:38`). *Done when* nine entries fit 1,280 by 800 and every old
  address lands.
- [ ] **9. The phone** (M, after 8, and only if the owner opens it there; Plan and the sign-up review
  work on one before this). A Menu button in place of the strip, tables as cards under 640 px in the one
  shared `Table` (`shared/ui/index.tsx:170`), a title and a skip link per page. *Done when* every act can
  be reached at 360 px without sliding a table.

### Later, each on its own sign

| What | The sign |
|---|---|
| Visits by site and GitHub's figures drawn daily | Reading them once a week, as Claude does for the note, no longer keeps up |
| What went out, marked on the charts, with the seven days before and after it | Three things have gone out and the note no longer says enough |
| The counts of Results written daily into the bucket, for the note | The owner has pasted them four weeks in a row. docs/backoffice.md § *Architecture* keeps no figure worked out ahead but the database's size, so that is reopened first |
| A weekly review that starts by itself, with an account of its own that can write the plan and nothing else | Four reviews in a row that were worth reading |
| *Sales* as an entry in the menu | The first organisation past the free seats that is no pilot |
| Health and releases as one page, Records in tabs, the phone's bar of four | The owner opens it from a phone in most weeks |
| People read from the API in pages | 1,000 accounts |
| The queue as a page again | More than ten rows for a week |
| A record of each lookup, and the audit's *who* | A second person on the allowlist, with PRIVACY.md first |
| A deploy of its own | More than five pushes a week that touch only the back office, for a month, or the first one whose failure holds up an API fix. 14 of the 99 builds since 2026-11-08 were such pushes, none failed |

## Left out

- **Incident pages, snoozing, a list of restrictions.** Still for a second reader who does not
  exist (docs/backoffice.md § *What it does not keep*).
- **A board, a timeline or a calendar for the plan.** One person needs one ordered list with a
  holder on each step.
- **Pages of their own for drafts, channels, a funnel and sales.** One page holds them.
- **A count of who asked about what.** A handful of mails is a line in the week's note.
- **A list of prospects or press contacts.** Personal data about people who never signed up, with
  duties attached.
- **An AI chat inside the back office.** The owner talks to Claude already, and the site that can
  erase accounts should hold no model key.
- **Accounts seen per day, kept daily.** A daemon left running counts as seen. Who logged time on a
  past day can be counted at any time.
- **Which channel an account came from**, a rate from visits to sign-ups, percentages and arrows.
  The first is a new fact about a person; the rest mislead in small numbers.
- **A Markdown reader, a versions page, an undo button for plans.** Plain sentences are enough, and
  the bucket keeps the old versions.
- **A new look.** The sky, the panels and the type stay.
