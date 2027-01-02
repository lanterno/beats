<p align="center">
  <img src="shared/brand/mark.svg" width="96" alt="LifePete logo — the day ring">
</p>

<h1 align="center">LifePete</h1>

<p align="center">
  <strong>Know where your hours went, and whether you are owed any.</strong><br>
  A time tracking app for everyone: hobbies, side projects, studying or your full-time job.
</p>

<p align="center">
  <a href="https://lifepete.com"><img src="https://img.shields.io/badge/use%20it-lifepete.com-f5b301" alt="Use it at lifepete.com"></a>
  <a href="https://github.com/lanterno/beats/releases/latest"><img src="https://img.shields.io/github/v/release/lanterno/beats?label=release" alt="Latest release"></a>
  <a href="https://github.com/lanterno/beats/actions/workflows/api.yml"><img src="https://github.com/lanterno/beats/actions/workflows/api.yml/badge.svg" alt="API checks"></a>
  <a href="https://github.com/lanterno/beats/actions/workflows/ui.yml"><img src="https://github.com/lanterno/beats/actions/workflows/ui.yml/badge.svg" alt="Web app checks"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/lanterno/beats" alt="MIT licence"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/web-app-dusk.webp">
    <img src="docs/images/web-app.webp" alt="A day job's page in LifePete's web app: a running timer, 14.8 hours over the contract, this week's hours day by day with New Year's Day taken out, and the vacation and public holidays to come" width="820">
  </picture>
</p>

LifePete (the codebase is called **Beats**) gives you one place for the hours you
put in. Start a timer with one click in the browser, or from the terminal. At the
end of the week you know where the time went, whether the day job's hours add up,
and when you do your best work.

## Two ways to use it

