# Account controls

What the API enforces about an account itself: suspension, sign-out
everywhere, the day last seen, and per-account limits; and how the web app
tells the person of a new way into it. The controls shipped 2026-11-04 as
step 1 of the control plane ([backoffice.md](backoffice.md)), whose premise
they serve: a control plane can only control what the API enforces. The
control plane's commands delegate to the same rules
(`beats/domain/accounts.py`), and `api/scripts/suspend_account.py` stays as
the break-glass path beside them.

Each act means one thing, and they deliberately do not overlap:

- **a logout ends one sign-in** — the browser's own, on every instance;
- **sign-out everywhere ends every sign-in** and disconnects every assistant,
  unless the person keeps their assistants — devices stay paired;
- **revoking ends one device** (`DeviceRegistration.revoked`, which predates
  this work);
- **suspension ends both.**

## Suspension, end to end

`User.suspended_at` set is what "suspended" means; `suspended_by`,
`suspended_kind` (`abuse`, `erasure`, `other`) and `suspended_reason` ride
with it. The reason is the operator's own and is never shown to the person.

The refusal is the same everywhere: **403 `ACCOUNT_SUSPENDED`** in the error
envelope — not a 401, which would sign the person out with the words for an
expired session. The `detail` says what to do, worded around the brand's
contact address (`CONTACT_EMAIL`, stamped from `shared/brand.json`):
"This account is suspended. Write to {contact} from this account's address."
An `erasure`-kind suspension says instead that the account is being deleted on
the day its 7-day window ends (`suspended_at` + `ERASURE_WINDOW_DAYS`), so an
account holder whose address was impersonated in a deletion mail finds out the
moment they next open the app, inside the week they have to stop it
(`suspension_detail` in `beats/domain/accounts.py`).

Where it is refused:

- **The middleware, on every request carrying a valid session**, public path
  or not — the session branch runs before the `is_public` check, which is what
  covers SSO linking.
- **The device branch**, after the revocation check and before the path
  allowlist. A device token has no expiry by design, so an account whose
  daemon still writes flow windows has not been suspended.
- **The doors the middleware never sees**, each refusing only *after* its
  ceremony or exchange succeeds, so only someone who can actually sign in
  learns of the suspension: passkey login, registration verify on an existing
  account, `POST /api/auth/sso/complete`, and the pairing exchange (a code
  made before the suspension must not mint a device token that starts working
  the moment the suspension lifts).
- **An outside assistant**, at the MCP server by the middleware, and at
  `/api/oauth/token` with OAuth's own `invalid_grant`. Nothing of it is deleted
  and its refresh token is not spent, so it works again when the suspension
  lifts ([mcp.md](mcp.md)).
- **`/api/reports`**: a suspended account's report links answer that route's
  one 404. Suspension is for abuse, and a public link serving the account's
  data is the account acting.

What it does not touch: an organisation's record of the person (the stamped
rows it already reads, and an admin entering time on the assignment — that is
the organisation acting), and background work, of which there is none per
account.

An account that no longer exists (erased while a token lived) answers **401
`INVALID_TOKEN`** on the session branch — the session ended with the account,
and a client's sign-out handling of a 401 is right for it — and **403
`DEVICE_REVOKED`** on the device branch, which erasure's deletion of the
registrations already produced.

## Sign-out everywhere, and auth_time

`User.sessions_valid_after` set means every session whose sign-in is older is
refused (401 `INVALID_TOKEN`). One field; no token list to share between
instances.

The comparison is against the token's **`auth_time`** claim — when the passkey
or SSO sign-in happened — which `refresh_token` copies unchanged, so a
refreshed token is exactly as old as the sign-in behind it. `iat` could not
serve: every refresh renews it, so an actively refreshed session would always
read newer than the cut and outlive it for good. A session token without
`auth_time` (minted before the claim existed) is refused outright by
`validate_session_token`: a refresh would have nothing to copy, and reading
such a token's `iat` would let a tab that renews every 55 minutes outlive
every sign-out.

The person signs out everywhere themselves from Settings (`POST
/api/account/sign-out-everywhere`, added 2026-12-15); the operator's
`account.sign_out_everywhere` and the script run the same rule
(`AccountService.sign_out_everywhere`). Both end the caller's own session too,
and both **end every assistant's access** ([mcp.md](mcp.md)), by a pasted
token or by having signed in: a sign-out everywhere answers a lost device or a
borrowed session, and an assistant connected from one would be among them.
What an assistant had asked the person to approve goes with its access. Only
the person may keep them, by ticking *Keep my assistants connected*
(`keep_assistants`), which starts unticked; the operator's command, the answer
to a taken-over account, never keeps them. Paired devices stay paired either
way.

