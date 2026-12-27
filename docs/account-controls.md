# Account controls

What the API enforces about an account itself: suspension, sign-out
everywhere, the day last seen, and per-account limits; what it takes to add or
remove a way into it; what its address says; and how the web app tells the person of one that is new,
or is to go. The controls shipped 2026-11-04 as
step 1 of the control plane ([backoffice.md](backoffice.md)), whose premise
they serve: a control plane can only control what the API enforces. The
control plane's commands delegate to the same rules
(`beats/domain/accounts.py`), and `api/scripts/suspend_account.py` stays as
the break-glass path beside them.

Each act means one thing, and they deliberately do not overlap:

- **a logout ends one sign-in** — the browser's own, on every instance;
- **sign-out everywhere ends every sign-in**, disconnects every assistant and
  revokes every API key, unless the person keeps those — devices stay paired;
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
"This account is suspended. Write to {contact} from this account's address,
with its id: {id}" — the id because an address can be on two accounts
(*Addresses*, below), and a suspended person can't read theirs in Settings. An
outside assistant is refused without it.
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
  learns of the suspension: passkey login, `POST /api/auth/sso/complete`, `POST /api/auth/email/verify`, and the pairing exchange (a code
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
the person may keep them, by ticking *Keep my assistants and API keys*
(`keep_assistants`), which starts unticked; the operator's command, the answer
to a taken-over account, never keeps them. Paired devices stay paired either
way.

Assistants, and with them the keys for a person's own scripts
([public-api.md](public-api.md)), have a cut of their own, `assistants_valid_after`: a token made, or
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

Ten routes hand out a credential that outlives the session asking for it,
and each takes a **sign-in from the last ten minutes**, not only a live
session (`beats/api/fresh_sign_in.py`, 2026-12-15): making an assistant token
or, since 2026-12-25, an API key ([public-api.md](public-api.md)), letting an assistant in that signs in (`/api/oauth/authorization/approve`),
adding a passkey (`/credentials/start`), linking a single sign-on identity
(`/sso/{provider}/link`) and, since 2026-12-16, making the code that pairs a
device (`/api/device/pair/code`), linking the identity somebody first came with
(`/sso/claim`, *A first sign-in through a provider*, below), and letting an address sign
in, one of theirs (`/addresses/code` with `to_sign_in`) or the one they first came with
(`/addresses/claim`, *Signing in by email*, below), and since 2026-12-27 staying signed
in (`/stay-signed-in`, below). A session borrowed for a few minutes — a script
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
finished after it (`require_live_session` in `api/fresh_sign_in.py`). So does
whatever answers a confirmation with a renewed session, which would otherwise
bring an ended one back.

A pairing code is spent by whoever holds it, with no session, so its end is
checked against the account instead: it keeps when the session that made it
signed in, and a sign-out everywhere that ended the session ended the code. It is read and removed in one step, so two requests with it pair one
device.

A session taken within those ten minutes still gets by, so the web app says what
was added (*The notice of a new way in*, below).

The proof without signing out is a passkey, a code from the authenticator app where one
is on, or where none is the provider of a linked identity or a code sent to an address that
signs in:

- **A passkey** signs behind the session (`POST /api/account/reauth/options` and
  `/verify`). Only the account's own are offered and pass. A failed check is 400
  `REAUTH_FAILED`, never a 401, since the session is still good. The challenge is
  used once, whatever the outcome, and only by the sign-in that asked for it, as
  the one for adding a passkey is. An account with none gets 409 `NO_PASSKEY`.
- **A provider** (since 2026-12-16) is a third kind of single sign-on flow,
  `confirm`: `POST /api/account/reauth/provider/{id}` starts it, and the browser
  comes back to the provider's callback as from a sign-in. Only the sign-in that started
  it can finish it (403 `SSO_SESSION_MISMATCH`), and only an identity already on
  the account passes (403 `SSO_NOT_YOURS`), since the browser may be signed in to
  somebody else's. It shows that this browser is signed in to the provider and no
  more, which is why removing a way in asks for more than a recent sign-in
  (below). Until then such an account had to sign out and in again.
  With the authenticator app on it renews nothing (409 `SECOND_FACTOR_REQUIRED`), or a
  borrowed session with the provider open beside it would go round the app.
- **A code sent to an address that signs in** (since 2026-12-16):
  `POST /api/account/reauth/email` mails it and `/reauth/email/verify` takes it, in the
  sign-in that asked, once. It counts for what a provider counts for: with the app on it
  renews nothing, and signs for removing or keeping a way in all the same, or somebody with
  an address alone could not keep their own. It works as long as mail is sent, also where
  signing in by email was switched off since: who is still signed in can then add a passkey.
- **A code from the authenticator app**, or a recovery code, at
  `POST /api/account/reauth/code`. Being inside is the first step, so nothing more is
  asked (*The authenticator app*, below).

Either answers with a token for the same sign-in (`sid`) with `auth_time` now,
revoking the one presented at once. Which can confirm is in
`/api/account/me` (`confirms` on each of `ways_in`), and the web app offers the
passkey first. It asks and sends the refused call once more (`useFreshSignIn` in
`features/auth`, for Settings, pairing a device among it, and the page that connects an assistant); after a
provider the person is back on the page they left, and does it again.

Each of them also reads the account again past the cached lookup below:
a sign-out everywhere or a logout another instance took reaches this
instance's cache only within its TTL, and a credential made in that window
would outlive the sign-out meant to end it. A session that read shows ended is
401 `INVALID_TOKEN` there and then.

## Addresses

An address is a label until its holder has proved it. `User.email` is the main
one, as it was typed, checked or not. `User.emails` holds the proved ones, each
with when it was proved and, for one that may sign in, since when, and a unique
index keeps a proved address to one account. Where the deployment sends mail, a
sign-up proves its address, with a passkey (*Signing up with a code*, below) or
through a provider (*A first sign-in through a provider*, below), and a person
proves others from inside (*Changing them*, below). An account from before that has
none until then. One signs its person in only where they let it
(*Signing in by email*, below).

They are stored and compared in one form (`normal_form` in
`beats/domain/addresses.py`): trimmed, in lower case, the domain in ASCII, as a
mail's headers write it. Dots
and `+tags` stay, since only the domain's own mail server knows what they mean.
The main address keeps the spelling it was given.

So an address can be on two accounts. `Ana@` and `ana@` can each sign up with a
passkey, and so can two people who finish at the same moment with one spelling.
`users.email` has an index and not a unique one: nothing may rest on there being
one account with an address. Where no mail is sent, a passkey sign-up is refused
all the same when somebody's account was made with the address as it is spelled,
or somebody has proved it (409). A row that
a sign-up from before 2026-12-15 left undone keeps its address from nobody: the
new account is made beside it. An account a provider made before 2026-12-16, or
where no mail is sent, has an invented address, `<random>@sso.invalid`, which names neither the provider nor the
identity, since an organisation the account joins is shown it. Three things ask whose it
is, and each prefers the proof:

- **An invitation** to a proved address is that account's alone, whether it is
  its main one or not. One that nobody has proved is for whoever's main address
  it is, and takes the link as well ([organisations.md](organisations.md),
  decision 11).
- **The operator's lookup** finds every account an address may mean
  (`infrastructure/account_addresses.py`), and says of each whether it has proved
  it. Where a second account answers to an account's address, an act on it is
  confirmed with its id, not its address. The scripts in `api/scripts/` act on
  an id alone; `erase_account.py` lists the ids an address matches.
- **A request by mail** — to delete an account, stop a deletion, lift a
  suspension, or take over an organisation with no owner — counts for the account
  that has proved the address it came from. Where none has and one account carries
  it, it counts for that one. Where several do, the person gives the account's id
  as well, which Settings → Security and the suspension message show. On
  lifepete.com the same section says how to have the account deleted. None of
  these requires being inside the account, since a suspended person can't be.
  **An address proved in the last seven days, or taken off the account, is not
  enough by itself** (2026-12-16): somebody with a session taken soon after its
  sign-in can prove one of their own and make it the main one, and one taken off may
  be a past employer's, or the stranger's that the owner threw out. The account's
  other addresses are written to first, beginning with the one proved longest ago. A
  deletion is stopped by a mail from any address that gives the account's id, since
  the person's own may have been taken off. The back office shows the day each was
  proved. An address taken off, or a main one only typed that another took the place
  of, is **kept for 30 days** with its days (`former_addresses`,
  `infrastructure/addresses.py`), still finds the account there, and is among those
  written to: it may be the owner's, taken off by a stranger.

### Changing them

`/api/account/addresses` (2026-12-16). Each change takes a recent sign-in, and
`addresses` in `/api/account/me` lists them.

- **Adding one**, or confirming the main one: `POST /code` mails a code and
  `POST /prove` takes it, in the sign-in that asked. **It opens nothing** until they
  let it. Whoever runs a work mailbox could otherwise read the person's whole timeline. That
  another account has it is said only once the code was right (409
  `ADDRESS_ON_ACCOUNT`). An account has ten at most.
- **Another main one**: `POST /main`, for a proved one. The old one stays if it was
  proved, and is gone if it was only typed. An organisation keeps the address it
  knew somebody by as they joined.
- **Letting one sign in**: `POST /code` with `to_sign_in` mails another code and
  `POST /sign-in` takes it. Another, since one proved long ago may be somebody else's by
  now. An address of the account's alone, and only where signing in by email is on.
- **Removing one**: `POST /remove`, for any but the main one, so the main address,
  once proved, always is. One that signs in is refused (409 `ADDRESS_OPENS_ACCOUNT`) until
  it is stopped, which goes by the rule for the ways in. What is left opens nothing, so no
  older way in has to sign for it.
- Each is one write that asks for what it rests on (`infrastructure/addresses.py`),
  so of two at once neither undoes the other.

### What is mailed

Where the deployment sends mail, every proved address is told
(`beats/api/notices.py`, 2026-12-16) when

- an address is added, removed or made the main one;
- a passkey is added, a sign-in linked, or an address let sign in;
- a way in is removed, is to be removed in seven days, or was to be and is kept;
- an assistant is connected: as its token is made, or, for one that signs in, once it
  has its first and not as it is approved;
- an API key is made;
- a device is paired;
- the authenticator app is turned on or off, is to go off in seven days, or was to and
  stays on; or five wrong codes were typed that day, told apart by whether whoever typed
  them was signing in or signed in.

**A removal that waits begins its week only once that mail was taken by the mail
server** (409 `MAIL_FAILED`). The week is for the owner to hear of it, so one that
nobody was told of would be worth nothing to them. It is the address **proved longest
ago** that has to take it, and the others are written to after it: whoever asks may
have proved one of their own. If that one is dead, it can be taken off the account. With no mail server, or no proved
address, it begins whether or not anybody took a mail, and the app says it on every page. **Nothing else waits
for mail**: it goes after the act and can't fail it, least of all a removal at once,
which is how an owner throws somebody out.

**An address that opens an account is told that itself**, as the account is made with it or
it is let open one somebody already had: one code talked out of its holder is enough for
that, and they would share the account with whoever did it from then on.

**One address that isn't proved on the account is told one thing**: a Google account's
own, where Google keeps it, that the Google account now signs in to an account here. It
is told as the identity is linked, or an account made with another address. Whoever sits
at a browser that is signed in to somebody's Google account could otherwise link it to an
account of their own, and the owner would later sign in to that one and share it. Both of
these are counted 20 a day by the address, since a count by account would be the stranger's to
use up, and under the same 400.

An address just added isn't told of itself, since its holder typed the code, and one
only typed never is: it may be a stranger's. An address taken off is told too, however
much was told that day: it may be the owner's. For the 30 days it is kept it is
also told if a way in is to go, and of nothing else: the three proved longest ago of
those taken off, also where the account has no proved address left, and none of them
has to take it. **No mail
holds a name that somebody typed**, of a passkey, an assistant or a device, since
whoever added it chose it and could have LifePete send their words. Nor does it say
which address was changed: a mailbox at work is not to learn the one at home. After a
removal it says not to sign out yet where the person still is, since what went may
have been their last way in, and to write in where nothing left is theirs. The day a
way in goes is said to the minute in UTC, since by some clocks it goes the day before.

An account is told of 20 changes a day, the last saying that it is the last, and 400
such mails go out a day in all, counted apart from the codes; the log says
`NOTICES_SPENT` at the first one refused. Past either, no removal that waits can begin
until the next day. Two accounts changing back and forth all day could use up
the 400 and keep the others from being told that day.

### Codes sent by mail

Eight digits sent to an address show that whoever types them reads its mail
(`beats/auth/email_codes.py`, 2026-12-16). A passkey sign-up asks for one, where a
mail server is set (`MAIL_SMTP_URL`, `MAIL_FROM`), and so do adding an address, signing
up through a provider that doesn't keep the address it gives, and signing in by email.

- A code works for ten minutes, five tries, and only with the ticket its browser
  was given; one asked for in Settings, only in that sign-in. A try is taken off
  before the answer is looked at, so twenty at once are still five.
- A day allows 30 codes from one network, 10 to one mailbox (a `+tag` and, at
  Gmail, dots count as the same one) and 300 in all, which leaves room under the
  sender's limit for mails that warn people. The network is counted first, so
  that somebody at its limit can't use up anybody's mailbox. The log says
  `MAIL_HALF_SPENT` at 150 and `MAIL_SPENT` when one is refused at 300.
- **Codes that confirm it's you are counted apart**: 30 a day from one network, 10 in a
  sign-in, 100 on an account and 200 in all, with `CONFIRMS_SPENT` in the log at the last.
  Only somebody signed in can ask for one. Anybody can use up a mailbox's ten, and its
  person may need one that day to keep a way in.
- **Why eight.** With the day's 300 all spent on guessing for a year, somebody would get
  into some account with a chance of 42% at six digits and 0.5% at eight. Against one
  mailbox it is 1 in 55 and 1 in 5,500.
- **The day's 300 are the same for everybody.** A share kept for addresses that have an
  account would tell a stranger which those are.
- A count that can't be written sends nothing. A mail that fails is counted.
- `email_codes` keeps the ticket's SHA-256 and the code's HMAC, since eight digits
  under a plain hash are read back in a second. `email_code_counts` is keyed by
  HMACs that change every day, and names neither an address nor a network.
- The mail holds the code in its text and not its subject, which a locked phone
  shows, and nothing that anybody typed. It goes only to what every mail server
  reads as one plain address (`may_be_mailed`).

### Signing up with a code

Where the deployment sends mail, a passkey sign-up shows that its address is
theirs before there is an account (2026-12-16):

1. `POST /api/auth/register/start` mails a code and answers a ticket, the same for
   every address. Nobody learns here who has an account, and the mail says only
   that somebody is making one.
2. `POST /register/code` takes the ticket and the code. Only now is it said that somebody has proved the address already (409
   `ADDRESS_ON_ACCOUNT`). An address that another account only typed stops nobody:
   the new account is made beside that one and reaches nothing of it.
3. `POST /register/options` takes the ticket for the passkey's options, and
   `POST /register/verify` makes the account with its address proved. Reading the
   mailbox doesn't open it: the passkey does, and the address only once they let it.

Options are for one passkey, asked for right before the device is, and can be asked
for again: after a reload, or a passkey that was refused. The account's id is the
same each time, so one account comes of it, and the device puts a new passkey in the
place of the last. That would shut the person out if the last was the one that opens
the account. So there are no options once it is there (409 `SIGN_UP_DONE`); and where
two were asked for at the same moment, in two tabs, the second to finish gets the same
answer and its passkey is kept too.

A web app from before this would go on to the passkey and find no options, so one
that can ask for a code says so (`can_confirm`), and another is told to reload (409
`EMAIL_CODE_REQUIRED`) and sent nothing. With no mail, nothing here happens and the
options come at once. While mail fails, or the day's is spent, nobody new can join but
through Google with an address that it keeps; everybody with a passkey or a linked
identity signs in as always.

The web app keeps the ticket in the tab (`features/auth/lib/signUpWaiting.ts`),
since reading the mail may reload the page.

## Signing in by email

A code sent to an address signs its person in, where the deployment sends mail and
`EMAIL_SIGN_IN` is on (2026-12-16; `routers/email_sign_in.py`). `GET /api/auth/email` says
whether it is, with a 200 either way, since a 404 on a public route is in an alert. An
API from before this has none, which the web app takes for a no.

`POST /start` mails a code and answers a ticket, **the same for every address**. Nobody is
looked up, and the mail says neither that there is an account nor that there is none.
`POST /verify` takes the ticket and the code, and only then says which it is, to somebody
who reads the mail:

| The address | Then |
|---|---|
| signs in to an account | a session, or with an authenticator app on, a ticket for its code |
| is on an account it doesn't sign in to | 409 `ADDRESS_NO_SIGN_IN`, which says how to let it, and to write in if that account isn't theirs |
| is on none | `first_time`: make an account, or let it open the one they have |

- **An address signs in only where its person said so**: by making the account with it,
  by claiming it, or in Settings. Proving one is not saying so (*Changing them*, above).
- **A code signs in once.** One that found nobody is kept 15 minutes for the answer to the
  question, and from then on signs in to nothing, whoever has the address by then.
- **A sign-out everywhere ends the codes asked for before it**, and a suspension is said
  only here, once the code was right.
- **With the app on, its code is asked for after this one**, as after a provider
  (`signed_in`, *The authenticator app*, below).

**Making an account** is `POST /create`, with the ticket. The id is chosen as the code is
sent and the insert decides, so one ticket makes one account, and whoever comes second is
told that it is over and never signed in to it. The address goes in proved and signing
in, with one moment for both. The operator's pause and slow-downs hold here, as the
question is put and as the account is made; asking for a code is never refused by them,
since it isn't known yet whether it is a sign-up. Then comes the offer of a passkey and an
app, as after a provider: whoever can read the mailbox can open the account, and that is
said before it is made.

**Letting it open the account they have** is `POST /api/account/addresses/claim`, once they
have signed in there the way they always do and said so with both named. **It is never put
on an account for having signed in**, for the reason a provider's identity isn't
(*Linking it to the account they have*, below). Asked twice it changes nothing.

**Where an account was made with the address, however spelled, and nobody confirmed it
there** (`unconfirmed`), that is asked about first: most likely it is theirs, and they signed up
before addresses were confirmed. They can sign in to it, or make a new one, which then has
the address. The mailbox's holder is never let into the one that is there: its passkeys
would still be whoever's made it.

### Stopping it

An address that signs in is a way into the account like any other, and is stopped by the
rule for those (*The ways into an account*, below). What goes is that it signs in: the
address stays, proved, and can be taken off after that. Three things are an address's own:

- **It never stops itself at once**, not after 90 days either. A passkey asks for a
  finger or a PIN. A mailbox left open asks for nothing, and whoever sits there could shut
  its person out for good.
- **Codes that run out call its removal off.** Anybody can use up a mailbox's ten a day,
  and whoever needs one to say *Keep it* would be shut out when the week is over. So once
  no code can be sent to it, it goes on signing in, its person is told, and who wants it
  gone asks again. The mail goes after the answer, which would otherwise take longer for an
  address that was to stop, and say so to anybody.
- **Where signing in by email is off, none waits to stop.** Nobody could sign in with it to
  keep it. A removal that would wait is refused (409 `EMAIL_SIGN_IN_OFF`), and those that
  wait are called off as the API starts. One signed for by an older way in is done at once
  as ever.

### Switching it off

It shuts out everybody who has no other way in. *People* in the back office counts them,
per door ([backoffice.md](backoffice.md)). Whoever is still signed in can confirm by mail
that it's them and add a passkey. No release from before this may be served again once
somebody has made an account by email: that one takes it for a sign-up left undone.

### Known, and left

- **Somebody with email alone depends on the sender, and on nobody using up their codes.**
  Ten requests a day from anybody who knows the address keep them out for as long as that
  goes on. The offer of a passkey is the answer to it.
- **That the ten are spent shows that a mailbox was asked for today**, by somebody, to
  whoever asks for one more. It says nothing of an account.
- **While codes are spent the owner can't get in with one to throw a stranger out.** Signed
  in, confirming has a count of its own, which a stranger who is in as well can use up
  from several sign-ins.
- **A dead mailbox that signs in** and was proved longest ago can keep any week from
  beginning, since it has to take the mail (*What is mailed*, above). It can be stopped once
  what they confirm with is 90 days old, or by writing to us.
- **A stranger with one phished code** can make an account with somebody's address, or put
  it on theirs, and wait for its person to use it. The mail to the address says so, and the
  notice and Settings list every way in.

### What an attacker meets

| They try | What stops it | What is left |
|---|---|---|
| Registering somebody's address first | An address nobody proved opens nothing | The label is still wrong on the stranger's own account. Where no mail is sent, it also stops a passkey sign-up with that address |
| Guessing a code | Eight digits, five tries, ten codes a day, all counted in Mongo | 1 in 5,500 a year against one address, at the limit every day |
| A page that asks for the code and passes it on | The authenticator app, where it is on and the page didn't ask for that code too; the mail's words; a mail after any lasting change, and a notice in the app of any new way in; the older way in wins | **A real risk, and the main cost of this door.** The stranger is in, and reads everything, until the owner notices; after 90 days unnoticed they can't be told from the owner. A page can ask for the app's code as well and pass on both. Only a passkey can't be passed on, and NIST does not accept email as a way to authenticate at all |
| Flooding a mailbox | The day's counts by mailbox, by network and in all | Ten unwanted mails a day |
| Using the counts to shut somebody out | Passkeys and providers stay open, confirming it's you is counted apart, and a removal is called off | Whoever has email alone (*Known, and left*, above). 300 a day from many networks do it to everybody, and nobody new can join that day. `MAIL_HALF_SPENT` says it has begun |
| Learning who has an account | One answer and one mail for every address | Where no mail is sent, a passkey sign-up still says that an address is taken |
| A borrowed laptop, signed in | Ten minutes, then it asks who you are | One click, if the mailbox or a provider is open on it too. A passkey is what protects it |
| Taking over the mailbox | The authenticator app. Without it nothing, for an address that signs in: the mailbox is the key | With it, seven days in which nobody looks |
| Turning on an app of their own, to shut the owner out | Any older way in turns it off for seven days, and the mail about it says so | An owner who looks at neither mail nor app for a week |

## A first sign-in through a provider

Somebody a provider vouches for and no account knows is **asked first** (2026-12-16):
make an account, or link this to the one they have. Until then an account was made on the
spot: a person with a passkey who tried the provider's button would have got a second,
empty account and taken their own for lost.

`POST /api/auth/sso/complete` answers `first_time`: who came, and a ticket. What the
provider said waits under the ticket's hash (`sso_sign_ups`,
`beats/domain/sso_sign_ups.py`), and no account is made yet. A web app from before this
can't ask, doesn't say `can_ask`, and is told to reload (409 `SSO_ASKS_FIRST`).

