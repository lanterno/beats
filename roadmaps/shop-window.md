# What a stranger meets

**Blocks:** [marketing.md](marketing.md): no form and no stranger before steps 3 to 7, and no post before
the imprint of step 9, steps 10 and 11, and step 5 of [backoffice.md](backoffice.md) as well. A store
listing may go out after step 3, Chrome's only after that imprint too, and people the owner knows may be
asked earlier. **Blocked by:** the owner's yes to a release (steps 3 and 6), to who pays from the sixth seat
(step 4), to the home page's first sentence (step 7), to an address that may be public and to the name (both
step 9, the name for its month sheet), and to the tap (step 11).

On 2026-12-22 the way in was followed as four strangers would: the daemon and a new account by running
them, the rest mostly by reading the code and the documents. The code is well tested; the way in is not,
so most of what was found had been wrong for weeks with every test green.

| Who | Steps to a first hour | Where they give up |
|---|---|---|
| A developer | 10 to 12 to a running timer, about a dozen more for the daemon | At `beatsd pair`: the published daemon talks to `localhost` until a file names another server, and the app doesn't say where to get it |
| Somebody who runs their own | 12, two images built from source | At the build; or at sign-in from a second device, since passkeys need https and nothing says so |
| An employee who wants to know their overtime | 10, one of them a form with 15 inputs | On the home page, where overtime, contracts, holidays and vacation are never mentioned |
| A small employer | About 20, across two people | At the price: nothing on the page shows what an employer sees |
| For comparison, the browser extension | 4 | In no store yet |

What already works in any browser, and is hardly told: a day job's contract with its overtime
balance, regional holidays and vacation ([docs/work-contracts.md](../docs/work-contracts.md)); what
each client owes ([docs/billing.md](../docs/billing.md)); the assistant connection
([docs/mcp.md](../docs/mcp.md)); and an employer's record with its four rules
([docs/organisations.md](../docs/organisations.md)). The home page tells of a daemon first.

Sizes are Claude's work: S is one short session, M a long one, L several.

## What must not happen

- **No invitation before the released files work on a clean machine.** The first reader of a post
  pastes what they see.
- No claim on a public page without a line that works for a stranger, or a picture of the real thing.
  Not sold until built: an organisation's own sign-in provider, invoices, sleep and heart data, the
  Mac and phone apps.
- Public pictures come from made-up accounts.
- A daemon or an editor that belongs to another server must never start talking to lifepete.com, not by
  being updated either: step 3 says how.
- Whatever is newly stored goes into PRIVACY.md and DATA.md before it ships: which app a device is, the
  tap's weekly counts, the presses on the links of step 9's month sheet.
- No analytics beyond the signed-out pages PRIVACY.md names, and its sentence comes first. Cloudflare's
  *automatic setup* stays off: it would count signed-in pages and report links, whose address holds
  their secret. The token that reads the counts gets *Account Analytics: Read* and no right on the
  domain.
- `index.html` is also the fallback for every route in `ui/firebase.json`, `ui/nginx.conf` and the
  service worker. The home page is not split off it halfway: all three change in one release, or a
  signed-in person offline gets the marketing page and `/r/<token>` breaks.
- A page beside the app is let through by the service worker (`navigateFallbackDenylist`,
  `ui/vite.config.ts:107`), or everybody who has opened the home page once gets the app's own 404 in its
  place. It is also kept out of the worker's list (`:104`), or every installed copy of the app downloads it.

## Work

In order. Steps 1 and 2, the button that deletes what the daemon sent and what the README claims, shipped
on 2026-12-22.

