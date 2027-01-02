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

The browser extension is in Chrome's and Firefox's stores by now. The employee's row has changed since, in
both columns: the home page has the balance in its third section, and the first run
asks three things in place of the form with 15 inputs. Counted again from the code on 2026-12-29, an employee
reaches a running clock in about nine presses from the home page. A freelancer with two clients reaches the
month's amounts and a link for a client in about four presses to make the account and twenty-five more
([marketing.md](marketing.md), *Where it stands*).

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
- A page beside the app is let through by the service worker (`navigateFallbackDenylist`,
  `ui/vite.config.ts`), or everybody who has opened the home page once gets the app's own 404 in its
  place. It is also kept out of the worker's list (`globIgnores` there), or every installed copy of the app downloads it.

## Work

In order. Steps 1 and 2, the button that deletes what the daemon sent and what the README claims, shipped
on 2026-12-22, and step 3, `beatsd` v0.10.0 that reaches lifepete.com, step 4, plainer words, and
step 5, a first screen that starts a timer, step 6, v0.11.0 with images to run your own, and step 8,
typefaces of our own, on 2026-12-24, and with them step 10, the daily look from outside (CLAUDE.md, *The shop
window*), step 7, a home page of what works in a browser, step 12, a timer offer that comes
(daemon/README.md, *The timer offer*; on people's machines since `beatsd` 0.12), and
step 11, the one tap that asks where somebody heard of LifePete (PRIVACY.md). It is taken out again if it
only names the same places as the visitor counts.

- [ ] **9. Pages beside the app** (M). The imprint, `sitemap.xml` and the documentation under `/docs/` are built since
  2026-12-24, written by `scripts/gen_pages.py` in the `deploy` job (CLAUDE.md, *The imprint*), and the next pages go the same way,
  each into the sitemap's list too. The four pages beside the home page (ui/CLAUDE.md, *The home page*) are written by
  `pnpm build:home` instead, since they are made of its parts.
  - The month sheet's next step, once people use it: taking its days along into an account, which starts
    empty today. The sheet itself is live since 2026-12-24 (`ui/client/month/`, lifepete.com/month.html
    and /monat.html), and has the German states since 2026-12-26.

  PRIVACY.md first, if a page is to carry the home page's counter. *Done when* each page opens in a browser that
  has been there before, and a self-hosted build holds none of them.

### Later, each on its own sign

| What | The sign |
|---|---|
| The extension's timer as a page with no account (M). `tracker/keeper.ts` takes its storage, clock and network as arguments; two open tabs need one writer | People leave at sign-up |
| German, from signing in to the monthly sheet (L) | The count on step 9's month sheet, or organisations that say the language stopped them |
| A break in a logged session (M) | Employees who stay ask for it |
| The importer ([docs/time-import.md](../docs/time-import.md)) on real files. It was written from the columns the trackers name and tried on files made up from them, never on a real export; headings are read in English alone | Somebody writes that theirs is refused or read wrongly, or a real file is at hand |
| A sheet of one's own in German (*Datum, Beginn, Ende, Pause*, no column for a project) read into a project the person picks (M). The importer refuses it twice over, and it is the cheapest widening of what it reads ([add-ons.md](add-ons.md), *What was learned*). How many people keep such a sheet is not counted | Somebody writes that theirs is refused, or the API's log shows files refused: `POST /api/time-import/preview` answering 422 |
| A script that turns a Traggo database into our own backup file, and a page that says how (M). Its maintainer archived it in November 2026. Its code is GPL, so read its data model only | People who run their own ask for it, or a post to them is agreed |
| An expiry for the daemon's readings, about 65 MB a person and year (S) | The database past half its limit |

## Left out

- **A shared demo account.** Anybody could write in it, spend Pete's budget and leave words for the next
  visitor. Real pictures, a sample report link and the extension answer the same question. The sample report
  is not made yet ([marketing.md](marketing.md), *Work*).
- **Unblocking the training crawlers.** The agents that search and answer get in. The home page has its words
  without a script since 2026-12-27. Step 9's pages have theirs, the month sheet since 2026-12-29.
- **Tours, checklists and onboarding mails.** One good first screen does the work, and PRIVACY.md promises no
  reminders.
- **Counting self-hosted copies.** No ping home, by promise.
- **A redesign of the home page.** The look is good. The words, the pictures and the order are what changes.
