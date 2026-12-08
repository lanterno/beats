# Marketing lifepete.com

**Blocks:** nothing in the code. **Blocked by:** the landing page's four claims
the product does not keep (below), which come first; the Play launch (#289,
#290) and Developer ID signing (#300) for the channels that need an installer;
counsel's review of the legal drafts (#352) for anything aimed at employers.

Written on 2026-12-08 for #280, which asked for a marketing plan. Nothing here is
started. The plan is ordered by what costs least and is ready soonest, and it is
bound by the promises PRIVACY.md already makes: no advertising, no tracking
beyond the landing page's cookieless visitor counts.

## What there is to sell

Two things, to two audiences, and the second must not drown out the first.

- **For a person, free:** time tracking that notices when you are working. The
  daemon (`beatsd`) samples the frontmost app and the editor, scores flow and,
  after eight minutes of it with no timer running, offers to start one; the
  VS Code extension feeds it the workspace; the web app, the Mac/Android/iPhone
  companion and a wall clock show the same timer. No screenshots, no window
  titles leave a Linux machine, key presses are counted and never recorded
  (PRIVACY.md, *The daemon and the editor extension*). MIT, every line on
  GitHub, and self-hostable on one port (`compose.selfhost.yml`).
- **For an organisation, per seat after the beta:** a working-time record its
  members keep themselves, with the four rules that stop it becoming
  surveillance (`docs/organisations.md`), at €8 a seat annually, free to five
  seats (`docs/pricing.md`). The sales story is EU working-time law: Spain's
  register since 2019, Germany's electronic-recording reform still a draft.

The line that separates LifePete from every competitor in `docs/pricing.md`'s
table is the one the landing page already draws: "Better than surveillance —
because we don't watch you." Hubstaff and its kind take screenshots; LifePete
refuses to, and can be read to prove it.

## First: make the landing page true

A launch sends strangers to `ui/client/pages/homepage/HomePage.tsx`, and four of
its claims are not what the product does (checked against the code on
2026-12-08). A privacy product caught overclaiming once loses the argument it
exists to make.

| The page says | What is true | Where |
|---|---|---|
| The daemon "auto-starts a beat", "starts your timer", "Tracked automatically · nothing to log", the extension needs "No buttons to press" | The daemon *suggests* a timer after eight minutes of flow; a person presses Start | `daemon/internal/autotimer/suggest.go`, `POST /api/signals/suggest-timer` |
| "Real-time WebSocket sync" | No WebSocket anywhere in the API; clients poll | `git grep -i websocket api/src` finds nothing |
| The VS Code extension has "a status-bar timer and sidebar" | A status-bar item and commands; no view or sidebar is contributed | `integrations/vscode-beats/package.json` § `contributes` |
| The companion "Pulls sleep, HRV, and activity from HealthKit, Health Connect, Fitbit, and Oura — automatically" | Nothing is pulled from any of them yet | #293, #294, `roadmaps/biometric-sync.md` |

Smaller: "A 6 MB Go binary" (a stripped `beatsd` built on 2026-12-08 is 8.4 MB),
and "Flutter app on iOS and Android", which leaves out the Mac, where most of
the companion's desktop work is.

## The channels, in order

1. **GitHub, the shop window that exists.** The repository is public, MIT, with
   topics set and five stars. Cut a release first: the last is v0.9.1 of
   2026-10-18, so the Homebrew formula and release archives predate everything
   since. Then the lists people browse: awesome-selfhosted (time tracking),
   the quantified-self and open-source time-tracking lists. Each takes a pull
   request against their contribution rules.
2. **One launch post, to developers and self-hosters.** Show HN, r/selfhosted,
   lobste.rs. Same story everywhere: flow-aware tracking that refuses to watch
   you, readable to the last line, self-hosted in one command. Show HN and
   r/selfhosted reward a working self-host path over a hosted sign-up, so the
   post leads with `compose.selfhost.yml` and offers lifepete.com second.
3. **Where developers look for tools.** The VS Code Marketplace and Open VSX:
   the release workflow packages a `.vsix` and deliberately does not publish it
   (`.github/workflows/release-vscode.yml`, line 11). Publishing needs a free
   publisher account on each and a decision to start. `beatsd` is in this
   repository's own tap; homebrew-core comes later, once the formula has users.
4. **The stores, when they open.** Google Play after #289 and #290; the Mac app
   after #300, then its Cask (#303). Product Hunt waits for these: a launch
   there with "build it yourself" installers wastes the one launch it allows.
5. **Writing, from what is already written.** `docs/` already explains, at
   length and with sources, things people search for: how a flow score can be
   computed without reading the screen, what Spain's and Germany's working-time
   rules require, why a working-time record is not monitoring. Each is an
   article with the code as its evidence. The site has no blog; where they live
   is a decision (below).
6. **Employers, last.** Works councils, DACH and Spanish SMEs, through the
   works-council sheet and the DPIA template. None of it may reach a customer
   before counsel signs the drafts off (#352), and per-seat collection does not
   exist (#345), so this waits until the beta's end is decided.

## Measuring it, inside the promises

Paid advertising is out: every ad network needs the tracking PRIVACY.md rules
out. What can be counted:

- **Visitors:** Cloudflare Web Analytics on the signed-out home page only,
  counts by referring site, country and device (PRIVACY.md, *The website*). A
  launch post shows up as its referrer.
- **Interest:** GitHub's stars, clones and traffic referrers
  (`gh api repos/lanterno/beats/traffic/views`, kept 14 days, so read them
  during a launch week).
- **Sign-ups:** the back office counts accounts; it reads operational metadata
  and never content (`docs/backoffice.md`).
- **Installs:** the Play console, the VS Code Marketplace once published, and
  release download counts.

## A launch day is a load test

The production database is on Atlas's free tier, 0.5 GB
(`roadmaps/database-ceiling.md`), and Cloud Run scales to zero (#402). The back
office can slow sign-ups to a number an hour without a deploy (the `signups`
control, `docs/backoffice.md`). Before a launch post: read Capacity, decide the
number to slow sign-ups to if growth outruns the tier, and expect the first
visitors after a quiet spell to wait for a cold start.

## Work

- [ ] Correct the landing page's four claims above (UI copy, one commit).
- [ ] Cut a release, so the formula and archives carry what shipped since v0.9.1.
- [ ] Submit to the self-hosting and time-tracking lists.
- [ ] Write the launch post; post it to Show HN, r/selfhosted and lobste.rs on
  one day, with the back office open.
- [ ] Decide on publishing the VS Code extension to the Marketplace and Open
  VSX, and if yes, create the two publisher accounts and add the publish step.
- [ ] After #289/#290 and #300: the store listings, then Product Hunt.
- [ ] After #352 and the beta's end: the employer material.

## Decisions for the owner

- **The first audience.** This plan says developers and self-hosters, because
  everything they need exists today. Quantified-self people come after
  biometrics sync; employers after counsel and payments.
- **Where articles live:** pages on lifepete.com (a route in the SPA, or static
  pages beside it on Firebase Hosting), or a hosted blog on another domain.
- **The two names.** The product is LifePete; the repository, the binary and
  the database are `beats` (CLAUDE.md, *The product name*). A launch post
  naming one and linking the other needs a sentence saying they are the same.