**Nobody is looked up for them.** That an account has the same address is neither said nor
used, since a provider's `email` may be whatever its user typed.

### Making an account

`POST /api/auth/sso/create` takes the ticket and makes the account, and nothing else makes
one of a provider's word. Its address is settled first:

| | The address |
|---|---|
| Google, for a `gmail.com` address or one at a domain it hosts (`hd`), which it says it checked | taken as theirs, with no code |
| any other, also one that Google checked once | shown to be theirs by a code, that one or another: `POST /create/code` |
| where no mail is sent | none asked for, and one is invented |

- Google names those two as the addresses its word is enough for. Whose another one is
  today it can't say. It goes by the issuer, since a provider's id is whatever the
  deployment called it.
- They may take another address than the one Google keeps, with a code.
- An address that another account has proved is refused (409 `ADDRESS_ON_ACCOUNT`), and
  said only to whoever has shown that it's theirs. The question stays open, for another
  address or to link to that account.
- **One question makes one account.** The account's id is chosen with the question, and
  the insert decides. Whoever comes second is told that it is over (400 `SIGN_UP_OVER`)
  and never signed in to what was there first. They sign in again and are let in as
  anybody is.
- The operator's pause and slow-downs hold here (`closed_by`): as the question is put, so
  the page can say it, before a code is mailed, and as the account is made. `allow_signup`
  is asked with them. Linking to an account they have works all the same.

