# Beats UI

React 19 SPA — Vite 8, TypeScript 6, TailwindCSS 4, pnpm.

## Architecture

Feature-Sliced Design (FSD):

```
client/
├── app/           App.tsx (router + providers), Layout.tsx (authenticated
│                  shell), session.ts (wires auth into the session port)
├── pages/         Route-level components — homepage, index, insights, coach,
│                  plan, projects-index, project-details, clients, organisations,
│                  assistant-request, connect-assistant, connect-browser, settings,
│                  not-found
├── widgets/       Cross-page composite UI — sidebar (desktop) + mobile header,
│                  new-access (the notice of a new way into the account)
├── features/      User interactions — timer, quick-log, auth, assistant-access, api-keys
├── entities/      Business objects — project, absence, session, planning,
│                  coach, intelligence, calendar, github, client, billing,
│                  organisation, assistant-note, assistant-request
├── shared/        No business logic — api client, lib helpers, ui primitives,
│                  config, session port
└── main.tsx       Entry point
```

Layer rules: `app/` can import from anything; `pages/` from widgets/features/
entities/shared; `widgets/` from features/entities/shared; `features/` from
entities/shared; `entities/` from shared only; `shared/` from nothing.

Each slice is reached through its `index.ts` barrel, never by importing a file
inside it. That is what makes a slice's internals free to move, and it is why a
dead export is worth deleting rather than leaving: the barrel is the only thing
that says what the slice offers, so anything listed there reads as supported.

The rules bind in one direction, so the awkward case is a lower layer needing
something only a feature has: the API client must attach a bearer token, and
per-account browser storage needs a key identifying the account. Both live in
`features/auth`. Rather than let `shared/` reach up for them, `shared/session`
declares the port it wants — `getToken`, `getUserKey`, `subscribe`, `clear`,
`signOut` — and `app/session.ts` hands it the auth feature's implementation
before the first render. Callers get `sessionToken()`, `useSessionUserKey()`,
`endSession()` and `signOut()`; a test wires a stub with `provideSession()`
instead of mocking the module. Until it is wired the port answers as a
signed-out visitor, which is what a caller reaching it that early would be.
`app/session.ts` also empties the query cache when another account signs in, since
signing out does not load the page again.

## Running

```bash
pnpm dev           # Vite dev server on :8080
pnpm build         # Production build → dist/spa/
pnpm test          # Vitest unit tests
pnpm e2e           # Playwright E2E (needs API on :7999 + UI on :8080)
```

## Key Details

- **Path alias**: `@/` → `client/`
- **API**: Connects to `VITE_API_URL` (default `http://localhost:7999`)
- **Data fetching**: TanStack Query v5 with Zod v4 validation
- **API schema**: `pnpm gen:types` dumps the OpenAPI document straight from the
  FastAPI app (no server needed; it reads `api/.env.test` for the settings the app
  needs to import) and regenerates `shared/api/generated.ts`, which `coachApi.ts`,
  `intelligenceApi.ts` and `importSummary.ts` read through `shared/api/schema.ts`;
  `gen:types:check` fails on drift, in pre-push and in CI. The generator,
  `openapi-typescript`, drives the TypeScript compiler API that `typescript@7` no
  longer exposes, so it lives in its own workspace package, `tools/openapi-types`,
  with a TypeScript below 7 of its own — a peer dependency cannot be overridden away from
  the root's compiler, and the SPA's compiler stays on 7. The API's own `/docs` sits
  behind the auth middleware and a browser tab carries no bearer token, so it is not
  reachable from the SPA — read `shared/api/openapi.json` instead.
- **Linting**: Biome (replaces ESLint+Prettier) — tabs, line width 100. Covers
  `client/`, `e2e/` and the root config files; accessibility rules fail the
  check, all but `noAutofocus` (dialogs focus their first field on purpose).
- **Styling**: TailwindCSS 4 (`@theme`, `@layer base` syntax), Radix UI primitives (see
  Theme below)
- **PWA**: vite-plugin-pwa — the built app precached, the API
  never (the note in `vite.config.ts`); the app registers the worker itself and moves
  an open page onto a new release at its next change of page (`client/app/release.ts`)
- **Node**: >=25.0.0

## Theme

Two hours: `afternoon` (light, the default) and `dusk`. `client/global.css` defines
the tokens on `:root` and redefines them under `:root[data-theme="dusk"]`; they are
the names every component already reads (`--card`, `--accent`, `--muted-foreground`
…), as HSL triples so `hsl(var(--x) / .5)` works by hand, and `@theme` maps them to
Tailwind colours. `shared/lib/useTheme.ts` owns the hour, the density and the page layout (boxes, or
one sheet per page — the `page-sheet` rules at the foot of `global.css`): the
storage keys, the `data-theme` /
`data-density` / `data-layout` attributes and `theme-color`; a stored value that is
not one of the offered ids reads as the default. The inline script at the top of
`index.html` stamps all three before first paint, so a stored dusk or sheet does not
flash, and repeats the keys and the dusk sky's hex — change them in both places.