Assistants have a cut of their own, `assistants_valid_after`: a token made, or
a sign-in approved, at or before it is refused, and deleted when it is next
presented or listed. An assistant that signed in is refused a new pair of
tokens too, and so is one whose code the person had approved and it had not
yet exchanged. Both cuts are one write to the account, so a sign-out is never
half done, and the operator's needs no access to `mcp_tokens` or
`oauth_tokens`, which its database role cannot write. A token being made as
the sign-out lands is dated before the account is read, so the cut ends that
one too.

The person's route also deletes the tokens, and answers how many, so they stop
at once. The operator's stop within the cached lookup's 30 seconds (a refresh
reads the account past the cache, and is refused at once), and so do the
sessions, at once on the instance that took the request. The cut is compared
in whole seconds, so a sign-in in the same second survives it; the person's
route therefore also revokes the token it was called with, on the instance
that took it.

## Fresh sign-in

Four routes hand out a credential that outlives the session asking for it,
and each takes a **sign-in from the last ten minutes**, not only a live
session (`beats/api/fresh_sign_in.py`, 2026-12-15): making an assistant token,
letting an assistant in that signs in (`/api/oauth/authorization/approve`),
adding a passkey (`/credentials/start`) and linking a single sign-on identity
(`/sso/{provider}/link`). A session borrowed for a few minutes — a script
injected into the page, a laptop left open — must not leave with a way in.
They take the same proof because they would otherwise unlock each other: a
stale session that could add its own passkey would use it for the fresh
sign-in the others ask for. Freshness is `auth_time`, which a refresh copies,
so a session kept alive is no fresher than its sign-in. An older one is
refused with **403 `REAUTH_REQUIRED`**.

Adding a passkey asks for it at the start, so its end has to be the same
sign-in's. Each passkey ceremony is a document of its own
(`webauthn_challenges`, `auth/challenges.py`), found by the challenge the
browser signed and, for a signed-in account, only by the account and the sign-in
that started it. Until 2026-12-15 the latest challenge of a kind, kept in the
instance's memory, served whoever asked next, so an old session could finish a
ceremony that a stranger, freshly signed in to their own account, had started.
Linking an identity is held to the same: the flow keeps the sign-in that
started it, and no other may finish it.
The request that stores the passkey or the linked identity reads the account
once more, past the cache, so one started before a sign-out everywhere is not
finished after it (`require_live_session` in `api/fresh_sign_in.py`).

A session taken within those ten minutes still gets by, so the web app says what
was added (*The notice of a new way in*, below).

The proof without signing out is a passkey assertion behind the session
(`POST /api/account/reauth/options` and `/verify`): only the account's own
passkeys are offered and pass, and the answer is a token for the same sign-in
(`sid`) with `auth_time` now, revoking the one presented, as a refresh does.
A failed check is 400 `REAUTH_FAILED`, never a 401, since the session is
still good. The challenge is used once, whatever the outcome, and only by the sign-in that
asked for it, as the one for adding a passkey is. An account with no passkey
gets 409 `NO_PASSKEY` and signs in again through its provider, which is a fresh
sign-in like any other. The SPA
asks for the passkey and sends the refused call once more (`useFreshSignIn` in
`features/auth`, for Settings and the page that connects an assistant).

Each of the four also reads the account again past the cached lookup below:
a sign-out everywhere or a logout another instance took reaches this
instance's cache only within its TTL, and a credential made in that window
would outlive the sign-out meant to end it. A session that read shows ended is
401 `INVALID_TOKEN` there and then.

## The notice of a new way in

The web app says when an assistant was connected, a passkey added or a sign-in
linked, until the person answers that it was them or takes it away (2026-12-15).
The API sends no email ([organisations.md](organisations.md), decision 11), so
this is where they hear of it. It is one notice for all three
(`ui/client/widgets/new-access`), on every signed-in page but the two where the
person is answering an assistant. The assistants' part was decided first, in
[mcp.md](mcp.md), 105 to 108, and the other two follow it:

- **What was said is kept in the browser, never on the server**, where somebody
  signed in elsewhere could dismiss it. Each kind has a memory of its own, for
  each account (`told.ts` in `ui/client/features/auth`). A browser with none
  says those of the last 14 days; one with a memory says any it does not know,
  however old.
- **A passkey is known by when it was added**, not by its credential id.
  Whoever adds a passkey chooses that id, so a stranger could remove one the
  person's browsers know and add their own under the same id. A linked sign-in
  goes by `linked_at`, which no later sign-in changes.
