# Beats — Developer Guide

Personal time-tracking system: Python API + React SPA + Go daemon + Flutter companion + browser extension + VS Code extension + ESP32 wall clock.

## Repository Layout

```
shared/                       Cross-surface data (app-labels.json, brand.json, brand/ — the logo's SVGs)
scripts/                      Cross-surface codegen (gen_app_labels.py, gen_bill_sheet.py, gen_brand.py, gen_companion_fonts.py, gen_docs.py, gen_icons.py, gen_latin_dash.py, gen_privacy.py), and gen_pages.py, which the site's deploy runs
api/                          Python (FastAPI + PyMongo/MongoDB)
ui/                           React 19 SPA (Vite + TypeScript)
backoffice/                   The operator's control plane UI (its own pnpm workspace; served by the operator deployment)
daemon/                       Go ambient daemon (beatsd) — flow score + auto-timer
HomebrewFormula/              The beatsd Homebrew formula; this repo is the tap, and a release bumps it
companion/                    Flutter desktop companion (timer, coach, integrations)
browser-extension/            Chrome + Firefox extension: a timer that needs no account (its own pnpm workspace)
integrations/vscode-beats/    VS Code extension (workspace heartbeats + status bar)
integrations/grandtotal/      GrandTotal plug-in: billable sessions into its invoices; gen_pages.py zips it into the site
integrations/obsidian/        Obsidian plug-in: hours and an overtime balance in notes, no account (docs/obsidian.md)
wall-clock/                   ESP32 firmware (Arduino/C++)
terraform/                    GCP infrastructure
site/                         lifepete.com's own pages beside the app, in no other build: its documentation (site/docs)
docs/                         What is built, and why — one file per area, plus the README's images
server.json                   The MCP server's entry for the MCP Registry, not published yet (roadmaps/mcp.md)
roadmaps/                     What is not built yet: the plan behind an epic, design seeds, drafts, open work
```

`docs/` and `roadmaps/` split on whether the thing is done. A decision that
shipped, and the reasoning behind it, is documentation; a plan, a seed for work
nobody has started, a mockup of a design still being argued, or a draft awaiting
somebody's review is a roadmap, and so is the open work itself: what a plan
still owes, under its *Work* section, and a bug or follow-up that belongs to no
plan, in a file of its own.
Code comments cite `docs/`: a comment describes what the code does, and what it
does is built. A file moves from `roadmaps/` to `docs/` when its subject ships,
and the part of a roadmap that ships is deleted rather than copied across.

## Project Management

Open work is written in `roadmaps/` (decided 2026-11-04; [roadmaps/README.md](roadmaps/README.md)
says what goes there), not filed as an issue: anything found along the way goes
into the *Work* section of the plan it belongs to, or a file of its own. `docs/` and
the READMEs hold decisions and designs, never to-do lists. The
[GitHub issues](https://github.com/lanterno/beats/issues) filed before then stay
open until done, and roadmaps cite them by number. The `github-issues` skill
(`.claude/skills/github-issues/`) has the loop for both: branch `<type>/<n>-<slug>`
(`<type>/<slug>` for a roadmap step), `Fixes #n` in the PR body, no issue number in
commit subjects. Milestones group the issues, labels say the surface and what blocks
it, and `decision` marks an open question. Until 2026-10-26 the tracker was Linear,
which is why older commit subjects end in `(AHM-n)` and a few test comments cite
those ids.

The organisations epic is #353, with what it still owes as issues linked from it;
[roadmaps/organisations.md](roadmaps/organisations.md) keeps its reasoning and
[docs/organisations.md](docs/organisations.md) its decisions and model. Five
pieces that grew out of it have roadmaps of their own, because none is an
organisations feature: SSO per organisation and SCIM
([roadmaps/organisation_sso.md](roadmaps/organisation_sso.md)),
the operator's control plane ([docs/backoffice.md](docs/backoffice.md), shipped
2026-11-04 and redesigned in full by 2026-11-14 — operator routes in this API,
mounted only by a second deployment behind IAP, which also serves a UI of its
own; operational metadata, never user content; its second version, with a
marketing and sales center, is planned in
[roadmaps/backoffice.md](roadmaps/backoffice.md)), the
public status page ([docs/status-page.md](docs/status-page.md)),
several verified addresses on an account
([roadmaps/account-emails.md](roadmaps/account-emails.md), built by the plan for signing
in by email and social accounts, [roadmaps/sign-in.md](roadmaps/sign-in.md)), server push
([roadmaps/server-push.md](roadmaps/server-push.md)) and collecting the
per-seat price ([roadmaps/subscriptions.md](roadmaps/subscriptions.md)).
[roadmaps/README.md](roadmaps/README.md) indexes them.

## Quick Start

```bash
# API — requires Docker for MongoDB (testcontainers handles it automatically)
cd api && uv run --group dev pytest src/ -v

# UI
cd ui && pnpm dev          # Dev server on :8080
cd ui && pnpm test         # Vitest unit tests
cd ui && pnpm e2e          # Playwright (needs API + UI running)

# Back office (docs/backoffice.md)
cd backoffice && pnpm dev           # Dev server on :8081, proxying /api/operator to :7998
cd backoffice && pnpm e2e           # Every page in Chromium, on made-up days (no API, no database)
cd api && just run-operator-locally # The operator API on :7998 (needs .env.operator)

# API local server
cd api && just run-locally  # uvicorn on :7999

# Daemon
cd daemon && go test ./...                  # All packages
cd daemon && go run ./cmd/beatsd run        # Foreground run (after `beatsd pair`)

# Companion (Flutter)
cd companion && flutter test                # Widget + unit tests
cd companion && flutter run -d macos --dart-define-from-file=config/local.json  # Desktop dev run, against the local API

# Browser extension (docs/browser-extension.md)
cd browser-extension && pnpm dev    # Rebuilds dist/chrome on change; load it unpacked
cd browser-extension && pnpm e2e    # The built extension in Chromium (pnpm build first)

# VS Code extension
cd integrations/vscode-beats && npm test    # tsc + node --test
```

## Git Hooks (Lefthook)

Pre-commit (parallel, fast — runs only on staged files for the relevant surface):
- `ruff check` + `ruff format --check` (Python)
- `ty check src/` (Python type check)
- `biome check` (TypeScript lint + format; ui/, backoffice/ and browser-extension/ each)
- `gofmt -l` (Go formatting)
- `flutter analyze` (Dart)

