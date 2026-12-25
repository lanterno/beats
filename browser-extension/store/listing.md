# The listings

What each store is told. Edge Add-ons takes the Chrome zip, the Chrome column of the pictures and
the Chrome answers below; the text never names a browser, so it is the same for all three. The name and the short description come from the manifest
(`src/manifest.ts`). A change to what the extension stores or sends changes the answers here,
[PRIVACY.md](../../PRIVACY.md) (*The browser extension*) and, for Firefox, the manifest's
`data_collection_permissions`, in one commit.

## Description

> A timer for what you work on, one click away in the toolbar.
>
> Name a project, press Start, and get on with it. The icon counts the minutes. Click another
> project to switch, and Stop when you are done.
>
> • No account. Install it and it works.
> • Your time stays in your browser. Nothing is sent anywhere.
> • Today's sessions, and this week beside the last with the hours of each project.
> • Left it running overnight? It says so, and you slide the end to when you stopped.
> • Alt+Shift+T starts the last project or stops the timer. You can change the keys.
> • Download everything as a CSV whenever you like.
> • Light and dark, as your system is.
>
> It never sees the pages you visit. It doesn't ask for that permission, or any other when you
> install it.
>
> If you want the same timer on your other devices, you can connect a free LifePete account, and
> bring in what you have tracked so far. You don't have to.
>
> LifePete is open source: github.com/lanterno/beats

## Pictures

| File | Chrome Web Store | Firefox Add-ons |
|------|------------------|-----------------|
| `../public/icons/icon-128.png` | Store icon | Icon |
| `1-timer.png`, `2-week.png`, `3-yours.png` (1280 × 800) | Screenshots | Screenshots |
| `promo-440x280.png` | Small promo tile | not used |

`pnpm build && pnpm store-images` takes them again.

## All three

- **Category:** Chrome: *Productivity → Workflow & Planning*. Edge: *Productivity*. Firefox: the nearest it offers.
- **Website:** https://lifepete.com
- **Support:** https://github.com/lanterno/beats/issues
- **Privacy policy:** https://lifepete.com/privacy.html
- **Licence (Firefox):** MIT

## Chrome Web Store: privacy practices

- **Single purpose:** A timer that records how long you work on each of your projects.
- **`storage`:** Keeps the projects, the sessions and the running timer in the browser.
- **`alarms`:** Updates the minutes on the toolbar icon while a timer runs, and, once an account is
  connected, checks every five minutes whether the timer was changed on another device.
- **`identity`:** Opens the web app in a window when the person chooses to connect an account, and takes
  its answer. Nothing is read from the browser's own account.
- **Host permission `https://api.lifepete.com/*` (optional):** Asked for only when the person
  chooses to connect a LifePete account, to run that account's timer. The extension works without it.
- **Remote code:** No.
- **Data collected:** *Authentication information* (the token that connecting an account gives this
  browser) and *personally identifiable information* (project names and session times, kept under the
  person's account). Only from people who connect an account.
- **Certifications:** not sold, not used for anything but the single purpose, not used for
  creditworthiness: all three are true.

## Firefox Add-ons

- **Data consent:** in the manifest: nothing required; `authenticationInfo` and
  `personallyIdentifyingInfo` optional, asked for when an account is connected. Mozilla has no
  category for what somebody types into a timer; this is the nearest, and it says too much
  rather than too little.
- **Source code:** yes, `packages/source-<version>.zip`.
- **Notes to the reviewer:**

  > Built with Vite from the attached source. Node 24+, then:
  > `npx pnpm@12.30.1 install --frozen-lockfile && npx pnpm@12.30.1 build`. The result is dist/firefox.
  > The linter's two innerHTML warnings are in React's own code; ours never sets it.
  > Everything but "Connect an account" on the settings page works offline and with no account. To
  > try that too, press Connect and make a free account at https://lifepete.com in the window that opens.
