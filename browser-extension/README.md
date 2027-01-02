# Browser extension

A timer in the toolbar of Chrome, Edge and Firefox. It needs no account: projects and sessions
stay in the browser. Whoever wants their time elsewhere can connect a LifePete account, and
the same popup then runs the account's timer. How to add it and use it is
[on lifepete.com](https://lifepete.com/docs/browser-timer.html). The decisions are in
[docs/browser-extension.md](../docs/browser-extension.md).

## Building it

Node 24 or later and pnpm 12.30.1. This is also how a reviewer rebuilds the zip a store was
given, from the source zip beside it:

```bash
npx pnpm@12.30.1 install --frozen-lockfile
npx pnpm@12.30.1 build          # dist/chrome and dist/firefox
```

There is one source for every browser, and Edge runs the Chrome build; only `manifest.json` and a constant differ
(`src/manifest.ts`, `vite.config.ts`). React and the two typefaces are the only code and data
that are not in `src/`, and both come from npm.

## Working on it

```bash
pnpm dev                        # rebuilds dist/chrome on every change
pnpm dev:firefox                # the same for dist/firefox
pnpm test                       # the logic, with no browser
pnpm e2e                        # the built extension in Chromium: run pnpm build first
pnpm lint:firefox               # Mozilla's linter over dist/firefox
```

- **Chrome:** `chrome://extensions`, turn on *Developer mode*, *Load unpacked*, `dist/chrome`.
- **Firefox:** `pnpm exec web-ext run --source-dir dist/firefox`, or `about:debugging`,
  *This Firefox*, *Load Temporary Add-on*, `dist/firefox/manifest.json`.

`pnpm e2e` uses the Chromium that `pnpm exec playwright install chromium` downloads, or the one
`CHROMIUM_PATH` names.

### Against another server

The API's address is built in, because the manifest names it as what the extension may ask to
reach. For the local API, or a LifePete you host:

```bash
LIFEPETE_API_URL=http://localhost:7999 LIFEPETE_WEB_URL=http://localhost:8080 pnpm build
```

`e2e/account.spec.ts` connects to a real API and skips itself without one. With the API and its
MongoDB running as the root [CLAUDE.md](../CLAUDE.md) says for the web app's end-to-end tests:

```bash
export LIFEPETE_API_URL=http://localhost:7999
export LIFEPETE_WEB_URL=http://localhost:8080   # the web app's dev server, for connecting with a click
LIFEPETE_API_GRANTED=true LIFEPETE_OUT_DIR=dist/e2e pnpm exec vite build --mode chrome
DB_DSN=mongodb://localhost:27019 DB_NAME=beats_dev JWT_SECRET=<same> pnpm e2e
```

`LIFEPETE_API_GRANTED` puts the API's address among the permissions granted at install, since no
test can answer the browser's own question.

The web app on its dev server connects any unpacked extension. A built one connects only the
addresses in `ui/client/pages/connect-browser/extension.ts`; an extension of your own takes a
typed code.

## Where things are

```
src/background.ts      The browser's side of the keeper: storage, badge, shortcut, alarms
src/messages.ts        What the pages ask of it, and what is stored
src/tracker/keeper.ts  The one writer, in the browser's storage or in the account
src/tracker/local.ts   The timer with no account, as plain functions
src/tracker/api.ts     The calls a connected browser makes
src/tracker/carry.ts   Bringing the browser's own sessions into an account
src/popup/             The popup
src/options/           The settings page: connecting, the file, deleting
store/                 The listing's text and pictures (pnpm store-images takes them)
```

## Publishing a version

1. Raise `version` in `package.json`: no store takes the same one twice.
2. Commit, then `pnpm package`. It writes `packages/chrome-<version>.zip`,
   `packages/firefox-<version>.zip` and `packages/source-<version>.zip`, and refuses a build
   pointed at another server.
3. **Chrome Web Store:** upload the Chrome zip in the
   [dashboard](https://chrome.google.com/webstore/devconsole).
4. **Firefox Add-ons:** upload the Firefox zip at
   [addons.mozilla.org](https://addons.mozilla.org/developers/), and the source zip when it asks
   for source code, which it does because the code is bundled.
5. **Edge Add-ons:** upload the same Chrome zip in
   [Partner Center](https://partner.microsoft.com/dashboard/microsoftedge/).

A store gives the extension its id at the first upload. Chrome's and Edge's go into
`ui/client/pages/connect-browser/extension.ts`, or Connect works there only with a typed code.

The listing's text, the pictures and the answers to the stores' questions are in
[store/listing.md](store/listing.md).