Pre-push (sequential, full test suites):
- `pytest src/` (API, with testcontainers Mongo — ~40s for 3317 tests)
- `tsc` + `vitest` + `pnpm gen:types:check` (UI typecheck, unit tests, generated-API-types drift check; backoffice/ runs the same three against the operator API's schema)
- `go test ./...` + `go vet ./...` + `staticcheck ./...` (daemon)
- `flutter test` (companion)
- `tsc` + `vitest` (browser extension)
- `npm test` (VS Code extension — biome + tsc + node --test)

Install: `lefthook install` (from repo root). Source of truth is [`lefthook.yml`](lefthook.yml).

## Key Commands

| What                   | Where                         | Command                          |
|------------------------|-------------------------------|----------------------------------|
| API lint               | api/                          | `uv run --group dev ruff check`  |
| API typecheck          | api/                          | `uv run --group dev ty check`    |
| API test               | api/                          | `uv run --group dev pytest src/` |
| UI lint                | ui/                           | `pnpm lint`                      |
| UI lint fix            | ui/                           | `pnpm lint:fix`                  |
| UI typecheck           | ui/                           | `pnpm typecheck`                 |
| UI test                | ui/                           | `pnpm test`                      |
| UI E2E                 | ui/                           | `pnpm e2e`                       |
| Backoffice lint        | backoffice/                   | `pnpm lint`                      |
| Backoffice typecheck   | backoffice/                   | `pnpm typecheck`                 |
| Backoffice test        | backoffice/                   | `pnpm test`                      |
| Backoffice E2E         | backoffice/                   | `pnpm e2e`                       |
| Daemon test            | daemon/                       | `go test ./...`                  |
| Daemon format          | daemon/                       | `gofmt -w .`                     |
| Daemon vet             | daemon/                       | `go vet ./...`                   |
| Daemon staticcheck     | daemon/                       | `go run honnef.co/go/tools/cmd/staticcheck@v0.8.2 ./...` |
| Companion analyze      | companion/                    | `flutter analyze`                |
| Companion test         | companion/                    | `flutter test`                   |
| Browser extension lint | browser-extension/          | `pnpm lint`                      |
| Browser extension typecheck | browser-extension/     | `pnpm typecheck`                 |
| Browser extension test | browser-extension/           | `pnpm test`                      |
| Browser extension zips | browser-extension/           | `pnpm package`                   |
| Obsidian plug-in lint  | integrations/obsidian/        | `npm run lint`                   |
| Obsidian plug-in test  | integrations/obsidian/        | `npm test`                       |
| GrandTotal plug-in test | repo root                    | `node --test integrations/grandtotal/plugin.test.mjs` |
| VS Code extension lint | integrations/vscode-beats/    | `npm run lint`                   |
| VS Code extension test | integrations/vscode-beats/    | `npm test`                       |

## Testing Strategy

- **API integration tests** use testcontainers (auto-starts MongoDB). Just run `pytest` —
  the full suite (3317 tests) takes about 40 seconds. `src/test_organisations.py` holds
  the organisations contract, including the wall tests in the shape of 1c's: a sentinel
  planted on a personal project, a tag, a flow window and a biometric is in no byte the
  organisation can read.
  The HTTP suites are one file per router area (`src/test_api*.py`) and the domain
  and coach suites one per module under test; what they share lives in the
  helper modules api/CLAUDE.md names, which are deliberately not `test_`-prefixed.
  Set `BEATS_TEST_ENV=1` to skip testcontainers and point the suite at an
  already-running MongoDB via `DB_DSN`/`DB_NAME` (CI does this with a service
  container; locally it is the fallback when Docker is unavailable):

  ```bash
  docker run -d --name beats-test-mongo -p 27018:27017 mongo:9
  BEATS_TEST_ENV=1 DB_DSN=mongodb://localhost:27018 DB_NAME=beats_test \
    uv run --group dev pytest src/
  ```

  The suite shares one Mongo connection and one index build across the whole
  run; `clean_db` empties collections between test classes rather than dropping
  them, so indexes (including TTL indexes the app creates at startup) survive.
  Dropping and rebuilding them per class is what previously exhausted mongod's
  file descriptors and crashed the database partway through a run.
  The pytest suite covers the HTTP contract end-to-end (TestClient, real Mongo).
- **UI unit tests** are in `client/**/*.test.{ts,tsx}` (Vitest, jsdom env) — 1522 of them across 185 files. The `.ts` files cover pure helpers and stores — `shared/lib/`, the entity models and query helpers, the auth store; the `.tsx` files cover React components and hooks via `@testing-library/react`. Both globs are wired in `vitest.config.ts`.
- **E2E tests** are in `ui/e2e/` (Playwright, Chromium only) — 188 of them, run by
  `.github/workflows/e2e.yml` on a push that touches `ui/` or `api/`, outside the deploy,
  which does not wait for them. By hand they need the API on :7999 and a
  MongoDB behind it; the dev server starts itself. A `setup` project
  mints a session with `api/scripts/e2e_session.py` and plants it in
  localStorage — every page under test sits behind `ProtectedRoute` — but for
  `signing-up.spec.ts`, which signs up and in through Chromium's virtual
  authenticator, and with a code from the mail when the API sends to the catcher of
  `api/compose.yml` and `MAIL_CATCHER=http://localhost:8026` is set, and
  `email-sign-in.spec.ts`, which needs that and `EMAIL_SIGN_IN=true`, and
  `first-timer.spec.ts`, which makes accounts as the first does and skips itself with `MAIL_CATCHER`. The same script seeds a project, three tagged sessions and a week of flow windows,
  a client billed for a freelance project with two sessions this month, and a
  billing budget on each (40 h a month on the client; €200.00 in total on the
  project, which those sessions leave near its limit), because several
  assertions are about UI that only exists once there is data.
  Layout is what the suite is for that the unit tests cannot be: jsdom draws
  nothing, so a bar at no height or a panel's failure state is checked here.
  `pages.spec.ts` opens every route of the app and the dialogs people use most, at 360 px at
  dusk and at 1,440 px in the afternoon, and fails on a page that breaks a rule of axe, slides
  sideways, has no title or two, or logs an error: a new route fails there until it is listed.
  Its people come from `pages.setup.ts`, new ones on every run, made through the API's routes.

  ```bash
  docker run -d --name beats-dev-mongo -p 27019:27017 mongo:9
  cd api && DB_DSN=mongodb://localhost:27019 DB_NAME=beats_dev JWT_SECRET=<32+ bytes> \
    FORWARDED_ALLOW_IPS=127.0.0.1 uv run uvicorn --app-dir src server:app --port 7999 --no-proxy-headers &
  cd ui && DB_DSN=mongodb://localhost:27019 DB_NAME=beats_dev JWT_SECRET=<same> \
    FORWARDED_ALLOW_IPS=127.0.0.1 pnpm e2e
  ```
- **The shop window** is what a stranger meets, looked at from outside once a day by
  `.github/workflows/shop-window.yml`: `scripts/shop_window.py` (the newest release, the
  daemon in it, the advisories it must have the fixes of, www, the preview picture, the pages
  in the sitemap and the imprint, the words of the home page, the pages beside it and the month sheet without a script, and a 404 for an
  address that is none), `ui/scripts/home-hosts.mjs` (the live home page asks no host off
  its list; PRIVACY.md comes before a new one), `ui/scripts/home-speed.mjs` (how soon its first
  screen shows on a slow phone; it prints the figure and fails above four seconds) and the README's commands for a copy of one's own. By
  hand, `gh workflow run shop-window.yml -f tag=v0.9.1` must come out red.
- **The back office's pages** are opened by `backoffice/e2e/` (Playwright, in CI): every
  route on three made-up days, a quiet one, a busy one and one with the database away, at
  360 and 1,440 px. The built page is served by `operator_server` with its headers, and the
  browser's calls are answered from `days.ts`, which holds an answer for every read of the
  operator API, typed by its schema: a new route or read fails there until it has one. It
  fails on a page that slides sideways, has no title or two, logs an error, breaks a rule
  of axe or says that it could not be read on a good day (backoffice/README.md).
- **Daemon tests** live next to the code (`*_test.go` per package). The CLI's pure formatters (`formatRecentTable`, `formatStatusJSON`, etc.) are tested directly without spinning up an HTTP server; integration paths use `httptest`.
- **Companion tests** are in `companion/test/` (flutter_test) — 469 of them. Pure helpers — bundle labels, repo path shortening, brief preview, tray icons — have parity tests that mirror the equivalent Go and TypeScript tests.
  The SDK is the Homebrew install at `/opt/homebrew/share/flutter`, on
  `PATH` through `/opt/homebrew/bin`, which the lefthook gates inherit from the
  shell that runs `git`. It has to be the version `companion/.fvmrc` pins (3.50.3),
  the one CI runs and `pubspec.lock` is resolved on: `pubspec.yaml` refuses anything
  older, and a newer stable can stop the locked packages compiling, as 3.50 did to
  the tray plugin's `nativeapi` (companion/README.md § *Running*). So the cask moves
  after a commit moves `.fvmrc`, not before. `flutter doctor`
  reports the Android, Chrome and Linux-desktop toolchains as missing; that is
  expected and does not affect `analyze` or `test`, which is all the hooks run.
  Building the companion for a real target needs those installed.
- **Bundle-label parity** is structural, not tested: `shared/app-labels.json` is the
  single source and `scripts/gen_app_labels.py` renders it into the Go, TypeScript
  and Dart tables. Edit the JSON, run the script, commit the output;
  `--check` fails CI and pre-push when it is stale.
- **The product name** is structural the same way: `shared/brand.json` holds the name
  people see (LifePete), and `scripts/gen_brand.py` stamps it into the SPA's
  `shared/config/brand.ts`, the browser extension's `src/brand.ts`, the API's
  `beats/brand.py`, the companion's `lib/brand.dart`
  and the companion's native manifests and runners. Code reads those constants, never a
  literal. The AI assistant's name (Pete, what people call the coach) is a second value
  in the same file, stamped as `ASSISTANT_NAME` (`assistantName` in Dart) into the three
  code constants only; `--check` flags it written out as a word, so LifePete is no hit.
  Code, routes, collections and keys still say coach. `--check` runs in pre-push and the
  Brand workflow. Build identifiers (bundle IDs, package and binary names, `beatsd`, the
  `beats` repo and database) are not the name and stay put.
- **The privacy policy** is one text, PRIVACY.md. `uv run scripts/gen_privacy.py` renders it
  into `ui/public/privacy.html`, which lifepete.com serves at `/privacy.html` and the landing
  page links to, so pushing a change to it publishes it. `--check` runs in pre-push and the
  Brand workflow.
- **The imprint** and `sitemap.xml` are in no build but lifepete.com's: the `deploy` job of
  `ui.yml` runs `scripts/gen_pages.py` on the built site, with the name and the address from
  repository secrets, and `VITE_IMPRINT_URL` shows the links. The same script writes the articles of `site/`, whose
  figures are checked against the app's own arithmetic. The pages beside
  the home page, one a topic, are written by `pnpm build:home` (ui/CLAUDE.md, *The home page*). Never put a page of ours into
  `ui/public/`, which everybody's own copy carries. The month sheet, `ui/client/month/`, is the one such page
  with a script: `pnpm build:month` in the same job, which also writes the page's words into its HTML
  (ui/CLAUDE.md, *The month sheet*). Its holidays and the balances its tests are held to come
  from `api/scripts/dump_month_sheet.py`. `scripts/site_page.py` is the frame both
  page scripts fill. Only the standard library in `gen_pages.py`: the job has no `uv`.
- **The documentation** on lifepete.com, `/docs/`, is Markdown in `site/docs/`, rendered by
  `uv run scripts/gen_docs.py` into the HTML beside it, which is committed and which
  `gen_pages.py` copies into the built site. The MCP server's tools, resources and prompts in it
  come from `site/docs/mcp.json`, dumped from the server's code: after a change to one, run
  `(cd api && BEATS_ENV_FILE=.env.test uv run python scripts/dump_mcp.py ../site/docs/mcp.json)`
  and render again. The REST API's addresses come from `site/docs/api.json`, written the same way by
  `scripts/dump_public_api.py ../site/docs/api.json`, which refuses a change that would break a
  script (docs/public-api.md). Pre-push, the API and the Brand workflow fail on a stale copy. `VITE_DOCS_URL`
  shows the links, on lifepete.com alone. No script and no library: `scripts/site_page.py` is the
  frame, `scripts/site_markdown.py` the Markdown.
- **The logo**, the day ring, is drawn by hand in `shared/brand/` (the tile, a full-bleed
  copy for launchers that cut their own shape, a tileless 32-grid favicon with its own
  light and dark colours, and the macOS icon on Apple's 1024 grid). `scripts/gen_icons.py`
  copies and rasterizes them into `ui/public/`, `browser-extension/public/icons/` and every
  companion target: the macOS and
  iOS AppIcon sets, Android's mipmaps, the Windows `.ico` and the Flutter web shell. It
  needs `rsvg-convert` and has no `--check`, so run it after editing an SVG and commit what
  it wrote. Android's adaptive icon is drawn again by hand as vector drawables
  (`res/drawable/ic_launcher_*`), and the Linux runner sets no icon. In code, `BrandMark`
  draws the tile beside the name (`shared/ui/brand-mark.tsx`, and in the companion's
  `screens/shell.dart`), and two places draw the ring in a project's colour: the
  running-timer favicon (`useFavicon.ts`) and the menu bar icon (`tray_icon.dart`).
- **Browser extension tests** are in `browser-extension/src/**/*.test.ts` (Vitest, node env,
  Europe/Berlin): days and weeks, the local timer, bringing its history into an account, and
  `keeper.test.ts`, which runs the background whole with a storage in memory and a small
  scripted server. `e2e/` loads the built extension into Chromium: `local.spec.ts` needs
  nothing else and runs in CI, and `account.spec.ts` pairs with a real API and skips itself
  without one (browser-extension/README.md has the command). Firefox is linted
  (`pnpm lint:firefox`) but has no end-to-end test: Playwright cannot load an extension into it.
- **Obsidian plug-in tests** are in `integrations/obsidian/test/` (`node --test`): the arithmetic,
  held to `parity.json`, and the note's text. That file and `src/holidays.json` come from
  `api/scripts/dump_obsidian.py`. Obsidian itself is not in CI, so what is drawn has no test.
- **VS Code extension tests** are in `integrations/vscode-beats/src/*.test.ts` (`node --test`, no framework). The pure helpers (`buildInsightsUrl`, `formatStatusBar`) have cross-language parity assertions matching the daemon and companion equivalents.

### What to test, and what not to

A test earns its place by failing when something is **broken**. A test that
fails when something is merely **different** costs more than it returns: it has
to be edited as part of every deliberate change, and once people are used to
editing tests to make them pass, the ones that matter stop being read.

**Worth testing**

- **Logic with interesting inputs.** Week math, flow aggregation, fuzzy
  ranking, goal resolution, bundle labels. Boundaries, empty sets, DST,
  timezone conversion, the off-by-one. These are where bugs actually live, and
  they need no fixture beyond the arguments.
- **The HTTP contract.** The `test_api*.py` suites drive real routes against real Mongo:
  status codes, the error envelope, auth boundaries, what a route accepts and
  returns. A client on the other end depends on those; a refactor must not move
  them silently.
- **Bugs that happened, pinned where they broke.** The asyncio GC race that
  reaped in-flight webhook dispatches, the idempotency replay, the device-token
  path. Each is a test because the failure was real, subtle, and would look
  like nothing from the outside.
- **Rules implemented more than once.** Bundle labels and status-bar formatting
  exist in Go, TypeScript and Dart. Parity assertions in each language are what
  keep three implementations of one rule honest.
- **Contracts between layers.** That a service refuses what the domain forbids,
  that a port's implementations agree. The narrow protocols in
  `domain/ports.py` exist so this is cheap.

**Not worth testing**

- **Configuration, by restating it.** A test asserting that the CORS allowlist
  contains the origins the CORS allowlist contains proves nothing: it passes
  until someone edits the list, then fails precisely because they meant to. It
  cannot catch the real failure — *forgetting a deployment exists* — because
  that judgment happens before the edit. Config is protected by a comment
  saying who breaks when it changes (see `origins` in `src/server.py`), and by
  checking the deployment, not by a unit test that mirrors the value.
- **The framework.** Starlette's CORS middleware, FastAPI's request validation,
  Pydantic enforcing its own field types, TanStack Query caching. Upstream
  tests these. Test what *we* do with it.
- **Whatever a mock was just told to return.** `AuthModal.test.tsx` mocks
  `@simplewebauthn/browser` wholesale — correctly, since the real ceremony
  needs an authenticator — but that means those tests say nothing about the
  WebAuthn library. Know which half of a mocked test is real, and don't count
  the other half as coverage. When the mocked dependency is upgraded, read its
  signatures; the green suite is not evidence.
- **Getters, wiring, and re-exports.** That a barrel re-exports a symbol, that
  a constructor assigns its arguments, that a dataclass holds fields.
- **Private helpers, directly.** Test them through the public path that uses
  them. A test bound to a private name is a refactor tax.
- **Coverage for its own sake.** The 65% floor is a floor, not a target.
  Reaching for a number produces exactly the tests above.

**When something breaks in production, ask what would have caught it** before
adding a test. Sometimes it is a test. Sometimes it is a type, a narrower port,
a comment on the line that looked dead, or a smoke check against the running
deployment — and a test written in the shape of the bug would have caught
nothing.

## Conventions

- Size: a Python file above 1000 lines is too big; a frontend file above 5000 is
  (stated 2026-11-06). The fix is carving at an existing seam, never adding a
  layer — a test file by the router or module under test, a module by the
  section its docstring already names — and the shared fixtures of a carved
  test file go in a helper module beside `conftest.py` that is deliberately not
  `test_`-prefixed. One file stands 9% over by decision: `domain/organisations.py`,
  whose operator twins sit beside the member methods they twin, and moving them
  would cost a mixin the type checker cannot see or a fourth class in the chain.
- Python: Ruff for linting/formatting, ty for type checking, line length 100.
  Repository interfaces are `Protocol`s in `infrastructure/repositories.py`; the
  Mongo classes inherit them for a nominal check while test fakes satisfy them
  structurally. Domain services depend on the narrow ports in `domain/ports.py`
  instead, so the dependency points inward and a service that reads beats cannot
  quietly start writing them.
  The ruff select list in `api/pyproject.toml` documents what each group is for
  and, just as usefully, which groups are deliberately left out. `ty` runs with
  `error-on-warning = true` and the tree is clean, so a new diagnostic fails CI.
- TypeScript: Biome for linting/formatting, tsc strict mode, tabs, line width 100.
  Biome covers `client/`, `e2e/` and the root config files, and the VS Code
  extension has its own config. Accessibility rules are on and fail the check, all
  but `noAutofocus`: dialogs put the cursor in their first field on purpose. A site
  that follows an ARIA pattern the rules misread, such as the project picker's
  combobox, carries a `biome-ignore` saying which.
- Go: gofmt + `go vet` + `staticcheck`; tests use stdlib `testing` only (no testify).
  `main()` only turns `run(args) int` into a process exit, so the CLI dispatch is
  testable without spawning a process. Pure formatters are extracted from CLI commands so they're testable without HTTP fixtures.
- Dart: `flutter analyze` (no extra linter config); tests use `flutter_test` package.
- API auth: JWT Bearer token for all endpoints. Three ways to obtain one — beats'
  own WebAuthn passkey login, a code sent by email, or single sign-on through an OpenID
  Connect provider. Whichever it was, the token is an ordinary beats session; nothing downstream knows which
  door was used.
- Dates: API sends UTC, UI converts to local timezone on display
- API errors: every non-2xx response shares the unified envelope `{detail, code, fields?}` (see `api/src/beats/api/errors.py`), but for `/api/oauth/token` and `/revoke`, whose refusals are OAuth's own JSON. The daemon Go client, UI ApiError, and companion ApiException all parse this shape.
- Contracts: every project has a `kind` (`day_job`, `freelance`, `side_project`) and only a
  day job carries a `contract` — dated terms, the employer's holiday region, an opening
  balance, an `ended_on`. `ProjectService` refuses a contract on any other kind
  (409 `NOT_A_DAY_JOB`) and checks the region on every contract write. Two startup passes
  run in `lifespan` (`api/src/beats/infrastructure/migrations.py`), each keyed on document
  shape and so idempotent: `migrate_project_kinds` stamps `kind` on every project without
  one and derives a day job's contract from its target goal; `clear_personal_goal_on_day_jobs`
  unsets `weekly_goal` on every day job whose term in force today is time-based. The
  `holidays` package is imported in `domain/holidays.py` and nowhere else, and
  `contract_holidays` there is the one place the region's calendar meets the contract's own
  additions and removals (`company_holidays`, `holidays_not_given`); the arithmetic in
  `domain/contracts.py` takes holidays as a set of dates. Worked time is bucketed by the
  local date each beat started on, in the request timezone (`tz`, default UTC); the holiday
  region is the employer's, whatever the timezone. `GET /{id}/ledger` is the project page's
  one read for every week figure — `domain/ledger.py` assembles N weeks from one worked map,
  one absence list, one adjustment list and one holiday calendar, and `/contract/week`
  carries the four terms under its balance (`balance_opening + balance_worked -
  balance_expected_through + balance_adjusted`, equal to `balance` within 0.025, since each
  term is rounded on its own). Where an employer's contract counts the hours on all of the
  organisation's projects (below), the ledger's `worked` and `days` stay the project's own and
  `contract_worked` and `contract_days` are what the contract counts. A day job's balance
  takes dated balance adjustments (a
  signed `delta`, a `reset` to a value, a `cap` at a ceiling), one per day, each applied at
  the start of its day against the day before's close; they go with the contract. A week's
  closing balance is the Sunday close, before Monday's adjustment, read off one running
  total (`running_balance`) with today's terms and every adjustment's `applied`. The balance
  counts a day's hours only under a term that owes hours (`counts_worked`): what is worked
  under an objective or 0-hour term is not overtime. On the week a contract starts or ends
  mid-week, or such a term begins or ends, `worked` counts hours the balance does not, so the
  page's +/− is each week's `balance_moved`: the move between two closes, less the
  adjustments between, read off the same pass even for the oldest week shown. A contract
  may carry a `vacation` entitlement — days per year for a five-day week, a carry-over
  rule, and a dated opening where counting starts (nothing before it is reconstructed) —
  that `domain/vacation.py` reads one calendar year at a time; only `vacation` absences
  cost it. A contract write that leaves out `vacation` or a holiday list keeps the stored
  one (`keep_unsent_contract_fields`), and both writes refuse an opening left outside the
  contract's dates (409). The decisions are in
  [docs/work-contracts.md](docs/work-contracts.md) and
  [docs/project-page.md](docs/project-page.md).
- Money: integer minor units everywhere — in storage, on the wire and in the SPA — with
  `currency` and `minor_units` beside every amount. The minor units come from the API's
  table (`domain/currencies.py`, served at `/api/meta/currencies`), never from `Intl`, whose
  ICU data disagrees with ISO 4217 on some codes. A client has one currency, locked once
  anything is priced in it or a money billing budget is in it (409 `CURRENCY_IN_USE`). The
  arithmetic is pure, in `domain/billing.py`: `Decimal`, rounded half-up once per report
  line (hours to 0.01, the amount to a whole minor unit), every total a sum of lines, and a
  beat billed on the local day it started on in a required `tz`; a running beat is not
  billed. Billing is never a field of `Project` or `Beat` and never under a device prefix:
  clients, project billing, billable overrides and billing budgets are their own
  collections, under `/api/clients` and `/api/billing` (the comment beside
  `DEVICE_ALLOWED_PREFIXES` in `server.py`). Only a freelance project is billed (409
  `NOT_FREELANCE`), and a billed one keeps its kind (409 `PROJECT_HAS_BILLING`). A write
  that would change figures before the 1st of the current month in `tz` needs
  `rewrite_past: true`, else 409 `RETROACTIVE_CHANGE` naming the month; the SPA's
  `withPastConsent` asks in the API's words and sends again. A billing budget, one per
  client or billed project, stores only its limit: what it has spent is summed month by
  month from the same lines (`domain/billing_budgets.py`), so a total agrees with the
  invoices, and a running timer is in no figure but answered with the instants at which it
  would cross the warning and the limit. Stopping billing on a project with one needs
  `remove_billing_budget=true` (409 `PROJECT_HAS_BILLING_BUDGET`). The decisions are in
  [docs/billing.md](docs/billing.md).
- Organisations: a party that owns projects and reads the hours on them
  ([docs/organisations.md](docs/organisations.md)). One person, one account, one timeline:
  a membership (`org_members`) adds the organisation's projects a member is assigned to
  (`org_assignments`) to their own list, merged by `MongoProjectRepository` — the one
  user-scoped repository whose scope is wider than `user_id`. An organisation's project
  document carries `ORGANISATION_FIELDS` and no `user_id`; the member's assignment carries
  `PERSONAL_FIELDS` (goal, overrides, auto-start paths, and in this stage the contract),
  and a member's write to an organisation field is 409 `ORGANISATION_PROJECT`. A beat or
  absence written against such a project is stamped `organisation_id`, and the
  organisation's read (`MongoOrganisationRecords`, behind `/record` and `/visible`) asks
  for that stamp over its own project ids and nothing else — finished entries with their
  note, absences without theirs, totals, a contract's balance; no running flag. Connecting
  a project hands the document over and stamps history from the chosen day; leaving ends
  the assignments so the project is not found, and both sides keep the stamped rows.
  Once the person leaves, those rows are frozen: nobody edits them (decision 34).
  Erasing an account (`infrastructure/erasure.py`, `scripts/erase_account.py`) keeps
  those rows — and the timesheets — under a tombstone and deletes everything else.
  Employment (stages 3–4, `domain/employment.py`): the employer can manage an
  assignment's contract (member writes answer 409 `CONTRACT_MANAGED`, but for changing
  their own balance adjustments, which the employer's write never replaces: 409
  `MEMBER_ADJUSTMENT`; absences become requests a decider approves), a submitted month is approved into a stored
  `FrozenMonth` — the one stored derived working-time figure, by decision — after which
  every write dated inside it answers 409 `PERIOD_APPROVED` until a recorded reopen, and a
  contract write, which is dated inside no month, marks the approvals it moves
  (`superseded_at`, `contract_diverges_from`) rather than being refused. A managed contract
  counts its own project's hours, or with a `reach` on the assignment those on all of the
  organisation's projects (decision 39): one rule, `holder_of` in `domain/contract_reach.py`,
  says whose contract an hour counts for, on the member's pages, the record, the frozen month
  and its lock, and an hour counts for one contract at most. Contract figures carry the part from
  elsewhere (`worked_elsewhere`), project figures never do; teams
  scope the `manager` role, `viewer` reads the record only, and the audit log is readable
  by admins. Roles are owner ≥ admin ≥ manager ≥ viewer ≥ member, with the real rules on
  the role's capabilities (`administers`, `decides`, `reads_record`);
  `/api/organisations` is reachable by no device token. An organisation that is not paid for is
  read-only (`read_only_since`, decision 40; nothing sets it yet): `api/read_only.py` is the one
  gate, and a member's own hours are never behind it.
- Theme: two hours, `afternoon` (light, the default, on `:root`) and `dusk`
  (`:root[data-theme="dusk"]`), picked in Settings beside the density. `useTheme.ts` owns the
  storage keys, and a stored value that is neither hour reads as afternoon. Behind the app and
  the marketing page is the sky — `SkyBackdrop` (`ui/client/shared/ui/sky-backdrop.tsx`: gradient, sun, clouds,
  hills), a fixed layer at z-index −1, so nothing between it and the root may paint a
  background. Surfaces are `Panel` (rounded, the panel shadow, no border) and controls are
  pills. Two rounded faces: M PLUS Rounded 1c for display figures and every column of digits
  (`font-heading`, `font-mono`), Zen Maru Gothic for everything read (`font-body`); real code
  is `font-code`. Every surface carries its own copies, and none asks Google Fonts. Zen Maru's em dash is the full-width Japanese bar, so body text takes that
  character from a Latin face in front of it: on the web the `Latin Dash` `@font-face` in
  `global.css`, in the companion the `LatinDash` family that `scripts/gen_latin_dash.py` cuts
  from M PLUS Rounded 1c (rerun it and commit what it wrote to change it). A script in `ui/index.html` stamps the stored hour and density before first
  paint, so a stored dusk does not flash the afternoon; it repeats the keys and the dusk
  sky's hex, so a change to either is made in both places. The Mac companion is drawn
  in the same two hours from the same tokens, copied into `companion/lib/theme/sky.dart`;
  a colour changed in `global.css` is changed there too, and in
  `api/src/beats/coach/views/frame.css`, which an assistant's client draws with.

## Daemon CLI

`beatsd` is the Go daemon. After `beatsd pair <code>`, every read-side command (`recent`, `top`, `stats`, `status`, `doctor`, `config`, `version`) supports `--json` for shell pipelines. `--here` is shorthand for `--repo $(git rev-parse --show-toplevel)`. See [daemon/README.md](daemon/README.md) for the full command reference.

## Infrastructure

**One deployment is live: lifepete.com** on Google Cloud — API on Cloud Run
(shipped by `api/cloudbuild.yaml` + `terraform/`), SPA on Firebase Hosting (shipped
by the `deploy` job in `.github/workflows/ui.yml`). **Two origins**,
`lifepete.com` and `api.lifepete.com`, joined by CORS.

Nothing you run locally resembles it, and that is the trap: the entries in
`origins` (`api/src/server.py`) that keep lifepete.com working read as dead
config from inside the repo. They are not: removing them breaks the site in a
browser with every test still green. The same goes for the Firebase `deploy`
job and `ui/firebase.json`, and for `FORWARDED_ALLOW_IPS` in `terraform/cloudrun.tf`:
it names Cloud Run's front end as the one proxy whose `X-Forwarded-For` the API
believes, and the rate limits key on the visitor's address only because of it (a
Cloudflare proxy on `api.lifepete.com` would be a second hop to name). A change that
touches origins, hosts, proxies, auth cookies, or the deploy pipeline has to be
considered against that topology.