- **What was made in this browser is not said in it**, the way in an account was
  made with included: the browser that signs up knows it. Another browser used
  within 14 days says that one once. It is not guessed to be the oldest there
  is, since a stranger may have removed the older ones. An assistant that signed
  in is said even where it was let in ([mcp.md](mcp.md), 108).
- **It says to remove a passkey or a linked sign-in before signing out
  everywhere**, which neither of them ends. For that to be possible, an
  account's only passkey can be removed while an identity is linked through a
  provider that is still configured (`signs_in` in `/api/account/me`), as an
  identity can be unlinked while there is a passkey or another such identity.
  Otherwise an account that signs in through a provider could not
  be rid of a passkey somebody else added. Without such an identity the only
  passkey is refused with a 400. Two removals sent together, each counting what
  the other was about to take, used to empty an account, so each first marks
  what it is after and counts what is not marked (`infrastructure/leaving.py`).
  Nothing is deleted and put back, since anybody may register a credential id
  the moment it is free. An account that is empty all the same is still somebody's,
  and only a row nobody was ever signed in to gives way to a sign-up with its
  address. It is deleted then and never handed over, since two sign-ups can
  finish at once, and whoever lost could have signed in to the row they shared.
  A passkey's name is at most 100 characters, so
  that none can make the list too long to read.

What it does not catch:

- One added in the browser the person themselves uses, in Settings on a laptop
  left open, is taken for theirs and not said there. Another browser of theirs
  says it. A script injected into the page could write the browser's memory too.
- One added and removed again before the app was next opened, and, in a browser
  with no memory yet, one older than 14 days.
- A passkey or a linked sign-in that was **removed**. Removing one takes no
  fresh sign-in, so a session that can add a passkey can also take the person's
  only one away. The new one is then the account's only way in: it can't be
  removed, and signing out would lock the person out. The notice, which only a
  session still open sees, then says not to sign out but to add a passkey of
  their own and remove the new one. That takes a sign-in from the last ten
  minutes, so it also gives the operator's address (`CONTACT_EMAIL`) to write
  to.
- A paired device. Pairing takes any live session, and a device stays paired
  when everything is signed out. They are listed in Settings.

## Logout, and sid

A logout ends the sign-in it was taken with, on every instance, and nothing
else: the account's other browsers stay signed in. Until 2026-11-15 it only
added the token to the memory of the instance that took it (#451), so the
next instance, or the same one after a restart, still took the token, and a
refresh there minted a new one: a copy of a token outlived its logout for as
long as someone kept refreshing it.

Each session token carries a **`sid`**, set at sign-in and copied by every
refresh, as `auth_time` is; `jti`, new on every refresh, names one token
and could not serve. The logout records the sid on the account
(`ended_sessions`, written by `account_access.end_session`) with an `until`:
the session's TTL plus the cached lookup's below, past which no token of
that sign-in can still be unexpired, since no instance refreshes one after
reading the entry. The middleware refuses a token whose sid is listed (401
`INVALID_TOKEN`). Every write drops the entries past their `until`, so the
list holds about an hour of logouts. It is not a field of `User`, so
that nothing writes it back from a read made earlier; one pipeline update
writes it, so two logouts at once keep both entries.

A token minted before `sid` existed is named by its `auth_time`
(`signed-in-<auth_time>`, `session_id_of` in `beats/auth/session.py`), and
its next refresh writes that name into `sid`, so nobody signs in again. Two
such sign-ins by one account in the same second share the name, and a logout
of one ends both.

## The cached lookup, and the day last seen

Suspension, the sign-out cut and the ended sign-ins are checked on every
authenticated request.
Done naively that is a Mongo round-trip per request, so the account's auth
state is cached the way a device's revocation verdict is
(`beats/auth/account_access.py`, the shape and reasoning of
`device_access.py`): process-local, 30-second TTL, the token's signature still
checked every time. A suspension or sign-out written by another process — the
script today, the operator deployment later, which cannot drop entries here —
takes effect within the TTL on every instance. The account's `account_limits`
ceilings ride the same entry: one cache, two reads on a miss, for everything
that needs the account on the request path.

The same lookup stamps **`User.last_seen_on`** — the day (UTC) a request last
carried the account's credential. A date, deliberately not a time: a session's
times are the account's own business, and a day is all "is this account in
use?" needs. Written with a conditional update at most once a day, however
many instances see the account. A device registration's `last_seen` (a BSON
datetime; `update_last_seen` used to write an ISO string and had no caller)
is stamped the same way on the device cache's miss, also at most once a day.