Then the account is offered a passkey, and an authenticator app where there is one to be
had, once and while the sign-in is recent. The provider is its only way in so far, and
whoever loses that account loses this one.

### Linking it to the account they have

They sign in to that account the way they always do, and only then are asked whether the
provider's account may open it, with both named. `POST /api/account/sso/claim` takes the
ticket and a sign-in from the last ten minutes, as linking from Settings does, and is told
by mail and in the notice as that is. **It is never linked for having signed in**: the
browser may hold somebody else's Google account, or the question may have been left there
by somebody else. An account that an employer or a school runs is said to be one, since
whoever runs it can get in with it. Asked twice it links once and says the same.

### How long it waits

Ten minutes, or while a code sent for it works, and never more than 30: what it stands
for is that the provider vouched for them just now. A code that would outlive that isn't
sent. The ticket is in the tab alone (`features/auth/lib/firstSignIn.ts`), so a reload
goes on where it was. It is deleted once an account is made. Once linked it is left to its
time, so that an answer that got lost can be asked for again.

### Back from the provider

- **Each provider has a callback of its own**, `/auth/callback/<id>`, where its
  `redirect_uri` is set; the shared `/auth/callback` is for a deployment with one provider,
  and for a web app that doesn't know the others (`own_callback`). With several behind one
  address, a provider that turned bad could pass its visitor on to another and be handed
  that one's code. The API is told which callback the browser came to and refuses another
  before the code goes anywhere, and compares the `iss` beside the code (RFC 9207), which
  has to be there if the provider says that it sends it.