- **Hosted, at [lifepete.com](https://lifepete.com).** Sign in with a passkey,
  a code by email, Google or GitHub and start a timer; there is nothing to install or run. The
  daemon pairs with your account from Settings, and so do the browser extension and the Mac
  and phone apps, which you build from source for now. The VS Code extension talks to the
  daemon and needs no pairing. lifepete.com runs this repository's `main`, and using it is
  what keeps the project going.
- **Self-hosted.** Everything lifepete.com runs is here, under MIT, and [runs on a machine of
  yours](#run-your-own).

## Run your own

With Docker, on amd64 or arm64:

```bash
mkdir lifepete && cd lifepete
curl -fLO https://github.com/lanterno/beats/releases/latest/download/compose.yml
curl -fLO https://github.com/lanterno/beats/releases/latest/download/setup.sh
sh setup.sh
docker compose up -d
```

Then open <http://localhost:6008> and create your account. That is for the computer it runs
on. People sign in with passkeys, which need https and a host name anywhere else, never an
IP address: `sh setup.sh https://time.example.com`, with a proxy such as Caddy in front.
MongoDB 9 needs a processor with AVX, or ARMv8.2-A on arm64, so a Raspberry Pi 4 can't run
it. [docs/self-hosting.md](docs/self-hosting.md) has the recipe, updates and backups.

## Highlights

- **One-click timers, weekly goals.** Per-project targets and caps, a ring for today,
  and a week that tells you what the rest of it needs.
- **Day-job contracts.** Hours as a percentage of full time, your region's public
  holidays, absences, and a running overtime balance you can trust.
- **Flow Score.** A local daemon measures how focused a session is, from the app in front,
  how often you switch, idle time and, on a Mac or Windows, how much you type and move the
  mouse. The app, the idle time, the switches and the scores are what it sends, once a
  minute, and with the editor extension also the folder's path, the git branch and the
  language; never which keys, a window's title or what you type.
  [PRIVACY.md](PRIVACY.md) has it all.
- **Distraction shield.** The daemon gives you a nudge when a music, video, chat or
  social app stays in front while a timer runs.
- **Pete, an AI coach.** A morning brief and a chat that know your week and your flow, from the assistant the product is named for.
- **Body data, on your own server.** Sleep, HRV and resting heart rate from Google Health
  (a Fitbit, a Pixel Watch), with a Google client of your own
  ([docs/body-data.md](docs/body-data.md)). lifepete.com does not offer it yet.
- **Insights.** Contribution heatmap, daily rhythm, streaks, tags derived from flow
  signals, monthly retrospectives and a year in review.
- **Painted, not plain.** Two hours, afternoon and dusk: a sky over green hills
  behind every screen, in three densities.
- **Yours to keep.** Sign-in with no password to lose, a JSON backup of your projects,
  sessions, contracts and billing that you can import again, your sessions as CSV, webhooks,
  and a page that shows what the daemon sent and deletes it.

## Everywhere you work

| Surface | What it does |
|---------|--------------|
| **Web app** ([`ui/`](ui/)) | The full experience: projects, contracts, insights, Pete (the coach), settings. Installable as a PWA, with an offline timer. |
| **Desktop app** ([`companion/`](companion/)) | A native Mac window and menu bar item: the timer, flow, Pete (the coach) and body. Quick start, start the last project, stop and add to the note from any app, on keys you choose; a focus mode; and logging time you forgot. Also builds for iOS and Android. Built from source for now. |
| **Daemon** ([`daemon/`](daemon/)) | `beatsd`, which runs in the background on macOS, Windows and Linux to compute the Flow Score, plus a CLI to query it from the terminal. |
| **Browser extension** ([`browser-extension/`](browser-extension/)) | A timer in the toolbar of Chrome or Firefox that needs no account: time stays in the browser until you connect one. In [Chrome's store](https://chromewebstore.google.com/detail/time-tracker-for-work-hou/pbhpjmjpeigafngofialnidghmpjfkki) and [Firefox's](https://addons.mozilla.org/firefox/addon/lifepete/). |
| **VS Code** ([`integrations/vscode-beats/`](integrations/vscode-beats/)) | Tags flow windows with your repo, branch and language, and shows the live flow score in the status bar. |
| **GrandTotal** ([`integrations/grandtotal/`](integrations/grandtotal/)) | A plug-in that brings billable hours into the invoices of GrandTotal on the Mac. |
| **Wall clock** ([`wall-clock/`](wall-clock/)) | An ESP32 with LEDs and an e-ink display that shows the day's progress on the wall. |

## How it fits together

```
                            ┌─────────────┐
                            │  FastAPI    │ ◄────► MongoDB
                            │  (Python)   │
                            └──────┬──────┘
            ┌──────────────────────┼──────────────────────┐
            │             ┌────────┼────────┐             │
     ┌──────┴──────┐ ┌────┴────┐ ┌─┴──────┐ ┌─────────┐ ┌─┴────────┐
     │  React UI   │ │ Flutter │ │ beatsd │ │ VS Code │ │  ESP32   │
     │  (Vite/TS)  │ │  app    │ │ daemon │ │  ext    │ │  clock   │
     └─────────────┘ └─────────┘ └───┬────┘ └────┬────┘ └──────────┘
                                     │           │
                                     └─heartbeat─┘
```

| Component | Stack |
|-----------|-------|
| **API** | Python 3.15, FastAPI, PyMongo (async MongoDB), Pydantic v2 |
| **UI** | React 19, TypeScript, Vite, TanStack Query, Tailwind CSS v4 |
| **Daemon** | Go, macOS/Windows/Linux signal collection, Flow Score engine |
| **Companion** | Flutter (macOS, iOS, Android, Linux, Windows) |
| **Browser extension** | TypeScript, React, Vite (Manifest V3, Chrome and Firefox) |
| **VS Code extension** | TypeScript |
| **Wall clock** | ESP32 firmware (Arduino/C++), WS2812B LEDs and an e-ink display |
| **Infrastructure** | Docker Compose for self-hosting; Cloud Run and Firebase Hosting on Google Cloud (Terraform) |

## Getting started

```bash
# API: needs uv, just and Docker
cd api && uv run --group dev pytest src/ -v       # the tests start a MongoDB of their own
cd api && cp .env.example .env                    # settings for a run on your computer
cd api && docker compose --profile dev up -d db   # MongoDB on :27017
cd api && just run-locally                        # uvicorn on :7999

# Web app
cd ui && pnpm install && pnpm dev                 # Vite dev server on :8080

# Desktop app
cd companion && flutter run -d macos --dart-define-from-file=config/local.json
```

A [devcontainer](.devcontainer/devcontainer.json) is included for VS Code and GitHub
Codespaces, with what the API, the web app and the daemon need. The desktop app needs
Flutter besides.

### The daemon

[HomebrewFormula/README.md](HomebrewFormula/README.md) installs it.

```bash
beatsd pair <code>            # pair it with your account at lifepete.com
beatsd pair <code> --server https://beats.example.com    # or on your own server
beatsd run --dry-run          # see what it would send
beatsd run

beatsd status                 # paired? running? API reachable? the last hour's flow
beatsd recent --here          # the last hour of flow in this repo
beatsd top --here --json      # top repos, languages and apps, ready for jq
beatsd open --here            # open Insights filtered to this repo
```

Every read-side command takes `--json`, and `--here` stands for the current git repo.
[daemon/README.md](daemon/README.md) has the full reference.

## Repository layout

```
api/                          Python API (FastAPI + MongoDB)
ui/                           React SPA (Vite + TypeScript)
companion/                    Flutter desktop and mobile app
daemon/                       Go daemon: signal collection + Flow Score
HomebrewFormula/              Homebrew tap for beatsd (this repo is the tap)
browser-extension/            Chrome and Firefox extension: a timer that needs no account
integrations/vscode-beats/    VS Code extension
integrations/grandtotal/      GrandTotal plug-in
integrations/obsidian/        Obsidian plug-in
wall-clock/                   ESP32 firmware
shared/                       Data shared across surfaces: app labels, brand name, logo
scripts/                      Codegen that stamps shared/ into each surface
compose.selfhost.yml          Self-hosted stack (Mongo + API + SPA on one port); selfhost/ has its setup script
justfile                      Stack verbs (build, up, health, logs, backup) and the test sweep
terraform/                    Google Cloud infrastructure (lifepete.com)
docs/                         Design notes
```

## Testing and code quality

```bash
cd api && uv run --group dev pytest src/          # unit + HTTP contract, against real MongoDB
cd ui && pnpm test                                # Vitest
cd ui && pnpm e2e                                 # Playwright (needs the API running)
cd daemon && go test ./...
cd companion && flutter analyze && flutter test
cd browser-extension && pnpm test
cd integrations/vscode-beats && npm test
```

[Lefthook](lefthook.yml) runs linters and type checks on every commit (Ruff, ty, Biome,
gofmt, `flutter analyze`) and the full test suites on every push. GitHub Actions runs
the same checks on every pull request.

## Deployment

**Self-hosted.** The commands are [near the top](#run-your-own), and
[docs/self-hosting.md](docs/self-hosting.md) has the rest: a host name, settings, updates
and backups.

**lifepete.com** runs on Google Cloud: the API on Cloud Run, built by Cloud Build with
Terraform owning its config, and the SPA on Firebase Hosting, shipped from
`.github/workflows/ui.yml`. That splits the SPA and API across two origins joined by
CORS, which nothing local resembles. Read Infrastructure in [CLAUDE.md](CLAUDE.md)
before removing anything that looks like dead config.

## Design notes

These documents hold the decisions and designs behind what is built. What is not
built yet — the plan behind an epic, drafts awaiting review, and the open work
itself: bugs, follow-ups, what each plan still owes — is in [roadmaps/](roadmaps/).
The [GitHub issues](https://github.com/lanterno/beats/issues) filed before
2026-11-04 stay open there until they are done.

| Document | What it covers |
|----------|----------------|
| [Work Contracts](docs/work-contracts.md) | Day-job contracts: percentage of full time, regional holidays, absences, the overtime balance |
| [Project Page](docs/project-page.md) | The project page built around where you stand, the week ledger behind it, and the afternoon and dusk theme |
| [Obsidian plug-in](docs/obsidian.md) | Hours and an overtime balance in notes, without an account: the decisions and how it is published |
| [Billing](docs/billing.md) | Clients a freelancer bills: rates and billable marks, the month's figures, billing budgets and the report links a client reads |
| [Organisations](docs/organisations.md) | One account, one timeline, many employers: the four rules, the decisions, the data model, employment and scale |
| [Pricing](docs/pricing.md) | What an organisation pays, decided against the vendors' own pages |
| [MCP server](https://lifepete.com/docs/connect-an-assistant.html) | Your figures for an assistant you already use: how to connect one, [every tool](https://lifepete.com/docs/mcp.html), and [the decisions behind it](docs/mcp.md) |
| [REST API](https://lifepete.com/docs/api.html) | Your figures for a script of your own: how to make a key, every address, and [the decisions behind it](docs/public-api.md) |
| [Data handling](DATA.md) | Every field stored, where, and how to get it back out |
| [Privacy](PRIVACY.md) | What LifePete does with your data, in plain English |
| [Architecture](ARCHITECTURE.md) | How the API, the web app and the wall clock are put together |
| [Companion](companion/README.md) | The Flutter companion: what it does on a Mac and a phone, its architecture, pairing and the API |
| [Daemon](daemon/README.md) | `beatsd`: the flow score, the auto-timer, and its CLI |
| [Homebrew formula](HomebrewFormula/README.md) | This repo as the `beatsd` tap, and how a release reaches `brew upgrade` |

## Community

- **Questions and ideas** go to [Discussions](https://github.com/lanterno/beats/discussions),
  **bugs** to [issues](https://github.com/lanterno/beats/issues/new/choose), and
  **vulnerabilities**, privately, as [SECURITY.md](SECURITY.md) says.
- **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md) covers where to start, the hooks
  and how commits are split. Everyone is expected to follow the
  [code of conduct](CODE_OF_CONDUCT.md).
- **Help with your lifepete.com account:** [SUPPORT.md](.github/SUPPORT.md).
- **Supporting the project:** use [lifepete.com](https://lifepete.com), or sponsor it on
  [GitHub Sponsors](https://github.com/sponsors/lanterno) or [Ko-fi](https://ko-fi.com/lanterno).

## License

MIT. See [LICENSE](LICENSE).
