# What LifePete records — one page for the works council

> **Interim version** (#352), not reviewed by a lawyer; a customer receives
> it with that said. Product facts re-read against the code 2026-12-24.
> Every claim below is checkable against the running product and the open
> source code, which is the point of it.

LifePete is a personal time tracker that an employer can read working-time
records from — not a monitoring tool with a privacy page. The difference is
structural, and this sheet says exactly where the line is so a works council
can check it rather than trust it.

## What the employer sees, in full

On **its own projects only**: the project itself (name, description,
colour, category and linked GitHub repository, which on a project the
employee connected are what the employee had given it); each entry's start,
end, duration and note (the web app and the companion say so at the note's
input, and `beatsd note` says so when it writes one); absences as date, type
(vacation, sick or other) and whole or half day; the contract a member holds
on one of its projects — its dated terms with any note on each (marked
the same way), holiday
region, the company holidays it adds with their names and the public
holidays it does not give, opening balance, end date and vacation
entitlement — and its balance; each
timesheet's status and history, who acted at each step and any reason given,
and the figures frozen when it is approved; a request for a day off, with
the note addressed to whoever decides it; and, derived from the entries on
every read, each day's first start, last end, breaks and total on each
project, and the day's compliance warnings. A month can be printed, a sheet
per project and person: the same days, with the public holiday or day off and
the hours the contract asked for, and where the balance is shown, any
adjustment made that day and the balance at the day's end. Of each member: the name and
email address they joined under and whether the address is confirmed, their role and teams, the day they
joined, and which of its projects they are on and since when. Of people who
are not members yet, to admins: the name and address of anyone who asks to
join and whether the address is confirmed, and the addresses it invited. And an audit log of who did what in the
organisation, and when. That is the entire list.

Inside the organisation, owners and admins read all of it. A manager reads
the same for the members of their teams only, and not the audit log. A
viewer reads everyone's entries, absences, balances, timesheets and
compliance figures, but of a contract only what a balance is made of (the
opening balance, and on a printed month each day's expected hours, holiday and
adjustment), no request and no audit log. Managers
and viewers also see every team and who is in it.
Any member can read the others' names, addresses, roles and joining days,
and the audit-log entries about themselves.

## What the employer can never see

- Whether anyone is working **right now** — the record carries finished
  entries only, no running flag, by decision and by code. The one trace of
  the present is narrow: approving a month that has ended is refused while a
  timer started inside it is still running.
- Screenshots, what was typed, websites visited — **never built**, for
  anyone, not "off by default".
- The personal tracker's own data: flow scores, tags, insights, biometrics,
  calendar, the coach, and what the optional `beatsd` daemon samples on the
  person's own computer for their flow score — which app was in front,
  which repository, branch and language the editor had open, how often the
  app changed, when a distracting app was opened during a timer, idle time,
  and a count of keyboard and mouse events, never which keys. It is
  collected for the person alone, also
  while a timer runs on the employer's project, and never crosses; no admin
  setting changes this.
- Personal projects, or that they exist.
- Whether an employee uses an AI assistant of their own, the notes one left
  for them, or what one asked them to approve. An entry the employee had an
  assistant start or stop, or approved at its asking, is on the record as
  theirs, like any other.

One thing is the employee's to choose. An email address can open a LifePete
account with a code sent to it, and a Google or GitHub account can open one
too, if the employee made the account that way or allowed it. Whoever runs that
mailbox or that Google or GitHub account could then sign in as them and see
everything, so it should not be a work one. An authenticator app on the account
only holds this off.

A second thing is theirs to choose, and an employer should know of it. An
employee can let an AI assistant they use outside LifePete (Claude, an
editor's assistant) read their own hours, those on the employer's projects
with their notes included, and their contract, balance and timesheets there.
It never reads another member's, whatever the employee's role. What it reads
goes to the company behind that assistant, under the employee's own account
there. The employee can leave the employer's projects out. The employer has no
switch for it, and LifePete does not tell it.

Every employee can open **"What _[employer]_ sees"** at any time (the
Timesheets tab, *See the actual data*): it is the employer's own read of
the record (entries, absences, balance), narrowed to them — the actual
data, not a description of it.

## The four rules the code keeps

1. One person, one account, one timeline — joining never creates a work
   account; leaving touches nothing on personal projects, and the employee
   keeps a read-only copy of their entries and absences on the employer's
   projects (their contract and balance there stay with the ended
   assignment). From then on those entries are frozen: neither the
   employee, the employer nor LifePete changes them, and a correction is a
   statement the employer keeps beside the record, not an edit to it.
2. Every project has exactly one owner; what anyone sees follows from that.
3. Hours, not the person (the lists above).
4. Nothing is retroactive without consent — connecting an existing project
   shares its entries and absences only from a day the employee chooses.
   A contract on it crosses whole: every term back to its start, the
   opening balance, and its balance adjustments, as one sum and, on a printed
   month, by day. Its running
   balance and those daily figures are withheld as long as any entry or absence on the project was
   kept back.

## Why this satisfies the law — and the council

- **CJEU C-55/18 (2019)**: member states must require "an objective,
  reliable and accessible system" recording daily working time. LifePete's
  record and compliance export are exactly that shape (per member, project
  and day: first start, last end, every break, the day's and the week's
  total, with rest-period and maximum-hours warnings at the limits of the
  employer's country, judged over the member's whole day on the employer's
  projects and derived on every read).
- **BAG 1 ABR 22/21 (2022)**: German employers must already record working
  time; the works council co-determines **how**. Germany plans a
  duty to record it electronically in this parliament and has set no date.
  Records are kept two years (§16(2) ArbZG). LifePete records
  electronically, by a running timer or by hand; nothing forces an entry to
  be made on the day, and the record does not show when an entry was
  written. Only approving a month stops further changes.
- **§87(1) Nr. 6 BetrVG** applies to systems that *could* monitor
  behaviour. LifePete is designed so the capability is absent, not merely
  unused: the surveillance signals are never written where an employer can
  query them, and the reads that serve employers are separate and narrow:
  one reader for the working-time record (`MongoOrganisationRecords`,
  behind `/record`), and the organisation's own collections for contracts,
  timesheets, requests, members and the audit log. A council's technical
  adviser can read them all.
- **Approved months freeze**: once a timesheet is approved, every write
  dated inside the month (an entry, an absence, an adjustment, the
  employer's own) is refused until a recorded, reasoned reopen. A change
  to the contract's terms, which span every month, is accepted rather
  than refused: the month stays locked, its figures frozen at approval
  stay the record, and it is marked as changed since approval when the
  new terms can move it. An approved month cannot drift silently. Every
  employer-side act (contract changes, approvals, reopens, admin-entered
  time) is in an audit log, and each employee reads the entries about
  them. A balance adjustment the employer enters never replaces one the
  employee made on the same day; only the employee changes their own.
  Reading or exporting the record is not logged.
- **Retention**: Spain requires four years (art. 34.9 ET; a missing or
  incorrect register is a serious infringement, LISOS art. 7.5, fined
  €751–7,500 under art. 40.1.b — the "€10,000 per worker" figure sometimes
  quoted comes from a bill the Congreso rejected in September 2025).
  Germany: two years (§16(2) ArbZG). How long LifePete keeps the record is
  the organisation's setting: four years by default, never less than its
  country's statutory period. In Germany that floor is two years, so a
  German employer keeps four unless it lowers the setting — a figure the
  council may want to agree. Nothing deletes on a schedule: expiry is an
  act the operator starts by hand. It takes the employer's stamp off a
  current employee's entries and absences, which stay theirs, and deletes
  the rows kept for deleted accounts, the timesheets of months wholly past
  the period, decided requests and older audit entries.
  The employee's departure or account deletion does not destroy the record,
  nor extend what the employer sees. The employer can delete it by closing
  the organisation, after at least 30 days' notice every member sees: each
  member keeps their own entries, and the exports taken during the notice
  are the copy of the record that survives. If no owner is left, LifePete's
  operator does this only when the members ask, on the same notice, and the
  act is in the organisation's audit log as LifePete's.

## The line not crossed

The CNIL fined Amazon France Logistique €32 M over the activity indicators
its warehouse scanners computed (SAN-2023-021). On 23 December 2025 the
Conseil d'État cut the fine to €15 M (no. 492830): it set aside the finding
that three of the indicators had no legal basis, and upheld the finding that
keeping every indicator for 31 days breached data minimisation. LifePete
writes no such indicator where an employer can read it, so an employer has
none to keep. The EU AI Act art. 5(1)(f) bans AI systems that infer
emotions in the workplace. LifePete's coach and biometrics exist **for the
person only** and are structurally unreachable by the employer — which is
why this product can be signed off where monitoring tools cannot.