- Google is asked to let them choose the account (`prompt=select_account`), or a browser
  signed in to one comes straight back with that one.
- A sign-in that the provider didn't confirm is 400 `SSO_REJECTED`, never a 401, which the
  web app takes for the end of a session. Our own client refused by the provider, a wrong
  secret, is 503 `SSO_UNAVAILABLE` with an error in the log, since the person can do
  nothing about it.
- What the provider writes beside an error (`error_description`) isn't shown. It is for
  whoever registered the app, and anybody can make a link to the callback with words of
  their own in it.

### Microsoft, whose issuer is a template

Everybody signs in at one address, configured as
`https://login.microsoftonline.com/common/v2.0`, and the ID token names the directory they
are in as its issuer: a company's, or the one that all personal accounts share.
`MicrosoftSignIn` (`beats/auth/microsoft.py`) is an OpenID Connect provider but for that.

- **The issuer a token may name is made from its own `tid`**, which has to be a GUID, and
  the key that signed it has to be one published for that issuer. Microsoft publishes the
  keys of personal accounts apart, so none of them signs for a company.
- **The person is kept under that filled-in issuer and their `sub`**, which Microsoft gives
  nobody else and each app differently. So another app registered in place of this one
  knows nobody.
- **Its address is confirmed by a code.** Whoever runs a directory writes any address into
  it, and Microsoft says never to go by one. It doesn't say whether it checked it, and the
  page says that.
