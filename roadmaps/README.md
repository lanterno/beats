# Roadmaps

**What is not built yet.** [docs/](../docs/) is the other half — what is
built, and why.

| File | What it covers |
|------|----------------|
| [organisations.md](organisations.md) | The organisations epic (#353): what it still owes, why each piece waits, and the three constraints any of them must keep |
| [organisation_sso.md](organisation_sso.md) | SSO per organisation (#342) and SCIM (#343): a per-organisation attestation over the OIDC code that exists |
| [sign-in.md](sign-in.md) | Signing in by an emailed code and through Google and GitHub, with an authenticator app behind them, beside the passkey: the architecture, the steps and the owner's open decisions |
| [account-emails.md](account-emails.md) | Several verified addresses on one account — what #341 waits on. Its list is built; the rest is steps 3 and 9 of [sign-in.md](sign-in.md), which also revisits decision 11's no-email rule |
| [server-push.md](server-push.md) | APNs and FCM (#298): the channel #351 waits on, and the Cloud Run shape that decides its architecture |
| [subscriptions.md](subscriptions.md) | Collecting the per-seat price (#345). What to charge is decided in [docs/pricing.md](../docs/pricing.md); this is the machinery |
| [bundled-daemon.md](bundled-daemon.md) | `beatsd` inside the desktop app on macOS, Windows and Linux: one install and one pairing, off until turned on, and then the only way to get the daemon. Waits on Developer ID signing (#300) on the Mac and on a first installer elsewhere |
| [hourly-summaries.md](hourly-summaries.md) | The daemon's hourly summaries, which nothing sends and nothing here reads: their endpoints go once no companion in use asks for them |
| [biometric-sync.md](biometric-sync.md) | Body data from Google Health is built and off: turning it on for lifepete.com, and why Oura isn't built |
| [backoffice.md](backoffice.md) | The back office, second version: *Today* for both halves, who stays, nine entries instead of fourteen, and the marketing and sales center in it, where Claude writes the plans and the owner answers with a press |
| [shop-window.md](shop-window.md) | What a stranger meets on the way in, and what has to work before anybody is invited: the daemon, running your own, the first screen, the home page |
| [marketing.md](marketing.md) | Marketing and selling LifePete (#280): whom it is for, what we say, how we go about it, where people can find it and how it is counted inside PRIVACY.md's promises. The days, targets and drafts are private |
| [store-apps.md](store-apps.md) | Apps people find in a store and use with no account: publishing the browser extension, what comes after it and what each waits on |
| [add-ons.md](add-ons.md) | LifePete inside other programs: the add-ons for GrandTotal, Obsidian and VS Code still to be published, the ones that may follow and what each waits for, and the platforms read and left out |
| [dashboard-recipes.md](dashboard-recipes.md) | The recipes for Glance and Homepage, drafted from each program's documentation: what a run in the program has to settle before they join the page of recipes |
| [mcp.md](mcp.md) | The MCP server's version 2: a review of the first cut, the features worth adding, the two listings the owner has to publish, the owner's decisions of 2026-12-15 and the security each needs. The first cut, the timer on the person's word, the notes assistants leave, the changes the person approves, connecting by signing in, the billing reads and the views drawn in the conversation are built ([docs/mcp.md](../docs/mcp.md)) |
| [rest-api.md](rest-api.md) | The API for a person's own scripts is built ([docs/public-api.md](../docs/public-api.md)) and only reads: starting the timer with a key, once somebody asks |
| [billing.md](billing.md) | Invoices — the one unbuilt idea left from billing, and the two decisions already made that shape it |
| [legal/](legal/) | Legal drafts, put away for now and not reviewed by counsel: for #352 a processing agreement, a works-council sheet and a DPIA template; and the terms of service, which the product does not show yet |

Five pieces were split out of `organisations.md` on 2026-10-31. The test
each had to fail to stay: **is it an organisations feature?** A control
plane, push, an account's addresses, taking money and an identity protocol
are none of them, and filing them under the epic was shaping each around one
view of one feature. The control plane has since shipped in full
([docs/backoffice.md](../docs/backoffice.md), 2026-11-14) and its file went
(the backoffice.md above plans a second version), as did the five records it
left undecided (decided 2026-12-08, in docs/backoffice.md § What it does not
keep); the four others are above. Three of the epic's own items wait on one of them
(#341 on the addresses, #345 on the money, #351 on push), and its file
keeps, for each of those three, the paragraph saying what stays the epic's
when the blocker clears.

## What belongs here

A plan behind an epic. A design seed nobody has started. A mockup of
something still being argued. A draft awaiting review. **And the open work
itself**: what a plan still owes is written in its own file, under a *Work*
section, step by step. A bug or a follow-up that belongs to no plan gets a
file of its own here. Issues already filed are cited by number; new work is
not filed as one (decided 2026-11-04).

**What does not belong here**, since the repository is public: when and where
something is announced, targets and stop rules, drafts of posts, whom we might
write to, and figures about lifepete.com's accounts. That half of
[marketing.md](marketing.md) is private, and is to live in the back office
([backoffice.md](backoffice.md)). Nor does a fault of the live product that the
law, an attacker, an employer or a competitor could use, until it is mended: the
entry names the fix and leaves out the fault, as [SECURITY.md](../SECURITY.md)
asks of others. Commit subjects follow the same line.

Two things that look like roadmaps and are not:

- **A decision not to build something.** "Left out of 1b" in
  [docs/billing.md](../docs/billing.md) reads like a to-do list and is the
  opposite of one: it records scope deliberately cut, so it is not re-argued.
  That belongs with the thing it was cut from.
- **Anything a code comment cites.** A comment describes what the code does,
  and what it does is built — so comments point at `docs/`. There are no code
  references into this folder, and that is deliberate: it is what keeps the
  two halves from drifting.

## Writing for whoever picks this up

Assume a competent stranger — quite possibly an agent — with no memory of the
decisions. That means: say what is blocked and by what, in the first screen;
name real files and issue numbers rather than describing them; state the
mistakes already avoided, because those are what a fresh reader will make;
and say what *must not* happen, not only what should.

Do not restate what `docs/` already says. If you need a rule from there, link
to it. The four rules of the organisations epic lived in both files until
2026-10-31, the two copies had already drifted, and a rule that exists twice
is a rule nobody can trust.

## When something ships

The file moves to `docs/`; if only part of it shipped, that part is **deleted
here and written there**. Never copied — two accounts of one decision
disagree the first time one of them is edited.

What points at it changes in the same edit. If the whole file moved, its
row in the table above goes and [docs/README.md](../docs/README.md) gains
one. Every link into it is rewritten, not only repointed, because a sentence
that sends a reader here says the thing is not built: `CLAUDE.md` names
several roadmaps by path, `docs/` and the other roadmaps link here, and
issue bodies link to their headings. `git grep -n '<file>'` from the root
finds the first three, and
`gh issue list --state all --search '"roadmaps/<file>" in:body'` the
issues. Nothing else will — when `organisations.md` was split and its
headings renamed on 2026-10-31, the links to them from #340, #342, #343
and #351 broke without a sound.
