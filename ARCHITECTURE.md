# Beats Architecture

Beats is a personal time tracking system with four components: a **Python API**, a **React web UI**, an **ESP32 wall clock**, and **Terraform infrastructure**. This document covers how they fit together and the key design decisions behind each.

---

## System Overview

```
┌─────────────┐     HTTP/REST     ┌─────────────┐    PyMongo     ┌──────────┐
│   React UI  │ ◄──────────────► │  FastAPI     │ ◄────────────► │ MongoDB  │
│  (Vite/TS)  │   localhost:8080  │  (Python)    │                │ (Cloud)  │
└─────────────┘                   └──────┬───────┘                └──────────┘
                                         │
                                         │ HTTP polling
                                         │
                                  ┌──────┴───────┐
                                  │  ESP32 Wall  │
                                  │    Clock     │
                                  └──────────────┘
```

The API is the single source of truth. The UI and wall clock are both clients that read and write through it. There is no direct communication between the UI and the wall clock.

---

## API (`/api`)

**Stack:** Python 3.15, FastAPI, PyMongo (async MongoDB), Pydantic v2, uvicorn

### Layered Architecture

```
api/src/
├── server.py                    # FastAPI app, middleware, lifespan
├── conftest.py                  # Pytest config (testcontainers)
├── test_api.py                  # Integration tests
└── beats/
    ├── settings.py              # Pydantic Settings (env-based config)
    ├── domain/
    │   ├── models.py            # Beat, Project (kind, Contract), Absence, WeeklyPlan, Webhook, …
    │   ├── services.py          # BeatService, ProjectService, TimerService, ContractService
    │   ├── contracts.py         # Work-contract arithmetic: term in force, expected hours, balance, closing balances
    │   ├── ledger.py            # Pure assembly of a project's weeks for the ledger route
    │   ├── holidays.py          # The only importer of the `holidays` package: calendars, regions
    │   ├── analytics.py         # AnalyticsService (heatmap, rhythm, gaps)
    │   ├── intelligence/        # Score, digests, patterns, planning, focus, health
    │   ├── ports.py             # The narrow persistence protocols the domain asks for
    │   ├── flow.py              # Pure aggregation over the daemon's flow windows, for the coach
    │   ├── calendar.py          # Google Calendar OAuth + events
    │   ├── github.py            # GitHub OAuth + commit correlation
    │   ├── fitbit.py            # Fitbit OAuth + biometric sync
    │   ├── oura.py              # Oura PAT + biometric sync
    │   └── utils.py             # Timezone normalization
    ├── coach/                   # AI coach: chat, gateway, context, tools, memory
    ├── infrastructure/
    │   ├── database.py          # PyMongo async client singleton (connect/disconnect)
    │   ├── migrations.py        # Startup passes: `kind` on every project (a day job's
    │   │                        # contract too), then the personal goal cleared under it
    │   └── repositories.py      # Abstract repos + Mongo implementations
    ├── auth/
    │   ├── session.py           # JWT session management
    │   ├── storage.py           # WebAuthn credential storage
    │   ├── device_access.py     # Cached device-revocation verdicts
    │   ├── oidc.py              # OpenID Connect: discovery, code exchange, ID-token checks
    │   └── sso_accounts.py      # A provider's identity → a beats account (whose it is, made, linked)
    └── api/
        ├── dependencies.py      # FastAPI Depends() wiring
        ├── schemas.py           # Request/response Pydantic models
        └── routers/
            ├── projects.py      # CRUD, timer start/stop, stats, contract and its week, ledger, timesheet, holidays
            ├── absences.py      # Absences under /api/projects/{id}
            ├── beats.py         # Session CRUD, filtering
            ├── timer.py         # Timer status
            ├── analytics.py     # Heatmap, rhythm, tags
            ├── intelligence.py  # Digests, score, patterns, focus, inbox
            ├── planning.py      # Weekly plans
            ├── coach.py         # Brief generation, streaming chat, usage
            ├── signals.py       # Daemon flow windows and summaries
            ├── biometrics.py    # Daily health data
            ├── webhooks.py      # Webhook CRUD + dispatch
            ├── export.py        # JSON backup/restore, CSV export
            ├── device.py        # Wall clock status + favorites + pairing
            ├── meta.py          # Holiday-region list
            ├── account.py       # me, refresh, credentials, logout
            ├── auth.py          # WebAuthn registration/login
            ├── email_sign_in.py # Signing in by a code sent to an address
            ├── sso.py           # SSO providers, start + complete a sign-in
            └── sso_sign_ups.py  # Somebody no account knows: make one, or link it to theirs
```

