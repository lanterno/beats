# Apps from the stores

**Blocks:** nothing.
**Blocked by:** for the browser extension, the reviews of Firefox and Chrome, and the owner's account with Edge.

Small apps somebody finds in a store and uses at once, with no account, that make LifePete
known (asked for on 2026-12-22, as marketing: [marketing.md](marketing.md)). The browser
extension is the first and is built: [docs/browser-extension.md](../docs/browser-extension.md)
has its decisions, and the ones on what stays local and how history is brought in are meant for every app after it.

**What must not happen:** an app here that works worse without an account than its listing says,
nags for one, or counts its users. PRIVACY.md is the listing's strongest line.

## Work

### Publish the browser extension

- [ ] **Owner:** a developer account for
  [Edge Add-ons](https://learn.microsoft.com/en-us/microsoft-edge/extensions/publish/create-dev-account)
  (free). Microsoft's page says that the account type, individual or company, cannot be changed after enrolment
  (read 2026-12-28), so it is opened as what will publish. Those with Mozilla and Chrome exist.
- [ ] **Owner:** try both builds by hand, above all Connect. Chrome's own permission
  question is the one thing no test here has seen; Firefox's was answered in a driven Firefox 162 on 2026-12-25.
- [ ] **Owner:** submit it to Edge, from `pnpm package` and `browser-extension/store/listing.md`. Firefox has it since
  2026-12-25 and Chrome since 2026-12-30, and both are looking at it.
  A change to the extension's screens before that needs its pictures taken again (`pnpm store-images`).
  Edge takes the Chrome zip as it is. PRIVACY.md's section has to be live on lifepete.com before any upload,
  since every listing links to it.
- [ ] After the first upload to Edge, and before the listing goes live: the store shows the id it
  gave. Put `https://<id>.chromiumapp.org/` into `ui/client/pages/connect-browser/extension.ts`. Until then the
  page Connect opens doesn't know the extension, and only a typed code works. Firefox's and Chrome's addresses are
  in it already.
- [ ] Once they are listed: links from the home page and the README (which says "not in the stores
  yet"), and Settings → Daemon naming the extension. That tab's text speaks only of `beatsd` and the
  phone (`ui/client/pages/settings/DaemonSection.tsx`), and it is where the extension sends people
  for a code.

### Then, in the extension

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
  of [shop-window.md](shop-window.md), step 9, ask for it. Whether it still waits is the owner's to say since
  2026-12-29, when individuals were put first ([marketing.md](marketing.md), *Still the owner's*). A desktop
  app with no account is left out: on a computer the extension is that.

## Decided

- **The name stays LifePete** (2026-12-24, [marketing.md](marketing.md), *Decided*), so the listings can be
  promoted, and the extension keeps the id `timer@lifepete.com`, which Firefox never lets change.
