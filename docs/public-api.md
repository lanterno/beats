# The public API

A person's own scripts read their figures with a key they make in Settings: a
spreadsheet that fetches the week, a display on the wall, a report of their
own. `/api/v1` is for them and for nothing else, and what is in it stays in it.
Built 2026-12-25. The page for whoever writes a script is
`site/docs/api.md`, on lifepete.com at `/docs/api.html`; what may come later is
in [roadmaps/rest-api.md](../roadmaps/rest-api.md).

The web app's own API is not this. It changes with the app at any release, takes
a browser's session, and is promised to nobody.

## Decided by the owner, 2026-12-25

1. **People may make keys of their own**, for their own scripts.
2. **Reading only, at first.**
3. **A year's notice before a route is removed.**

## Decided while building it, 2026-12-25

4. **Routes of its own, not the app's under another door.** The app's answers
   follow the app's pages, and 41 of its routes did not even say what they
   answer with. The public ones have models of their own
   (`api/public_models.py`), so a change to a page or to a tool for assistants
   cannot reach a script by accident.
5. **The figures are the ones already worked out.** Each route asks the reader
   an assistant's tool asks (`coach/reads/`), or the service behind the page,
   and none does arithmetic. What it leaves behind are the tools' sentences:
   `contract` in place of "work contract, after holidays and days off", a day
   off by its `kind`.
6. **A key is a row among the assistants' tokens** (`mcp_tokens`, with `kind`
   `key`), not a collection beside them. What had to hold for a token has to hold
   for a key too: the end of its lifetime, 90 days unused, erasure, a merged
   project, a sign-out everywhere, the projects it is limited to. So each holds
   without being written twice. The price is that whoever lists or counts
   assistants has to leave keys out, which `live_tokens` does by asking for the
   kind.
7. **It opens one door, and nothing else opens that one.** Its prefix is `lpk_`.
   A key is refused everywhere but under `/api/v1/` (403
   `API_KEY_PATH_FORBIDDEN`), and there a session, a device and an assistant's
   token are refused (403 `API_KEY_REQUIRED`, `MCP_PATH_FORBIDDEN`): what reads
   there is then on the list a person revokes it from. A release from before keys
   doesn't know the prefix, takes a key for a broken session and refuses it.
8. **The timezone is kept with the key**, as the browser had it when the key was
   made, and `?tz=` names another. A script that forgets it would otherwise read
   somebody's Monday in UTC.
9. **A day off is a day off.** `days-off` and the timesheet never say whether it
   was sickness, as no assistant is told: a script's output ends up on walls and in
   shared sheets. A company holiday's name is given, since the person or their
   employer typed it for them to read.
10. **No answer hides that a part is missing.** In a week, a project that could not
    be read is in `unreadable`, not silently absent; one without hours or a goal is
    there with 0, since a script that finds no row can't tell why. A name is given as
    it was written, where a tool cuts and tidies it for a model.
11. **No page of another site can use a key.** There is no CORS entry for one, on
    purpose: a key in a web page is a key given away.
12. **The brief is not in it.** It stays with the person ([mcp.md](mcp.md),
    decision 110), as do the score, focus, notes of assistants and everything of
    an organisation's record.

## The key

Made, listed and revoked under `/api/account/api-keys`, as an assistant's token is
([mcp.md](mcp.md), *The token*): a name, every project or some, 30, 90 or 365 days; a
sign-in from the last ten minutes; ten at most, counted apart from the assistants (409
`API_KEY_LIMIT`); shown once and stored as its SHA-256. The person is told by mail
(`api_key_made`) and by the web app's notice of a new way in
([account-controls.md](account-controls.md)). *Keep my assistants and API keys*, at a
sign-out everywhere, is one choice for both, since `assistants_valid_after` is one cut.

The back office counts keys among the assistants and can't tell which is which, as it
can't tell a token from an assistant that signed in.

## Recipes

`site/docs/recipes.md`, on lifepete.com at `/docs/recipes.html`, is one script that prints the
timer, the week and the balance in a line, and what tmux, Waybar, SwiftBar, xbar and Argos each
need around it. Written 2026-12-28 ([roadmaps/add-ons.md](../roadmaps/add-ons.md) says why: it
answers *does it work with X?* without a shop or an add-on to keep).

- **The key is in a file of the person's own, mode 600, and reaches `curl` on its standard
  input.** As an argument it would be in the list of processes that every account on the
  computer reads, and a bar's own settings for a plug-in are often a file others can read.