## Per-account limits

One `account_limits` document per account (`AccountLimits` in
`domain/models.py`), present only when something is overridden, and keyed on
`user_id` **deliberately** so erasure's sweep takes it with the rest of the
account. `null` on a field means the global setting decides.

- **Write ceilings** — the first rate limits on the routes a hostile or
  broken client can flood, keyed on the account rather than the address
  (`beats/api/rate_limits.py`): one shared bucket over `POST`/`PUT`/`DELETE`
  `/api/beats`, one over the daemon's `POST`s under `/api/signals`, one on
  `POST /api/export/import`. The global defaults are settings
  (`WRITES_PER_MINUTE_BEATS`, `WRITES_PER_MINUTE_SIGNALS`, `IMPORTS_PER_HOUR`),
  **off until set**: before turning one on, check it against the per-account
  rate the routes actually see in the request logs — a default that refuses a
  real client is a 429 storm in the SPA's sync engine, which retries 429. The
  recommended starting values (120, 60 a minute and 10 an hour — about ten
  times the clients' own cadence) are the comment in `settings.py`. Counted
  per instance, like the IP limits and by the same decision (#391, the
  comment above `limiter` in `routers/auth.py`). slowapi's limit callable is
  synchronous, so the ceiling is read off the cached account lookup the
  middleware filled on the way in.
- **The coach's ceiling** (`coach_monthly_budget_usd`) is read before the
  global by `UsageTracker.enforce_budget` and by `GET /api/coach/usage`, so
  the SPA's usage bar and the refusal agree.
- **`webhooks_disabled`** turns an account's webhooks off at dispatch —
  registered ones fall silent — and answers 403 `WEBHOOKS_DISABLED` on
  create. On the account, not the webhook, so deleting and re-creating the
  same URL gets around nothing; `Webhook.active` stays the owner's own flag.

## What each client does with a refusal

No client drops a write because the account is suspended: suspension can be
undone, and dropping would make it delete the person's own writes.

The platform-wide pauses (docs/backoffice.md § Controls) answer 409 with
`COACH_PAUSED`, `IMPORTS_PAUSED` or `SIGNUPS_PAUSED` and a fixed sentence.
No client branches on them: each shows the API's `detail` for a code it does
not know — the SPA through `describeError`, the coach stream through the
event's `error`, the companion through `ApiException.message` — which is
what an old client against a newer API needs. The daemon calls none of the
paused routes.

- **SPA.** `ACCOUNT_SUSPENDED` from any call — refresh and `/me` included —
  shows the API's sentence as a full-page notice
  (`shared/lib/suspension.ts`, the gate in `app/App.tsx`), stops the sync
  engine's polling until the page reloads, and ends the session as a sign-out
  would, without the 401 path's redirect into a sign-in loop. Separately, and
  standing on its own: the IndexedDB write queue is the browser's, not the
  account's, so every queued write is stamped with the account it was made
  under (the token's `sub`, read synchronously — the user key waits on
  `/me`), and the drain replays only the signed-in account's rows. A write
  queued before a suspension waits, under its own account, for the next
  sign-in that is allowed; rows from before the stamp existed replay as they
  always did.
- **Daemon.** On `ACCOUNT_SUSPENDED` or `DEVICE_REVOKED` — the envelope's
  code, carried by the client's typed `APIError` — a `RefusalGate`
  (`internal/client/gate.go`) shared by the flush loop, the timer-context
  poller and the drift posts pauses all API traffic, logs the refusal once,
  and lets one call through every ten minutes as the probe that notices the
  refusal lifting. Windows flushed meanwhile are held in the retry buffer, so
  a short suspension loses nothing; past its 32-window cap the oldest go —
  accepted, they are derived signals, not the person's record. `beatsd
  status` and `doctor` name the refusal ("refused (account suspended) — …")
  from their own calls; `status --json` carries `api.refused`.
- **Companion.** Its queue keeps any 403 (rule 7,
  [companion-offline.md](companion-offline.md)). `isChatForbidden` and
  `needsNewerServer` read the envelope's code (`DEVICE_PATH_FORBIDDEN`), not
  the bare status — a suspended account's 403 is not an old server, and no
  newer server would fix it. `ACCOUNT_SUSPENDED` shows the API's sentence as
  a banner over the shell: the client's one error path sets the notice, and
  the next timer poll that succeeds clears it.
- **Wall clock.** On a 403 it drops from its 10-second poll to one a minute —
  the slow poll is the probe — pauses heartbeats, and repaints a stale
  running timer as the idle face.
