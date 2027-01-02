# Pricing

> LifePete is free for a person. An organisation pays per seat for the record
> it reads. During the beta everything is free — a 100% discount, shown as one,
> so the price is known before it is charged.

Decided 2026-10-28, closing the one pricing decision the organisations epic
(#353) left open. This file records the decision and the market it was priced
against; the payment machinery that would collect it is deliberately not
built — see *What this does not decide*, below.

## The model

- **Personal use is free.** Joining or leaving an organisation never changes
  the person's plan — the epic fixed that before any price existed.
- **An organisation pays €8 per seat per month billed annually, €10 billed
  monthly**, plus VAT where it applies (the owner approved those words on
  2026-12-26). Priced in euros, for small firms that sell their hours and
  already pay for such a tool: the bill that comes out of the hours is the sales story, and
  the EU's working-time rules come after it.
- **Free up to 5 seats.** A small team, a pilot, or a works council evaluating
  the product starts without procurement. From the sixth seat **every seat is
  paid**, the first five too: six seats cost six (decided by the owner
  2026-12-24).
- **Single sign-on is included in the paid tier.** Most of the market parks
  SSO in its top tier; for a product whose pitch is privacy and compliance,
  charging extra for secure sign-in would undercut the story it sells.
  An organisation's own provider is not built (#342), so the home page names
  the ways to sign in that work today and says nothing of this one.
  SCIM, when it exists (#343), belongs to a later sales-led enterprise tier.
- **One subscription per organisation.** A person in three organisations is
  three seats, each paid by its organisation, as Notion bills each workspace.

## What a seat is

A seat is an **active member of the organisation**, whatever their role and
whether or not they are on a project: owners, admins, managers, members and
viewers alike (decided by the owner 2026-12-24, "for now, for simplicity").
Until that day this file left out viewers, an accountant or a works council,
and whoever was on no project.

- One rule, and the organisation's own list of members is the count: nobody
  has to work out who is paid for.
- Who was in when is kept with each membership (`earlier` on `org_members`,
  since 2026-12-27), so the seats of a past period can be counted
  (`domain/seats.py`); the back office shows the last twelve months.
- Invited-but-not-joined, pending join requests, and members who left or were
  removed do not count. A seat begins when somebody joins, never with the
  invitation.

## The beta

Everything is free during the beta, framed as a **100% beta discount with the
real price shown struck through**, so no one builds on a price they have not
seen: on the home page, and to an organisation's owners with the count of its
seats and what they come to (its *People* tab, on lifepete.com alone; both take
the price from `ui/client/shared/config/price.ts`). Both say *plus VAT where it applies*, as the
approved words do. Beside the price, both also give the address to write to, for a firm that wants
to ask: an account's address is sent codes and security notices and nothing else (PRIVACY.md,
*Mail*), so nobody writes first to a firm that tries an organisation in silence, and it has to be
told that it can write. lifepete.com/teams.html (`ui/client/pages/homepage/TeamsPage.tsx`) says the same in
its section on the price, not struck through, with the same address. On these pages the address is written out between two
`email_off` comments: Cloudflare, in front of lifepete.com, hides every other address in a page from
a reader that runs no script. **The beta ends by 2027-06-30** (decided by the owner 2026-12-08).
When it ends:

- organisations over 5 seats get **notice and a grace period (60 days)**;
- an organisation that does not pay degrades to **read-only — never deletion**.
  Its working-time record is a legal record: it stays readable and exportable,
  and members' own data is theirs regardless (rule 1). How is decision 40 in
  [organisations.md](organisations.md).

## The market it was priced against

Checked on the vendors' own pricing pages, October 2026; the figures quoted
before that came from aggregators and were not relied on:

| Product | Free tier | Team tier (annual, /seat/mo) | SSO gated at |
|---|---|---|---|
| Toggl Track | up to 3 users | Starter $9 ($12 monthly) | Premium ($16) |
| Clockify | up to 5 users | Pro $7.99 ($9.99 monthly) | Enterprise ($11.99) |
| Harvest | 1 seat, 2 projects | Teams $9 ($11 monthly) | Enterprise ($14) |
| Everhour | up to 5 seats | Team $8.50 ($10 monthly), 5-seat min | included |
| Hubstaff | trial only | Team $10 ($12 monthly) | Enterprise ($25) |
| Timing | trial only | Connect ~$14–16 | not offered |
| absence.io | trial only | Pro €4.99 (time tracking + SSO) | included |
| Factorial | none | "from $8", quote-based | not public |

The usable team tier clusters at **$8–12/seat/month annual**. €8 sits in the
cluster, above Clockify's cheap end — LifePete is not competing on cheap — and
below the Hubstaff-style monitoring tools whose model it exists to refuse.
Seat-counting fine print is where competitors bite (Clockify bills every
invited user, Everhour bills a 5-seat minimum, Harvest adds a usage meter);
the seat definition above is chosen to have none.

## What this does not decide

Collecting the money — a payment provider, tax, invoices, dunning — is the
first money flowing *to* us and is its own project
([roadmaps/subscriptions.md](../roadmaps/subscriptions.md)). Nothing here
obliges a provider choice. Organisation-side money (rates, costs, budgets
inside an organisation) is a separate space, planned in
[roadmaps/organisation-billing.md](../roadmaps/organisation-billing.md) and
not built, read by owners and admins when it exists — a capability on the role, decided 2026-10-31, where
the epic had long assumed a permission of its own (#340) — and this file
prices seats, not that.
