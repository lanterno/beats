# What a stranger meets

**Blocks:** nothing: the daily check (step 10) has been green since 2026-12-24, and no post goes out on a day it is red. **Blocked by:** nothing.

On 2026-12-22 the way in was followed as four strangers would: the daemon and a new account by running
them, the rest mostly by reading the code and the documents. The code is well tested; the way in is not,
so most of what was found had been wrong for weeks with every test green.

| Who | Steps to a first hour | Where they give up |
|---|---|---|
| A developer | 10 to 12 to a running timer, about a dozen more for the daemon | At `beatsd pair`: the published daemon talks to `localhost` until a file names another server, and the app doesn't say where to get it |
| Somebody who runs their own | 12, two images built from source (5 commands since v0.11.0) | At the build; or at sign-in from a second device, since passkeys need https and nothing said so |
| An employee who wants to know their overtime | 10, one of them a form with 15 inputs | On the home page, where overtime, contracts, holidays and vacation are never mentioned |
| A small employer | About 20, across two people | At the price: nothing on the page shows what an employer sees |
| For comparison, the browser extension | 4 | In no store yet |

What already worked in any browser, and was hardly told: a day job's contract with its overtime
balance, regional holidays and vacation ([docs/work-contracts.md](../docs/work-contracts.md)); what
each client owes ([docs/billing.md](../docs/billing.md)); the assistant connection
([docs/mcp.md](../docs/mcp.md)); and an employer's record with its four rules
([docs/organisations.md](../docs/organisations.md)). The home page told of a daemon first.

Sizes are Claude's work: S is one short session, M a long one, L several.

## What must not happen

- **No invitation before the released files work on a clean machine.** The first reader of a post
  pastes what they see.
- No claim on a public page without a line that works for a stranger, or a picture of the real thing.
  Not sold until built: an organisation's own sign-in provider, invoices, sleep and heart data, the
  Mac and phone apps.
- Public pictures come from made-up accounts.
- A daemon or an editor that belongs to another server must never start talking to lifepete.com, not by
  being updated either: [daemon/README.md](../daemon/README.md#configuration) says how.
- Whatever is newly stored goes into PRIVACY.md and DATA.md before it ships: which app a device is, the
  tap's weekly counts, the presses on the links of the month sheet.
- No analytics beyond the signed-out pages PRIVACY.md names, and its sentence comes first. Cloudflare's
  *automatic setup* stays off: it would count signed-in pages and report links, whose address held
  their secret until 2026-12-24. The token that reads the counts gets *Account Analytics: Read* and no right on the
  domain.
- `index.html` is also the fallback for every route in `ui/firebase.json`, `ui/nginx.conf` and the
  service worker. The home page is not split off it halfway: all three change in one release, or a
  signed-in person offline gets the marketing page and a report link breaks.
- A page beside the app is let through by the service worker (`navigateFallbackDenylist`,
  `ui/vite.config.ts:107`), or everybody who has opened the home page once gets the app's own 404 in its
  place. It is also kept out of the worker's list (`:104`), or every installed copy of the app downloads it.

## Work

In order. Steps 1 and 2, the button that deletes what the daemon sent and what the README claims, shipped
on 2026-12-22, and step 3, `beatsd` v0.10.0 that reaches lifepete.com, step 4, plainer words, and
step 5, a first screen that starts a timer, step 6, v0.11.0 with images to run your own, and step 8,
typefaces of our own, on 2026-12-24, and with them step 10, the daily look from outside (CLAUDE.md, *The shop
window*), step 7, a home page of what works in a browser, and
step 11, the one tap that asks where somebody heard of LifePete (PRIVACY.md). It is taken out again if it
only names the same places as the visitor counts.

- [ ] **9. Pages beside the app** (M). The imprint and `sitemap.xml` are live since 2026-12-24, written by
  `scripts/gen_pages.py` in the `deploy` job (CLAUDE.md, *The imprint*), and the next pages go the same way,
  each into the sitemap's list too:
  - How to connect an assistant, which the assistants' directory asks for ([mcp.md](mcp.md), *Listings*).
  - The month sheet's next half, once people use it: the German states, and taking the sheet's days along
    into an account, which starts empty today. The sheet itself is live since 2026-12-24
    (`ui/client/month/`, lifepete.com/month.html and /monat.html).
  - How an overtime balance is counted.

  PRIVACY.md first, if a page is to carry the home page's counter. *Done when* each page opens in a browser that
  has been there before, and a self-hosted build holds none of them.
- [ ] **12. What strangers hit** (M, a reserve). First candidate: the daemon's timer offer. With no timer
  running a minute on Linux scores 0.60 at most and the offer needs 0.70
  (`daemon/internal/autotimer/suggest.go`), so it never comes; on a Mac it needs eight minutes in a row in
  one app. `collector/loop.go:73` and `:91` pass the running project, and Settings → Daemon then names it among
  what is sent, as PRIVACY.md does already; a part nobody measured carries no weight; eight of the last ten
  minutes, not eight in a row; `signals.py:529` falls back to the project tracked last; a Start button on the
  web. Insights then says from which day scores read higher.

### The owner's

- [ ] Cloudflare: hello@lifepete.com forwarded,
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
