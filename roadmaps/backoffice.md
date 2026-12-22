# The back office, second version

**Blocks:** the first post, by step 5; nothing else. **Blocked by:** nothing for steps 1, 2 and 5;
the owner's yes to a private bucket for steps 3 and 4, and to a sentence in PRIVACY.md for step 6.

Asked for by the owner on 2026-12-22: a much better back office, with a marketing and sales
center in it where Claude builds the plans. What is built is
[docs/backoffice.md](../docs/backoffice.md), and its line holds for everything here: operational
metadata, never user content. What the marketing itself does is [marketing.md](marketing.md).
What a stranger meets on the way in is [shop-window.md](shop-window.md).

**The short version.** The back office was built to run the platform. It is thorough about what
can go wrong and says little about who comes and who stays. So it gets a second half:

- **Today** says how both halves stand, running the product and growing it, and names one next
  step.
- **Plan** is the marketing and sales center: one page over one private file that Claude writes
  and the owner answers with a press.
- **Results** says who came and who stayed.
- The menu shrinks from fourteen entries to nine, so the center joins a smaller back office.

Sizes below are Claude's work: S is one short session, M a long one, L several. Paths that begin with
`app/`, `pages/` or `shared/` are in `backoffice/client/`, and those with `operator/`, `infrastructure/`
or `coach/` in `api/src/beats/`.

---

## What is wrong with it today

Measured on 2026-12-22 on two copies with made-up data, a small one and one with 164 accounts.

- **Today can say all is well while the product is down.** Its sentence is read off the queue
  alone (`pages/Today.tsx:48`). With the API failing almost half of its requests it still said
  "Nothing needs you right now. Every check came back clear.", with the bad figures further down.
- **Nothing on it says whether anybody came.** After 131 sign-ups in a month it said "One thing
  needs you. First: Organisation e00b01 has no owner.", on which the operator may act only when
  somebody there writes in.
- **Two titles mislead.** People said "147 were here in the last 30 days" of 164, but 131 of those
  had signed up in the same 30 days. Hours logged joins the hours of all time to the people of the
  last 30 days.
- **A review can say something untrue.** When its preview fails, it gives "At once" as the time for
  an erasure that waits seven days (`pages/Review.tsx:511`). Below 1,024 px its button stands above
  the changes it asks you to check.
- **Rows show ids where a name is allowed and already served.** "Waiting out a window" shows a
  job's id, and never says that somebody's account is about to be erased.
- **It can hardly be used on a phone.** The menu is a strip 2,074 px long with three entries in
  view, one person in the list takes 99 px with the address broken over four lines, and the link
  that cancels a job is off the screen. The phone design approved in
  [docs/backoffice-mock/](../docs/backoffice-mock/) was never built.
- **Fourteen entries need 964 px** and run off a laptop's screen. People and Accounts draw the
  same list.
- **It asks for typing.** Seven of the 23 boxes in the reviews want a date or one of a few words.
  Slowing sign-ups, the act most likely on a busy day, takes an instant in UTC written by hand.
- **No test opens a page in a browser**, so none of this could have been caught.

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
| Plan | new | What are we trying, what waits for me, what is Claude on? |
| Results | Hours logged, and the sign-ups chart of Trust and safety | Who came, and who stayed? |
| People | Accounts, its lookup on top | Who is this, and what can I do about it? |
| Organisations | gains seats, months approved, last act | Which teams rely on it, and who would pay? |
| Releases, Capacity and cost | | What shipped before it broke? Will the database and the money last? |
| Limits and abuse | Trust and safety, and the switches of Access and controls | Who uses far more than the rest, and where is the brake? |
| Records | five pages, unchanged | What was done, what was promised, what waits |

Sales has no page of its own: a list of organisations by how far they have got would be the list
on Organisations a second time. Old addresses redirect (`/queue`, `/accounts`, `/hours`). Merging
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