- **The sky** is `SkyBackdrop` (`shared/ui/sky-backdrop.tsx`), rendered first by
  `Layout` and by the marketing page: a `position: fixed` layer at z-index −1 with the
  gradient, the sun, five drifting clouds and three hills, coloured by the `--sky-*`,
  `--cloud*` and `--hill-*` tokens. It shows only while nothing between it and the
  root paints a background or opens a stacking context, which is why `Layout`'s root
  and `.homepage-root` do neither. Never `background-attachment: fixed` on `body`:
  iOS Safari paints it black under a `backdrop-filter` overlay (the note in
  `global.css`).
- **Text on the sky** glows in the sky's colour (`--sky-halo-shadow`), because the page
  scrolls over the hills and the dusk's warm band, where no ink clears 4.5:1. `Layout`'s
  `<main>` carries `.on-sky`, which every descendant inherits; any element with a `bg-*`
  class, and every form control, turns it off for its subtree. The marketing page applies
  the shadow to its sky copy by class instead.
- **`Panel`** (`shared/ui/panel.tsx`) is the one card: `rounded-[1.625rem] bg-card
  shadow-soft`, no border, `p-6` unless `padding` says otherwise. Controls are pills,
  separators inside a list are the hairline (`border-border`), highlights are washes
  (`bg-secondary`). A wash vanishes on the bare sky, so a control there sits on the
  card surface.
- **What a control shows is in its name**: an `aria-label` that leaves out the visible words
  cannot be said aloud to it, so it repeats them or is an `sr-only` prefix instead. A box that
  scrolls sideways is `Scroller` (`shared/ui`), which the keyboard reaches while it scrolls.
- **The accent is sunlight** and marks today, the running timer and a page's primary
  action. As text it is `text-accent-ink`, never the raw accent, which is under 2:1
  on a panel by day; small text in a tone takes `--success-ink` or
  `--destructive-ink`, and big figures and fills the tone itself, but a fill with small
  text on it (a Delete button, a count) is `--destructive-ink`. No text takes the muted
  ink at part opacity: it is chosen to be just readable whole. Vacation, sick,
  holiday and other are the `tint-*` tokens.
- **Fonts**, the app's own files (`client/fonts.css`, from `@fontsource`: Latin, Greek and
  Cyrillic; any other script is the system's): M PLUS Rounded 1c
  (500 / 700 / 800) is `font-heading` and `font-mono` — the display figures and every
  column of digits, whose numerals are one width, so no `tnum`. Zen Maru Gothic
  (400 / 500 / 700) is `font-body`, everything read. Real code is `font-code`, since
  `font-mono` is not a monospace.
- Under `prefers-reduced-motion` nothing moves: the clouds stop, and every animation
  and transition jumps to its end state.

## The home page

`pages/homepage` is what a stranger reads at `/`. Every claim on it has a picture of the
app, a line to paste or a link beside it, and nothing is told that is not built. It calls
no other host but for the status file and the visitor counter. Its six pictures, each
once wide and once for a phone, are made-up people in the real app, taken by
`node scripts/home-pictures.mjs` (its head says what it needs), which also draws the card
a shared link shows, `public/social-preview.jpg`. Take them again when the pages in them
change, and keep them `.webp` and `.jpg`: the service worker stores every `.png` on each
installed copy. The commands to run your own are the README's, and change with it.

On lifepete.com the page is HTML before any script runs, for the search engines, assistants and
link previews that run none: the deploy renders the app once in Node (`pnpm build:home`,
`scripts/prerender-home.mjs`) and writes it into `index.html`, from which the browser goes on
(`hydrateRoot` in `main.tsx`). So the first render of `/` for somebody with no session must be
the same in Node: nothing on the page may read the clock, the storage or the window's size as
it renders. Every other address starts from `app.html`, the empty shell: by the list of
addresses in `firebase.json`, which a new route has to be in (`app/addresses.test.ts`), by the
service worker, and as `404.html`, which Firebase sends with a real 404. A copy somebody runs
has no home page, and there `index.html` stays the shell.

`/` sends somebody who is signed in on to the app, but an address that names a section, such as the
four pages' `/#pricing`, is read signed in too and not counted (`HomeOrDashboard`; the script
`prerender-home.mjs` writes into the page has the same rule).

Beside it are four pages, each about one thing: `/hobbies.html`, `/overtime.html`, `/freelance.html`
and `/teams.html` (`besidePages.ts`; the parts they share with the home page are `parts.tsx` and
`Frame.tsx`). `pnpm build:home` writes them as plain HTML with the app's stylesheet and no script but
the one that stamps the hour, so nothing on them may need one: no button, no state, no `CodeBlock`. The
app never imports them, only `app/prerender.tsx` does, so no copy somebody runs has them or their
pictures, and the home page links them only where `config.docsUrl` is set. Their rules go in
`HomePage.css` or in Tailwind classes, since a stylesheet of their own would be in no build that is
served. `pnpm dev` does not show them: build with `VITE_API_URL`, `VITE_DOCS_URL=/docs` and
`VITE_IMPRINT_URL=/imprint.html` set, then `pnpm exec vite preview`. A new one also goes into `LISTED` in
`scripts/gen_pages.py`, `BESIDE` in `scripts/shop_window.py`, `scripts/home-hosts.mjs`, the footer in
`Frame.tsx`, and the sentence of PRIVACY.md that names these pages (*The website*).