- [ ] **3. `beatsd` reaches lifepete.com: v0.10.0** (S, the owner's word for the release).
  `daemon/internal/config/config.go:60` and `:63` default to https://api.lifepete.com and
  https://lifepete.com. `beatsd pair <code> --server <url>` writes both addresses into
  `~/.config/beats/daemon.toml`, for a server of one's own, whose web app has the same address
  (`compose.selfhost.yml` publishes one port). `--web <url>` names the web app where it has another, as in
  local work: `--server http://localhost:7999 --web http://localhost:8080`. Settings → Daemon
  (`DaemonSection.tsx`) shows the lines to install and to paste with a Copy button, and `--server` when the
  page is not lifepete.com, with `--web` where the two differ (`:118` knows both).

  New defaults alone would point a daemon that is already paired elsewhere at lifepete.com as soon as it is
  updated. So:
  - `beatsd pair` writes both addresses every time and changes nothing else in the file. A stored token with
    no `[api] base_url` in the file was therefore paired before v0.10.0, with another server. Then no command
    sends or opens anything, not only `beatsd run`: each asks to pair again and names `--server`. `status`,
    `doctor`, `recent`, `top`, `stats`, `start`, `stop` and `note` use the same token, and `open` puts a
    folder's path into the address. One check before the dispatch in `cmd/beatsd/main.go` covers them all.
  - A file that names only `[api]`, as `daemon/README.md` had it until 2026-12-22, takes its web address from it
    (lifepete.com only for api.lifepete.com).
  - The editor extension asks the daemon's `/health` for the web address when *Open Insights* is pressed, and
    takes `beats.webUrl` only where somebody set it (`integrations/vscode-beats/package.json:66`,
    `src/extension.ts:220`). The question it asks every minute will not do: it is asked only while the status
    item is shown, and no more after the first change of a setting (`src/extension.ts:70`, `:87`). With no
    address from either it opens nothing and says to start or update the daemon. It becomes 0.8.0, since
    v0.9.1 already carries a 0.7.0.

  In the same change, `PairExchangeRequest` (`api/src/beats/api/routers/device.py:216`) takes `app`
  (`beatsd`, `companion`, `browser_extension`, `wall_clock`), shown in Settings, and each sends its own:
  `daemon/internal/client/client.go:289`, `companion/lib/services/api_client.dart:76`,
  `browser-extension/src/tracker/api.ts:119` before its first upload to a store, and the curl line in
  `wall-clock/README.md:41`. Today a row holds only the name a device gives itself ("Firefox on Mac", a host
  name), which is no sure sign of the app, and nothing can be added to rows already made. PRIVACY.md and
  DATA.md get their sentence.

  Then the tag, as GitHub's Latest: that place is held by an Android bundle nobody can install, so the
  companion's release command gets `--latest=false` (`companion/store/README.md:24`). The published advisory
  is edited to name 0.10.0 as the fixed version; until then it names a commit on `main`.
  `daemon/internal/config/config_test.go` pins the old addresses. *Done when* the downloaded archive answers
  a wrong code with the API's refusal and not "connection refused", in an empty container that has public
  certificates (`alpine`; `ubuntu` has none, so every https address fails there), and no command of a daemon
  paired with a local server before the update sends anything after it.
- [ ] **4. Plainer words** (S, one commit per surface).
  - The price in one plain sentence (`HomePage.tsx:884` to `:891`), with
    [docs/pricing.md](../docs/pricing.md), [subscriptions.md](subscriptions.md) (*What exists*) and
    `ui/e2e/pricing.spec.ts`, which pin the present one. Who pays from the sixth seat is the owner's to
    say first, and whether somebody who only runs the organisation is one: the home page counts people
    on a project, docs/pricing.md also them. The card names the ways to sign in that work today; an
    organisation's own provider joins it with #342.
  - The comparison with a timer names no other product (`HomePage.tsx:626`).
  - The project form says of autostart paths what the daemon does with them: it offers a timer there, and
    starts none by itself (`AdvancedFields.tsx:210`). DATA.md and docs/organisations.md follow.
  - PRIVACY.md:9 says what an employer can see, and its list of the providers a page load passes through is
    read again against what serves the site, with [legal/dpa.md](legal/dpa.md); then run
    `scripts/gen_privacy.py`.
  - Pete says he is an AI and can be wrong, in his greeting and in a line that stays beside the box you
    type in, on the web and in the companion (`Coach.tsx:125`, `coach_screen.dart:519`).
- [ ] **5. A first screen that starts a timer** (M). A new account is graded 17 in a red ring before it
  has tracked anything (`domain/intelligence/scoring.py`, `ProductivityScore.tsx:22`), and Start stays
  disabled after the first project is made until it is picked in the sidebar. New
  `ui/client/pages/index/FirstRun.tsx`, shown while the account has no session (read from `useAllBeats()`,
  which the sidebar has loaded): "What are you working on?", one name, three kinds, *Start the clock*.
  - Whoever has projects already sees those with a play button and not the question. An organisation's new
    member has none yet: joining gives no project, an admin assigns one afterwards
    (`domain/organisations.py:699`, `:841`). Whoever belongs to an organisation or has an invitation waiting,
    and has no project, reads first that an admin there gives them one, with the question below it for time of
    their own. Otherwise they would make a private project, and their team would never see the hours.
  - A day job asks three things more: the hours in a full week; the country, filled in from the browser's
    time zone (a small table, since nothing here maps one to the other); and the canton or state where the
    country has them (`/api/meta/holiday-regions`). A time zone never tells those, and the balance needs
    them: on weekdays in 2027 Switzerland alone has 2 holidays, Zurich 5 and Ticino 10.
  - No score, brief or empty week until there are finished sessions on three days. The score counts finished
    sessions only, so otherwise the red 17 is back the moment the first timer runs.
  - `useTimer.ts:195` keeps the project after a stop, and `:117` when the timer is stopped elsewhere. Each
    project gets a play button; while another timer runs it switches, through a route over
    `TimerActions.switch` (`api/timer_actions.py:40`), which only the assistants reach today, since the API
    refuses a second start. Pages reach the timer through `<Outlet context>`: `useTimer()` lives once, in
    `Layout.tsx:32`, and a second call would be a second clock.

  *Done when* an end-to-end test goes from a new account to a running timer with one name and one press,
  with no score beside it, at 390 and 1,440 px. `ui/e2e` runs in no workflow, so it is run by hand or gets
  one.
- [ ] **6. Running your own means pulling, not building: v0.11.0** (M, after 3).
  - A workflow on `v*` tags builds `api/Dockerfile` and `ui/Dockerfile` for amd64 and arm64 and pushes them
    to GitHub's registry, ending with an anonymous pull. Let the workflow make the first push: an image
    first pushed by hand starts private.
  - `compose.selfhost.yml` names those images, with one `.env` beside it and a script that makes the
    secrets; building moves to an override file. The root `.gitignore` takes `.env` in the same commit,
    since only `api/` and `ui/` ignore theirs today. `settings.py` refuses the example's `JWT_SECRET`
    unless the origin is localhost.
  - On a plain-http page `SignInForm.tsx:58` says that passkeys need https and a host name, instead of
    blaming the browser. A self-hosted build opens on sign-in, not on our price list
    (`ui/client/app/App.tsx:99`); it is the one whose `config.apiBaseUrl` is empty
    (`ui/client/shared/config/index.ts`), and the web app has no other sign of it.
  - The typefaces of step 8 ship in this release: people who run their own look at the network tab.
  - README, near the top: the commands, https or localhost, a recipe with a host name (a browser makes no
    passkey for an IP address), and the processors MongoDB 9 needs (no Raspberry Pi 4).
  - The release has notes of its own for the server; v0.9.x holds only the daemon and the editor extension.
    They speak first to those who run a server already: `api/.env` moves beside the compose file, and a
    server that kept the example's `JWT_SECRET` does not start until it is changed, which signs everybody
    out and ends every pairing.

  *Done when* the README's commands, copied as they stand onto an empty machine, end at a running timer.
- [ ] **7. The home page from what works in a browser** (M, after the owner's choice of its first
  sentence). In this order: the balance, clients, your assistant, what an employer can and cannot see,
  running it yourself, the price, who makes it. Then the daemon and the editor "for developers", with the
  lines to paste; phone and Mac "in testing"; the wall clock in the README only.
  - Three real pictures of a made-up account, taken by a script, replace the six drawings (the card beside
    the title, `HomePage.tsx:207`, is the sixth). The account needs a seed of its own, with a contract,
    clients and a team: `api/scripts/e2e_session.py` has neither contract nor team.
  - Pictures are `.webp` and the preview a `.jpg`: the service worker stores every `.png` on each installed
    copy of the app (`ui/vite.config.ts:103`).
  - `ui/index.html:27` to `:49` in the same change: title, description and the preview texts, which are all
    that search engines and shared links show, and an `og:image` from `docs/images/social-preview.html` with
    the new sentence. The repository's description on GitHub, which still promises the Mac and phone apps,
    takes it too.
  - The stars and the commit list go, and with them the calls to GitHub and their sentences in PRIVACY.md and
    [legal/dpia-template.md](legal/dpia-template.md).

  *Done when* every claim has a line a stranger can run or a picture.
- [ ] **8. The typefaces are ours** (S, in time for step 6). `@fontsource` files as `browser-extension/`
  has them, in place of Google's, in the web app (`ui/client/global.css:1`, two caching rules in
  `ui/vite.config.ts`), the back office (`backoffice/index.html:9`) and the companion
  (`companion/lib/theme/sky.dart:204`). Pages load faster, and one request to Google goes. Google still gets
  each visitor's address, because every page reads the status file from it, so no text may say otherwise.
  Then PRIVACY.md (*The website*, *The status page*, *The apps*), [legal/dpa.md](legal/dpa.md),
  [legal/dpia-template.md](legal/dpia-template.md), docs/backoffice.md § *Deployment*, docs/status-page.md,
  `ui/CLAUDE.md`, `ui/README.md` and [server-push.md](server-push.md).