**Running it** is the first of these that is true: a check did not answer, and which; errors over
2% or p95 over 5 s (the alerts' own lines, `terraform/alerts.tf:105` and `:167`), a release that did
not start, or an outage customers are being told of, in figures; something of the operator's is
overdue, then due; "The product is running fine." **Growing it**: something went out in the last 48
hours, and what followed; a step waits for the owner; nothing waits, and what Claude is on.

Only four kinds of queue row are the operator's to act on: a failed job, an open erasure request,
an account near its coach cap, the database near its limit. Step 5 adds a fifth, Pete's spending near
its ceiling. Those are *Yours to do* and the badge. The other kinds are *Worth knowing*, which ends
the row that reads "Today" for ever.

### What Results says

Per week of sign-up: signed up; logged time; logged it on a second day in the first week; in days 7
to 13; in days 28 to 34. And one number to steer by, the **regulars**: people who logged time in
three different weeks, the last within 14 days. It is one count, over everybody, and beside it over
the accounts made since the day a bet counts from, once five have come since: a bet is judged by who
came after it began. Neither is a group, so both are shown from one up.

- Left out, and the page says how many: the owner's own accounts, and everybody who is or was a
  member of an organisation. They were asked to come, and their entries are their employer's record.
- Only finished sessions the person logged themselves, begun after the account was made, count.
  The browser extension brings in weeks of older time, which would make everybody look active on
  arrival.
- `last_seen_on` is never use: a paired daemon keeps it fresh with nobody there.
- "18 of 41", never a percentage under 100 people. Weeks are joined until they hold five people,
  and a window still open shows the day it closes, not a zero.
- Under the table, each from five people up: what people tapped for *Where did you hear of
  LifePete?* ([shop-window.md](shop-window.md), step 11), how many accounts paired each of our apps
  (step 3 there), and how many who logged time in the last four weeks have a day job or do freelance
  work. Beside them stand the presses on the German link (step 9 there), from one up: they come from
  visitors and no accounts, and nothing else shows them. Each has its sentence in PRIVACY.md first.
- Charts get a scale, and weeks where days would be too thin. A sign-up is never tied to a channel,
  and the page says so.

## The marketing and sales center

It answers two questions: what do I do next, and did the last thing work?

**Who does what.** Claude researches, writes the plan, drafts for our own pages and the stores,
prepares everything a step needs and writes a short note each week. The owner decides, writes by
hand what a community wants from a person, signs, and talks to people. The back office shows the
plan, keeps the answers and counts what followed. Claude gets no role, no allowlist entry and no
database user there.

### What it holds

Three things and one fixed part, in one file. Marketing and sales use the same three.

| | What it is | Fields | States |
|---|---|---|---|
| **Bet** | What we try, and what would make us go on or stop | whom it is for, one count and the day it counts from, a line for *go on*, what follows in between, a line for *stop*, how many must have come before *stop* can be said, the day it is decided, why | proposed, running (three at most), then kept, changed or stopped |
| **Step** | One thing one person does | its bet, title, why in a sentence, who holds it (the owner, Claude, somebody else), minutes, the week, what it waits for, the place, words to copy or facts only, two to four answers with one recommended, the day it went out | waiting, ready, done, dropped |
| **Place** | Somewhere with rules of its own: a community, a store, a country's law on writing to companies | name, link, who writes (the owner by hand, Claude drafts and the owner sends, nobody), the rules, not before, the day they were read | fresh, or stale 14 days after it was read |
| **The words** | What we say, approved once: a line, a paragraph, the price, the answers to the hard questions | the text, and its proof in this repository | |

A decision is a step whose answers are its options. A post is a step with a place. A pilot team is
a chain of steps. The weekly review is the file's own note, a few lines with one row of figures.
Everything else a plan could hold (scores, a content calendar, a backlog, a pipeline, contacts) is
upkeep for one person and changes no decision.

With made-up values:

```json
{"format": 1, "written_at": "…", "minutes_a_week": 90,
 "note": ["Nine people signed up this week, usually two.", "…"],
 "bets": [{"id": "stay", "title": "People who stay", "for": "…", "count": "regulars",
   "counts_from": "…", "now": 3, "go": 8, "between": "…", "stop": 2, "at_least": 50,
   "read_from": "…", "decide_on": "…", "state": "running", "why": "…"}],
 "steps": [{"id": "store", "bet": "stay", "title": "Send the timer to a browser's store",
   "why": "…", "holder": "owner", "minutes": 35, "week": "…", "waits_for": [], "place": "store-a",
   "words": "…", "facts": [], "state": "ready", "out_on": null,
   "answers": [{"key": "out", "label": "It is out", "recommended": true},
     {"key": "later", "label": "Not this week"}, {"key": "back", "label": "Something is wrong"}]}],
 "places": [{"id": "store-a", "name": "…", "url": "https://…", "who_writes": "claude_drafts",
   "rules": ["…"], "not_before": null, "read_on": "…"}],
 "words": [{"id": "price", "text": "…", "proof": "docs/pricing.md"}]}
```

`now` is written by Claude, or left empty, until Results can answer it. `minutes_a_week` is the owner's
limit. `read_from` is the day of the first reading: from then on `check` compares with the version it
pulled and refuses a changed `go`, `stop`, `at_least`, `counts_from`, `decide_on` or `read_from` itself.

### What the owner sees and presses

```
Plan                                                     written 2 days ago
Two things wait for you, 40 minutes.

WAITING FOR YOU
 1  Is this picture right?          5 min   (Use it) (Another one)
 2  Send the timer to the store    35 min   [Open the step]

THE BETS                                  now   go on at   decided
 People who stay                            3       8         …
 Teams that would switch                    0       2         …

WITH CLAUDE     the page on overtime; images to pull
WITH OTHERS     the store's review, day 2
THIS WEEK       three sentences and one row of figures

THE ROADMAP     4 of 11 steps done                                   (Open)
THE WORDS       a line, a paragraph, the price, five answers         (Open)
PLACES          nine, one to be read again                           (Open)
```

A step opens in place: why, the words in parts with a Copy button on each (or only facts with their
sources, where the place wants the owner's own words), the place's rules and the day they were
read, the link, and its answers. Three things wait for the owner at most. Nothing turns red: a
missed week moves the open steps along, and after three the plan rests and offers one thing to
start again with.

Below, closed until opened, stands the whole roadmap: every step in order, by week, with its
holder, its minutes and its state. Under it the words, each with a Copy button, and the places with
their rules. This is where a plan Claude has built is read from end to end. The owner asks for a new
plan, or a change to one, in the chat.

### Sales

Selling is a bet like the others, with its steps. Organisations gains what the price is counted in:
seats (counted as [docs/pricing.md](../docs/pricing.md) defines one, people and not assignments),
past the free ones or not, how many months are approved, and the day of the last act in its log.
Those are counts and days from `org_members`, `org_assignments`, `org_timesheets` and `org_audit`,
**never an entry**, and [legal/dpa.md](legal/dpa.md) § 2 names each read before it ships. Whom one
may write to, by country and by means, is a set of places. No prospect is stored anywhere. When
somebody writes in, the owner says so in the next sitting, and the note says what about, with no
name.

### Where it is kept

`plan.json` lies in a private Cloud Storage bucket, the shape the status file and the deploy freeze
already have, with old versions kept, `public_access_prevention = "enforced"` and
`force_destroy = false` (both existing buckets set it to true). The operator's account may only
read it. Claude writes it from the owner's computer, with the owner's own sign-in to Google Cloud,
through `api/scripts/plan.py` (`pull`, `check`, `push`), which checks with the module the page reads
with and refuses to replace a version it has not read (`--if-generation-match`). The answers go into
a second bucket, which the operator's account writes through the runner.
`.claude/skills/marketing/SKILL.md` holds the routine and, being public, nothing private.

Until the page opens, the plan is a private page outside this repository with the same content.

| Instead of the bucket | Why not |
|---|---|
| Files in this repository, like `client/shared/runbooks.ts` | It is public, and each change would rebuild and redeploy the public API (`terraform/cloudbuild.tf:91`) |
| Mongo, through a new role for Claude | The app looks at a role in one place, when a command runs (`operator/runner.py:85`), so whoever is on the allowlist can read every address. It would also take an Atlas grant made by hand |
| An MCP server for the operator | A second door onto that same role |
| A private GitHub repository | A writing token that expires, held by the one site that can erase accounts |
| A model call in the job runner | That process can write every collection |

### What it refuses

- To post, mail, sign up or answer anybody. No step runs a command.
- Words for a place that wants a person's own. There it holds facts and likely questions.
- To hand over a step whose place was read more than 14 days ago.
- A bet without a count, two lines and a day; a fourth running bet; a fourth thing waiting for the
  owner; a line changed after its first reading; a week over the owner's limit of minutes.
- A person: there is no field for one, and `check` turns away anything shaped like an address
  outside lifepete.com.
- HTML, pictures, and links that are not https. This site can erase accounts, so plan text is a
  stranger's text and is shown as plain text.
- A file it cannot read shown as an empty plan. It says so, as Today does for the status file.

## Decisions this reopens

In [docs/backoffice.md](../docs/backoffice.md) § *The pages, by the job they serve*, each to be
changed there when its step ships:

| Under | Says today | Becomes |
|---|---|---|
| *Today* | Its sentence is read off the queue | Health, deploys and the status page are read first. A launch makes "is it up?" and "did anyone come?" the first two questions |
| *Work queue* | It has a page | Its rows stand on Today. A second page only makes the counts disagree |
| *Work queue* | The badge counts every row the queue lists | It counts only the kinds that are the operator's to act on, so a row nobody can act on no longer keeps it lit |
| *Work queue* | "Nothing is stored" about a row | Holds for the platform's rows. A plan's step is a task, so it has a state |
| *Review* | Every command is carried out from a page of its own | `plan.answer` acts where it stands. It touches no person, reaches nothing outside, and another press undoes it |
| *People* and *Hours logged* | They are for the people who market the product, not for its operator | They are the owner's, so they sit in the owner's menu |

## What must not happen

- **The center must not become the reason marketing waits**, nor eat the time.
- "Fine", "clear" or "nothing needs you" is printed only when every read behind the sentence
  answered in the last two minutes.
- No address and nothing typed goes into a URL; Cloud Run keeps every URL for 30 days.
- No third value in `OperatorIdentity.role` without a gate in front of every read, and a test that
  asks each route as that role.
- Two pages never list the same people or organisations.
- A new count ships after the PRIVACY.md sentence that describes it, never before, and enters the
  *Sees* column of docs/backoffice.md in the same change. Before anybody signs,
  [legal/dpa.md](legal/dpa.md) § 2 and [legal/dpia-template.md](legal/dpia-template.md) § 3 also name
  what steps 6 and 8 will add: totals of who stays, seats, months approved, the last act.
- Every new route joins the wall test (`api/src/test_operator.py`), the center's included.
- The Terraform goes in a commit of its own, after checking that Cloud Build's account still holds
  its wide roles (terraform/README.md § *Operator Deployment*): a failed apply blocks every API
  deploy.
- A secret for an outside source is read as the job runs, never mounted on `beats-operator-jobs`: a
  mounted secret that cannot be read stops the job, and with it the erasures.
- Days, targets, drafts, places and figures of the plan stay out of this repository, its commit
  subjects and its Actions logs. It is public.

## Work

In order. Each step ships on its own.

- [ ] **1. A test that opens every page in a browser** (M). Playwright in `backoffice/e2e`.
  `page.route("**/api/operator/**")` answers from fixtures typed with `client/shared/api/schema.ts`,
  so CI needs no API and no database. Vite serves the pages (`webServer`, as in
  `ui/playwright.config.ts`; `browser-extension/` serves none), and `tsconfig.json` and `biome.json`
  take in `e2e/`, or nobody checks the fixtures' types. Every page at 360 and 1,440 px, on a quiet
  day, a busy one with a job waiting, and an outage; it fails on sideways scrolling, anything but one
  `h1`, a console error (but for a read the day answers with a failure) or an axe violation. What it
  finds is mended in the same change:
  - `Pair` (`shared/ui/index.tsx:59`) lacks `grid-cols-[minmax(0,1fr)]` and pushes two of Today's
    panels off a 360 px phone. At 390 px the page still fits, so that width would not show it.
  - The same in `pages/Review.tsx:359`: the review that cancels a job is 432 px wide on a 390 px
    phone.
  - Tables that scroll and cannot be reached by keyboard (`shared/ui/index.tsx:139`), and the empty
    heading over the buttons on Jobs, Releases, Compliance, an account and the lookup's matches
    (`pages/Accounts.tsx:113`), which show only after a lookup.

  *Done when* it is a green job in `backoffice.yml`, and red with the fault in `Pair` put back.
- [ ] **2. The sentences that are not true, and the headers** (S, after 1).
  - `pages/Today.tsx:48` reads health, the deploy state and the public status before the queue.
  - `shared/lib/usage.ts:107` and `:78`: "164 people have an account. 75 logged time last week." and
    "3,692 hours in the last 30 days, by 111 people." The first takes `HoursBucket.accounts`, served
    and never shown, from `/hours?unit=week&periods=2`. The second needs `last_30d_hours` in
    `HoursReport`: `infrastructure/operator_usage.py:186` works it out and drops it. People leaves out
    sign-ups nobody finished, by the rule `_completed_between` in `operator_reads.py` uses.
    `usage.test.ts` and `test_operator_usage.py` pin the old words and counts; the accounts the latter
    plants have no way in and would be left out.
  - `pages/Review.tsx`: a dash for the time when the preview has not answered (`:511`), the changes
    above the button on a narrow screen (`:359`), and no "hard to take back" on a suspension.
  - `api/src/operator_server.py` sends the response headers the web app sends (`ui/firebase.json`),
    `X-Content-Type-Options: nosniff` and this content policy, under which every page opened on
    2026-12-22: `default-src 'none'; script-src 'self' 'sha256-…'; style-src 'self'
    https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self'; connect-src 'self';
    base-uri 'none'; form-action 'self'; frame-ancestors 'none'`. The hash is that of the page's one inline
    script, worked out from the built `index.html` at start, so that an edit to it cannot break the page.
    Google's two hosts go with shop-window.md step 8. One middleware sends all of it, registered last so
    that it wraps refusals too.
  - `coach/pricing.py`: a cached read costs 5% of the input price on the newest Opus and Sonnet in the
    table (`:40`, `:44`) and 2.5% on the Fable (`:39`), not 10%, and four newer models are missing. One of
    those costs five times as much for long prompts; the table holds one price, so it takes the higher.
    Source: platform.claude.com/docs/en/about-claude/pricing, read 2026-12-22.
    `test_cache_rates_follow_the_standard_multipliers` (`src/beats/test_coach.py:344`) pins 10% for every
    model and changes with it. Until then Capacity reads the coach's cost too high, and accounts reach
    their monthly limit early.

  *Done when* the outage day opens on the failing figure, and `curl -si localhost:7998/api/operator/me`
  shows the headers, on a refused write too (on the live address Google's sign-in answers first).
- [ ] **3. Plan opens** (M, after 1 and the owner's yes to the bucket). The owner approves a drawing
  first. `TestIAPVerifier` moves out of `api/src/test_operator.py` (1,033 lines) before the new route
  joins the wall there. Then four commits:
  - `terraform/plans.tf` (bucket, versioning, lifecycle, `objectViewer` for the operator) with the one
    `env` block for `OPERATOR_PLANS_BUCKET` in `terraform/operator.tf`, where the service is, and
    nothing else.
  - `operator/bucket.py`, taken out of the two copies in `status_page.py` and `deploy_freeze.py`, with
    `operator/plan.py` (the shape and its rules), `GET /api/operator/plan` and `api/scripts/plan.py`.
    The script goes through `gcloud storage`, since `bucket.py` takes its token from Google Cloud's
    metadata server. It refuses to write inside a git checkout that has a remote, and `lefthook.yml`
    refuses a commit that holds a `plan.json`, at the root or in any folder (`glob: "*plan.json"`;
    `**/plan.json` lets the one at the root through).
  - `pages/Plan.tsx` with `shared/lib/plan.ts`, the palette, and the menu, where four rare pages (Jobs and
    windows, Privacy and compliance, Audit log, Runbooks) close into *Records* in the same change: Plan
    would otherwise join a list that already runs off a laptop's screen. *Access and controls* stays in the
    menu until step 8 takes the switches off it, since it holds the brake.
  - The skill and the documents.

  Locally `OPERATOR_PLAN_FILE` reads the same file from disk, which the settings refuse outside the
  dev stand-in. Until step 6 the note holds only what Claude can read itself: visits, GitHub, the
  stores. *Done when* a line changed on the owner's computer shows on a phone within a minute and
  without a deploy, the whole roadmap can be read on the page at 360 px, `plan.py check` refuses a file
  with four things waiting for the owner, and a commit with a `plan.json` in it is refused.
- [ ] **4. Answers are kept** (S, after 3). The second bucket, with `objectUser` for the operator on it
  alone, and `plan.answer {step, answer or none, seen}` through the runner, where `seen` is a hash the
  API gives with each step: 409 `PLAN_MOVED` if that step changed since the page loaded (the file's own
  generation moves with every push). The answer is kept with that hash and the day it was given. One
  given to an older wording of the step counts no more. `later` is the one key with a meaning of its
  own, *Not this week*: it counts until the week is over, and then the step waits again. Every other
  answer takes the step off the owner's list and leaves it to Claude. The step and the answer's key go
  in the audit, never text. `pages/Review.test.ts:451` fails for a command without an entry in
  `shared/commands.ts`; this one acts where it stands, so the test names it as its exception. Its own
  tests go in a new file: `test_operator_commands.py` has 21 lines left under its ceiling. *Done when*
  an answer pressed on a phone is in the next `plan.py pull`.
- [ ] **5. Ready for many people at once** (M, after 1). `CommandField.kind` (`shared/commands.ts:23`)
  gains `until`, `choice` and `day`: four buttons for an end (1 hour, 4 hours, tomorrow at 09:00 by the
  device's clock, 7 days) and ready reasons, with 4 hours and the first reason already chosen, sending the
  same JSON as today. Sign-ups say *Slow or pause* (`pages/Access.tsx:117`) and offer 20, 50 and 100 an
  hour, beside the sign-up signal.

  One monthly ceiling for Pete over all accounts together, beside the one each account has. It is a limit in
  `platform_controls`, so it is raised from a phone while deploys are frozen, and none set means none, as on
  a copy somebody runs. `UsageTracker.enforce_budget` (`coach/usage.py`) asks it first, before it returns
  early for an account with no limit, and reads the month's sum over everybody at most every 30 seconds. The
  person reads a sentence without figures ("Pete has used up what LifePete spends on him this month. He is
  back on the 1st."), since `BudgetExceeded` prints both sums. Capacity shows it, and at 80% it is a row on
  the queue. The owner sets the amount there; no file names it.

  A runbook, *Many people at once*. For such a week one warm instance (#402) and a lower coach budget
  per account. The day's limit on mailed codes stays
  ([docs/account-controls.md](../docs/account-controls.md)): codes, confirmations and security notices
  share what the sender allows. *Done when* sign-ups are slowed from a phone in three presses (*Slow or
  pause*, a number, the act), with nothing typed.
- [ ] **6. Results** (M, after its sentence in PRIVACY.md is live). `GET /api/operator/growth?since=` in
  a new `infrastructure/operator_cohorts.py`: `operator_reads.py` has 16 lines left under its ceiling,
  and `operator/growth.py` already means the database's pace. One aggregation from `users`: `$convert`
  on `created_at` first, which is text on newer rows and a date on older ones (`operator_usage.py:103`),
  then `$lookup` into `timeLogs` by the id as text, over the index `(user_id, start, _id)`, with
  `entered_by` empty. No collection and no nightly roll-up. Sign-ups nobody finished are left out, by
  the rule step 2 gives People. The members of organisations are left out (`org_members`, former ones
  too), and the owner's own accounts by id: `OPERATOR_OWN_ACCOUNTS`, from a Terraform variable whose
  value is in the `beats-terraform-tfvars` secret, never here. `pages/Results.tsx` takes over `/hours`,
  with one chart that has a scale in place of `DayBars` (`shared/ui/index.tsx:283`), and a *Copy for
  Claude* button that puts the week's counts on the clipboard as plain text, no group under five. The
  four counts under the table are drawn here too, and one with no rows yet is left out.

  The sentence for PRIVACY.md, after "None of it says what you worked on.": "I also count, in totals,
  how people get on with LifePete: of everyone who made an account in the same week, or in neighbouring
  weeks until there are at least five, how many logged time, came back on a second day, and still logged
  time one and four weeks later; how many people in all, and how many of those who came since a day I
  chose, logged time in three different weeks; and, from five people up, how many who logged time in the
  last four weeks have a day job or do freelance work. The page never says which account it was. I may show
  these totals, and never an account, to the AI I plan with."

  *Done when* it says "x of y came back on a second day", shows no group under five, and a wall test of
  its own finds no id, address or day of a session in the answer. That test plants five accounts made in
  one week the page shows, each with a session on a Wednesday (a group is named by its Monday), and
  checks first that the group is there: the one account and the one session of 1999 that the wall plants
  today give an empty answer, which passes whatever the code does.
- [ ] **7. Today, both halves** (M, after 3 and 6). `shared/lib/today.ts` with three pure functions:
  what is running, what is growing, what is next. The queue's rows with their reasons, `/queue`
  redirecting. The figures' age is printed. *Done when* the badge, the sentence and the list agree on
  all three fixture days.
- [ ] **8. One list of people, names, seats, nine entries** (L, after 6 and 7). The lookup moves on top
  of People; pills instead of typing, from what a row already holds (new this week, no session yet,
  suspended), 50 rows at a time, kept in the URL. No *came back* and no *quiet* there: that would take
  each person's working days, and Results says how many, in groups. The queue and the job list carry an
  organisation's name and a command's own title instead of ids; a review never prints what it asks you
  to type. Organisations gains its columns, with the organisation reads carved out of
  `operator_reads.py`. *Limits and abuse* keeps `/trust` and gains the two switch panels of
  `pages/Access.tsx`; what is left of that page becomes *Who can get in* and keeps `/access`, and the
  links to the switches move along (`shared/lib/queue.ts:120`, `:128` and `:139`, `pages/Today.tsx:295`,
  `shared/commands.ts:113`). The menu, the phone and ⌘K read one list, where today two are kept by hand
  (`app/App.tsx:70`, `shared/lib/palette.ts:38`). *Done when* nine entries fit 1,280 by 800 and every old
  address lands.
- [ ] **9. The phone** (M, after 8, and only if the owner opens it there; Plan and the sign-up review
  work on one before this). A Menu button in place of the strip, tables as cards under 640 px in the one
  shared `Table` (`shared/ui/index.tsx:127`), a title and a skip link per page. *Done when* every act can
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

### Small faults to take along

- Privacy and compliance opens with the purge; the erasure requests, which have a legal month, come
  first, as the mock has them (`pages/Compliance.tsx`).
- `pages/Audit.tsx:115` shows `u_…` as the example id; real ids are 24 hex characters.
- An unknown path draws an empty page. This matters once addresses move.
- After an act, the focus falls to the document's body and nothing is announced.
- A coach budget of 0 for one account removes its limit instead of stopping Pete
  (`coach/usage.py`, `enforce_budget`); the form does not say so.
- Capacity names a day years ahead to the day ("28 January 2032"); "in about five years" is enough.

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
