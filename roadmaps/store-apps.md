# Apps from the stores

**Blocks:** nothing. **Due by 2027-02-01**, and waiting for nothing else here: the trader's question, first in *Work*.
**Blocked by:** for the browser extension, the owner's store accounts and [shop-window.md](shop-window.md), step 3
(an app says which one it is when it pairs, which cannot be added to rows already made).

Small apps somebody finds in a store and uses at once, with no account, that make LifePete
known (asked for on 2026-12-22, as marketing: [marketing.md](marketing.md)). The browser
extension is the first and is built: [docs/browser-extension.md](../docs/browser-extension.md)
has its decisions, and the ones on what stays local and how history is brought in are meant for every app after it.

**What must not happen:** an app here that works worse without an account than its listing says,
nags for one, or counts its users. PRIVACY.md is the listing's strongest line.

## Work

- [ ] **Owner, by 2027-02-01, and waiting for nothing below:** Google Play asks every developer account whether its
  owner is a trader ([Google](https://support.google.com/googleplay/android-developer/answer/17594752?hl=en)).
  Ours has a closed test (`companion/store/README.md`). An account that has not answered can have its updates
  blocked and its app removed.

### Publish the browser extension

- [ ] **Owner:** a [Chrome Web Store](https://chrome.google.com/webstore/devconsole) developer
  account (a one-time fee, and two-step verification on), an
  [addons.mozilla.org](https://addons.mozilla.org/developers/) one, and one for
  [Edge Add-ons](https://learn.microsoft.com/en-us/microsoft-edge/extensions/publish/create-dev-account)
  (free). Chrome shows a trader's name, address and phone number on the listing, and it never lets the account's e-mail address change.
- [ ] **Owner:** try both builds by hand, above all Connect: the browser's own permission question
  is the one thing no test here has seen.
- [ ] **Owner:** submit them, Firefox first, from `pnpm package` and `browser-extension/store/listing.md`.
  Edge takes the Chrome zip as it is. PRIVACY.md's section has to be live on lifepete.com before any upload,
  since every listing links to it.
- [ ] Once they are listed: links from the home page and the README (which says "not in the stores
  yet"), and Settings → Daemon naming the extension. That tab's text speaks only of `beatsd` and the
  phone (`ui/client/pages/settings/DaemonSection.tsx`), and it is where the extension sends people
  for a code.

### Then, in the extension

- [ ] Correcting and looking back in a connected browser too. It shows today's sessions and the week's totals
  alone (`accountView` in `browser-extension/src/tracker/account.ts`), so PRIVACY.md gets its sentence first.
- [ ] "Started earlier": moving a running timer's start, for the one everybody forgets.
  `PUT /api/beats/` takes it; `/api/timer/status` does not give the running session's id.
- [ ] Connecting without typing a code: a page of the web app that hands the code over. The permission this
  takes in Chrome (`identity`) shows no warning, so it can come in an update
  ([docs/browser-extension.md](../docs/browser-extension.md), decision 3, holds for permissions that warn); what
  Firefox does is not yet read to the end.
- [ ] Starts and stops offline while connected, if anybody misses them.

### Other stores, by cost

None of these starts before the first listings show that people use it, or that browsers from them
connect an account. The number is in the private plan ([marketing.md](marketing.md)). Edge does not wait: it
is the same file.

- [ ] **Safari:** the same code in an Xcode wrapper. Waits on the Apple developer account (#300).
- [ ] **A phone app with no account** (L): a running balance, holidays by region, breaks, a month to print, kept
  on the phone. An app of its own and not the companion, which opens on pairing and whose offline store keeps
  the API's answers and no model ([docs/companion-offline.md](../docs/companion-offline.md), decision 1). It is
  the most work on this page, and it may bring few people: of 190 hours apps drawn by lot from Google's own list,
  half have fewer than 150 installs, and 22 to 33% of those old enough had 1,000 after a year. Of the 65 that are
  free and without ads, half have fewer than 30 (counted 2026-12-22). So it waits until people on the month sheet
  of [shop-window.md](shop-window.md), step 9, ask for it. A desktop app with no account is left out: on a
  computer the extension is that.

## Decided

- **The name stays LifePete** (2026-12-24, [marketing.md](marketing.md), *Decided*), so the listings can be
  promoted, and the extension keeps the id `timer@lifepete.com`, which Firefox never lets change.