- **It always prints something short and exits 0**: one line, and for a menu a row for each
  project under it. A bar shows whatever is printed, and several hide a module or show an error
  for anything else. So a missing program, a missing or refused key, too many requests, no
  network and an answer that can't be read each have their words, by the API's status and not by
  `curl --fail`, which says the same for all of them.
- **The figures beside a goal are what the goal counts**: `worked_hours` and
  `counted_from_other_projects_hours` together, since an employer's contract may count both. A
  goal of 0, as in a week of holidays or after a contract has ended, is shown as none, and such
  a project is not the one the line is about while another has a goal.
- **A timer on a project the week does not list** (an archived one) is shown beside another
  project's week, with that project's name, never as its own.
- **A project's name is somebody's text.** A `|` begins a menu line's parameters, a leading
  `--` makes a submenu, and tmux reads `#[` as a style, so each is taken out or doubled.
- **No cache.** A run is two requests, and a bar asks once a minute, against 60 allowed. tmux
  alone would not: it starts a `#()` command again each time it draws its status line, up to
  once a second and for each client, so its recipe is a loop that tmux starts once and that
  sleeps a minute between runs.
- **What was run and what was not.** The script against a local API, in dash, bash, zsh and
  BusyBox's sh, through each refusal and with stand-in answers for what a made-up account
  doesn't have. Not with jq 1.6 or the bash 3.2 that is a Mac's `sh`, which were read. None of
  the five bars was started: their parts are a line or a few of configuration from each
  program's documentation and source, and the page says so and asks to be told.

## The routes

All in `api/routers/public_api.py`, all `GET`: `projects`, `sessions`, `timer`, `week`,
`plan`, `billing`, `billing/sessions`, `billing/budgets`, and of one project `weeks`, `vacation`, `days-off`
and `timesheet.csv`. Every answer but the CSV begins with `timezone`, `today` and
`covers`.

- **A key for some projects** gets the readers of `coach/reach.py`, as a limited
  assistant does. `test_api_public.py` plants everything beside its projects and asks
  every route the router has, so one added later is held to it too. A project outside
  is the same 404 as one that doesn't exist. A contract that counts hours on a project
  outside has `contract_withheld` and no goal, balance or adjustment, and its timesheet
  is 409 `CONTRACT_COUNTS_OTHER_PROJECTS` ([mcp.md](mcp.md), 116). The adjustments are
  left out whole, since `moved_balance_by_hours` tells the balance and was promised never
  to be null.
- **Limits**: 60 calls a minute for each key and 180 for the account, over all the
  routes together. The context is built inside the route and not as a dependency, so a
  call over the limit reads nothing.
- **`billing/sessions` is for an invoicing program** (added 2026-12-26, for the GrandTotal
  plug-in): every session on a billed project, with whether it is billable and its rate.
  `sessions` says neither, and a program that went by it would put an hour somebody marked
  as not billable on an invoice. The rate is the entry's own from `billing.period`, over the
  page's days. A month's hours are rounded to 0.01 once for a line and then priced, so the
  sessions' own amounts can miss it by up to 0.005 h at the rate for each line.
- **Never cached**: `Cache-Control: private, no-store`.

## What is promised

`site/docs/api.json` is the OpenAPI document lifepete.com serves, the source of the
page's reference, and the promise itself. `api/scripts/dump_public_api.py` writes it from
the code and first holds the new one against the old. A route, a parameter or a field
that is gone, a type or a default that changed, a parameter that became required, a value
or a range that was taken away, a column of the CSV that moved: each is refused, with
what a script would miss. Adding is always
allowed, and the page tells scripts to expect it.

After a change:

```sh
(cd api && BEATS_ENV_FILE=.env.test uv run python scripts/dump_public_api.py ../site/docs/api.json)
uv run scripts/gen_docs.py
```

Pre-push and the API's workflow run the first and fail on a stale copy. What the check
cannot see is a field that keeps its name and type and comes to mean something else. That
is a break too, and only a review finds it.

One such change was weighed on 2026-12-27: `worked` in the timesheet, and `worked_hours`
in `balance_today`, can now hold hours on other projects
([organisations.md](organisations.md), 39). It was judged no break. The sheet was always
the contract's and not the project's: `difference` is `worked` less `expected`, the
balance follows from it, and a `worked` short of what the contract counts would leave
neither adding up. It differs only where an employer turned this on for that contract;
in every other sheet `worked_elsewhere` is 0 and each figure is what it was. A
project's own hours are `worked` less `worked_elsewhere`, and the page says so. A week's
`worked_hours`, which is about the project, stays its own.

To take something away: say it on the page with its last day, a year ahead, and mark the
route, parameter or field `deprecated`, which the check lets by. On that day, `--notice-given` writes the document without it.