- **An account in any directory but the personal one is a company's or a school's**, and is
  said to be.
- A deployment for one company configures `https://login.microsoftonline.com/<its id>/v2.0`
  instead, and lets nobody else in.
- **It isn't asked for the person again when they confirm it's them**, though it offers to
  (`prompt=login`; decided 2026-12-16). Whoever sits at the browser can take that out of
  the address, and the claim that would show it (`auth_time`) is not to be had by an app
  that personal accounts may use. Nor would it guard anything: they could sign out, and in
  again with one click, for the same fresh sign-in.

### GitHub, which gives no ID token

It speaks OAuth alone, so `GitHubSignIn` (`beats/auth/github.py`) stands in for the
provider that everyone else is (`beats/auth/oidc.py`), known by its issuer,
`https://github.com/login/oauth`. The rest of this page holds for it.

- **The code buys a token, which reads who it is and is thrown away.** No signature says
  so. The API buys the token itself, with the client's secret and the sign-in's PKCE
  verifier, so a token from anywhere else has no way in.
- **The person is the account's number**, never the username: that can be changed, and is
  then anybody's to take.
- **Its address is confirmed by a code**, Gmail's too. GitHub checked it once, and the same
  mailbox may be somebody else's by now. An app that may not read addresses still signs
  people in, with the box empty.
- **It needs a callback of its own and a secret**, or the API doesn't start. GitHub's
  documents say that it sends `iss`, and call themselves a preview, so a missing one is let
  by and a wrong one refused. The callback is what tells it from another provider, so it is
  never sent to the shared one, whatever the web app asks for.
- **An employer's account** is known by the `_` in its username, before the employer's short
  code. Nobody can choose one with it.
- **Its app is not the one that reads commits** (Settings, *GitHub commits*), whose access to
  repositories would come along. This one reads addresses and nothing else. Connecting
  commits signs nobody in, and signing in connects nothing.
- GitHub refuses a code with a 200, and somebody who has no confirmed address there is told to confirm
  it first.

## The ways into an account