`node scripts/made-up-organisation.mjs` makes an organisation of eight the same way, to look
at on a copy of your own: contracts, one of which counts its own project alone, days off,
months approved and one waiting. With `--show` it leaves the owner's window and an employee's
open. Both scripts take their people from `scripts/people.mjs`. The freelance half of the
person in the home page's pictures is also written as a backup file by
`api/scripts/sample_freelancer.py`, for the sample report a visitor opens, so a change to the
clients, rates or sessions is made in both.

## The month sheet

`client/month/` is lifepete.com/month.html and /monat.html, a page beside the app with a build
of its own (`vite.month.config.ts`), in no copy somebody runs. `Frame` in `Page.tsx` is the page
around the sheet, the same for everybody: `pnpm build:month` renders it alone in Node
(`unscripted.tsx`, `scripts/prerender-month.mjs`) and writes it into both files, for readers
that run no script. Unlike the home page, the browser does not go on from it: `main.tsx` draws
the page anew, since the sheet comes from the browser's storage and its months from the clock.
So nothing in `Frame` may read the clock, the storage or the browser, and a word added to it is
in the HTML too. Until the script has drawn, `month.css` holds back what stands below the sheet
(`.unscripted`). `pnpm dev:month` shows the page without these words.

## The timer and the first screen

`useTimer` lives once, in `Layout`; calling it again would be a second clock. A page reaches
the timer with `useTimerControls` (`features/timer`), which `Layout` hands down through
`<Outlet context>`, and draws `ProjectTimerButton`: it starts a project's timer, switches to
it while another runs, in one write (`/api/projects/{id}/switch`), or stops it. A refused
write is followed by a read of what runs, shown by hand, since a polled status that has not
changed sets nothing; writes go one after another. A stop names the timer it is for
(`expected`), so that one sent late, or queued offline, never ends a timer another device has
started since (409 `TIMER_CHANGED`, said in a toast). While a start or a stop waits in the
queue, the polled status is not shown, and what runs is read once the queue was sent
(`onReplayed`). A stop refused because the session had ended is queued too, under the account it was
made in, and sent once that account signs in again; a start or a switch is not, since days later it
would open a timer that has run since then (`outlivesSession` in `shared/api/client.ts`). Until such
a stop has its answer, no other call's 401 loads the page anew: `ProtectedRoute` leads to signing in
without. A write waiting for another account is neither counted, shown nor waited behind (`isOfAccount`). A stop
keeps the project picked, and a pause is a stop that also keeps when it was (`pausedAt`, in this
browser alone), so that the sidebar offers to go on for the rest of the day; `Layout` drops a pick that is gone and picks an only project.

The home page (`pages/index`) of an account with no session is `FirstRun`: one name, three
kinds, *Start the clock*; a day job is asked its hours, country and region too, or the
projects there are, each with its play button, and under them *Log a past session*. Somebody in
no organisation is told in a line where to make one for a team. A member of an organisation without a project
reads first that an admin gives them one. The score, the brief and the week wait for finished
sessions on three days (`newcomer.ts`), since the score would grade the days before the
account existed. `e2e/first-timer.spec.ts` goes through it. For two weeks after the first session, once one is
finished, `HeardOf` asks in one line where the person heard of the product, on lifepete.com alone and not where
the browser asks not to be tracked; that it was answered or skipped is kept in this browser, never on the account.

A past session is entered by hand in `features/quick-log`: `QuickLog` on the home page, which the
command palette's *Log a past session* opens through the router's state, and `LogSessionForm` on a
day of the project page. How End follows Start's day, the night that is offered over midnight and
what is refused are pure functions in `logTimes.ts`. A start still to come is refused; an end still to
come is only said. The other fields for a time, in the edit form and the sidebar, are `LocalTimeInput`
(`shared/ui`): while it is half typed it has no time, which it reports, and nothing is written back into it.

The day's and the week's figures there, in the sidebar and in Insights are worked out from the one read of all
beats with `select` (`useFigure` in `entities/session`) and have no cache entry of their own, so they follow
every write; the local day comes from `useToday`, which renders again at midnight. The sidebar's Today, This
week and hours per project and the home page's This Week and Projects count the running session as well, up to
now and on the day it started (`useFigureUpToNow`), and move together as a minute begins; the rest keep to finished ones.

