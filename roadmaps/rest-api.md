# The REST API, for other people's scripts

**Blocks:** nothing. **Blocked by:** the owner's answers to the three questions below.

lifepete.com has a page about the MCP server since 2026-12-24 (`site/docs/mcp.md`), and the REST API is to
follow. Its page is the smaller half. Today the API is the web app's own: nobody else can call it, and any
release may change it.

- **There is no key.** A session's token lasts an hour and belongs to a browser. A paired device's token
  reaches the routes its app needs. An assistant's opens `/api/mcp` and nothing else.
- **Most of it is nobody else's business.** Of 246 routes (counted 2026-12-24), signing in, the account,
  pairing, connecting calendars, the coach and the organisations' pages are not for a script.
- **41 routes don't say what they answer with** (an empty schema in `openapi.json`), the sessions, the timer's
  status and the week's plan among them, so a page made from the schema would be silent about them.

## The owner's to decide

1. **What for?** The guess: a person's own scripts, a dashboard, a spreadsheet that fetches the week. If so,
   reading alone goes a long way, and nothing of an organisation's belongs in it.
2. **A key of one's own?** Made in Settings, limited like an assistant's token: some projects or all, reading
   or more, an end date, and revoked in the same list.
3. **What is promised?** A public route can't change under somebody's script. The guess: these few routes
   change only by addition, and a year's notice before one goes.

## Work

Once answered, in this order. Each is of no use without the one before.

- [ ] **1. The key** (M). A third kind of row beside the assistants' tokens (`auth/mcp_tokens.py`), with a
  prefix of its own and a wall of its own in `server.py`: whole paths and methods in a list, never a prefix,
  and the limit to some projects under the routes, as `coach/reach.py` has it for the tools. A fresh sign-in to
  make one, a mail when one is made, and its sentences in PRIVACY.md and DATA.md first.
- [ ] **2. The routes** (M). About a dozen that read: projects, sessions, the timer, a project's ledger, the
  contract's week, holidays, vacation, the month's timesheet, a month's billing. Then, if wanted, starting and
  stopping the timer. Each says what it answers with, and a test holds the public ones to their schema, so a
  field can't vanish by accident.
- [ ] **3. The page** (S). `site/docs/api.md`, its lists written by `scripts/gen_docs.py` from
  `ui/client/shared/api/openapi.json`, for the public routes alone, as the MCP server's are from
  `site/docs/mcp.json`.

## Left out

- **A documentation library** such as Swagger UI, Redoc or Scalar. They draw the whole schema with a script of
  up to several megabytes. For a dozen routes the pages we have do it without one, open at once and need no
  exception for what they load. One with a "Try it" button would also have people paste a key into a web page.
- **The whole API as it is.** Documented once, somebody relies on it.
