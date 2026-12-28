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
need around it. After the script the page has a recipe for each of two dashboards that people
host themselves, Glance and Homepage (*The two dashboards*, below). Written 2026-12-28
([roadmaps/add-ons.md](../roadmaps/add-ons.md) says why: it answers *does it work with X?*
without a shop or an add-on to keep).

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

### The two dashboards

A dashboard's recipe is configuration and nothing else, which only the dashboard's own program
reads: a template in Glance, a list of mappings in Homepage. So each was drafted from the
program's documentation and source, and neither was published before it had been seen working
in its dashboard.

- **Both call the API from the computer they run on**, so the key never reaches the browser.
  Dashy has no recipe, because whoever opens its page can get the key
  ([roadmaps/add-ons.md](../roadmaps/add-ons.md)).
- **The key is where each program's own documentation puts a secret**: Glance's `.env`, or its
  `docker-compose.yml` where that has no `env_file`, and Homepage's `environment:`. Other
  accounts on the computer can read those files, unlike the status bars' key file. So the page
  has the reader run `chmod 600` on the file and keep it out of a public repository. Before
  that, it says that a dashboard's key should open only the projects that may be seen there.
- **Both were looked at on 2026-12-28, before either was downloaded.** Glance is from April
  2024 and Homepage from August 2022. Both are widely used, and each is released by one person.
  Glance had eight advisories published in October and November 2026, fixed by 0.8.8. Homepage
  had five since 2024. The last let a visitor pass the login, and 2.6.0 fixed it. No tampered release and no
  telemetry was found. What is inside either image, and the packages each is built on, were not
  looked at. Neither image is signed, and both run as root by default, listen on
  every interface and ask for no login. So the page names those two versions as the oldest to
  use, and says first that whoever can open the dashboard reads the hours.
- **How they were run.** Glance v0.8.9
  (`sha256:fc61df09f3fcd996df2a860687af6103556bcf88477c9b6a58b2754ef295a24a`) and Homepage
  v2.11.0 (`sha256:4a82cc6e2cd63d709039a9ea8827274751a1bb04575ef354b8f7295c1d5403b3`), on a
  Docker network with no way out, beside the API built from the checkout and a stand-in server
  for the answers that a made-up account does not give. In that first run neither ran as root
  and neither had a capability, and Glance's folder was read-only. For a key in a file, Glance
  was also started once as root with Docker's default capabilities, as its image is, on the
  same closed network. What was run are the blocks copied out of the rendered page, with only
  the address changed. Every call was plain http, so neither program has called the API over
  https with this recipe.
- **The steps around the blocks were run with Docker Compose**, after three readers showed that
  they had only been read. The compose files were written after each project's own, not
  downloaded. For Glance: the key in `.env` of mode 600 behind `env_file`, the widget included
  from a `home.yml` that `glance.yml` includes, as in Glance's template, and the key under
  `environment:` where there is no `env_file`. For Homepage: the key under `environment:` as a
  map, which Compose reads as the same configuration as the list form, and the block at the end
  of a `services.yaml` that had a group already.
- **What the run changed.** In a narrow column Glance cut a project's name to five letters
  beside its figures, so a row now wraps and a long name takes a line of its own. A key from a
  file needs a placeholder of its own in Homepage, `{{HOMEPAGE_FILE_…}}`, where the draft used
  the variable's for both. And the page said that Glance does not start without its variable,
  which is true of a start only: one that is running keeps its old page, without the widget.
- **What was seen.** Both draw a name with HTML in it as text. A refusal is shown in the API's
  own words, by Glance in the widget and by Homepage behind a click. An answer that is no JSON,
  an address that does not answer and one that takes longer than Glance's five seconds are
  drawn by Glance in a box of its own, with the address and without the key, while the widget
  has had no answer yet. After a first answer Glance keeps the old figures and marks the
  widget's title, with the error behind the mark. A running Glance also keeps its old page
  when a file has an error, and its log says which. Homepage's box names the host alone. No error's text and neither program's log held the key, though Glance's
  log prints the body of an answer that is no JSON. With its variable unset, Homepage sends the
  placeholder as the key and shows the API's refusal.
- **A key in a file.** Glance reads a Compose secret only if the user it runs as can read the
  file: as root as the image is, or as another user with a file of mode 644, and not as another
  user with one of mode 600, where it does not start. Homepage read its file as the user who
  owns it. As another user, or with the file missing, it shows no cards at all, the reader's
  own included, which the page says.
- **What a recipe cannot do.** Homepage does not check a certificate when it calls, which the
  page says in bold. Its list shows one field in each row, so the hours and the balance are two
  cards, a balance has no plus sign, and a row under a contract that counts several projects
  shows the project's own hours. Glance sorts names with capitals first. In Glance's template
  a figure is compared with `0.0`, never `0`: its template language refuses to compare a float
  with a whole number.
- **What rests on Homepage's source and not on its documentation.** In a list, `suffix` and
  `remap` are read because the whole of `mappings` goes to the formatter, and `none` is drawn
  because the list turns a null into an empty text first. Both are the same from 2.6.0 to
  2.11.0. A release that changes either needs the block read again.
- **Not run:** an older version of either, and a page in a hidden tab, of which the page says
  nothing: Homepage only hands the interval to the library it polls with.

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
