# Back office

The operator's control plane UI ([docs/backoffice.md](../docs/backoffice.md)):
today, the plan and its results, people, organisations, releases, capacity,
limits, jobs, privacy and the audit — operational metadata, never user content. Served by the operator
deployment itself (`operator_server.py` mounts the build), behind Google Cloud
IAP, so the browser has one origin and the credential is IAP's cookie.

It wears the app's look (the sky, the panels, the two hours; tokens in
`client/tokens.css`), with a "Back office" mark on every page so an operator is
never unsure which surface they are on, and a label above every page saying
*which* deployment it is — the hostname is the only source for that, since one
image serves local and production alike (`shared/lib/where.ts`).

## Running

```bash
pnpm install
pnpm dev             # Vite on :8081, proxying /api/operator to :7998
cd ../api && just run-operator-locally   # the operator API (needs .env.operator;
                                         # copy api/.env.operator.example)
```

Both ports are overridable, for a second checkout on the same machine:

```bash
BACKOFFICE_PORT=8085 BACKOFFICE_OPERATOR_API=http://localhost:7995 pnpm dev
```

The port is strict rather than stepping to the next free one, and
`OPERATOR_ORIGIN` in `api/.env.operator` has to name whichever port you chose:
the operator API refuses a write whose `Origin` is not its own, so a dev
server that quietly moved reads every page and cannot run a command.

```bash
pnpm test            # Vitest (node env — the pages are tables over API figures)
pnpm e2e             # every page in a real Chromium, built and served by
                     #   operator_server; needs no API and no database
                     #   (once: pnpm exec playwright install chromium)
pnpm lint            # biome check .
pnpm typecheck       # tsc
pnpm build           # → ../api/src/beats/operator/static (gitignored; Cloud
                     #   Build runs this before the API image build)
pnpm gen:types:check # regenerate client/shared/api/* from the operator API's
                     #   schema and fail on drift (pre-push and CI do this)
```

`e2e/` opens every route of `app/App.tsx` on three made-up days (`e2e/days.ts`:
a quiet one, a busy one, and one with the database away) at the width of a
small phone and of a desk, and fails on a page that slides sideways, that has
no title or two, that logs an error to the console, that axe finds a fault in,
its contrasts at dusk and in the afternoon included, or that says it could not
be read on a day when everything can. `acts.spec.ts` presses what the pages
offer: an act from its review, a lookup. A new route fails it
until it is listed there, and a new read of the API until each day answers it.
The page is served with the headers it has in production and drawn in its own
typefaces, which come with the build; whatever it asks another host for fails. In CI it
is the last step of the Backoffice workflow, which no deploy waits for.

## Layout

Feature-Sliced like `ui/`, as far as this app needs layers:

```
client/
├── app/App.tsx        the shell: the grouped sidebar, the mark, the
│                      deployment label, the /me badge, the routes
├── app/Palette.tsx    ⌘K: pages, a command's review, one exact account
├── pages/             Today, Account, Review, Organisations,
│                      Trust, People, Plan, Results, Capacity, Releases,
│                      Jobs, Compliance, Audit, Access, Runbooks — one file per
│                      operator job
└── shared/
    ├── api/           same-origin fetch client (no token: IAP's cookie is the
    │                  credential), the command POST, generated types + schema
    ├── lib/           renderings (bytes, days, counts), the hour, which
    │                  deployment this is, what a failure says to the
    │                  operator, Today's two sentences, and the queue's, the
    │                  plan's, the palette's and the organisations' rules
    ├── commands.ts    every command in the operator's words, as its review
    │                  shows it: who notices, the undo, the boxes, the change
    ├── runbooks.ts    the runbooks, each with its reviewed_on
    ├── config/        brand.ts, stamped by scripts/gen_brand.py
    └── ui/            Page, Panel, Table, Facts, Chip, the buttons and the
                       icons; Answer, which shows a read for as long as it has
                       ever answered
e2e/                   the browser test, and the days it opens the pages on
```

The sidebar is grouped by the question being asked — Marketing and sales,
Customers, Run, and Records, which opens onto the five pages seldom needed —
and it, the phone's strip and ⌘K read one list, `shared/lib/menu.ts`. A place
is listed only once its page exists, so the nav never offers a screen that is
not there. What each page is for is in
[docs/backoffice.md](../docs/backoffice.md) § *The pages*.

A workspace of its own: `ui/`'s workspace reaches only its `tools/*`, so this
one pins the same `packageManager` and copies its supply-chain policy
(`pnpm-workspace.yaml`); `tools/openapi-types` repeats `ui/`'s package for the
same reason (openapi-typescript drives the compiler API that typescript@7 no
longer exposes). Nothing is shared with `ui/` on purpose — the API-client
pattern is small enough to copy once and let diverge.

Every mutation is carried out from its review, `/review/{command}/{subject}`
(`pages/Review.tsx`), which previews it and then sends
`POST /api/operator/commands/{name}` (docs/backoffice.md § Commands); a page
offers an act only as a link there. The browser adds the `Origin` header the
server requires on writes; nothing here can or should fake one.
