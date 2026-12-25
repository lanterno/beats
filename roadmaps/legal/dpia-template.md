# DPIA template — LifePete working-time records

> **Interim version** (#352), not reviewed by a lawyer; a customer
> receives it with that said. A data protection impact assessment is the
> **customer organisation's** document (art. 35 GDPR); this template
> prefills the parts that describe LifePete so their DPO starts from
> facts. Bracketed parts are the organisation's own. A position marked
> *(interim; for counsel)* is the conservative one, offered until counsel
> has reviewed it; the organisation's DPO may take another. Whether a
> DPIA is required at all is their call — time recording alone usually
> is not, but co-determination under §87(1)
> Nr. 6 BetrVG and some DPAs' blacklists (systematic monitoring) make
> having one ready the cheaper path. The AEPD's employment guidance
> expects a legal-obligation basis and minimisation; both are prefilled
> below.

## 1. Description of the processing

- **Purpose**: recording daily working time as required by [member state
  implementation of the Working Time Directive; CJEU C-55/18], timesheet
  approval, absence management.
- **Legal basis**: art. 6(1)(c) GDPR — the employer's legal obligation to
  record working time. No consent is sought and none is needed for the
  record itself (AEPD, *La protección de datos en las relaciones
  laborales*).
- **History a member chooses to share**: a member who connects a project
  they already tracked picks the day from which its hours are the
  organisation's. Nothing bounds that day but today, so it may lie before
  they joined (docs/organisations.md, rule 4 and decision 8). Entries and
  absences before it stay theirs alone; a contract on the project is
  shared with it, terms included (decision 32), and its balance is
  withheld from the record while any history before that day is kept
  back (decision 16). The project itself (its name, description, colour,
  category and linked GitHub repository) becomes the organisation's. This history reaches the
  organisation by the member's choice. History from the start of the
  employment or engagement is part of the record (art. 6(1)(c)); history
  from before it rests on the organisation's legitimate interest in a
  complete record of work done for it (art. 6(1)(f)), never on the
  member's choice as consent (art. 7(4); the employment relationship)
  *(interim; for counsel)*.
- **Categories of data**: per member, on the organisation's projects
  only — entry start/end/duration/note, and who entered an entry when a
  decider did; absence date, type (`vacation`, `sick` or `other`), half
  day; the contract (its dated terms, each with the member's note if
  they wrote one, holiday region, company holidays
  with their names, the region's public holidays it does not give,
  opening balance, end date and vacation entitlement), its balance and
  the adjustments behind it; absence requests (date, type, half day, the
  member's note to the decider, the decision and its comment);
  timesheets with their status, comments and history (each submit,
  decision, reopen with its reason, and terms change), and an approved
  month's frozen figures; per-day breaks, totals and rest and
  maximum-hours warnings, derived on each read and never stored. Across
  the organisation: teams; the audit log of acts inside it; the roster
  (name, email and whether it is confirmed, role, when each joined and
  left, and how each left); invitations (the address one names) and join
  requests (the requester's name, email and whether it is confirmed).
  **Sick days:** because an absence's type can be
  `sick`, the organisation learns which days a member was off sick. No
  diagnosis is held, and the record never shows an absence's note; on a
  contract the organisation manages, though, a day off is asked for with
  a note to the decider, who reads it (docs/organisations.md, decision
  22). A `sick` absence is treated as data concerning health (art. 9
  GDPR; cf. CJEU C-101/01 *Lindqvist*), processed under art. 9(2)(b),
  the employer's obligations in employment law, as [the national
  provision] implements it *(interim; for counsel)*. No location, no
  device
  telemetry, no app or website activity, no health readings. For the
  person's own use, and structurally unavailable to the organisation —
  document this as a mitigating design fact, not a policy — the product
  keeps, from the optional daemon and editor extension, which app was in
  front each minute, idle time, app switches, flow scores and the
  repository, branch and language worked in; and it has a place for
  sleep, heart-rate variability, resting heart rate, readiness, steps
  and workouts, though no LifePete app or integration fills it yet. The
  phone and Mac apps keep an offline copy on the device (the last 14
  days of sessions with their notes, each day job's weeks and balance),
  deleted on unpairing (PRIVACY.md, The apps); a browser extension
  connected to an account keeps what it shows, the sessions of this week
  and last week, until it is disconnected (PRIVACY.md, The browser
  extension).
- **Data subjects**: [employees / contractors assigned to projects]; those
  who run the organisation (owners, admins, managers, viewers), who may
  hold no assignment; former members, those who deleted their account
  included, whose rows are kept under a tombstone (docs/organisations.md,
  decision 3); and people who are not members: whoever an invitation
  names, and whoever asked to join.
- **Recipients**: inside the organisation, by role [who holds each]:
  owners and admins read the whole record and its CSVs, every contract,
  timesheet and absence request (the member's note to the decider
  included), the teams, open invitations, join requests and the audit
  log; managers read the record and its CSVs, the contracts, timesheets
  and absence requests of their teams' members, and the teams; viewers
  read the whole record and its CSVs, the teams and every timesheet; each
  member reads the audit-log entries about them.
  **Every member, whatever their role, sees every active member's name,
  email address, role and join date.** Outside it, the processor — a
  company in Switzerland, which the EU recognises as adequate, with the
  API and database in Belgium — and its sub-processors (see the DPA).
  Separately, a member who uses the coach
  sends Anthropic, at their own request, their own sessions — those on
  the organisation's projects with the rest: project name, start,
  duration and note — and on a day job the week's figures against its
  contract (PRIVACY.md, The coach). Nothing only the organisation holds
  is sent: not its reads of other members, its roster or its audit log
  (docs/organisations.md, decision 15). Because those sessions are also
  the record, the DPA treats Anthropic as a sub-processor, with the
  transfer to the US on the standard contractual clauses in its terms
  *(interim; for counsel)*. A member can also connect an AI assistant of
  their own from outside LifePete, which then reads the same on their
  behalf: their entries on the organisation's projects with their notes,
  their contract, balance, timesheets and absence requests there, and
  never another member's. That goes to the assistant's provider under the
  member's own agreement with it, not LifePete's. The organisation has no
  switch for it and LifePete does not tell it (docs/organisations.md,
  decision 37) *(interim; for counsel)*. The web app's pages pass through Cloudflare and
  Google's Firebase Hosting, with Fastly's network, which see a member's IP
  address and the page's address, and never a record. Every
  page of the web app fetches the public status file from Google Cloud
  Storage once a minute, which shows Google the same address, and the signed-out home page counts visits
  with Cloudflare Web Analytics. The host logs every request (IP address, full URL, user
  agent) for 30 days (PRIVACY.md, Logs).
- **Retention**: the organisation's own setting, counted from each
  record's date and never below the floor of its country (section 3):
  [4 years (ES, art. 34.9 ET) / 2 years (DE, §16(2) ArbZG) / other]. Left
  unset it is four years, or the floor where that is longer, so an
  organisation in Germany that means to keep two years sets two. What is
  not a dated record stays until the organisation is deleted
  (docs/organisations.md, decision 29): the roster of current and former
  members (name, email and whether it is confirmed, role, when each
  joined and left), invitations
  with the address they name, join requests, teams, and each member's
  assignment with the contract on it. A deleted account's membership and
  assignment go once its last row has expired (section 3), and its join
  requests, absence requests and accepted invitations when the account is
  erased.

## 2. Necessity and proportionality

- The recording duty is statutory; the proportionality question is
  **scope**, and the scope is fixed in code rather than configuration:
  on its own projects only, the organisation reads finished entries,
  absences, and the contract with its balance, besides what the
  membership itself produces (the roster, timesheets, absence requests,
  the audit log), and nothing else of the tracker: no running timer, no
  activity signals, no personal projects. Its one glimpse of the present:
  approving a month is refused while a timer started inside it still
  runs (docs/organisations.md, decision 23). There is no admin setting
  that widens it.
- Minimisation: the record's response (`RecordResponse`) is written field
  by field, so what crosses cannot grow by inheritance; the two models it
  embeds whole, the organisation's project and a member's all-time
  totals, carry only the organisation's own fields and sums of the
  member's stamped entries. The employer's other reads are not built that
  way: a decider reads the whole contract, and an audit event's details
  are free-form. The public and member-facing documentation lists what
  the record holds.
- Transparency: every member has "What [organisation] can see" on the
  organisation's Timesheets tab: in words, what the record holds of them
  and that the contract's terms are read as well (deciders read those on
  a route of their own), and behind *See the actual data* the
  organisation's record narrowed to them, live. Each member also reads
  the audit-log entries about them. [Attach a screenshot;
  cite it under arts. 12–14 measures.]
- Accuracy and integrity: approval freezes a month, and every later write
  dated inside it (an entry, an absence, a balance adjustment, time a
  decider enters) is refused until a recorded, reasoned reopen. A change
  to the contract's terms, dated inside no month, is not refused: it
  marks the approved months it moves, which stay locked on their frozen
  figures (docs/organisations.md, decision 23). Until a month is
  approved, a member can correct their entries in it, and those edits are
  not in the audit log (decision 19). A balance adjustment a decider
  enters never replaces one the member made on the same day; only the
  member changes their own. Once a member leaves, their entries are
  frozen: nobody changes them, not they, not the organisation (which adds
  time only for a current member and edits no entry, decision 24), not
  the processor. A correction after leaving is a documented statement
  the organisation keeps in its own files, outside the record, and both
  sides keep a read-only copy (art. 16 GDPR) *(interim; for counsel)*.
  Employer-side acts, and LifePete's acts on the organisation,
  are in an audit log the works council can ask about.

## 3. Risks, and the measures against them

| Risk | Likelihood / severity | Measures |
|---|---|---|
| Function creep: the record becomes behaviour monitoring | The classic risk of time tracking | The daemon's readings are stored under the person's account, where no organisation read reaches. The tags derived from them (repository and language names) sit on the entry itself, but the organisation's read returns only start, end, duration and note, and an entry kept after erasure loses them. The employer's read of the record is one narrow code path; open source makes the claim checkable; AI-Act art. 5(1)(f) emotion inference is structurally impossible on employer-visible data |
| A member's personal life leaks through a note | Possible, self-inflicted | The session editor and the Mac app's quick note say "[organisation] can read this note", following the project picked; `beatsd note` says so after writing one; the request for time off says "Whoever decides it reads this note: an owner, an admin or your team's manager. The organisation's record never shows it."; a contract term's note and the company holidays, which deciders read with the contract, say "[organisation] can read this note" and "[organisation] can read these names". Any surface that brings back a note input ships with the same marker (docs/organisations.md, decision 1) |
| The organisation opens a member's account through a mailbox or a Google or GitHub account it runs | Low / high | An address or a Google or GitHub account signs in only if the member made the account with it or allowed it. The screen that allows an address warns of a mailbox an employer runs. An authenticator app holds it off for a week at most unless the member acts. LifePete can't tell the organisation from the member. [The organisation's rule that nobody signs in as a member.] *(interim; for counsel)* |
| The record reaches an AI provider the organisation did not choose | [org-specific] | Only by the member's own act, for the member's own rows, and never through an organisation's route. An assistant is connected on a page that names it and says what it will read, can be limited to some projects, and can be revoked at once. It writes a past entry or a day off only after the member approves it in the app. [The organisation's rule on assistants and its projects.] *(interim; for counsel)* |
| Access beyond need inside the organisation | [org-specific] | Roles: managers scoped to their teams; viewers read-only; money (when it exists) read by owners and admins only, a capability of their role rather than a permission of its own (#340); [the organisation's own role assignments here] |
| Record manipulation before an inspection | Low | Frozen months, reasoned reopens, and an audit log of acts inside the organisation. Not covered: a month not yet approved, which the member can change without a trace while they are a member (docs/organisations.md, decision 19), and a decider approving their own timesheet or absence request (decision 33). [How promptly the organisation approves each month.] |
| Unlawful retention beyond the statutory period | [org-specific] | A retention period is refused below the floor of the organisation's country, the one holiday country in its settings (Spain 4 years, Germany 2, France and the Netherlands 1, Austria 1 (§26 AZG names no retention period; the year is the limitation period for administrative penalties *(interim; for counsel)*), Portugal 5, Poland 10, Switzerland and Denmark 6, since each asks for five years from later than the record's own date; an unset country gets 4, and so does the setting in a country not listed here, whose records the purge leaves alone until its period is known). Every floor is counted from each record's own date, but art. 94 pkt 9b Kodeks pracy counts Poland's ten years from the end of the calendar year in which the employment ended, which can be later: an organisation in Poland sets a period long enough to cover its longest employment [the period chosen, and why]. A period never set is four years or the floor, whichever is longer. Expiry removes the organisation's record, not the person: a living member's entries and absences lose the stamp and are theirs alone. What is deleted is what existed only for the record: a deleted account's rows under its tombstone, then its membership (name, email) and assignment (contract) once none of those rows is left; timesheets for months wholly before the cutoff, frozen figures with them; decided absence requests dated before it; and audit events older than it. The purge is an act the operator starts, for one organisation or all, from the control plane (carried out a day later, so it can be cancelled) or from a script. It is recorded in the organisation's audit log as LifePete's act, with counts and the cutoff and no data. Nothing schedules it, so nothing deletes on its own |
| Processor compromise | Low / high | The DPA's security measures (section 2): sign-in with a passkey (WebAuthn) or with a code sent to an address the person has confirmed, or with the person's own Google or GitHub account, after each of which an authenticator app is asked for where they have one on, and no passwords; an organisation can't keep its members from signing in by email or with Google or GitHub, nor require the app of them *(interim; for counsel)*; SSO per organisation is not built (#342); a paired device (the daemon, a phone or Mac app, the wall clock) holds a device token, minted from a pairing code a signed-in session creates, which reads and writes entries on the organisation's projects like any other and is refused on every organisation route (docs/organisations.md, decision 14); per-user query scoping |
| Access by the processor's own staff | [the organisation's assessment] | One operator, who can read and write every document in the database: there is no privileged-access boundary (PRIVACY.md, Who can see your data), and the organisation's audit log does not record the operator's reads. The operator's day-to-day tool, the control plane (behind Google's Identity-Aware Proxy and an allowlist), shows an organisation's name and settings, how many members hold each role, how many projects and assignments it has, how many timesheets stand in each status, how many months are approved, how many approved months changed afterwards, the day of the last event in its audit log that was not the operator's, how many requests for days off wait, and its audit events without their details; for each account, a member's included, its email addresses, the days it was made and last seen, how many projects and sessions it holds, which organisations it belongs to and in which role, and counts and dates of what is the member's own; the hours of every account added up; and how many accounts are or were in an organisation, which its counts of who stays leave out; never an entry, a note or a list of an organisation's members. Its acts on an organisation (granting ownership or closing it only when it has no owner and a member asks, erasing a member's account, the retention purge) appear in the organisation's audit log as LifePete's (docs/backoffice.md). Anyone given access at the processor is bound to confidentiality in writing first (DPA, section 2) |

## 4. Sign-off

[DPO opinion; the works agreement under §87(1) Nr. 6 BetrVG (or the
conciliation board's ruling, §87(2)) where applicable; prior consultation
with the supervisory authority only if residual risk stays high — not
expected given the scope above.]
