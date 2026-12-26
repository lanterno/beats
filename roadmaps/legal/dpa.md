# Data Processing Agreement — interim version

> **Interim version** (#352), usable now and **not reviewed by a lawyer**.
> A customer receives it with that said. It is written in plain language
> from the product's real architecture, not from a generic template that
> promises things the product deliberately does not do (or misses what it
> does better). Where the final text needs counsel, the position written
> here is the conservative one, marked *(interim; for counsel)*. Brackets
> are of two kinds: [Organisation] and its own details, filled per
> customer; and [operator: …], facts the operator fills once its company
> is registered.

**Parties.** [Organisation] (the **controller** of its working-time
records) and [operator: company name, seat, address, commercial-register
(UID) number], a company registered in Switzerland (the **processor**).
For a controller in the EU or EEA this is the agreement art. 28 GDPR
requires. The processor is also bound by Switzerland's revised Federal
Act on Data Protection (FADP, in force since 1 September 2023), and for a
controller in Switzerland this is the agreement of art. 9 FADP. The
processor's supervisory authority is the Federal Data Protection and
Information Commissioner (FDPIC); the controller's is its own. Notices
under this agreement go to [operator: contact address].

## 1. What is processed, and for whom

The controller's instruction is the product's contract itself
(docs/organisations.md): on the organisation's own projects, each member's
entries (start, end, duration, note, and who entered it when a decider
did), absences (date, type, half day), contract terms, balances and the
adjustments behind them, absence requests (date, type, half day, the
member's note to the decider, the decision and its comment), and
timesheets with their frozen figures and approval history; the teams; the
audit log; the membership roster (name, email and whether it is confirmed,
role, when each joined and left); and invitations and join requests (the
address an invitation names, a requester's name, email and whether it is
confirmed).

**Deliberately outside this agreement** because the processor never
makes it available to the controller: everything else in a member's
account. The member's personal projects, flow scores, biometrics,
calendar, coach history, tags, and what their own assistants noted or
asked for are processed for the **member, as their
own controller**, not for the organisation, and no setting of the
organisation changes that. This is the product's main privacy property,
and it narrows the controller's risk. The controller does not use a
mailbox or a Google or GitHub account it runs to sign in to a member's
account *(interim; for counsel)*.

- Data subjects: the organisation's members, current and former, erased
  ones included (section 3) — the employees and contractors it assigns to
  projects, and those who run it (owners, admins, managers and viewers,
  who may hold no assignment), whose acts the audit log and the approvals
  record; and people who are not members: whoever an invitation names, and
  whoever asked to join.
- Duration: the term of the agreement under which the organisation uses
  LifePete, plus the retention below.
- Nature and purpose: recording working time as CJEU C-55/18 and national
  law require, including time a decider enters for a member; timesheet
  approval; absence management; managing a member's contract and balance
  where the organisation holds them (a balance adjustment the controller
  enters never replaces one the member made on the same day; only the
  member changes their own); running the membership (invitations, join
  requests, roles, teams).

## 2. Processor obligations (art. 28(3) GDPR, art. 9 FADP)

- Process only on documented instruction — here, the product's documented
  reads and writes; anything beyond them is a new instruction in writing.
- The operator acts inside an organisation only when it has no owner and a
  member asks by mail, from an address on their account: granting the
  owner role to the requester (only if they hold the highest role among
  its active members), starting, moving or cancelling a closing notice,
  and deleting the organisation once the notice has run. It also runs the
  retention purge (section 3), for any organisation. Each act is in the
  organisation's audit log, marked as LifePete's rather than a person's,
  except the deletion, which deletes the log with the rest and is kept in
  the operator's own audit (docs/backoffice.md; docs/organisations.md,
  decisions 10 and 31). By this agreement the controller instructs the
  processor to take these acts, and no others, on such a request
  *(interim; for counsel)*.
- Confidentiality: access at the processor is limited to the people on the
  control plane's allowlist — today one person, the operator, who can read
  every document in the database: there is no privileged-access boundary
  (PRIVACY.md). Anyone the processor adds is bound to confidentiality in
  writing before they get access, and the duty outlasts their role
  *(interim; for counsel)*.
- Security (art. 32 GDPR, art. 8 FADP): sign-in with a
  passkey (WebAuthn) or with a code sent to an address the person has
  confirmed, or with the person's own Google or GitHub account, after
  each of which an authenticator app is asked for where they have one on;
  no passwords. Neither Google nor GitHub is a sub-processor by this: the
  person has their own agreement with each, and nothing of the
  organisation's is sent there *(interim; for counsel)*. An organisation
  can't keep its members from signing in by email or with Google or GitHub,
  nor require the app of them *(interim; for counsel)*. SSO per
  organisation is not built (#342); per-user scoping at the query layer;
  the organisation wall as a separate code path; encrypted transit;
  provider-managed encryption at rest; the organisation's audit log of the
  acts inside it (docs/organisations.md, decision 12), which records the
  operator's acts in it, marked as LifePete's, but no reads, neither the
  controller's nor the operator's; the operator's control plane, a second
  deployment behind Google's Identity-Aware Proxy with an allowlist and
  database users of its own, which reads only operational metadata: an
  organisation's name and settings, how many members hold each role, how
  many projects and assignments it has, how many timesheets stand in each
  status, how many months are approved, how many approved months changed
  afterwards, the day of the last event in its audit log that was not the
  operator's, how many requests
  for days off wait, and its audit events without their details; for each
  account, a member's included, its email addresses, the days it was made
  and last seen, how many projects and sessions it holds, which
  organisations it belongs to and in which role, and counts and dates of
  what is the member's own, such as paired devices; and the hours logged
  by day, week or month, added up over every account; and how many
  accounts are or were in an organisation, which its counts of who stays
  leave out; but never an entry,
  a note or a list of an organisation's members (docs/backoffice.md); open
  source as auditability.
- Sub-processors (general authorisation; the processor gives the
  controller notice of a change and time to object):
  - Google Cloud (API and control-plane hosting: Cloud Run in
    europe-west1, Belgium; request logs in Cloud Logging, kept 30 days,
    whose buckets are `global`. Each logged request holds the visitor's IP
    address, the full URL, which on an organisation's routes carries the
    organisation's, a project's and a member's ids, and the user agent; a
    few of the API's own lines name an account id, such as a refused write
    over the limit and an erasure — PRIVACY.md § Logs)
  - MongoDB Atlas on Google Cloud (the database, europe-west1 —
    api/README.md § Infrastructure)
  - Google Firebase (web app hosting; it delivers through the network of
    Fastly, US, its own sub-processor), and Cloudflare (US), through which
    every page of the web app passes first. Both see a member's IP address
    and the page's address, which can hold the organisation's or a
    project's id, and in a link from before 24 December 2026 or from an
    older app an invitation's secret or a folder's path, but never a
    record: that travels between the browser and the API, which neither is in front of
    (PRIVACY.md § The website)
  - Google Cloud Storage again, for the public status file, which every page
    of the web app asks for about once a minute, seeing a member's IP address
    (PRIVACY.md § The status page)
  - Proton (the operator's mail, Switzerland): requests about an
    organisation with no owner, and erasure requests, arrive there
    from hello@lifepete.com, the address PRIVACY.md names, which Cloudflare
    (US) receives and passes on
  - Cloudflare again (sends the service's mail, US): a member's email address,
    the text of a code or a security notice, and for 31 days a record of
    each mail (address, subject, time and whether it arrived). An address
    that bounced or complained stays on its suppression list for a day, a
    week or until removed. The copy of a mail's text is switched off. No
    entry, absence, contract or note is in a mail
  - Anthropic (the coach, US) — only at the member's own use, and never
    another member's data, but **not only the member's personal data**: a
    brief or a chat carries the member's own sessions, those on the
    organisation's projects among them with their notes, and the week and
    balance of a day-job contract held on one of its projects
    (`coach/context.py`). Those rows are also the controller's record. A
    memory rewrite reads the same sessions. Because of that, Anthropic is
    treated as a sub-processor of the controller's data *(interim; for
    counsel)*.
  - Not a sub-processor, but disclosed: a webhook the member sets up fires
    on every timer start and stop, the organisation's projects included:
    the project's id, its name on a start, the session's id, and its
    duration on a stop, sent to an address the member chose (PRIVACY.md §
    Integrations). The processor engages no one there; the member sends
    their own entries where they choose *(interim; for counsel)*.
  - Not a sub-processor either, and disclosed for the same reason: an
    assistant outside LifePete that the member connects to their account
    (claude.ai, Claude Code, an editor's). When the member uses it, it reads
    the member's own entries, those on the organisation's projects with
    their notes included, the contract, balance, absences, timesheets and
    absence requests the member has there, and the names of the project and
    the organisation; never another member's, whatever the member's role. It
    goes to the assistant's provider under the member's own agreement with
    it, which may be in any country. The member can limit an assistant to
    some projects. The controller has no switch for it and is not told of
    it, by this product or its audit log (docs/organisations.md, decision
    37; PRIVACY.md § Outside assistants). The processor engages no one there
    *(interim; for counsel)*. A controller that does not want this of its
    record says so in its own rules for its members.
- Assistance with data-subject rights: a member reads the controller's
  record of them a month at a time on the "What [Organisation] can see"
  page (the record's own read narrowed to them, with a CSV), reads their
  own timesheets and absence requests, and reads the audit-log entries
  about them. The page and the archive of their own rows that are the
  record, with its CSV, stay open to them after leaving. Once their
  account is erased they can read nothing, though the controller keeps
  their rows under a tombstone (section 3); those requests go to the
  controller, which answers from its own reads. On the controller's
  written request the processor answers, from the database, what the
  controller's reads do not show, in time for the controller to meet the
  one-month period of art. 12(3) GDPR *(interim; for counsel)*.
- Rectification: a member corrects their own entries while they are a
  member, until a month is approved; inside an approved month the
  controller reopens it first. **A former member's entries are frozen.**
  After leaving, nobody changes their entries on the organisation's
  projects — not they, not the controller, not the processor: the project
  is no longer found on their routes, and the controller enters time only
  for a current member and never edits or deletes an entry
  (docs/organisations.md, decisions 9, 19 and 24). The record stays as it
  was kept, as a working-time record; a former member who shows it is
  wrong asks the controller, which records the dispute and the correct
  figures in its own files, outside the record, and both sides keep their
  read-only copy *(interim; for counsel to confirm against art. 16 GDPR)*.
- Breach notice to the controller without undue delay after the
  processor becomes aware of a personal data breach (art. 33(2) GDPR),
  with what the processor knows of it then and the rest as it learns it.
- Audits (art. 28(3)(h)): for an open-source product, the code and this
  documentation are the standing audit, and the processor answers the
  controller's written questions about them. An inspection beyond that is
  allowed only where those answers do not show compliance, or where a
  supervisory authority requires it: by the controller or an auditor it
  names, bound to confidentiality, on 30 days' notice, remote unless that
  cannot serve, at most once a year, at the controller's cost. The law
  does not let a processor refuse audits altogether *(interim; for
  counsel)*.

## 3. Retention, return and deletion

- Working-time records are kept for the organisation's retention period,
  counted from each record's date. The period is the organisation's own
  setting, never below the statutory floor of its country — e.g. four
  years in Spain (art. 34.9 ET), two in Germany (§16(2) ArbZG) — and four
  years by default (docs/organisations.md, decision 30). The product
  counts every period from each record's own date. Where the controller's
  law counts it otherwise — Poland's art. 94 pkt 9b Kodeks pracy counts ten
  years from the end of the year in which the employment ended — choosing
  a period long enough is the controller's, as is the period itself. At expiry a
  living member's entries and absences lose the organisation's stamp and
  stay the member's own, and a deleted account's tombstoned rows are
  deleted. For everyone, the timesheets of months wholly past the period,
  decided absence requests and audit entries older than it are deleted
  too. The balance the expired rows came to stays, as one figure and its
  day, for as long as the record has the member on the project
  (docs/organisations.md, decision 38). Nothing applies expiry on a
  schedule: the operator starts the purge, for one organisation or all,
  from the control plane or a script,
  and it runs a day later; until it is run, a record can outlive its
  period.
- A member's account deletion does not delete the controller's record:
  their entries and absences, the contract and adjustments behind a
  balance it read, their timesheets with their history and the audit
  entries naming them survive under a tombstone id that no account has,
  with the roster's name, email and role. Nothing else of the member's
  account does: the notes on those absences and adjustments, their absence
  and join requests, the invitations to an address of theirs, accepted or
  not, and their place in teams go with it, and the audit log's line on
  such an invitation no longer names the address. Where another account has
  the same address and it may be that one's, an invitation never accepted
  stays, and so does the address in the log. What survives
  goes row by row as each passes the retention period above, when the
  operator runs the retention purge — the name, email and contract with
  the last row — or all at once when the organisation is deleted (below)
  (PRIVACY.md § Export and deletion; docs/organisations.md, decisions 3,
  29 and 30).
- At the end of the agreement (art. 28(3)(g)): export, then deletion,
  and deletion does not wait for the retention period above. Closing an
  organisation runs on notice of at least 30 days (60 by default), during
  which tracking carries on and the controller takes its final
  `record.csv` and `compliance.csv`: that export is the copy which
  survives, and the processor keeps none of the record for the rest of
  the statutory period: its own audit of the deletion holds the
  organisation's id and counts, never content, and the request logs above
  age out in 30 days. Nothing deletes an organisation when its closing
  day passes: from that day an owner can delete it (or the operator, on
  a member's request, when no owner is left), and until someone does, the
  organisation and its record stay as they are. Deletion hands each member a personal
  copy of every project they hold rows or a contract on, their rows moved
  onto it and no longer anybody's record (the member's own data from then
  on, outside this agreement, as in section 1), then erases everything
  that was the organisation's, its record and a deleted account's
  tombstoned rows included (docs/organisations.md, decision 29).
- Backups: the processor takes no backups of its own (DATA.md). Deletion
  takes effect in the live database at once; a copy the database
  provider holds in its own backups ages out on that provider's schedule,
  [operator: the window set on the database cluster], and is never
  restored into the service to bring deleted data back *(interim; for
  counsel)*.

## 4. Law and transfers

- Location: the API and the database are in the EEA (Belgium), held by a
  processor in Switzerland. The European Commission recognises Switzerland
  as giving adequate protection (Decision 2000/518/EC), so a controller
  in the EU makes no restricted transfer by engaging the processor, and
  Swiss law treats the EEA as adequate for a controller in Switzerland.
- Not bound to the EEA: Anthropic (US); Cloudflare (US), for the mail and
  the web app's pages; Cloud Logging's `global` buckets
  and Firebase Hosting, with Fastly's network, which may store and process data anywhere Google
  has facilities. For each, the processor
  relies on the standard contractual clauses in that provider's own data
  processing terms, with the adaptations the FDPIC recognises for Swiss
  law. Since a
  member's sessions on the organisation's projects reach Anthropic
  (section 2), no absence of transfer is claimed while the coach reads
  them *(interim; for counsel)*.
- EU representative (art. 27 GDPR): [operator: name and address, or
  none]. Whether a processor established in Switzerland that serves EU
  customers must name one is open for the operator to settle.
- Governing law and venue: Swiss law, the courts at the processor's seat,
  except where the GDPR or the controller's own law mandatorily applies
  to its duties as controller *(interim; for counsel)*.
- Liability: the limits in the terms of service under which the
  organisation uses LifePete ([terms.md](terms.md), section 10) apply to
  this agreement too, and the two together are one cap, not two. Neither
  party limits a liability the law does not let it limit, and nothing
  here limits what a data subject may claim from either party under art.
  82 GDPR *(interim; for counsel)*.