A passkey, an identity linked through a configured provider and an address that was let
(*Signing in by email*, above) each sign a person in. `beats/domain/ways_in.py` is the one place that knows them (2026-12-16): the
sign-ins, confirming it's you, removing one, and `ways_in` in `/api/account/me`,
which the web app goes by and works nothing out from. Until then three files
counted passkeys.

**Removing one is signed for by another, and the older way in wins.**
`POST /api/account/ways-in` takes the act and a passkey's answer together;
through a provider, the act goes with the `confirm` flow and is done as the
browser comes back; with a code by mail it goes beside the code. How recent the sign-in is makes no difference, and no
session has to say which door it was signed in by. Then:

- one that was added **before** the one going removes it at once;
- any other has it go **in seven days**, in which it works as before, every page of
  the app says so, a mail does where one can be sent (*What is mailed*,
  above), and *Keep it* calls it off, signed for by the one that is going, one older
  than it, or the one that asked first;
- two that are **both older than 90 days** count as equally old, and either removes
  the other at once.

So somebody who got in for a minute can't throw out an owner who looks within the
week, and the owner can throw them out at once. The wait is the price: somebody
whose oldest passkey is the lost one has to wait a week to be rid of it. The 90
days are for an account that began with an address or an identity somebody else
runs, a past employer's say; they also mean that a stranger's passkey nobody
noticed for 90 days is as good as the owner's.

- **What would leave nothing is refused**, with 409 `ONLY_WAY_IN`. One that is
  waiting to go doesn't count as one that is left, nor does an identity whose
  provider is no longer configured, nor an address where signing in by email is off.
- **A removal is void once the one that asked for it is gone.** Else a stranger's
  passkey, thrown out, would take the owner's with it a week later. It is also why
  the owner can throw out a stranger who has asked for the owner's only passkey to
  go. The removal keeps when each that asked for it was added (`going.asked_by`),
  which is enough to know them again and says nothing of who signed in how. Asking
  for one that is to go already puts nothing off, and keeps it going should the
  first to ask go.
- **Nothing runs on the day.** One whose seven days are over is deleted as the
  account's ways in are next read, which every sign-in and `/me` do first, so it
  opens nothing after its time. The question is asked again then: if the others
  went meanwhile, it stays. Several that are due go in the order of their days, the
  account read again after each, so that what is left doesn't depend on when
  somebody looks.
- **A suspension holds the days up**, since a suspended person can keep nothing. None
  goes while it lasts, and lifting it gives each its seven days anew, in the order
  they were in.
- **The attempts are counted by sign-in**, not by account (`session_key` in
  `api/rate_limits.py`). A stranger's session could otherwise use up the owner's, and
  the owner has only the week.
- **Two removals at once leave one.** Each first marks what it is after and counts
  what is not marked (`infrastructure/leaving.py`). Two sent together, each
  counting what the other was about to take, used to empty an account. Nothing is
  deleted and put back, since anybody may register a credential id the moment it
  is free.
- **The old routes** (`DELETE /credentials/{id}` and `/sso/{provider}`), which took
  a session and nothing else, answer 403 `REAUTH_REQUIRED` and ask an older web app
  still open in a tab to be reloaded.

An account that is empty all the same is still somebody's, and only a row nobody
was ever signed in to gives way to a sign-up with its address. It is deleted then
and never handed over, since two sign-ups can finish at once, and whoever lost
could have signed in to the row they shared.

## The authenticator app