`calendar.py`, `github.py`, `fitbit.py` and `oura.py` each have a router of the
same name, omitted above; they follow one shape — OAuth (or a PAT) in, cached
data out.

### Domain Layer

Pure business logic with no framework dependencies.

- **Beat** — A single time tracking session with start/end timestamps, project reference, optional note and tags. Computed properties: `duration` (timedelta), `day` (date).
- **Project** — A named time category with a `kind` (day job, freelance, side project), optional weekly goal (target or cap), color, and archive flag. A day job may carry a **Contract**: dated terms (full-time, part-time as a percentage of a basis, custom hours, or objective), the employer's holiday region, an opening balance and an `ended_on`. On a week a time-based term governs, the contract is the goal.
- **Absence** — One day off (vacation, sick or other; whole or half) on a day-job project. Reduces what the contract expects of that day.
- **WeeklyPlan** — Per-project hour targets for one week.
- **Webhook** — A registered URL to receive `timer.start` / `timer.stop` events.

Services orchestrate domain logic: `TimerService` enforces single-active-timer, `AnalyticsService` computes heatmaps and daily rhythm distributions, `ContractService` reads a day job's week and running balance against its contract, holidays and absences, and any project's ledger: its last N weeks, newest first, with the goal, the expectation and the balance at each week's close, assembled by the pure `domain/ledger.py`; and a day job's monthly timesheet, a row per finished day with its balance, assembled by the pure `domain/timesheet.py` and sent as CSV.

### Infrastructure Layer

- **Database** — Singleton async MongoDB connection via PyMongo's async client. Connected during FastAPI lifespan startup, disconnected on shutdown. Accepts `dsn` and `db_name` parameters for test override.
- **Repositories** — `Protocol`s (`BeatRepository`, `ProjectRepository`, …) with
  MongoDB implementations that inherit them for a nominal check, while test fakes
  satisfy them structurally. All async. `MongoStore` holds the CRUD shared by most
  of them, including ObjectId serialization. Domain services depend on the narrower
  ports in `domain/ports.py` instead, so the dependency points inward.

### Dependency Injection

FastAPI's `Depends()` wires everything together in `dependencies.py`:

```
Database.get_db() → MongoXxxRepository(collection) → XxxService(repo) → Router handler
```

Type aliases like `BeatServiceDep = Annotated[BeatService, Depends(get_beat_service)]` keep router signatures clean.

### Authentication

All requests (except public paths) require a JWT Bearer token from a sign-in (a passkey, a code by email or single sign-on), checked by middleware in `server.py`. The MCP server, `/api/mcp`, takes an outside assistant's token instead, pasted from Settings or given when the assistant signed in ([docs/mcp.md](docs/mcp.md)).

### Webhook Dispatch

When a timer starts or stops, `dispatch_webhook_event()` fires HTTP POSTs to all registered webhook URLs matching the event type. Uses `httpx.AsyncClient` with `asyncio.gather` for parallel delivery. Fire-and-forget with error logging.

---

## Web UI (`/ui`)

**Stack:** React 19, TypeScript, Vite, TanStack React Query, React Router, Tailwind CSS v4, Radix UI

### Feature-Sliced Design (FSD)

```
ui/client/
├── app/            # App shell, routing, providers
├── pages/          # Route-level components
│   ├── homepage/   # Marketing page, on the sky
│   ├── index/      # Dashboard (timer, feed, project list)
│   ├── projects-index/ # Every project with its week
│   ├── project-details/ # The standing, the days, the ledger; contract, time off
│   ├── plan/       # Weekly plan (planned hours per project)
│   ├── insights/   # Heatmap, rhythm, monthly retro, year review
│   ├── coach/      # Coach chat and memory
│   ├── settings/   # The hour and density, integrations, webhooks
│   └── not-found/
├── widgets/        # Complex composed UI (sidebar)
├── features/       # Cross-cutting features
│   ├── timer/      # Timer controls, hooks
│   └── auth/       # WebAuthn login
├── entities/       # Domain data layers
│   ├── session/    # Beat/session API, queries, types
│   ├── project/    # Project API, queries, types
│   ├── absence/    # Days off on a day-job contract
│   ├── planning/   # Weekly plans (planned hours per project)
│   ├── intelligence/ # Digests, score, patterns, focus, inbox
│   ├── coach/      # Chat + brief
│   ├── calendar/   # Google Calendar connection
│   └── github/     # GitHub connection
└── shared/         # Reusable utilities
    ├── api/        # HTTP client (fetch wrapper)
    ├── lib/        # formatDuration, parseUtcIso, etc.
    ├── config/     # Constants
    ├── session/    # Session port: the token and account scope lower layers read
    └── ui/         # Panel, SkyBackdrop, Button, Dialog, etc.
```