- [ ] **9. Pages beside the app** (M). `scripts/gen_pages.py`, on the pattern of `gen_privacy.py`, writes
  static pages and a real `sitemap.xml` in the `deploy` job of `.github/workflows/ui.yml`, not into
  `ui/public/`. What lies there is built into everybody's own copy (`ui/Dockerfile`), and a copy must carry
  neither our imprint nor our visitor counter (PRIVACY.md, *The website*). The imprint's name and address come
  from repository secrets, so they are in no commit and in no log: GitHub prints a variable's value in the
  job's log, and ours are public. The service worker lets every address that ends in `.html` or `.xml` through
  (`ui/vite.config.ts:107`; it knows only `privacy.html` today), and `scripts/gen_pages.py` joins the `paths`
  that start the workflow. The home page and the sign-in page link to the imprint, on lifepete.com alone. The
  first pages:
  - An imprint, before the first post.
  - How to connect an assistant, which the assistants' directory asks for ([mcp.md](mcp.md), *Listings*).
  - A month sheet with no account, in German and in English (M of its own, after the name is settled): start, end
    and breaks of each day, the holidays of the canton from the calendars the product already uses (the German
    states later), the hours owed, and the balance carried on from month to month, kept in that browser, with a
    print style.
    - Nothing is typed. The page asks first, by choosing, for the hours in a full week, the percentage, the
      canton, the usual times and the balance to start from. Then a working day starts with the usual times, and a
      day that was different, or off (vacation, sick or another reason, whole or half), is changed by pressing. A
      day nobody has pressed yet is shown and printed as planned, not as worked, and the balance leaves it out.
      One press confirms a whole week.
    - A browser can lose what it keeps: clearing the site's data deletes it, and Safari does so by itself after
      seven days of use without a click on the page. So the page says this in its first lines, asks the browser to
      keep the data, writes a backup file that it can read back in, and offers an account once there is something
      to lose. PRIVACY.md says first that the page keeps a month in the browser and sends none of it.
    - Balances are worked out in Python alone today (`api/src/beats/domain/contracts.py`), so this second copy
      runs the same cases in its tests. It is the first page beside the app with a script of its own: source and
      tests lie in `ui/client/month/`, where the web app's checks reach them, and only the deploy job builds it.
      The holidays are written into it there, through `api/src/beats/domain/holidays.py`, the one module that may
      import the calendars, which learns to give German names too.
    - It links to an account, and two more links say "I want all of it in German" and "I want it on my phone",
      which open a page that says thanks. A press on any of the three adds one to a weekly count, each language
      for itself, through a public route with a rate limit and nothing kept about the visitor. The home page's
      counter cannot do this: it keeps only a sample after seven days.
    - Not a table of working days for each canton, as first planned: search engines state such facts themselves
      now, and 17 of 18 sites that live on them lost visits within a year (public estimates, counted 2026-12-22).
    - *Done when* page and app agree on one contract over three months with a holiday and a day off in them, the
      month is still there after the browser restarts, the backup file brings it back, and it prints.
  - How an overtime balance is counted.

  PRIVACY.md first, if a page is to carry the home page's counter. *Done when* the imprint opens from the home
  page's footer in a browser that has been there before, `sitemap.xml` is XML, and a self-hosted build holds
  none of these pages.
