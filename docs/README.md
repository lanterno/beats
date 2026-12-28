# Docs

What is **built**, and why. One file per area, each holding the decisions
behind it, the data model, the HTTP contract and the rules the UI keeps.
[roadmaps/](../roadmaps/) is the other half — what is not built yet.

These are the files code comments cite, by path: a comment describes what the
code does, so it points here. Moving or renaming one means updating those
citations, which is why the files are flat and named for their subject rather
than filed into folders.

Open work is not here. A bug, a follow-up or a question to decide is written
in [roadmaps/](../roadmaps/), or is one of the
[GitHub issues](https://github.com/lanterno/beats/issues) filed before
2026-11-04; a "Remaining" or "Follow-ups" section in one of these files is a
mistake to fix, not a section to maintain.

| File | What it covers |
|------|----------------|
| [work-contracts.md](work-contracts.md) | Day-job contracts: dated terms, regional holidays, absences, the vacation entitlement, the overtime balance and the monthly timesheet |
| [project-page.md](project-page.md) | The project page, the week ledger behind it, and the afternoon and dusk theme |
| [billing.md](billing.md) | Clients a freelancer bills: rates, billable marks, the month's figures, billing budgets, and the report links a client reads with no account |
| [organisations.md](organisations.md) | One account, one timeline, many employers: the four rules, the decisions, the data model, employment and scale |
| [pete.md](pete.md) | Pete, the AI assistant and mascot: the name, the voice, the drawings and their moods, and the nudges he raises on each device |
| [mcp.md](mcp.md) | The MCP server: Pete's tools for assistants outside LifePete (claude.ai, Claude Desktop, Claude Code), how each is connected, by signing in or with a token, the wall around it, what it reads, billing included, and what it may change when the person says so: the timer, the notes it leaves for the next assistant, and the past sessions, days off and plans the person approves in the app |
| [public-api.md](public-api.md) | The API a person's own scripts read with a key: what the key opens, the routes, how it is held that none of them goes without a year's notice, and why the recipes for status bars and dashboards are as they are |
| [pricing.md](pricing.md) | What an organisation pays, and the market it was priced against |
| [status-page.md](status-page.md) | Telling customers what is happening: a public page and a banner off one file, which still work when the API is down, written from the back office |
| [time-import.md](time-import.md) | Hours brought along from Clockify, Harvest, Toggl Track or another tracker, out of the CSV file it exports: what is asked, what is guessed, and why it can be repeated |
| [browser-extension.md](browser-extension.md) | The timer for Chrome and Firefox that needs no account: what stays in the browser, what connecting one changes, how the time from before is brought in, and what it asks the browser for |
| [obsidian.md](obsidian.md) | The Obsidian plug-in: hours and an overtime balance in plain notes, without an account, and how it is published |
| [companion-offline.md](companion-offline.md) | The companion's offline queue: what is queued, in what order, and what a replay may and may not do |
| [account-controls.md](account-controls.md) | Suspension, sign-out everywhere, the day last seen and per-account limits: what the API enforces about an account itself, and what each client does with a refusal; and the web app's notice of a new way into an account |
| [body-data.md](body-data.md) | Sleep, HRV and resting heart rate from Google Health: what is read and when, the separate yes for Pete, why not Oura, and setting it up on your own server |
| [self-hosting.md](self-hosting.md) | Running your own: what it needs, starting it, a host name with https, settings, updates, backups, and moving from a copy built before v0.11.0 |
| [webhooks.md](webhooks.md) | What a webhook is told, and where it may be sent: the public internet alone, checked when it is registered and at each delivery, unless a self-hosted instance allows private addresses |
| [backoffice.md](backoffice.md) | The operator's control plane: the line (operational metadata, never user content), the two composition roots, the commands and their runner, the job queue, the switches and global limits, the deploy freeze, IAP, the deployment, and every page — Today, the queue, the palette, review before acting, live health, releases, limits and abuse with the network signal, the marketing plan, the erasure request log, runbooks — with the rollback postponed and the records it does not keep |
| [backoffice-mock/](backoffice-mock/) | The back office's design as the owner reviewed it: a picture and the source of every screen, readable without Claude |
| [images/](images/) | The README's screenshot, and the social preview with the command that renders it |

Documents outside this folder, because they are read by people who are not
working in it: [DATA.md](../DATA.md), [PRIVACY.md](../PRIVACY.md),
[ARCHITECTURE.md](../ARCHITECTURE.md), and a README per surface.