An assistant that signs in is told the API's own address, `API_ORIGIN`, which
`terraform/cloudrun.tf` sets from `api_domain` (docs/mcp.md, *Where it is offered*).
Without it the API would name the web app's origin, and every client would refuse it, on
lifepete.com and nowhere else.

A second deployment, `beats-operator`, runs the same image with the
`operator_server:app` command behind Cloud Run's own IAP, at
`backoffice.lifepete.com`: the operator's control plane
([docs/backoffice.md](docs/backoffice.md)) — operational
metadata, never user content, and never `JWT_SECRET`. It has been on since
2026-11-08 (`operator_enabled`, set in the tfvars secret; terraform/README.md
has the hand-made prerequisites). Its job runner, `beats-operator-jobs`, drains the
queued irreversible work on a Cloud Scheduler tick.

Anything else LifePete talks to — another identity provider, a service of
your own — connects through single sign-on or an integration.
`api/compose.yml` is what local development uses.

### Self-hosted

`compose.selfhost.yml` is for anyone running LifePete themselves
([docs/self-hosting.md](docs/self-hosting.md)): Mongo and the API on an internal network,
plus an nginx that serves the built SPA and proxies `/api`, on **one** published port, 6008.
Its two images are built and pushed to GitHub's registry by a `v*` tag
(`.github/workflows/release-images.yml`), and the release carries the file as `compose.yml`
beside `selfhost/setup.sh`, which writes the `.env` with the secrets. So a `v*` tag releases
the server too, and what is on `main` reaches nobody's own copy before one. `just build` adds
`compose.build.yml` and builds them from the checkout; the root `justfile` wraps the rest
(`pull`, `up-detached`, `down`, `health`, `logs`, `backup`, `restore`). `JWT_SECRET`,
`BEATS_DB_PASSWORD`, `BEATS_RP_ID` and `BEATS_ORIGIN` are required, and the API reads the same
`.env`, except `FORWARDED_ALLOW_IPS`, which the file sets to nginx's fixed address on its
pinned network, and `API_ORIGIN`, which it sets to `BEATS_ORIGIN`. The API refuses to start
with the `JWT_SECRET` of `api/.env.example` anywhere but at `localhost`. nginx also
proxies `/.well-known/oauth-*`, where an assistant that signs in starts. The SPA and
the API share one origin, so it needs no CORS entry: `ui/Dockerfile` builds with
`VITE_API_URL=""` and fails the build if the bundle still names `localhost:7999`. That build
opens `/` on signing in, not on the home page.

