# Apps from the stores

**Blocks:** nothing. **Blocked by:** for the first step, the owner's store accounts and
[shop-window.md](shop-window.md) step 3 (an app says which one it is when it pairs, which cannot be added
to rows already made); the name (below) before the listings are worth promoting.

Small apps somebody finds in a store and uses at once, with no account, that make LifePete
known (asked for on 2026-12-22, as marketing: [marketing.md](marketing.md)). The browser
extension is the first and is built: [docs/browser-extension.md](../docs/browser-extension.md)
has its decisions, and the ones on what stays local and how history is brought in are meant for every app after it.

**What must not happen:** an app here that works worse without an account than its listing says,
nags for one, or counts its users. PRIVACY.md is the listing's strongest line.

## Work

### Publish the browser extension

- [ ] **Owner:** a [Chrome Web Store](https://chrome.google.com/webstore/devconsole) developer
  account (a one-time fee, and two-step verification on) and an
  [addons.mozilla.org](https://addons.mozilla.org/developers/) one.
- [ ] **Owner:** try both builds by hand, above all Connect: the browser's own permission question
  is the one thing no test here has seen.
- [ ] **Owner:** submit both, from `pnpm package` and `browser-extension/store/listing.md`. PRIVACY.md's
  section has to be live on lifepete.com first, since both listings link to it.
- [ ] Once they are listed: links from the home page and the README (which says "not in the stores
  yet"), and Settings → Daemon naming the extension. That tab's text speaks only of `beatsd` and the
  phone (`ui/client/pages/settings/DaemonSection.tsx`), and it is where the extension sends people
  for a code.

### Then, in the extension

- [ ] "Started earlier": moving a running timer's start, for the one everybody forgets.
  `PUT /api/beats/` takes it; `/api/timer/status` does not give the running session's id.
- [ ] Connecting without typing a code: a page of the web app that hands the code over.
- [ ] Starts and stops offline while connected, if anybody misses them.

### Other stores, by cost

None of these starts before the first listing shows that people use it, or that browsers from it
connect an account. The number is in the private plan ([marketing.md](marketing.md)).

- [ ] **Edge Add-ons:** the Chrome zip as it is, a free account and another form.
- [ ] **Safari:** the same code in an Xcode wrapper. Waits on the Apple developer account (#300).
- [ ] **The phone and desktop app with no account:** the companion opens on pairing today. A timer
  kept on the device would make its Play listing (#289, #290) stand by itself, but its offline store
  keeps the API's answers and no model of its own
  ([docs/companion-offline.md](../docs/companion-offline.md), decision 1), so this is a design, not a
  switch.

## Still the owner's

- **The name.** The product may get a new one ([marketing.md](marketing.md), *Still the owner's*). It
  is stamped into the extension from `shared/brand.json` and both stores let a listing change its
  name, so publishing need not wait. Promoting it should. The Firefox add-on's id,
  `timer@lifepete.com`, cannot change after the first upload.
