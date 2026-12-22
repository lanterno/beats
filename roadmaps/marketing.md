# Marketing lifepete.com

**Blocks:** nothing in the code. **Blocked by:** the Play launch (#289,
#290) and Developer ID signing (#300) for the channels that need an installer;
counsel's review of the legal drafts (#352) for anything aimed at employers.

Written on 2026-12-08 for #280, which asked for a marketing plan. Its first step,
making the landing page claim only what the product does, shipped the same day;
nothing else here is started. The plan is ordered by what costs least and is ready soonest, and it is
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
   publisher account on each. **Decided 2026-12-08: yes, but not now**; the
   owner says when. `beatsd` stays in this repository's own tap and never
   goes to homebrew-core: it is to ship only inside the desktop app
   ([bundled-daemon.md](bundled-daemon.md), decision 3).
4. **The stores, when they open.** Google Play after #289 and #290; the Mac app
   after #300, then its Cask (#303). Product Hunt waits for these: a launch
   there with "build it yourself" installers wastes the one launch it allows.
5. **The browsers' stores.** A timer for Chrome and Firefox that needs no
   account ([docs/browser-extension.md](../docs/browser-extension.md)) is built
   and in neither store. It reaches people who search a store for "time
   tracker" and have never heard of the product, and it asks for an account
   only once they want their time elsewhere. Unlike the VS Code extension it
   needs no daemon. Publishing it, and the apps after it, are in
   [store-apps.md](store-apps.md).
6. **Writing, from what is already written.** `docs/` already explains, at
   length and with sources, things people search for: how a flow score can be
   computed without reading the screen, what Spain's and Germany's working-time
   rules require, why a working-time record is not monitoring. Each is an
   article with the code as its evidence. They live on lifepete.com (decided
   2026-12-08); whether as a route in the SPA or static pages beside it on
   Firebase Hosting is the build's to settle, and static pages are the
   likelier fit, since an article has to be readable without the app's
   JavaScript.
7. **Employers, last.** Works councils, DACH and Spanish SMEs, through the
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
- **Installs:** the Play console, the browsers' stores and the VS Code
  Marketplace once published, and release download counts.

## A launch day is a load test

The production database is on Atlas's free tier, 0.5 GB
(docs/backoffice.md, *The storage limit*), and Cloud Run scales to zero (#402). The back
office can slow sign-ups to a number an hour without a deploy (the `signups`
control, `docs/backoffice.md`). Before a launch post: read Capacity, decide the
number to slow sign-ups to if growth outruns the tier, and expect the first
visitors after a quiet spell to wait for a cold start. Capacity says how much of the 0.5 GB is used, and the queue has a row from 80%.

## Work

- [ ] Cut a release, so the formula and archives carry what shipped since v0.9.1.
- [ ] Submit to the self-hosting and time-tracking lists.
- [ ] Write the launch post; post it to Show HN, r/selfhosted and lobste.rs on
  one day, with the back office open.
- [ ] When the owner says so: create the Marketplace and Open VSX publisher
  accounts and add the publish step to `release-vscode.yml`.
- [ ] Publish the browser extension ([store-apps.md](store-apps.md), *Work*).
- [ ] Articles on lifepete.com: the first page, and the route or static
  pages that carry it.
- [ ] After #289/#290 and #300: the store listings, then Product Hunt.
- [ ] After #352 and the beta's end: the employer material.

## Decided

- **The first audience** (2026-12-08): developers and self-hosters, because
  everything they need exists today. Quantified-self people come after
  biometrics sync; employers after counsel and payments.
- **Where articles live** (2026-12-08): on lifepete.com.
- **Publishing the VS Code extension** (2026-12-08): yes, later.

## Still the owner's

- **The two names.** The product is LifePete; the repository, the binary and
  the database are `beats` (CLAUDE.md, *The product name*). A launch post
  naming one and linking the other needs a sentence saying they are the same.
  The name is a play on "life beats", with Pete the product's AI assistant
  and mascot (docs/pete.md). The owner is weighing a new name altogether
  (2026-12-08, still open after Pete was explained), so the launch post
  waits for that answer: a launch is the one moment a name gets attention,
  and spending it on a name about to change wastes it.