### Single sign-on (OpenID Connect)

A second, optional door beside beats' own passkey login: any provider that speaks
OpenID Connect (Google, Microsoft, Keycloak, Authentik, …). Off unless
`OIDC_PROVIDERS` names one; `api/.env.example` shows the shape. Each deployment sets
its own `OIDC_REDIRECT_URI` — the web app's `/auth/callback` — and may give each
provider a `redirect_uri` of its own, `/auth/callback/<id>`, which is registered with it.

The flow is the authorization code flow with PKCE and a nonce. The API keeps each
sign-in's state, nonce and verifier in `sso_flows` (TTL ten minutes, taken once); the
provider sends the browser to the web app, which checks the state is one this tab
started (sessionStorage) and posts the code to `POST /api/auth/sso/complete`. Doing
the exchange through the web app keeps the provider's redirect on the web app's
origin, whichever origin the API is on.

Somebody no account knows gets no session and no account but a question: make one, or
link this to the one they have ([docs/account-controls.md](docs/account-controls.md)
§ A first sign-in through a provider).

- `src/beats/auth/oidc.py` — discovery, the code exchange, and every ID-token check
  (asymmetric signature, `iss`, `aud`/`azp`, `exp`, `iat`, nonce).
- `src/beats/auth/microsoft.py` — Microsoft, whose issuer is a template filled in with the
  directory each token names.