- [ ] **10. The shop window is watched every day** (S, after steps 6 to 8, the imprint and the sitemap of
  step 9, and the redirect of www below; before that it is red every day). A scheduled workflow walks in as
  a stranger: the newest `v*` release downloads, runs and names lifepete.com; Latest is a `v*` tag and
  newer than the newest advisory; the images pull and answer `/health`; www redirects; the preview picture
  is a picture and the sitemap is XML; the home page calls no host off a short list. *Done when* it is
  green against the live site and the newest release, and red pointed at v0.9.1.
- [ ] **11. One tap: "Where did you hear of LifePete?"** (M, after its sentence in PRIVACY.md and the
  owner's yes). A line on the signed-in home page once a first session is finished, never a dialog: a fixed
  list and Skip. It adds one to that week's count and touches nothing on the account. Not shown under Do Not
  Track or Global Privacy Control. It cannot be asked afterwards, so it is live before the first post. The
  first to go if time is short, and taken out again if it only names the same places as the visitor counts.
- [ ] **12. What strangers hit** (M, a reserve). First candidate: the daemon's timer offer. With no timer
  running a minute on Linux scores 0.60 at most and the offer needs 0.70
  (`daemon/internal/autotimer/suggest.go`), so it never comes; on a Mac it needs eight minutes in a row in
  one app. `collector/loop.go:73` and `:91` pass the running project, and Settings → Daemon then names it among
  what is sent, as PRIVACY.md does already; a part nobody measured carries no weight; eight of the last ten
  minutes, not eight in a row; `signals.py:529` falls back to the project tracked last; a Start button on the
  web. Insights then says from which day scores read higher.

### The owner's, in two consoles

- [ ] Cloudflare: www.lifepete.com redirected (it does not resolve today), and hello@lifepete.com forwarded,
  after a sentence each in PRIVACY.md and [legal/dpa.md](legal/dpa.md). Then `contact_email` in
  `shared/brand.json` and `scripts/gen_brand.py`.
- [ ] Back office: a new status line. The public page still shows the first test post.

### Later, each on its own sign

| What | The sign |
|---|---|
| The home page as real HTML, with true 404s (L). A page that does not exist answers 200 today | Somebody searching finds the pages of step 9 and not the home page |
| The extension's timer as a page with no account (M). `tracker/keeper.ts` takes its storage, clock and network as arguments; two open tabs need one writer | People leave at sign-up |
| German, from signing in to the monthly sheet (L) | The count on step 9's month sheet, or organisations that say the language stopped them |
| A break in a logged session, an importer from Clockify and Harvest (M each) | Whoever stays asks for it: employees for the first, people with clients for the second. A month to print no longer waits: [marketing.md](marketing.md), *Work* |
| A Pause button that stops the timer and offers to go on, in the web app, the companion and the extension (S). The gap it leaves is the break | Together with the month to print, which shows breaks ([marketing.md](marketing.md), *Work*) |
| Staying signed in for 30 days on one's own computer (S), where what matters goes on asking for a fresh sign-in. A session token lives for an hour today, unless an open tab renews it (`SESSION_TTL` in `api/src/beats/auth/session.py`), and [docs/account-controls.md](../docs/account-controls.md), *Logout, and sid*, is built on that | The owner's yes |
| A script that turns a Traggo database into our own backup file, and a page that says how (M). Its maintainer archived it in November 2026. Its code is GPL, so read its data model only | People who run their own ask for it, or a post to them is agreed |
| An expiry for the daemon's readings, about 65 MB a person and year (S) | The database past half its limit |

## Left out

- **A shared demo account.** Anybody could write in it, spend Pete's budget and leave words for the next
  visitor. Real pictures, a sample report link and the extension answer the same question.
- **Unblocking the training crawlers.** The agents that search and answer get in; they find a page without
  words. Step 9's pages have words for them, and the home page gets some once it is real HTML (*Later*).
- **Tours, checklists and onboarding mails.** One good first screen does the work, and PRIVACY.md promises no
  reminders.
- **Counting self-hosted copies.** No ping home, by promise.
- **A redesign of the home page.** The look is good. The words, the pictures and the order are what changes.