While no timer runs, the Inbox on that page asks once a minute for the timers the daemon found
worth offering (`useTimerOffers`, daemon/README.md § *The timer offer*) and shows the newest
with a button that starts it. An answered one is remembered in this browser; the API drops
those from before the last session began. `FlowThisWeek` says from which day scores read
higher while the days it draws hold both of the daemon's formulas (`scoring_version`).

## The project page

`pages/project-details` answers "where do I stand?" in its first screen
(`docs/project-page.md`). `ProjectDetails.tsx` owns the reads its panels
share — `/contract/week` for the open week, the current week (the balance is pinned to
today) and the next, the ledger, the sessions and the running timer — and the open
week, which is the URL's `?week=`, so ‹ ›, a ledger row and a time-off entry all move
one navigator; it also owns the booking dialog every "Book time off" opens and the
Holidays dialog (`ProjectHolidaysDialog`, around the project entity's `HolidaysDialog`)
the register's constants open. Under
`ProjectHeader` the main column is `Standing` ("Where you stand": the balance and its
proof, or a side project's pace, beside the open week), `WeekDays` ("Days") and
`WeekLedger` ("Earlier weeks", whose "Adjust balance" and adjustment rows open the
`AdjustmentDialog`); the rail holds `ContractRegister` (the contract with
its step chart and the month's timesheet download, `TimesheetDownload`, or the
goal), `TimeOff` on a day job (whose tally reads the vacation entitlement's year
when the contract has one), `BillingPanel` on a freelance project that is no organisation's (its client and
dated billing terms, edited through `BillingDialog`, and its billing budget; the page
reads the billing and the entry marks and hands them to it and to `WeekDays`, whose
finished sessions then carry a Billable pill), and `QuietFacts`. Last in the main column,
once there is one, are the notes assistants left (`AssistantNotesPanel`, below). The layout
queries the content column (`@container/content`), not the viewport, and the rail sits
beside the column from 860 px of it. Every figure is the API's, a ledger row's +/− too
on a week that closes (its `balance_moved`); the page's own arithmetic — the sentence,
the Sunday projection, the ledger's rows, and the +/− on a week without a close
(worked − expected, else worked − goal) — is pure functions in `entities/project/model`
(`standing.ts`, `ledger.ts`), a test per branch.

An organisation's contract may count the hours on its other projects too (docs/organisations.md,
decision 39). `organisation.reach` says so on the contract's own project: its week and days carry the
part from elsewhere, a ledger week is read through `countedHours` and `countedDays` (`worked` and
`days` are the project's own), and the reads poll while a timer runs on a project it counts
(`useCountedBeat`). On such a project `organisation.countedBy` names the contract: the page points
there (`CountedBy.tsx`) and, without a contract of its own, offers neither to add one nor to book a
day off. `useLockedDays` is every day an approved month locks, the counting contract's included, as
it counts now and as its month was approved (`countedDays`); which contract that is on a day is
`countingProject`, and that one locks no day kept back at a connect.

Tests and E2E specs find the panels by their region names, never by class.

## A month to print

`pages/month-sheet` is `/project/:projectId/month`, `/organisations/:id/record/month` and
`/visible/month`, each with `?month=`, behind the session but outside `Layout`, so the page is
the paper: a sheet per project and person, black on white in both hours, each on a page of its
own (docs/work-contracts.md § *The month, printed*). Every figure is the API's
(`entities/month-sheet`), and the clock is read in the sheet's timezone, never the reader's.
Where another project's contract counts the hours too, the footer says so (`counted_by`).
The sheet names the app in its last sentence until the box in the bar is taken off (`useMadeWith`,
one choice with the client's report). On the person's own sheet, while the account has no name, the
bar says that it goes out under their address and links to where the name is set.
The register's *Print* and the record page's lead there.

## Notes from assistants

`entities/assistant-note` reads and deletes what assistants left on projects and
sessions (docs/mcp.md); nothing in the app writes one. `AssistantNotesPanel` on the
project page shows them in full, and `SessionNotes` puts a session's under its row in
`WeekDays` and on the home page's `TodayFeed`, a line each that opens, apart from the
person's own note and under the assistant's name. The notes on the sessions shown are one
read (`useSessionNotes`), never one per session, and the panel's are a list of their own.
Those on projects the person has left, which have no page, are in Settings under the
assistants' recent changes (`NotesLeftBehind`). Each is read again on coming back to the
tab. An API older than the notes answers 404, which is none. A note is drawn as plain text and a reference is never a link, since
something the assistant read may have told it what to write (`ui/parts.tsx`).

## Requests from assistants

An assistant may ask for a past session, days off or a week's targets, and the person's
approval is what writes it (docs/mcp.md). `entities/assistant-request` reads the requests
and decides them, and `pages/assistant-request` is `/assistant-requests/:id`, the link the
assistant gives: the change as it would be written, with Approve and Decline, and nothing
to edit. The page goes by the request's own state and never by which button was pressed, so
one decided in another tab, or written in part, reads as what became of it; a kind of
change this release cannot draw has no Approve. A decision is never retried by itself, and
an approval makes every read in the app stale, since a session or a day off is in nearly
every figure. Those waiting are also first in the home page's Inbox, without a dismissal,
and in Settings above the assistants' recent changes (`WaitingRequests`). An API older than
requests answers 404 on the list, which is none.

No site may frame the app (`frame-ancestors 'none'` in `firebase.json` and in
`nginx.conf`): a hidden frame could have somebody press Approve without seeing it.

What a page may run and reach is a policy written into the page as it is built, by
`scripts/content-policy.ts`: the app's own scripts, the hash of each one written into the
page, the API, the status file and, with its token, the visitor counter. The session's token
is in localStorage, so a script that got onto a page would have the account. Both deployments
get it with the page, and the dev server's page has none: a new host works in `pnpm dev` and
is stopped in the build until it is on that list. The month sheet and the pages
`gen_pages.py` writes have no policy.

## Connecting an assistant

An assistant that signs in sends the browser to `/connect-assistant`
(`pages/connect-assistant`), the authorization endpoint the API names. The page passes its
own query string to the API untouched and shows what the API read in it: the name the
assistant gives itself, the site it comes from as large, where the browser goes next.
Nothing is approved without the click, which counts only once the page has been in front
for half a second (`useInView.ts`), two clicks send one request, and the browser then
goes to the API's `redirect_to`, if it is https or this computer, in place of the page. The
tab remembers the answer (`memory.ts`), so a reload or Back does not offer it again. A
refusal the assistant must not be told stays on the page, in the API's words. Signed out,
the address comes back whole through `returnTo.ts`, whichever door is used; an account with
no passkey that has to sign in again finds its choices as it left them.

The choices (which projects, what besides reading, how long) are `AccessChoices` in
`features/assistant-access`, the same on that page and in Settings' token form, and both
take the fresh sign-in of `useFreshSignIn` (`features/auth`). Settings → Assistants puts
signing in first and folds the token behind it. Whether the API offers it, and the address
to give out, come from `/.well-known/oauth-protected-resource/api/mcp`, read with a bare
`fetch`: an older API answers 401 there, which through the API client would end the
session. Without it the section shows the token alone. The list has both kinds.

## API keys

Settings → Integrations → API keys (`ApiKeysSection`, `features/api-keys`) makes the keys a
person's own scripts read the public API with (docs/public-api.md). The choices of projects and
of how long are the assistants' (`ProjectsChoice`, `LifetimeChoice`), and so is the fresh
sign-in. A key is shown once. An API older than keys answers 404, which is no section.
Settings → Data & API prints one call to try a key with, and no call of the app's own routes, which
no key opens.

## Connecting the browser extension

`/connect-browser` (`pages/connect-browser`) is opened by the extension in a window of its own.
The click makes a pairing code and sends the window to the extension's address with it, and
only an address listed in `extension.ts` there is answered: a store's id for the extension is
part of its address (docs/browser-extension.md, decision 4).

## Telling the person what was let into the account

`NewAccessNotice` (`widgets/new-access`) says that an assistant was connected, an API key made, a passkey
added, a sign-in linked, an email address confirmed or let sign in, or an authenticator app turned on which
this browser has not told the account of, until *It was me* or until it is revoked, removed or unlinked. `Layout` shows it on every page but the
two where the person is answering an assistant; it floats, and `<main>` leaves room under
the page for it. The six kinds are one shape (`access.ts`), and it shares its reads with
the lists in Settings (`assistantsQuery`, `apiKeysQuery`, `passkeysQuery`, `linkedSignInsQuery`,
`addressesQuery`, kept apart by account), which take what is removed out of the cache, so it leaves the notice too.

What was told is kept in localStorage per account and per kind (`told.ts` in
`features/auth`), never on the server, where somebody else signed in to the account could
dismiss it. A browser that remembers none of a kind says those of the last 14 days; one
that does says any it does not know. The id is always the server's: a passkey's is its
`created_at`, since whoever adds one chooses its credential id, and a linked sign-in, which
has none, goes by its `linked_at`, as an address does by its `proved_at` and, for having been let sign in, by its `signs_in_since` (`saidOnce` makes one line of the two). What the person makes in this browser is remembered as
the API says yes, and kept apart while the browser remembers none of the kind: `rememberOwn`
in the token and key forms, `SsoCallback` and `useProveAddress`, `rememberOwnPasskey` in
`PasskeysSection`, and `rememberSignUp` at a sign-up. Never skip "the oldest" as the one the account was made with: a stranger
may have removed it. An assistant that signs in gets its row only after the browser has
left, so it is said too, and is never matched by name. A passkey or linked sign-in survives
signing out everywhere, so the notice says to remove it first, and not to sign out at all
where it is the account's only way in. docs/account-controls.md § *The notice of a new way
in* has the reasons and what the notice cannot catch.

With nothing to say, its place may go to an offer, once for an account in a browser, to
confirm the address the account was made with (`useConfirmOffer`). It is not made over
Settings → Security, where it leads. `EmailAddressesSection` there holds the code's screen,
the same `CodeEntry` as a sign-up's, and the code asked for outlives a reload in
sessionStorage (`keptInThisTab` in `features/auth`), since reading the mail on a phone may
unload the page. The section is hidden where no mail is sent and nothing was proved.

## Signing in by email

`EmailField` on `/sign-in` is there only where `GET /api/auth/email` says so; a 404, from an
older API, reads as no (docs/account-controls.md § *Signing in by email*). The code's screen
is `EmailSignIn`, and what a right code comes to goes on there: the app, `SecondStep`, or
for an address on no account `FirstByEmail`, which is a question of its own and not a branch
of the provider's. Each step is kept in this tab (`emailSignIn.ts`, `firstSignIn.ts`), since
reading the mail may reload the page. Before the question is put, a session that another tab
began is taken up and said.

Confirming it's you with a mailed code is `useMailedConfirm`. One that waits opens by itself
after a reload only where nothing is to be removed with it. The API's "done" is passed on,
since a removal signed for so may wait a week.

## Staying signed in

A token of an hour is swapped five minutes before it ends, and one that stays signed in once a day
(`swapAt` in `authStore.ts`; a timer for all 30 days would overflow and go off at once). The box on
`/sign-in` is remembered in the tab (`stayWanted.ts`) and `begin`, where every way in ends, asks the API for
it. *This device* in Settings → Security changes it (docs/account-controls.md § *Staying signed in*).

## A first sign-in through a provider

Somebody no account knows is asked on `/sign-in` what they want (docs/account-controls.md
§ *A first sign-in through a provider*). The callback's page keeps who came in this tab
(`firstSignIn.ts`) and `pages/sign-in` draws what is next from that and the session:
`FirstSignIn`, the sign-in form with `claiming`, `ClaimSignIn`, and `NewAccountOffer` for an
account made here (`newAccount.ts`). That page alone says where to next, once, so whatever
is still to be answered goes before the page they came for. Nothing is made or linked but
by a press that says so. A question left there is dropped once somebody signs in without
saying *I already have one*.

## The authenticator app

`AuthenticatorSection` (`pages/settings`) turns it on and off, and is there only where the
API offers it (docs/account-controls.md § *The authenticator app*). The secret and the
recovery codes live in component state and nowhere else. `AppCodeField` (`features/auth`) is
the one field for its codes, a recovery code in its place included.

A sign-in through a provider that the API answers with a ticket goes on in `SecondStep`, on
the callback's page. The ticket is kept in this tab (`secondStepWaiting.ts`), since fetching
a code on a phone may unload the page. Confirming it's you (`useConfirmYou`) offers a code
where the app is on, and then no provider for a renewal, which the API would refuse. It
answers "confirmed" when the code did what was asked, so the caller asks for no passkey.

Turning it on and confirming it's you end the token in hand and answer with the next. Such
a call goes through `postForToken` (`shared/api`): the API refuses the old token before it
answers, and every other call refused meanwhile waits for the new one and goes again,
instead of signing the person out. Another open tab takes the new token up from storage as
its own is refused (`replacedToken`).

An app the person turned off stays in `told.ts` with a mark, not off the list, and the
notice that one was turned off goes by an answer from after it was turned on: another
tab's answer about the account can be a day old.

## Google Health

`GoogleHealthSection` in Settings → Integrations connects it (docs/body-data.md), and is there only
where the server offers it, one is connected or days read before are left. The dialog before Google's
page is Google's own demand, and the box for Pete in it always starts unticked. `Nights` on Insights
draws the last seven, and nothing without any (`entities/google-health`).

A service that sends the browser back to `/settings?<service>=callback` lands on Integrations
(`cameBack` in `Settings.tsx`), since the section that takes its code is drawn only there.

## Hours from another tracker

`TimeImportSection` in Settings → Data & API takes another tracker's CSV file (docs/time-import.md).
The file goes to the API to be shown and again with what was chosen, by a `fetch` of its own in
`timeImport.ts`, since the API client sends JSON. What the API still has to ask, whose rows and which
day comes first, is put before anything else, and each answer reads the file again. A file whose
sessions are all here still offers to bill what it made and nobody bills yet (`toBill`). The first
screen of a new account links there.

## Clients and billing

`pages/clients` is `/clients`, a month of what each client is owed (`docs/billing.md`):
a page bar (the heading, the month stepper and *New client*, on a card rather than bare
on the sky), the month's totals per currency (`MonthTotals`, every figure one the API
already returned in `totals`), the index to the panels beside the sentence
(`ClientsOverview`, `summary.ts`), a `ClientPanel` per client, the freelance hours billed
to no one. An overview row is a fragment link to that client's panel (`anchors.ts`), not
a `?client=` that shows one at a time: the month is read by comparing clients, so every
figure stays on the page. Each panel's header carries its actions — Edit, *Share a
report* (which opens `ReportLinksBlock`, still reading nothing until it is open), *Month as
CSV* once the month has a line, Budget, Archive, Delete — and a state is always a word on a
wash (`Chip`), never a colour alone. The sidebar offers it once there is a client or a freelance project
of one's own (`useShowClients`). Every hour and amount is the API's `/api/billing/month`; the SPA
never prices. Money is integer minor units with the API's `minor_units`
(`shared/lib/money.ts`: `formatMoney`; `parseAmount` reads the string, never
`parseFloat`, and `parseMoney` and `parseHours` are made of it). The one billing rule
run here is the flag, `entryBillable` in `entities/billing/model/resolve.ts`,
parity-tested against the Python. A write that may change a month already over goes
through `withPastConsent`, which asks in the API's words before sending again with
`rewrite_past`. `ClientDialog` and `BillableSwitch` live in their entities, since both
the Clients page and the project page open them; the query roots a session or timer
write invalidates are in `shared/api/keys.ts`, so no entity imports another.

Billing budgets (phase 1b) are read as of today with `useBillingBudgets`, under the
billing root, so every billing write, session write and timer start or stop refreshes
them; `useTimer` also refreshes the root when the polled status's `since` changes, so a
timer started from a device reaches them. Their words, and the only thing worked out
here, a running timer's crossing instant against the clock, are pure functions in
`entities/billing/model/budget.ts` (`describeBillingBudget`, `billingBudgetState`);
`BillingBudgetRow`, `BillingBudgetMeter` and `BillingBudgetDialog` live in the entity,
since the Clients page and the Billing panel both draw and edit them. The minute's tick
is `useNow` and the hours are `hoursText`, both in `shared/lib`, so an entity or a widget
can read them. The Clients nav item wears a dot only while an active budget is used up
(`widgets/sidebar/useBillingBudgetAttention.ts`). When the budgets cannot be read, each
block says "Budgets aren't available right now." and the rest renders as before.

Report links (phase 1c) let a client read its own hours with no account. Each
`ClientPanel` opens its shared reports from the header (`ReportLinksBlock`, in the billing
entity, controlled by the panel; left uncontrolled it keeps a disclosure of its own):
the client's links with what each shows in words, Copy, Revoke, and *Share
<month>* behind two checkboxes. It reads only once opened — a panel per client would
otherwise be a request per client on load — and Copy builds the URL from the SPA's own
origin, since the API returns a bare token. The reader's page is `/r#<token>`
(`pages/report`), the second route outside `ProtectedRoute` and the only one that shows
anyone's data: no `Layout`, no nav, no sign-in prompt, and one message for every way a
link fails, because the API answers one 404 for all of them. Its `<title>` is the client and
the range, never the app's name. It reads through
`getPublic`, a GET that never attaches the session, so the page cannot read differently
for its owner than for the client they sent it to.

*Month as CSV* is a file the browser writes, not one the API sends (docs/billing.md, *The
month as a file*): `clientMonthCsv` in `entities/billing/model/clientMonthFile.ts` turns the
`ClientBilling` the panel already holds into the text, so the file is what the page shows.
It prices and sums nothing: hours are the API's hundredths, written with two decimals as the
panel's table writes a line's, and money is the API's minor units with the decimal point put
into the string (`minorToInput`). The file's name (`clientMonthFilename`) says where a month
stops that had not ended when the page read it. The pieces
any such file needs are in `shared/lib`: `csvCell` and `typedCsvCell` (`csv.ts`; a cell of
text somebody typed gets an apostrophe where a spreadsheet would run it as a formula),
`fileSlug` for a typed name inside a file's name, which the timesheet's name uses too, and
`saveFile` beside `downloadFile`, for text that needs no request. The byte order mark is
written as its escape, never as the character.

## Organisations

`entities/organisation` is the SPA's half of docs/organisations.md: the hooks under
`organisationsRootKey`, `OrganisationMark` (the tile and name every list marks an
organisation's project with), `describeShareFrom`, `inviteUrl`, and
`ConnectProjectDialog`. A `Project` carries `organisation` when an organisation owns it
and a `Session` its `organisationId`. `pages/organisations` is `/organisations` (my
invitations, my organisations, the ones I left), `/organisations/:id` (the organisation:
*What Acme can see* — ending in `AboutYouLog`, the organisation's audit entries about me, worded by `describeMyAuditEvent` — and *Leave* for everyone; members, invites, requests, projects,
assignments and settings for admins; for an owner on lifepete.com, `SeatsSection`: the seats and their price after the beta, from `shared/config/price.ts` as on the home page), `/organisations/:id/record` and `/visible` (one
component over two hooks: the organisation's read, and the same read narrowed to me),
`/organisations/:id/archive` (my own rows that are its record, with a CSV) and
`/organisations/join#<token>`. A link's secret, like the filters of Insights, stands behind
the `#`, which the browser sends to nobody (`useLinkSecret`, `useUrlParam`). On the project side: the index and the picker mark an
organisation's project (the sidebar names it on hover, since a tile there cost the name
its width); the activity feed offers *Everything · Personal · Acme* (`?owner=`); the
project page's header names the organisation, its rail's `OrganisationPanel` says whose
the project is and links to what they see, or on a personal project offers *Connect to
Acme…* (`ConnectProjectDialog`, on the page rather than inside the settings drawer), and
the settings drawer disables the organisation's fields; a note shown on an
organisation's project says "Acme can read this note".
Every write that changes what is on the member's own timeline — joining, leaving, an
assignment, a connect — invalidates the project and session roots too. The Organisations
nav item wears a count of the invitations to this account and of what waits on the person's
decision (`useOrganisationAttention`), a dot on a phone, and its label says what they are. The
decisions are counted by `useWaitingDecisions` for the organisation's tabs and its card too, and
nothing is read for a role that decides nothing. An invitation itself is joined through the
link the inviter sent, since the API hands out no token. A page behind `ProtectedRoute`
opened while signed out — an invite URL, a project link — is kept (`shared/lib/returnTo.ts`)
and is where sign-in, passkey or SSO, lands.

Employment (stages 3–4): the organisation page adds Teams, pending absence requests (the
note is addressed to the decider), timesheets with the frozen figures and
approve / ask-for-changes / reopen, *Your timesheets* with a submit for ended months, the
audit-log disclosure, Contract… and Enter time… per assignment, and the record page's
Record/Compliance CSV downloads; managers (scoped to their teams) and viewers read the
record. Contract… (`ManagedContractDialog`) toggles management and, where the
organisation manages the contract, lists its terms with edit, remove and "Change
contract from…" — through `ContractTermDialog`, the same dialog the member's register
opens, so a term is validated and corrected the same way on both sides; it is offered
only while managed, since the terms are otherwise the member's own. *Which hours count*
(`WhichHoursCount`, its rules in `reachChoice.ts`) is all of the organisation's projects or this one:
all from the first day for a first contract, all from today for one taken over from the member, and
for one already managed what is stored, which only a pick changes. A pick is followed by what it does to today's
balance (`useReachBalances`), which the API works out and stores nowhere. A first contract, and the
region, opening balance, end and vacation of one, are `ContractDialog` there, on the same
`ContractFrameFields` as the member's project form, and a payout or a reset is the
`AdjustmentDialog` of the project page, whose "Adjust balance" is then not offered. "Holidays…" there is `ManagedHolidaysDialog`: the
project entity's `HolidaysDialog`, which takes its calendar and its write from whoever opens
it, over the region's calendar. A day job's "Company holidays…" (`CompanyHolidaysDialog`)
gives everybody on it whose contract is managed the same days, and sends only what was
changed. On a managed assignment the member's project page asks instead of booking
(`RequestAbsenceDialog`, the request list in `TimeOff`), the contract register names the
organisation as the terms' owner, and the rail's Organisation panel carries the project's
timesheets and submit; a decider-entered session wears "entered for you".

## Pete's nudges

`useNudgeNotifications` (`entities/coach/model`, mounted in `Layout` beside
`useTimerNotification`) polls `/api/coach/nudges` every five minutes while the tab is
visible and raises each nudge as a browser notification, once per `key`: the raised keys
are stored per account and checked under a Web Lock, so two tabs raise one nudge once,
and the notification's `tag` is the key as a backstop. A click opens the project, a late
timer Today, anything else the coach's page. Settings → Notifications has the
companion's four switches, per account in this browser and **off by default**: turning
one on is the only place the app asks for permission, and a refusal is said beside them.
The rules (`parseNudge`, `nudgeSwitchFor`, `nudgesToRaise`, `nudgeTarget`) are pure in
`nudges.ts`, mirroring the companion's poller.

## Testing

- Unit tests: `client/**/*.test.{ts,tsx}` (Vitest, jsdom). `.ts` files cover
  pure helpers in `shared/lib/`; `.tsx` files cover React components and
  hooks via `@testing-library/react`. Both globs are wired in
  `vitest.config.ts`.
- E2E tests: `e2e/` (Playwright, Chromium only, auto-starts dev server). Needs a
  running API and Mongo; `e2e/auth.setup.ts` mints and plants a session because
  every page under test is behind `ProtectedRoute`. See the repo-root CLAUDE.md
  for the exact commands. `pages.spec.ts` looks at every route and at the dialogs people use
  most (`looks.ts` has what it looks for): a route is added to its list, and a dialog worth
  keeping readable to `OPENED`.
- Mocking pattern: see `client/features/auth/components/SignInForm.test.tsx`
  for the canonical setup — vi.mock the API module and the auth store; assert on visible DOM via
  `screen.findByRole` / `findByText`. Layout.test.tsx mirrors this shape for a
  hook-heavy component.

Before adding a test, see **What to test, and what not to** in the repo-root
`CLAUDE.md` — in particular that configuration, framework behaviour, and
whatever a mock was told to return are not worth pinning.

## Linting

```bash
pnpm lint          # biome check .
pnpm lint:fix      # biome check --write .
pnpm typecheck     # tsc
```