- `src/beats/auth/github.py` — GitHub, which gives no ID token and is asked who it is
  instead. Not the commit integration (`domain/github.py`), which has an app of its own.
- `src/beats/auth/sso_accounts.py` — whose an identity is, an account made for it, linking it. Identities are keyed on
  issuer + subject, at most one per provider per account. A provider creates
  accounts only with `allow_signup`; nothing is ever matched by email.
- `src/beats/api/routers/sso.py` — the public endpoints; linking and unlinking live in
  `account.py`, behind a session. A link must finish in the session that started it.
- `src/beats/api/routers/sso_sign_ups.py` — the answers to that question.
- `src/beats/test_sso.py`, `TestSSOAPI` and `src/test_api_sso_sign_ups.py` — against `src/fake_idp.py`, a scripted
  provider with real RS256 keys; so is `src/beats/test_microsoft_sign_in.py`, and
  `src/beats/test_github_sign_in.py` is against `src/fake_github.py`.

### Google Cloud — lifepete.com

Split across two origins: the SPA on Firebase Hosting at `lifepete.com`, the API
on Cloud Run at `api.lifepete.com`. Both are listed in `origins` in
`api/src/server.py`, and the SPA is built with
`VITE_API_URL=https://api.lifepete.com`.

The two halves ship independently: the SPA on every push to `main` that touches
`ui/**` (the `deploy` job in `.github/workflows/ui.yml`, needing the
`FIREBASE_SERVICE_ACCOUNT`, `IMPRINT_NAME` and `IMPRINT_ADDRESS` secrets), the API via Cloud Build. They can therefore
skew — an old SPA against a newer API is a real state to reason about when
changing anything both ends share.