Each entity follows a `model/api/ui` structure. Data fetching uses TanStack Query with query key factories (e.g., `sessionKeys.all`, `sessionKeys.heatmap(year)`).

### Project Page

A project's page opens on the **standing**: for a day job, the balance as of today with the three figures that make it (brought forward, worked since the contract began, expected through yesterday) and what Sunday will bring; for a side project or freelance work, the pace against the goal. Beside it sits the open week — Expected, Worked, Remaining — and below come that week's days and the earlier weeks, newest first down to the opening balance, with a rule row wherever the terms changed. A rail holds the contract register (the terms and a step chart of hours per week, or the goal and its overrides), time off with the booking dialog, and a few quiet facts. Every week figure comes from two routes, `GET /api/projects/{id}/contract/week` and `GET /api/projects/{id}/ledger`; the page adds the sentence, the Sunday projection and the ledger's rows with their +/− (the move between two closes), as pure functions in `entities/project/model` (`standing.ts`, `ledger.ts`).

### Theming

Two hours, picked in Settings: **Afternoon** (light, the default) and **Dusk** (dark). The tokens are CSS custom properties on `:root`, redefined under `:root[data-theme="dusk"]`, so every page follows the hour without rules of its own. Behind the app is a painted sky — `SkyBackdrop`, a viewport-fixed layer with a gradient, the sun, drifting clouds and three hills — and the content sits on `Panel`s: rounded, shadowed, no border. Two rounded typefaces, M PLUS Rounded 1c for the figures and Zen Maru Gothic for the text; one accent, sunlight, for today, the running timer and the primary action.

Three density levels (`comfortable`, `compact`, `spacious`); compact and spacious set the root font size to 14 and 18 px. Both choices are stored in localStorage, and a script in `index.html` applies them before first paint, so a stored dusk does not flash the afternoon.

### Insights Pages

- **Contribution Heatmap** — 52-week GitHub-style grid, filterable by project and tag
- **Daily Rhythm Chart** — 48 half-hour slots showing when you work
- **Weekly Card** — Shareable visual summary with copy-to-clipboard
- **Monthly Retrospective** (`/insights/month/:yearMonth`) — Stats, project breakdown, tag cloud
- **Year in Review** (`/insights/year/:year`) — Typographic poster with monthly chart, project rankings, work hours distribution

---

## Wall Clock (`/wall-clock`)

**Stack:** ESP32, Arduino/C++ (PlatformIO), HTTP client, WS2812B LEDs + e-ink display

A physical desk device with a button, status LED, and 7-segment energy meter. Communicates with the API:

- **Button press** → `POST /api/projects/{id}/start` or `POST /api/projects/stop` (toggle)
- **Status polling** → `GET /api/device/status` returns timer state, project color, daily progress, an accent color
- **Favorites** → `GET /api/device/favorites` for multi-project switching (double-press cycles)
- **Heartbeat** → `POST /api/device/heartbeat` reports battery, WiFi RSSI, uptime

The status LED shows the active project's color. The energy meter fills up based on daily hours tracked. It and the pulse animation use a fixed accent (ember): the firmware sends no theme, and `THEME_ACCENTS` in `api/src/beats/api/routers/device.py` still names the five retired themes, not the web UI's two hours.

---

## Testing

### Test Pyramid

```
Unit tests (beats/test_domain.py)     — Pure model/service logic, no DB
Integration tests (test_api.py)       — Full HTTP endpoint tests via TestClient
```

### Testcontainers (Local Integration Tests)