A code from an authenticator app (TOTP, RFC 6238), asked for after a provider's sign-in or
a code by mail and never after a passkey, which is two things in one already: the device, and what
unlocks it. Whoever wants one turns it on. [PyOTP](https://github.com/pyauth/pyotp)
makes the secret and checks a code; `beats/auth/second_factor.py` is what that leaves to
us.

**It is offered where something would ask for it**: where the deployment has a key
(`SECOND_FACTOR_KEY`) and the account something other than a passkey to sign in with.

### Signing in with it

`POST /api/auth/sso/complete` and `/api/auth/email/verify` give no session but a ticket, and
`POST /api/auth/second-factor` takes it back with a code or a recovery code.

- **Every door but a passkey's ends in `signed_in`** (`beats/api/second_factor.py`), so
  none goes round the app. A test lists whoever makes a session.
- **It asks by the row, not by the key.** An account with a row in `second_factors` has
  the app on, and a row is written only once a first code was typed. A deployment that
  lost its key opens nobody's account by it: codes answer 409 `SECOND_FACTOR_UNREADABLE`,
  with a line of that name in the log, and the recovery codes still work.
- **A code works once**, and so does every earlier one: its step is raised in the write
  that uses it. One step either side is right too, for a clock that is off.
- **A sign-in has five tries and an account 20 a day**, counted in Mongo. Only somebody
  past the first step can spend them. From inside they are counted apart, 20 a day in a
  sign-in and 100 in all, so that a borrowed session can't use up what its person signs
  in with.
- **A recovery code** is 80 random bits, one of ten, kept as a hash and deleted as it is
  used. Nobody guesses one, so they aren't counted and work where the day's tries are
  spent.
- **The ticket** is good for ten minutes, and ends with a sign-out everywhere, with the
  way in the sign-in began with, and with a suspension. The session is as old as the first
  step, so a sign-out everywhere that lands between the two ends it as well.
- A wrong code is never a 401, 403, 404 or 429, for the reason in *Codes sent by mail*. An older
  web app, which can't ask for the code, doesn't say `can_second_factor` and is told to
  reload (409 `SECOND_FACTOR_REQUIRED`).

### Turning it on

`POST /api/account/second-factor/start`, after a recent sign-in, answers a secret and the
same sealed for this sign-in. `/turn-on` takes the sealed one with the app's first code.
Nothing is stored between, so there is no half-finished app. It answers ten recovery
codes, shown once, and **ends every other sign-in**: one that somebody has already made is
never asked for a code. They end right before it is on and once more right after, so that
it is never on beside one, whatever fails. Assistants stay connected.

New recovery codes (`/recovery-codes`) take a code and not a recent sign-in. A recovery code
turns the app off, so a passkey newer than the app would otherwise have it off at once.

The secret is encrypted with AES-GCM and bound to its account (`beats/auth/sealed.py`),
under a key that isn't made from `JWT_SECRET`: changing that one signs everybody out, and
must not lock them out. `SECOND_FACTOR_KEY` takes several, separated by commas: the first
encrypts and all of them decrypt, so a new one goes in front. **Keep it with the backups
and not in them**: a database restored beside another key leaves everybody with their
recovery codes.

### Turning it off

| Signed for with | In its first seven days | After |
|---|---|---|
| a code from it, or a recovery code | at once | at once |
| a passkey older than it, or where both are older than 90 days | at once | at once |
| a provider or an address older than it | **at once** | in seven days |
| anything newer than it | in seven days | in seven days |

- **The first week is for the owner.** Somebody who got in once could turn on an app of
  their own and shut the owner out with it. So for a week it protects less than it will, and
  moving to another phone, which is off and on again, starts the week anew.
- **Codes by mail that run out start it anew too** (`new_until`), where the address is older
  than the app and the week isn't over. Whoever turned on the app could otherwise use up the
  mailbox's ten a day until it was. So anybody who knows the address can keep somebody's app
  in its first week, and one that is past it stays past it. A suspension or a closed door
  doesn't hold this week up.
- **After it a provider or an address waits**, since whoever has the provider's account or
  the mailbox is who the app is there to stop. Somebody who lost the phone and the recovery codes, and has no older
  passkey, gets past it that way: the other answer is an account closed for good. The
  cost is that whoever has the provider's account does too, if nobody looks for a week.
- **The screen that asks for the code offers it too** (`/api/auth/second-factor/turn-off`,
  with the ticket), since whoever needs it can't get past that screen. It signs nobody in.
- **Turned off at once there, none can be turned on for a day** (409 `SECOND_FACTOR_LATER`).
  A stranger who is signed in could otherwise put theirs straight back, which ends the
  owner's sign-ins too, until the week that the owner's own way in had left was over. Off by
  any other door it can be turned on again at once, for a new phone.
- **A code from the app calls the wait off**, wherever it is typed, and stops it from
  beginning if it is typed while the mail that tells of it is still going out (409
  `SECOND_FACTOR_KEPT`). A recovery code does only
  at `/api/account/second-factor/keep`: whoever lost the phone may be signing in with one
  while they wait. So does a passkey or a provider older than the app, or the one that
  asked first, through the same act as for a way in.
- **So does a code typed when the day's tries are spent**, right or wrong. Whoever asked
  for the app to go could otherwise use them up each day, and the owner's right code would
  be refused until the week was over.
- **The ways in are settled before it.** Where a way in that asked for the app to go is
  itself due by the time somebody looks, it goes first and what it asked for with it: the
  app stays on, even if it was due the earlier of the two.
- The rest is as for the ways in: the week begins once the person was told, is void once
  nothing that asked for it is left on the account, and starts anew after a suspension.
  Nothing runs on the day. The app goes as it is next asked after, which a sign-in does
  first, and that is mailed.

The app is no way in: where the last one is kept (409 `ONLY_WAY_IN`) it doesn't count.
**Never roll the API back to a release without it once somebody has turned it on**: that
one doesn't know the row, and a provider alone signs in again.

Nothing records that a code was used, beyond the step of the last one and the day's
counts. For its ten minutes the ticket also holds the date the way in was added, which the
table goes by.

## The notice of a new way in

The web app says when an assistant was connected, an API key made, a passkey added, a sign-in
linked, an address confirmed or let sign in, or an authenticator app turned on, until the person answers
that it was them or takes it away (2026-12-15, addresses and the app since 2026-12-16). Mail tells them too, but only where
it is sent and an address was proved before (*What is mailed*, above), so this is
where everybody else hears of it. It is one notice for all six
(`ui/client/widgets/new-access`), on every signed-in page but the two where the
person is answering an assistant. The assistants' part was decided first, in
[mcp.md](mcp.md), 105 to 108, and the others follow it:

- **What was said is kept in the browser, never on the server**, where somebody
  signed in elsewhere could dismiss it. Each kind has a memory of its own, for
  each account (`told.ts` in `ui/client/features/auth`). A browser with none
  says those of the last 14 days; one with a memory says any it does not know,
  however old.
- **A passkey is known by when it was added**, not by its credential id.
  Whoever adds a passkey chooses that id, so a stranger could remove one the
  person's browsers know and add their own under the same id. A linked sign-in
  goes by `linked_at`, which no later sign-in changes, and an address by when it
  was proved and, for news of its own, by when it was let sign in. Where both were one
  moment it is said once.
- **What was made in this browser is not said in it**, the way in an account was
  made with included: the browser that signs up knows it. Another browser used
  within 14 days says that one once. It is not guessed to be the oldest there
  is, since a stranger may have removed the older ones. An assistant that signed
  in is said even where it was let in ([mcp.md](mcp.md), 108).
- **It says to remove a passkey, a linked sign-in or an address that signs in before
  signing out everywhere**, which none of them ends with. Where the new one is the only way in
  left, which can't be removed, it says instead not to sign out and gives the
  address to write to (`CONTACT_EMAIL`). Adding a passkey of their own would not
  help: it is the newer one, which the stranger's removes at once.
- **One that is to go is said first**, with *Keep it*, and in place of what is new,
  since the two don't fit a phone together. It can be put away only until the app
  is opened again, and no browser remembers that it was: whoever asked for the
  removal may have used this one.
- **An address that was only confirmed signs nobody in**, so where one is all that is new
  the notice says to remove it and sign out everywhere, in either order. One that was
  stopped is still on the account, and the notice says to remove it too if it isn't theirs.
- **An authenticator app is to be turned off before anything else**, or signing in
  again would ask for a code that is not theirs. Beside something else that is new it is
  named, so that nobody turns their own off for a stranger's passkey. That one was turned
  off is said too, in a browser that knew it and didn't do it.
- **The offer to confirm the main address** takes the notice's place when it has
  nothing to say: once for an account in a browser, where mail is sent and the
  address was only ever typed. It is an offer, and the account works without it.
- A passkey's name is at most 100 characters, so that none can make the list too
  long to read.

What it does not catch:

- One added in the browser the person themselves uses, in Settings on a laptop
  left open, is taken for theirs and not said there. Another browser of theirs
  says it. A script injected into the page could write the browser's memory too.
- One added and removed again before the app was next opened, and, in a browser
  with no memory yet, one older than 14 days.
- A passkey or a linked sign-in **removed at once**, or an address stopped so, which takes an
  older way in, or one as good as it after 90 days. A proved address is told by mail.
- A paired device. Pairing takes a recent sign-in, and a device stays paired
  when everything is signed out. They are listed in Settings, and a proved address is
  told by mail.

## Staying signed in

A session token lives for an hour, and an open tab swaps it for a new one before it
ends, so whoever closes the app signs in again when they come back. Since 2026-12-27 a
person can say that a device is theirs: they then stay signed in until **30 days** go by
without opening the app. The token (the `stay` claim) is swapped once a day while the app
is used and lives for 31 (`STAY_TTL`), since the last visit may be up to a day after the
last swap.

- **It is asked for, never assumed.** The box on `/sign-in` starts unticked, each time,
  and is good for every way in: what was ticked is kept in the tab while a provider's
  page or a code by mail comes between. Settings → Security → *This device* changes it
  later.
- **One route, after the sign-in**: `POST /api/account/stay-signed-in` with `stay`
  answers the token that takes the place of the one presented. No door knows of it, so
  a new one needs nothing for it. If it fails, the person is signed in for an hour, and
  is told.
- **It takes a fresh sign-in** (above), since it makes a session last. Stopping takes
  none, and begins a sign-in of its own for the hour: the one before is ended as a logout
  ends it, so that no copy of the long token goes on, on any instance.
- **It opens nothing.** `auth_time` is still when they signed in, so each route that
  asks for the last ten minutes asks somebody who stays signed in too, and a sign-out
  everywhere ends the session as it does any other. That is what to do about a lost
  device, and Settings says so.
- **What it costs.** A token copied off a device used to be good for an hour, unless
  whoever had it kept swapping it, which they could for ever. Now it is good for a month
  without that. A refresh token beside a short one would not change it: both would lie
  in the same storage.

A token that was swapped goes on for one minute (`REPLACED_GRACE`), where it used to end
at once: a browser that opens four tabs in the morning has each of them swap the same
token, and the later ones were refused and signed the person out. Confirming it's you still ends the
old one at once. Both are kept in the memory of the instance that made the swap: on
another, or after a restart, a copy of a replaced token is good to its own end, unless the
sign-in is ended. The tabs take up what another one stored, for the same account, as it is
stored: a tab left with the old token would bring back, a day later, what was turned off.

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
31 days, the longest a token lives, plus the cached lookup's TTL below, past which
no token of that sign-in can still be unexpired, since no instance refreshes one
after reading the entry. It is as long for a sign-in of an hour: there may be a
token of it that stays signed in. It is moved to the
end of its day (UTC), so that the entry does not say at what time somebody stopped
working. The middleware refuses a token whose sid is listed (401
`INVALID_TOKEN`). Every write drops the entries past their `until`, so the
list holds about a month of logouts, and the day's first request drops them too. It is not a field of `User`, so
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
  `/api/beats`, one over the daemon's `POST`s under `/api/signals`, one over
  `POST /api/export/import` and `POST /api/time-import`. The global defaults are settings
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
  the SPA's usage bar and the refusal agree. Both count this month's rows of
  `llm_usage`, so those stay until the month is over when a person deletes
  the coach's data (`DELETE /api/coach/data`), and then go by themselves. A
  call is written down before it is made and put right after it, so a month
  can be passed only by what is under way when it is spent: three calls of an
  account in an instance, of 600,000 bytes at most (`coach/gateway.py`). A
  question has 4,000 characters at most (`coach/chat.py`).
- **`webhooks_disabled`** turns an account's webhooks off at dispatch —
  registered ones fall silent — and answers 403 `WEBHOOKS_DISABLED` on
  create. On the account, not the webhook, so deleting and re-creating the
  same URL gets around nothing; `Webhook.active` stays the owner's own flag.
  Where a webhook may be sent at all is [webhooks.md](webhooks.md).

## What an account can hold

Many reads go over everything an account has, so without a ceiling one account decides how long
a request takes, for itself and for everybody on the same instance. A contract is the dear part:
its balance is counted from the first day at each read. So there is room for so much and no more
(`domain/ceilings.py`, 2026-12-25), each past what anybody works with:

| What | At most | Refused with 409 |
|---|---|---|
| Projects of one's own, archived ones included | 1,000 | `PROJECT_LIMIT` |
| Work contracts of one person, archived projects included | 30 | `CONTRACT_LIMIT` |
| A contract's terms, and its first day | 100, from 1950 on | `CONTRACT_OUT_OF_RANGE` |
| Organisations one person owns, asked when they make one | 20 | `ORGANISATION_LIMIT` |
| Projects of an organisation, connected ones included | 1,000 | `PROJECT_LIMIT` |
| Webhooks, each of which is called at every start and stop | 20 | `WEBHOOK_LIMIT` |

- **Only what is new is refused.** An account past a ceiling keeps what it has and goes on editing
  it, a contract from before the limits included, so lowering a number takes nothing away. Being
  made an owner of one more organisation is not refused either: it is how one is handed over.
- **A backup is asked as a whole** before its first write, so a refusal leaves nothing half
  restored.
- **An employer's contract is counted against those the person has in organisations**, over every
  one they are in, and is the employer's 409. Not against their own: a refusal would tell the
  employer of private jobs. So the two together can pass 30, while a contract of one's own is
  counted against both.
- They are code and not settings, on every deployment alike. Two writes at the same instant may
  pass by one, which does no harm.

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