- **Deploy**: Terraform owns all Cloud Run config. Cloud Build builds the image and runs
  `terraform apply`, one build at a time: a mutex in the state bucket (`beats/deploy.lock`,
  `api/scripts/deploy_lock.sh`) covers both the apply and a check that the live commit does
  not already contain this one. A build superseded that way succeeds without deploying, so
  re-running an old build is no rollback: revert on `main` instead. A stuck lock is broken
  by the next build after 40 minutes, or by hand with
  `gcloud storage rm gs://beats-476914-terraform-state/beats/deploy.lock`; terraform/README.md
  has the detail, and what to do when a killed apply also left Terraform's state lock.
- **State**: GCS backend (`beats-476914-terraform-state`), shared by local and CI.
- **Secrets**: `terraform.tfvars` stored in Secret Manager (`beats-terraform-tfvars`) for CI.
- **Integrations**: Google Calendar and GitHub use per-user OAuth (system-wide client ID/secret, per-user tokens in MongoDB).

## API Routes

| Prefix | Purpose |
|--------|---------|
| `/api/projects` | Projects CRUD (with `kind` and `contract`), timer start/stop and `/{id}/switch` (whatever runs is stopped and this one started at the same instant, `time`), git activity; `/{id}/total/` (hours per local month in `tz`, a running timer up to now); `/{id}/ledger` (any kind: N weeks newest first, the goal and hours per week, and on a day job the adjusted expectation, each week's closing balance and today's with its terms); on a day job `/{id}/contract` (replace), `/{id}/contract/week` (the week, and today's balance with the terms that make it; hours its contract counts on other projects in them, and named), `/{id}/holidays`, `/{id}/absences`, `/{id}/adjustments` (POST, DELETE: balance adjustments), `/{id}/vacation` (one year of the vacation entitlement, in days), `/{id}/timesheet.csv?month=` (a month, a row per finished day, as CSV), `/{id}/month-sheet?month=` (the same as JSON with each day's first start, last end and breaks, to print) |
| `/api/beats` | Sessions CRUD; the list takes a `project_id` and a `date_filter`, a day in `tz` (default UTC), or a `week_of`, its Monday |
| `/api/timer` | Timer status |
| `/api/clients` | Clients you bill: CRUD, archive and unarchive; one currency each and dated default rates (`rate_minor`, minor units an hour). `PUT` takes `tz` and `rewrite_past`. `/{id}/links` (GET, POST, DELETE `/{id}/links/{link_id}`): the report links a client reads its own hours through. No device token |
| `/api/billing` | `/projects` (every billed project; PUT, DELETE `/{id}`: a freelance project's client and dated billing terms; the DELETE takes `tz`, `rewrite_past` and `remove_billing_budget`), `/entries` (every override; PUT, DELETE `/{beat_id}`: one entry marked billable or not), `/month?month=&tz=` (each client's lines, entries and amount, totals per currency, and freelance hours billed to no one), `/budgets?tz=` (every billing budget read as of today: spent, left, state, projection and a running timer's crossing instants; PUT, DELETE `/budgets/clients/{id}`, `/budgets/projects/{id}`: one limit per client or billed project, in hours or money, monthly or in total). No device token |
| `/api/analytics` | Heatmap (a year, or the week of `week_of`), rhythm, gaps, tags |
| `/api/intelligence` | Digests, score, patterns, suggestions, focus scores (a day, or a week), inbox |
| `/api/plans` | Weekly plans (structured per-project hour targets) |
| `/api/webhooks` | Webhook CRUD; a webhook is sent to the public internet alone, checked at registration (422 `WEBHOOK_ADDRESS_NOT_PUBLIC`, `WEBHOOK_HOST_UNKNOWN`, `WEBHOOK_URL_INVALID`) and at each delivery, unless `WEBHOOKS_TO_PRIVATE_ADDRESSES` (docs/webhooks.md) |
| `/api/coach` | Brief generation and feedback (`PUT /brief/{date}/feedback`, which recent briefs' context reads), `/nudges` (what Pete would say now — a goal slipping or met, a day job's balance far over or owed by Sunday, a timer running late — by rules over the project page's figures, never a model; a paired device polls it), streaming chat, usage, memory |
| `/api/biometrics` | Daily health data: what Google Health gave, read again as the list is asked for (at most every half hour), and what a client sends; none does |
| `/api/google-health` | Google Health (docs/body-data.md), on a server with a Google client for it: `/status`, `/auth-url` (`assistant_reads`, whether Pete may have the figures, travels in the signed state), `/connect` (409 `GOOGLE_HEALTH_NOTHING_GRANTED`, `GOOGLE_HEALTH_NOT_LINKED`, 502 `GOOGLE_HEALTH_UNREACHABLE`), `PUT /assistant`, `DELETE ?figures=keep\|delete`, which has no default. No device token and no MCP token |
| `/api/calendar` | Google Calendar OAuth + events |
| `/api/github` | GitHub OAuth + status |
| `/api/fitbit`, `/api/oura` | `/status` and `/disconnect`, for whoever connected one before. Neither can be connected any more: `/connect`, and Fitbit's `/auth-url`, answer 410 `FITBIT_CLOSED`, `OURA_TOKENS_ENDED` (roadmaps/biometric-sync.md) |
| `/api/signals` | Daemon-emitted flow windows, the distractions among them and the timers it offered |
| `/api/device` | Wall clock status, favorites, weekly bars, heartbeat, pairing (`/pair/code` takes a sign-in from the last ten minutes, else 403 `REAUTH_REQUIRED`; `/pair/exchange` is public and spends the code) |
| `/api/export` | CSV/JSON export and import |
| `/api/time-import` | Hours from another tracker's CSV file (docs/time-import.md): `POST /preview` says what is in it and writes nothing, `POST` writes it as chosen. Both take the file, which is kept nowhere, and `tz`. 422 `NOT_A_TIME_EXPORT` says why a file can't be read. Safe to repeat. No device token and no MCP token |
| `/api/account` | User account management (me, `/name` (what the person is called; empty takes it away), refresh, `/stay-signed-in` (until 30 days without a visit in place of an hour, or no longer; after a recent sign-in), credentials — including `/credentials/start` and `/verify`, the ceremony that puts another passkey on a signed-in account — logout, `/sign-out-everywhere` (every sign-in, and every assistant token and API key unless `keep_assistants`), linking SSO identities (`/sso/claim` for the one somebody came with before they signed in), `/reauth/options` and `/verify` (a passkey renewing the session's sign-in without signing out) and `/reauth/provider/{id}` (a linked identity's provider doing the same where no authenticator app is on, finished at `/api/auth/sso/complete`) and `/reauth/code` (a code from that app) and `/reauth/email` with `/verify` (a code sent to an address that signs in, for what a provider may do), `/second-factor` (the authenticator app: `/start` and `/turn-on`, after a recent sign-in; `/recovery-codes`, `/turn-off` and `/keep`, for a code; a way in turns it off or keeps it through `/ways-in`; 409 `NO_SECOND_FACTOR`, `SECOND_FACTOR_ON`, `SECOND_FACTOR_NOT_OFFERED`, `SECOND_FACTOR_LATER`), `/ways-in` (a passkey, a linked identity or an address's say removed or kept, signed for with a passkey's answer in the same call; an older one removes it at once, any other in seven days, which begin only once a proved address was mailed; 409 `ONLY_WAY_IN`, `MAIL_FAILED`), `/addresses` (`/code` and `/prove` add or confirm an email address with a code, `/main`, `/remove`; `/code` with `to_sign_in` and `/sign-in` let one open the account, and `/claim` the one somebody came with before they signed in; each takes a recent sign-in and is mailed to the proved ones; 409 `MAIL_OFF` where no mail is sent, `ADDRESS_OPENS_ACCOUNT` for removing one that signs in), and `/mcp-tokens`: the outside assistants that reach `/api/mcp`, those with a token made here and those that signed in (`connected_by`, `client_domain`), listed and revoked alike, each for every project or for the ones in `project_ids` (422 `MCP_TOKEN_PROJECT_NOT_FOUND` for one the person cannot open), to read and, with `write:timer`, `write:notes` or `write:time` in `scopes`, to run the timer, leave notes or ask for changes to the person's hours too; and `/api-keys`, the same for the keys a person's own scripts read `/api/v1` with (GET, POST, DELETE `/{id}`; ten, 409 `API_KEY_LIMIT`); and `/assistant-changes`, the latest 50 changes assistants made or had approved, kept 90 days and shown to the person alone. Making a token or a key, letting an assistant in, adding a passkey and linking an identity take a sign-in from the last ten minutes, as pairing a device does, else 403 `REAUTH_REQUIRED`) |
| `/api/oauth` | An assistant signing in to `/api/mcp` (docs/mcp.md, *Signing in*). `POST /authorization/check`, `/approve` and `/decline` take the person's session and the query string the assistant sent the browser to `/connect-assistant` with, and answer who asks and where the browser goes next; nothing is registered, a client being the document at its `client_id`. **Public**, as whole paths: `POST /token` (a code or a refresh token for the next pair) and `/revoke`, forms in and OAuth's own JSON out, not the envelope. 404 `OAUTH_NOT_SERVED` where the API's address is plain http and not this computer's. No device token and no MCP token |
| `/.well-known/oauth-protected-resource` (also with `/api/mcp` after it), `/.well-known/oauth-authorization-server` | **Public.** Where an assistant finds how to sign in, as the 401 of `/api/mcp` tells it. The web app reads the first, to know whether signing in is offered |
| `/api/mcp` | **The MCP server** (docs/mcp.md): Pete's tools, which only read, for assistants outside LifePete (claude.ai, Claude Desktop, Claude Code), over Streamable HTTP, stateless, `?tz=` for the person's days. Each answer is text and the same figures as data, and the session lists are paged by cursor. Beside the tools are resources (the week, a project's ledger, a day job's month as CSV, which the ledger tool's answer links to), views a client can draw the week, today and a ledger with (`coach/views/`, checked in Chromium by `ui/e2e/assistant-views.spec.ts`) and prompts (a weekly review, a stand-up, a contract check, a month end, starting work on a project). Takes an assistant's token and nothing else, pasted (`lpm_`) or given when it signed in (`lpa_`), and such a token reaches nothing else; its 401 carries the `WWW-Authenticate` that starts a sign-in. A token limited to some projects reads those alone and is not offered the score, patterns, nudges or focus. `get_focus_now`, whether now is a bad moment to interrupt, is not Pete's, and neither are two more reads: `get_billing` (what each client owes for a month) and `get_billing_budgets` (what is left of each billing budget); a limited token is told a client's own budget only when every project billed to that client was given. A token with `write:timer` is also offered `start_timer`, `switch_timer` and `stop_timer`, for when the person asks, through the app's own path (`api/timer_actions.py`), and one with `write:notes` `leave_note`, a note on a project or a session that later assistants and Pete read back with `get_notes`. One with `write:time` is offered `log_session`, `mark_day_off` and `set_plan_targets`, which write nothing: each makes a request the person approves at `/api/assistant-requests`, and answers with the link. Pete has none of these seven. 120 calls a minute per token and 300 per account; a web page's `Origin` outside `origins` is 403 `ORIGIN_FORBIDDEN`. POST only |
| `/api/v1` | **The public API** (docs/public-api.md): what a person's own scripts read with a key (`lpk_`) made in Settings, `GET` only: `/projects`, `/sessions`, `/timer`, `/week`, `/plan`, `/billing`, `/billing/sessions` (each session of a billed project, whether billable and at what rate), `/billing/budgets` and, of one project, `/projects/{id}/weeks`, `/vacation`, `/days-off` and `/timesheet.csv`. Models of its own (`api/public_models.py`), over the figures the app and the assistants are given: add to them, and never take away, rename or retype without the year's notice that was promised. Takes a key and nothing else (403 `API_KEY_REQUIRED`), and a key reaches nothing else (403 `API_KEY_PATH_FORBIDDEN`). `?tz=`, else the timezone kept with the key. 60 calls a minute per key, 180 per account |
| `/api/assistant-notes` | The notes outside assistants left on the person's projects and sessions, for the person to read and delete; nothing here writes one. `GET` newest first, `limit` 100 at most and `before` the last answer's `next_before`: all of them, or with `project_id` (its sessions' included), `beat_id` (repeated, 100 at most) or `out_of_reach=true` (those on projects the person can no longer open); `DELETE /{id}`. No device token and no MCP token, and no organisation's route shows one |
| `/api/assistant-requests` | What outside assistants ask the person to approve (a past session, days off, a week's plan); nothing here makes one. `GET` those waiting, newest first; `GET /{id}` one, in whatever state, with the sessions it overlaps; `POST /{id}/approve` writes it through the app's own services and passes on their refusals (409 `PERIOD_APPROVED`, `CONTRACT_MANAGED` and the like, the request waiting on), `POST /{id}/decline` writes nothing. 409 `ASSISTANT_REQUEST_DECIDED` the second time, `ASSISTANT_REQUEST_EXPIRED` after 24 hours, `ASSISTANT_REQUEST_PARTLY_WRITTEN` when a range of days off failed midway; gone two days after it lapses. No device token and no MCP token, so no assistant approves its own |
| `/api/heard-of` | `POST` one place off a fixed list, where the person heard of the product: adds one to that week's count and stores nothing with the account (PRIVACY.md). Three a day. No device token and no MCP token |
| `/api/auth` | WebAuthn registration + login (public) |
| `/api/auth/email` | **Public.** Signing in by a code sent to an address, where mail is sent and `EMAIL_SIGN_IN` is on (docs/account-controls.md § Signing in by email): `GET` says whether it is, `/start` mails a code and looks nobody up, `/verify` ends in a session, in the authenticator app's ticket, in 409 `ADDRESS_NO_SIGN_IN`, or for an address on no account in a question (`first_time`), answered with its ticket at `/create` or `/api/account/addresses/claim`. 409 `EMAIL_SIGN_IN_OFF` while it is off |
| `/api/auth/sso` | Single sign-on: the providers offered, start and complete a sign-in (public). For an account with an authenticator app it ends in a ticket and no session (`second_factor`; 409 `SECOND_FACTOR_REQUIRED` unless `can_second_factor`). For somebody no account knows it ends in a question (`first_time`; 409 `SSO_ASKS_FIRST` unless `can_ask`), answered with its ticket at `/create` (the account, and a session), after `/create/code` (a code mailed to the address it is to have) where the provider's own isn't enough, or at `/api/account/sso/claim` |
| `/api/auth/second-factor` | **Public.** That ticket and a code from the app, or a recovery code, for a session; `/turn-off`, with the ticket alone, for somebody who has none: at once or in seven days (docs/account-controls.md § The authenticator app) |
| `/api/operator` | **Mounted only by `operator_server`, never by this app** (docs/backoffice.md): the control plane's reads (attention, live `/health`, `/releases`, the `/deploy-freeze` and the `/queue` of rows behind it, accounts by exact email in a POST body, one account's `/coach` spend a day and `/audit` of what was done to it, organisations with their detail-less audit, abuse, `/growth` (who came and who stayed, no group under five), the marketing `/plan` out of its private bucket, capacity, the operator audit and job queue, `/controls`, the read-only `/access` allowlist, the public `/status` read back and the `/erasure-requests` log), `POST /commands/{name}/preview` (what an act would change, writing nothing) and `POST /commands/{name}`, the one path a mutation takes. Behind IAP; operational metadata, never user content |
| `/api/organisations` | Organisations (docs/organisations.md): my memberships and invitations; create; `/join` (GET to preview, POST to take, the token in `X-Invite-Token` rather than the path); per organisation its settings, `/close` (notice, then `DELETE /{id}` hands members their projects back), `/members` (five roles: owner ≥ admin ≥ manager ≥ viewer ≥ member), `/leave`, `/invites`, `/requests`, `/projects` with `/members/{uid}` assignments and `/{pid}/merge`, `/connect`, `/record` (readers; a manager their teams), `/visible`(+`.csv`), `/record/sheets` and `/visible/sheets` (the month to print, a sheet per project and person), `/archive`(+`.csv`). Employment (stages 3–4): `/teams`, `…/members/{uid}/contract` (the employer's, `managed`, and `reach`: whether it counts the hours on all of the organisation's projects, and from when), `/projects/{pid}/company-holidays` (GET, PUT: one year's for everybody on a day job whose contract is managed), `…/adjustments`, `…/entries` (admin-entered time, `entered_by`), `/absence-requests`(+`/{rid}/decision`), `/timesheets` (submit; `/{tid}/figures`, what an approval would freeze, stored nowhere; `/{tid}/decision` approves and freezes the month, locking its days — 409 PERIOD_APPROVED everywhere after; `/{tid}/reopen` with a reason), `/audit` (admins), `/audit/me` (any member, former ones too: the entries about them), `/record.csv`, `/compliance.csv`. No device token |
| `/api/reports` | **Public.** `GET` with the link's token in `X-Report-Token`, never in the path (Cloud Run logs every URL for 30 days): one client's billable work over a report link's frozen range, to a reader with no account. Rate-limited, `no-store`, `noindex`; one 404 for every way a token fails. No device token |
| `/api/meta` | Static reference data: holiday regions for the contract picker, one region's holidays for a year, and the currencies a client may be billed in, with their minor units (cacheable, still behind auth) |