Integration tests use [Testcontainers](https://testcontainers.com/) to spin up a real MongoDB instance automatically. No manual setup required — just `uv run pytest`.

**How it works:**

1. `conftest.py::pytest_configure` starts a `MongoDbContainer("mongo:9")` on a random port
2. Sets `DB_DSN` and `DB_NAME` environment variables before any test module is imported
3. Pydantic Settings picks up the container's connection string (env vars override `.env.test`)
4. A session-scoped `test_client` fixture creates `TestClient(app)` inside a `with` block, triggering the FastAPI lifespan which connects PyMongo's async client to the container
5. A class-scoped `clean_db` autouse fixture empties every collection (`delete_many`) between test classes, keeping the indexes, including the TTL indexes the app builds at startup (using sync pymongo to avoid event loop conflicts with the async client)
6. After all tests, the container is automatically stopped and removed

**Two test modes:**

| Mode | Command | Database |
|------|---------|----------|
| Local (testcontainers) | `uv run pytest src/ -v` | Auto-managed container |
| Docker Compose | `docker compose --profile test up` | `db_test` service |

When `BEATS_TEST_ENV=1` (set by the compose test profile), testcontainers is skipped and tests use the compose-provided MongoDB.

**Key files:**

- `api/src/conftest.py` — Container lifecycle hooks + fixtures
- `api/src/test_api.py` — 299 integration tests, one class per router
- `api/src/beats/test_domain.py` — 277 unit tests (models, validation, analytics)

Counts drift; `api/CLAUDE.md` carries the current per-file
breakdown, and `pytest` is the authority over both.
- `api/.env.test` — Fallback test config (overridden by testcontainers env vars)

### Prerequisites

- **Docker** must be running (testcontainers uses the Docker daemon)
- First run pulls the `mongo:9` image (~200MB), subsequent runs use cache
- The tests need no cloud database and no Docker Compose. Running the API on your computer
  needs a MongoDB: [README.md](README.md#getting-started) has the lines

---

## Infrastructure (`/terraform`)

Terraform configuration for cloud deployment (GCP Cloud Run, MongoDB Atlas, etc.).

---

## Configuration

The API uses Pydantic Settings (`api/src/beats/settings.py`), each value overridable by an
environment variable of the same name:

| Variable | Default | Purpose |
|----------|---------|---------|
| `DB_DSN` | `mongodb://localhost:27017` | MongoDB connection string |
| `DB_NAME` | `beats` | Database name |
| `JWT_SECRET` | none: required | JWT signing key. At least 32 bytes, or the API refuses to start (`openssl rand -base64 48`) |
| `FORWARDED_ALLOW_IPS` | none: required | The proxies whose `X-Forwarded-For` is believed, as IP addresses and CIDR networks; never `*`. The rate limits key on the right-most entry none of them wrote. Cloud Run: `169.254.0.0/16` (terraform); self-hosted: nginx's fixed address (`compose.selfhost.yml`); local: `127.0.0.1` |
| `WEBAUTHN_RP_ID` | `localhost` | WebAuthn relying party ID; every passkey is bound to it |
| `WEBAUTHN_RP_NAME` | the product name (`beats/brand.py`) | The name in the passkey prompt; display only |
| `WEBAUTHN_ORIGIN` | `http://localhost:8080` | WebAuthn origin, which is the web app's address |
| `API_ORIGIN` | empty: the web app's origin | The address this API answers on, which an assistant that signs in is told ([docs/mcp.md](docs/mcp.md)). Needed where the API is on another origin than the web app: lifepete.com (terraform) and a local run (`http://localhost:7999`) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | empty: Calendar off | Google Calendar's OAuth app |
| `GOOGLE_REDIRECT_URI` | `http://localhost:8080/settings?calendar=callback` | Registered with that app |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | empty: GitHub off | GitHub's OAuth app |
| `GITHUB_REDIRECT_URI` | `http://localhost:8080/settings?github=callback` | Registered with that app |
| `FITBIT_CLIENT_ID`, `FITBIT_CLIENT_SECRET` | empty: Fitbit off | Fitbit's OAuth app |
| `FITBIT_REDIRECT_URI` | `http://localhost:8080/settings?fitbit=callback` | Registered with that app |
| `OIDC_PROVIDERS` | empty: no single sign-on | The OpenID Connect providers, as JSON (shape in `api/.env.example`) |
| `OIDC_REDIRECT_URI` | empty, and required once a provider is set | The web app's `/auth/callback`; https, except localhost. Each provider may name one of its own, `/auth/callback/<id>` |
| `ANTHROPIC_API_KEY` | empty: the coach answers 503 `COACH_NOT_CONFIGURED` | The coach's Anthropic key |
| `COACH_MODEL` | `claude-sonnet-5-5` | The model the coach talks with |
| `COACH_MONTHLY_BUDGET_USD` | `10.0` | What one account's coach may spend a month before it answers 429 |
| `WEBHOOKS_TO_PRIVATE_ADDRESSES` | `false`: the public internet alone | Whether a webhook may be sent to this machine or its network, for a self-hosted instance whose webhooks go to the machines beside it ([docs/webhooks.md](docs/webhooks.md)) |

Which env file they load is named, not guessed: `BEATS_ENV_FILE`, a path under `api/`
(default `.env`), which `conftest.py` points at the committed `.env.test` before anything
imports the settings. `BEATS_TEST_ENV=1` is the suite's own switch, not the settings': it
skips testcontainers and uses the `DB_DSN` and `DB_NAME` already set.
