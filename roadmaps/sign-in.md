# More ways to sign in: by email, and through Google, GitHub and Microsoft

Asked for by the owner on 2026-12-15. Today a person gets into LifePete with a
passkey, or through an OpenID Connect provider where one is configured, and
lifepete.com configures none. This adds two doors beside the passkey: **a code
sent by email**, and **social sign-in**, and behind those two **a code from an
authenticator app** for whoever wants it. The passkey stays, stays the one the app
recommends, and is never asked for a second step.

**What comes first.** The mail: every sign-up is to confirm its address, so it comes
before Google as well as before the email door. Cloudflare is to send it and
`mail.lifepete.com` is set up there (2026-12-16); nothing has been sent yet.

**Status:** a plan. What the owner has decided is listed first below. Everything
under *For the owner to decide* is a recommendation, and the rest follows from
it. The faults found while writing this were fixed on 2026-12-15, before any of it.

---

## The short version

| | Email code | Google | GitHub | Microsoft | Apple |
|---|---|---|---|---|---|
| Built today | nothing | all but the settings and the question before an account is made | no | one company's accounts only | no |
| Needs | a mail provider, DNS, new code | a client ID | a small adapter | a change to one check | the most code |
| Cost | cents a month at today's size | none | none | none | 99 USD a year |
| Step | 2, 3 and 6 | 5 | 7 | 8 | later, if ever |

Three rules hold the design together:

1. **An address is a label until its holder has proved it.** No address in
   `users.email` has ever been verified, so none of them opens anything. A
   person proves one by typing a code sent to it, and only a proved address can
   be a door.
2. **Nothing is ever joined by matching.** A Google account with the same
   address as a LifePete account is not linked to it. The person is asked, and
   links it by signing in to both.
3. **One place knows the ways in.** Whether the last one can be removed, what
   can confirm it's you, what Settings lists and what the operator sees are all
   answered by one function, not by counts of passkeys in several files.

## Decided by the owner, 2026-12-15

- Signing in by email and through social accounts, beside the passkey.
- **Every sign-up confirms its email address**, whichever door it comes through.
- **The second factor is an authenticator app**, checked by an established
  library. Never a code by email, and never one by phone, which costs money and
  can be taken over with the number.
- **A passkey signs in by itself.** It asks for no second step, on any account.

## For the owner to decide

| # | Question | Recommendation |
|---|---|---|
| 1 | Does "email-based" mean a code, a link or a password? | **A code.** A password needs a breach check, a reset and a store of secrets, and its reset is an email anyway; "No passwords stored, ever" is on the landing page. A link is opened by mail scanners and lands in another browser, where the page the person came for is lost |
| 2 | Which social providers, in what order? | **Google, GitHub, Microsoft.** Apple only if a phone app ever gets its own sign-in. Facebook, X, LinkedIn and Discord: no |
| 3 | Who sends the mail? | **Cloudflare Email Sending**, if its mail reaches the inbox in a test: the owner already uses Cloudflare and Google Cloud (said on 2026-12-16), and Google Cloud has no service that sends mail. It takes the Workers Paid plan, 5 USD a month, which the owner turned on that day. **Scaleway** (France) if not, or if the mail has to stay in the EU |
| 4 | May an email code do everything a passkey can: add a passkey, connect an assistant? | **Yes**, with 5 and 7. Somebody who lost their only passkey gets back in no other way. **The cost, where no authenticator app is on: one code typed into a phishing page lets a stranger in,** and without 7 they could add a passkey of their own, remove everything of the owner's, and keep the account for good |
| 5 | May LifePete also send security mail? | **Yes**, to the person's proved addresses: a passkey, sign-in or address added or removed, an address allowed to sign in or no longer, the main address changed, the authenticator app turned on or off or asked to be, five wrong codes from it, an assistant connected, a device paired. A removal is also told to the address removed. Nothing else: no reminders, no news, no invitations. One thing to settle: the draft terms promise a mail 30 days before they change (`roadmaps/legal/terms.md` § 11). Either that and the notice that a door is closing join this list, or the terms say *in the app* only |
| 6 | Does an address a person proves open their account? | **Only if they say so**, for every address but the one an account was made with by email. Whoever runs a work mailbox could otherwise read their whole timeline |
| 7 | What does removing a way in take? | **A recent sign-in**, as adding one does (asked on 2026-12-15, not answered yet), **and the older way in wins**: one can remove at once only what was added after it, and removing an older one waits seven days, in which the older one can cancel. So a stranger who got in can't throw out an owner who looks within the week, and the owner can throw them out at once. The cost: somebody whose oldest way in is the lost one waits a week, and a work address that began an account is hard to take from an employer (*Removing a way in*, below) |
| 8 | Is anybody's signed processing agreement in force? | If so, its sub-processor clause owes them notice, and time to object, before step 3 sends anything (`roadmaps/legal/dpa.md`) |
| 9 | Is the authenticator app optional? | **Yes, and offered** to whoever signs up by email or through a provider, beside the passkey. Required, it would send away people who only want to track an hour, and a lost phone would close more accounts than it saved. An organisation that asks it of its members is a later question |
| 10 | What when the phone and the recovery codes are both lost? | **A passkey older than the app turns it off at once. Without one, it goes off after seven days**, told to every proved address and in the app, and the app's code cancels it. The cost: whoever reads the mail of somebody who doesn't look for a week gets past it. The other answer is that the account is closed for good, as a lost only passkey's is |
| 11 | Is Google's word enough for an address that Google itself keeps? | **Yes, for `@gmail.com` and Workspace addresses**, the two cases Google says its claim can be relied on. Every other address, and every other provider's, is confirmed by a code. Asking everybody for a code is the simpler rule and one more step |


---

## How it looks to a person

One page, `/sign-in`, replaces the dialog over the landing page. It serves both
somebody new and somebody returning, because the person often doesn't know which
they are.

```
            Sign in to LifePete

   [  Continue with a passkey              ]   <- recommended

   [G Continue with Google                 ]
   [  Continue with GitHub                 ]
   [  Continue with Microsoft              ]

   ---------------- or ----------------
   Email  [                              ]
          [  Email me a code             ]

   No account yet? Any of these makes one.
```

- **By email:** address, then *Enter the code we sent to ana@example.com*, in
  the same tab, with *Send another* after a minute. No account yet: it is made
  there and then.
- **A new account by passkey:** address, the same code, then the passkey. An
  account exists only once both have checked out.
- **With the authenticator app on:** after the email code or the provider, *Enter
  the code from your authenticator app*, or a recovery code. After a passkey,
  nothing.
- **Through a provider, the first time:** *No LifePete account is linked to this
  Google account.* **Create an account**, or **I already have one**, which signs
  the person in their usual way, then asks *Let the Google account
  ana@example.com open this LifePete account?* before it links them. A new
  account then confirms its address by a code, unless Google keeps it (11).
- **After a new account by email or a provider:** one offer, a passkey first,
  saying why: *If you lose the only way in, nobody can let you back.* An
  authenticator app is offered under it. Both can be skipped.
- **A browser without passkeys** sees everything but the passkey button. Today it
  is told to use another browser.
- **Settings → Security** gains *Email addresses*: the proved ones, which of them
  can sign in, and a way to add, remove and make one the main one. And
  *Authenticator app*: on or off, and new recovery codes. With a passkey and no
  other way in it isn't shown, since nothing would ever ask for it.
- **Somebody who has an account already** sees nothing change until they press
  *Confirm your address*, which the app offers once and Settings keeps. Confirming
  asks one question with neither answer chosen: *Let this address sign me in;
  anyone who can read its mail could too*, or *Only for security mail*. Every
  address added later is asked about the same way.

The Mac and phone apps, the daemon, the wall clock and the VS Code extension need
no change: each is paired with a code from a signed-in browser.

### When a way in is lost

**An account whose every way in is gone cannot be opened again, by anybody.** A
lost passkey with no address allowed to sign in, a lost mailbox with nothing
else, a closed Google account with nothing else: LifePete can't tell who is
asking, so it restores nothing. (A lost authenticator app is not a lost way in:
decision 10.) That is true of passkeys today, and is why a
second way in is offered.

**Switching a door off locks out whoever has only that one.** That goes for
clearing the mail settings, dropping a provider, and letting Microsoft's secret
expire. Count those accounts first and give them notice; the back office shows
the count (step 6).

---

## Architecture

### What holds an account's ways in

```
   passkeys            identities[]             emails[]
   (credentials)       (users)                  (users, new)
   public key          issuer + subject         address, verified_at, signs_in
        \                   |                        /
         \                  |                       /
          `-----------  ways_in(...)  -------------'
                            |
     last one kept · confirming it's you · /me · the notice · the operator
                            |
                  SessionManager.create_session_token
                  (a session does not say which door)
```

`domain/ways_in.py` is new and pure. It takes the account, its passkeys, the
providers still configured and whether the email door is open, and answers two
questions: what signs the person in now, and what can confirm it's them.
`delete_passkey`, `unlink`, removing an address and `/reauth/options` ask it, in
place of the three counts in `webauthn.py`, `sso_accounts.py` and `account.py`.
The web app reads the answer from `/me` and does not work it out again, as it
began to with `signs_in` on an identity.

The two differ between steps 3 and 6, when an address allowed to sign in can
already confirm it's you and can't yet sign anybody in. Counted as a way in that
early, it would let a person delete their only passkey and be locked out.

### Removing a way in

The rule is decision 7's: **the older way in wins.**

- A removal is signed for there and then by one of the account's ways in: the
  passkey, a fresh code, the provider. If that one was added **before** the one
  going, it goes at once. Otherwise it goes in seven days.
- In those seven days it works as before, every page of the app says it is going,
  and *Keep it* cancels, signed for by the one that is going or by an older one.
- Two that are both older than 90 days count as equally old, and either can remove
  the other at once. This is what lets somebody who left a job take their account
  from the work address it began with, if they added a passkey in time. It also
  means a stranger's passkey nobody noticed for 90 days is as good as the owner's.
- Turning off *Let this address sign me in* is a removal.
- One that is waiting to go doesn't count as one that is left, and the question is
  asked again on the day: if nothing else would be left, it stays.
- The seven days start when the mail about them has been accepted, or with the
  app's notice where no mail is sent.

Only the dates the ways in were added are compared, and the waiting removal keeps
the date of the one that asked, so no session has to say which door it used.

### The second factor

A code from an authenticator app (TOTP, RFC 6238), asked for after an email code
or a provider and never after a passkey. A passkey already is two things in one:
the device, and what unlocks it. One that the device didn't unlock, a security key
touched and no more, still signs in alone, as the owner decided.

**The library is [PyOTP](https://github.com/pyauth/pyotp)**: MIT, no dependencies,
released this month. It makes the secret and the address behind the QR code and
checks a code. The web app draws the QR with `qrcode.react`, which it has already,
so the secret goes to nobody else. PyOTP keeps nothing, so what it leaves to us
is what this section is about.

```
  email code right, or the provider's answer checked
        |
  passkey? -- yes --> a session
        | no
  app on? --- no ---> a session
        | yes
  {second_factor: ticket}                     no session yet, and no word of
        |                                     the account but that it asks
  POST /api/auth/second-factor {ticket, code or recovery code}
        |
  a session
```

- **Turning it on** takes a recent sign-in. The secret is shown as a QR code and as
  text, and is on only once a code from it has been typed. Then ten recovery codes
  are shown, once, to save.
- **The secret is kept encrypted** (AES-GCM, bound to the account's id), under a key
  of its own, `SECOND_FACTOR_KEY`, and not one derived from `JWT_SECRET`: changing
  that one signs everybody out, and must not also lock them out. A deployment with
  no key has no authenticator app. If the key is lost, the recovery codes still
  work: each is 80 random bits, kept as a hash and deleted as it is used.
- **A code works once.** The step it belongs to is kept with the secret and raised
  in one atomic write, so the same code can't be used by a second request. One step
  either side is accepted, for a clock that is off.
- **5 tries for each sign-in and 20 a day for each account**, counted in Mongo.
  Only somebody past the first step gets to spend them, so a stranger can't use the
  limit to shut a person out without their mailbox or their Google account. At the
  limit every day for a year, a guess gets in with a chance of about 2%; the owner
  is told at the fifth wrong one.
- **The ticket** is 32 random bytes, hashed, ten minutes, for one account, and dies
  with a sign-out everywhere.
- **Confirming it's you**, from inside, takes a code from the app and nothing more,
  since being inside is the first step. That is better proof than a click on an
  open Google session.
- **Turning it off** takes a recent sign-in and a code, or a recovery code, or a
  passkey older than it. Without any of them it is decision 10's seven days.
- **In its first seven days any way in older than it turns it off at once.** A
  stranger who got in with one phished code could otherwise turn on an app of their
  own and shut the owner out with it. The mail about it says this. So for a week
  after it is turned on it protects less than it will.
- **Both are asked for on the screen that wants the code** as well as in Settings,
  since whoever needs them can't get past it: *I didn't set this up* in the first
  week, *I've lost it* after.
- **No session and no account log says it was used**, as for the doors.
- `/me` says whether it is on. The operator sees how many accounts have it, never
  which, and has no command to turn it off.

### Addresses

The list on the user's record is decided in [account-emails.md](account-emails.md).
This plan builds it and **reverses things that file said**: that an address is not
a door, that a verification message is the only mail, that `users.email` keeps its
unique index, how a pending address is kept, and which removal is refused. Its
text is marked where it changes.

- **`signs_in` on each address** (decision 6).
- **Only proved addresses are unique.** `users.email` has a unique index today,
  which lets whoever types an address first keep it from its holder for good. An
  unproved address becomes a label that two accounts may share, and the unique
  index moves to the address inside `emails`.
- **One normal form:** trimmed, lower case throughout, the domain in its ASCII
  form. Gmail's dots and `+tags` stay part of the address, since they are not ours
  to interpret. `Ana@` and `ana@` can be two accounts today; they stay two, and
  the one that proves the address first holds it.
- **`emails` is written by targeted updates** and is not dumped by `User`, for the
  reason `ended_sessions` is not: `User.update` writes the whole document back, so
  a claims refresh at the wrong moment would undo a proof. An account made by
  email is inserted with its address in the same write; a duplicate there means
  the other of two requests won, and the person is signed in to that account.

**A sign-up proves its address before the account is made.** The address waits with
the sign-up, `webauthn_challenges` for a passkey's and the ticket for a provider's,
and the account is inserted with it already in `emails`. It may sign in only where
the account was made by the email door (6). Three things follow:

- **When the mail is down or the day's is spent, nobody new can join**, by any door.
  Everybody who has an account still signs in by passkey or provider. This is the
  price of the owner's decision, and why the ceiling has an alert at half.
- **An account from before this keeps its unproved label** and is asked to confirm
  it, never made to. So the rules for unproved labels below stay needed.
- **A deployment that sends no mail** can't confirm anything. Sign-up there stays as
  it is today, and the address stays a label.

**Once labels can repeat, an address no longer names one account.** So before the
old index goes (step 2):

- *Invitations.* An address proved on one account matches invitations for that
  account alone. One that is only typed still needs the invitation's link, and
  where the deployment sends mail the list of invitations asks for it to be
  confirmed first. A join request and the list of members mark an unproved one.
- *The operator.* A lookup says for each match whether the address is proved.
  Where two accounts match, the typed confirmation is the account's id.
  `suspend_account.py` takes an id, as `erase_account.py` does.
- *Requests by mail*, to delete an account, stop a deletion, lift a suspension or
  take over an organisation with no owner. One counts for the account that has
  proved the address it came from. Where none has and one account carries it, it
  counts as today. Where several do, the person gives the account's id as well,
  which Settings and the suspension message show. **None of these ever requires
  being inside the account**: a suspended person can't be. PRIVACY.md and the two
  refusals in `domain/accounts.py` say the same.

### Signing in with a code

```
 tab                          API                              mail provider
  | POST /api/auth/email/start |                                     |
  |   {address}                | caps: address, network, day         |
  |                            | keep hash(ticket), hmac(code),      |
  |                            |   address, tries 5, 10 minutes      |
  |                            |---- "Your code is 4821 9035" ------>|
  |<------- {ticket} ----------|                                     |
  | the ticket stays in the tab (sessionStorage)                     |
  | POST /api/auth/email/verify|                                     |
  |   {ticket, code}           | one try taken before comparing      |
  |                            | right: the row is deleted, then     |
  |<-- {token}, {second_factor}|   the table below                   |
  |    or {choice} ------------|                                     |
```

- **The same mail and the same answer for every address**, with or without an
  account, suspended or not, sign-ups paused or not. What is true of the account
  is said only after the code is right, to somebody who holds the mailbox.
- **The ticket ties the code to the tab that asked.** Nobody can be signed in to
  somebody else's account by a link, and the page the person was going to is
  still in that tab. It is 32 random bytes, and the database has its hash.
- **The code is 8 digits**, shown as two groups of four. It is kept as an HMAC
  under a key derived from `JWT_SECRET`: a plain hash of 8 digits is undone in
  seconds.
- **Each code allows 5 tries, and each address 10 codes a day.** Six digits would
  be too few. With a ceiling of 300 codes a day for the whole deployment, all of
  it spent on guessing for a year, somebody would get into some account with a
  chance of 42% at six digits and 0.5% at eight. Against one address it is 1 in
  55 and 1 in 5,500.
- **One ceiling for everybody.** When the day's 300 are spent, every address gets
  the same answer: no code can be sent today. Keeping a share for addresses with
  an account would tell a stranger which those are. Security mail is outside it,
  or a stranger could spend it first and change things unannounced. The sender
  has a ceiling too: Cloudflare lets this account send 1,000 mails a day
  (read on 2026-12-16), which leaves 700 for that.
- **The counts are in Mongo**, on the code's own row and on a row per address and
  day, each changed in one atomic step. The rate limiter in `routers/auth.py`
  counts per instance, forgets when the service scales to zero, and says itself
  that it must not guard a code short enough to enumerate. It stays in front as
  the first line only. The address in a count is a keyed hash, gone after 48
  hours. For the count alone, `+tags` and Gmail's dots are folded, or one mailbox
  could be sent hundreds.
- **A code asked for from inside an account, to an address it has proved, has a
  small limit of its own**, outside the ceiling, so a stranger spending an
  address's ten or the day's 300 can't also stop its owner confirming it's them.
  One asked for to *add* an address counts with the public ones.
- **It is sent within the request.** Cloud Run gives the process no time after
  the answer. Since every address gets a mail, the time taken gives nothing away.
- **A sign-out everywhere ends the codes asked for before it**, by comparing the
  code's time with `sessions_valid_after`.

What happens once the code is right:

| The address is | Then |
|---|---|
| proved on an account, and may sign in | signed in, after the authenticator app's code where it is on. In a browser that doesn't know the account, they first see when it was made and every way into it, however old, with *This isn't all mine*: a stranger with one phished code could have made it and be waiting for them |
| proved on an account, and may not | told so. **Sign in your usual way**, or **that isn't me, or I can't get in**: the address leaves that account, if it still opens nothing there, and a new account is made with it. The account it left is told, and can take it back for seven days by proving it again from inside |
| on an account as typed, never proved | asked: *An account was made with this address, but nobody has confirmed it.* **It's mine**: sign in your usual way and confirm it. **It isn't, or I can't get in**: a new account, which then holds the address |
| nowhere | a new account, unless sign-ups are paused |

From inside an account, proving an address that another account holds moves it the
same way if it opens nothing there. If it does, the person is told to sign in
there and remove it.

Where the person has to choose, `verify` answers with a second ticket, for that
address alone, ten minutes, used once. The choice is made with it, and never with
the address.

The third row is what stops a stranger who registered somebody's address, with a
passkey of their own, from being given that person's timeline later. It is never
resolved by letting the mailbox's holder into the account that is there: that
account's passkeys, devices and assistants would still be the stranger's.

### Social sign-in

The flow in `routers/sso.py` stays: state, nonce and PKCE kept in Mongo, the
callback on the web app, the code redeemed by the API. What changes:

- **A provider becomes a small interface**, with `authorization_url` and
  `redeem`, the second giving an issuer, a subject, a name and an address.
  `OIDCProvider` is one implementation. `GitHubSignIn` is the other: GitHub gives
  no ID token for sign-in, so the code buys a token, the token reads `/user` and
  is thrown away. The subject is the numeric id, never the username, which can
  change hands.
- **A first sign-in asks before it makes an account.** `/complete` answers with
  a ticket, kept ten minutes, when the web app says it can ask. Then `/create`
  makes the account, or `/claim` links it: behind a fresh session, and only from
  the button that names both accounts. Without that button, a stranger could leave
  the question open on a borrowed laptop and have their own Google account linked
  by the owner's next sign-in. An older web app doesn't say it can ask, and gets
  today's behaviour.
- **The provider's address is filled in, and proves nothing by itself**, but for
  the two kinds Google keeps (11): it says its claim is authoritative for Gmail and
  Workspace addresses only. Microsoft says never to use its own for authorization,
  and GitHub's was true once. The person can change it, and confirms it by a code.
  It is never compared with anybody's account. Where no mail is sent, a new account
  gets an invented `@sso.invalid` address, as today, with the provider's shown
  beside it. Step 2 takes the provider's name out of the invented ones, those
  already made too, which answers the question left open at the end of #342 in
  [organisation_sso.md](organisation_sso.md).
- **Microsoft's issuer is a template.** Accounts of every company and personal
  ones arrive under `https://login.microsoftonline.com/{tenant}/v2.0`. For that
  one provider, the tenant in the token has to be a GUID, the issuer has to be
  the template filled in with it, and the filled-in one is stored. Every other
  provider keeps the exact match.
- **Two providers cannot be confused for each other.** With several, the
  callback has to show which one answered (RFC 9700, § 4.4.2). Each provider may
  name a callback of its own, `/auth/callback/<id>`, and the API compares it with
  the provider the flow began with. `iss` is checked too where the provider's
  discovery advertises it, as Google's does.
- **A work account is its company's.** Whoever administers a Workspace or an
  Entra tenant can sign in as anyone in it. Linking one says so, for the reason
  an organisation's own provider is never a door.

| | By hand, once | Watch for |
|---|---|---|
| Google | A client in a Google Cloud project of its own, so that its consent page and review stay apart from the calendar's and the back office's; brand check, to show the name and logo | A client unused for six months is deleted, with notice |
| GitHub | A GitHub App for sign-in, with read access to email addresses alone. Not the commit integration's app, whose repository access would come along | – |
| Microsoft | An Entra app, *any organisation and personal accounts*, unverified addresses removed from its claims | The secret lasts 24 months at most, and Microsoft advises under 12. When it expires, Microsoft sign-in stops for everybody. A certificate, which Microsoft prefers, needs code this plan leaves out |
| Apple | Programme membership, a Services ID, a key, the sending domain registered for its relay | It posts to the callback, which a static page can't read; the secret is a signed token of six months |

### Confirming it's you

Adding a passkey, linking a sign-in, connecting an assistant and now pairing a
device, changing an address and removing any way in take a sign-in from the last
ten minutes
([docs/account-controls.md](../docs/account-controls.md) § *Fresh sign-in*). An
account with no passkey can do that today only by signing out and in again.

- `/reauth/options` answers with the ways this account has: a passkey, a code from
  the authenticator app, and only where that is off, a code to an address that may
  sign in or its provider. The web app offers the passkey first.
- A code for this is bound to the session that asked as well as to the tab, and
  answers with a token for the same sign-in, as the passkey's does.
- Through a provider it is a third kind of flow, `reauth`, finished by the same
  session and only by an identity already linked. **Microsoft can be made to ask
  for the person again. Google and GitHub can't**, so for an account with only
  those, confirming shows that this browser is signed in to the provider and no
  more.
- It answers 409 `NO_PASSKEY` to an older web app, as it does now.

### The mail

- **A `MailSender` port with one method**, and one implementation: SMTP over TLS
  with the standard library, in a thread. It serves lifepete.com, somebody
  self-hosting with a mail server of their own, and the test catcher alike. Plain
  text, no pictures, no tracking, no link that signs anybody in.
- **Off unless set.** `MAIL_SMTP_URL` and `MAIL_FROM`, both or neither, checked at
  startup. A deployment that never sets them has no email door, no address
  section and no security mail, and everything else works as today.
- **Sent from a subdomain used for nothing else** (`mail.lifepete.com`), with SPF,
  DKIM and DMARC. They are there since 2026-12-16: Cloudflare made them when the
  subdomain was added with its CLI (`cf email-sending subdomains create`), and
  keeps them itself, so they are not in `terraform/cloudflare.tf`, where another
  sender's would go. `lifepete.com` itself has none. Replies
  reach a person.
- **The codes' mail names the site and says what nobody will ask:** *If you
  didn't ask for this, ignore it. Nobody from LifePete will ever ask you for this
  code.*
- **An address that bounced is shown to the operator, who can clear it.** A sender
  stops writing to one without a word, Cloudflare for a week or for good, which
  would end an email-only account's way in. Its list can be read and changed over
  its API.
- **The keys stay apart.** A Cloudflare token that sends can send as any domain set
  up on that account, so it gets that one permission and is not the one Terraform
  has.

| | Cloudflare | Scaleway | Amazon SES | Resend, Postmark |
|---|---|---|---|---|
| Already used here | yes, for the domain's DNS and the home page's visitor count | no | no | no |
| Held in | not said; a US company, whose processing agreement covers transfers | France | the region chosen | the US |
| The text of a mail | kept about 7 days for a preview, which is on at first and has been turned off | deleted once delivered, up to 3 days if held, 7 days in backups | not kept, by AWS's forum answers; its documentation doesn't say | kept 30 and 45 days |
| Open and click tracking | its documentation doesn't mention any | does not exist | off | off |
| Cost | 5 USD a month with 3,000 mails, then 0.35 per 1,000 | about €0.25 per 1,000 (from search results; its price page could not be read) | 0.16 USD per 1,000 | free, 15 USD a month |
| Against it | **in public beta since April 2026**: no promise of support or of being up; raises its daily limit by rules it doesn't publish; doesn't say how long it keeps who was written to | no independent word on how well it reaches inboxes; keeps who was written to and when while the domain is active | a US parent; a review before it sends to strangers | a sign-in code kept for weeks |

A sender in beta is bearable because the plan needs little of it. All of them take
SMTP, so leaving one is two settings and the domain's records. While mail is down,
passkeys and social sign-ins that are already there still open their accounts; new
sign-ups and email codes wait.

### What an attacker meets

| They try | What stops it | What is left |
|---|---|---|
| Registering somebody's address first | An unproved address opens nothing | The label is still wrong on the stranger's own account. Where no mail is sent, it also still stops a passkey sign-up with that address |
| Guessing a code | 8 digits, 5 tries, 10 codes a day, all counted in Mongo | 1 in 5,500 a year against one address, at the limit every day |
| A page that asks for the code and passes it on | The authenticator app, where it is on and the page didn't ask for that code too; the mail's words; a mail after any lasting change, and a notice in the app of any new way in; the older way in wins (7) | **A real risk, and the main cost of this door.** The stranger is in, and reads everything, until the owner notices; after 90 days unnoticed they can't be told from the owner. A page can ask for the app's code as well and pass on both. Only a passkey can't be passed on, and NIST does not accept email as a way to authenticate at all |
| Flooding a mailbox | Caps per address, per network and per day | Ten unwanted mails a day |
| Using the caps to shut somebody out | Only the email door shuts; passkey and provider stay open, and confirming it's you has its own count | **Ten requests a day, from anybody who knows the address, keep an account with email alone shut out for as long as they go on.** 300 a day from many networks do it to everybody. The alert at half the ceiling says it has begun |
| Learning who has an account | One answer and one mail for every address | Where no mail is sent, a passkey sign-up still says that an address is taken |
| A borrowed laptop, signed in | Ten minutes, then it asks who you are | One click, if Google, GitHub or the mailbox is open on it too. A passkey is what protects it |
| Taking over the mailbox | The authenticator app. Without it, nothing, for an address that may sign in: the mailbox is the key | With it, seven days in which nobody looks (10). The person can leave email off as a door |
| Turning on an app of their own, to shut the owner out | Any older way in turns it off for seven days; the mail about it says so | An owner who looks at neither mail nor app for a week |
| Stopping everybody's sign-ups | The caps per address and network; the alert at half the ceiling | 300 requests a day from many networks, and nobody new can join that day |

---

## Work

Each step ships by itself, and leaves the product whole if the next never comes.
S, M and L compare the steps with each other. Mail comes before any new door,
because every sign-up confirms its address; the authenticator app comes before
them too, so that nobody has a door it should guard and no guard. GitHub and
Microsoft can go in either order after step 5.

### Left over from before (S)

- A sign-up checks that the address looks like one, and refuses `.invalid`.
- Two first sign-ins at once through a provider, and a provider unlinked and used
  again, answer properly and not with a 500.
- A browser without passkeys is shown the providers.
- A sign-up that the API refuses after the device made its passkey (the five
  minutes were over, say) leaves that passkey on the device, where it is offered
  beside the working one and signs nobody in: each start makes a new account id.
  Confirming the address first (step 3) gives a place to keep one id for the retry.

### Step 1: one place for the ways in (M)

- `domain/ways_in.py`, with everything that counts passkeys today asking it, and
  `/me` answering it.
- Confirming it's you through a provider, and removing a way in by the rule above
  (7). They ship together, and before any new door: from here on one click on an
  open Google session can make an old sign-in fresh, and that must not be enough
  to throw the owner out. Passkeys and linked sign-ins both have the date they
  were added.
- The session token loses its `email` claim, which nothing reads, and the
  browser's per-account storage keys move from the address to the account's id.

### Step 2: addresses (M)

Nothing a person notices. In this order:

1. The invitation rule and the operator's changes under *Addresses*, with
   PRIVACY.md's wording on requests by mail.
2. `users.emails`, its unique index and the normal form. **A passkey sign-up stops
   deleting an abandoned row** (`_was_abandoned` in `routers/auth.py`): an
   account made by email has neither a passkey nor an identity, so left in place it
   could delete one nobody has been back to. No such row is made since 2026-12-15; the old
   ones, with no way in of any kind, are deleted once, after a count has been looked
   at.
3. **The release that drops the unique index on `users.email` does nothing
   else**, and is the oldest one that can be gone back to: an older API builds
   that index as it starts, and can't once two accounts share a label.

A passkey sign-up with an address that another passkey account has typed is
refused today. Where the deployment sends mail that refusal goes with step 3; the
cost is that somebody who forgot their account can make a second, empty one.

### Step 3: the mail, and confirming an address (L)

From here a passkey sign-up confirms its address. So mail goes to any address a
stranger types, and every cap ships here.

- Choose the sender: a trial from a Cloud Run revision to Gmail, Outlook, Yahoo,
  iCloud, Proton and GMX, looking at whether it lands in the inbox. It also
  settles whether Cloud Run lets SMTP out on 465, the one port Cloudflare takes,
  which Google documents for its network but not for Cloud Run. If it doesn't,
  Cloudflare also takes mail over HTTPS.
- `MailSender`, the settings, DNS, a mail catcher in `api/compose.yml`, bounced
  addresses in the back office, and an alert when sending fails or the day's mail
  passes half its ceiling.
- The codes' collection with its HMAC, tries, counts and ceilings, and its
  sentinel in `TestOperatorWall`.
- The passkey sign-up's code, between the address and the passkey. The web app that
  can ask for it ships first; an older one, open in a tab, is told to reload.
- *Email addresses* in Settings, the offer to confirm with its question (6), the
  main address changeable, security mails (5), a fourth kind in the notice of a
  new way in, and a code as a way to confirm it's you.
- Pairing a device takes a recent sign-in. A paired device outlives a sign-out
  everywhere, so it is the quiet way for a stranger to stay.
- **Before the first mail is sent:** PRIVACY.md (*"sends no email"*, the provider
  and what it keeps), DATA.md, the sub-processors in `roadmaps/legal/dpa.md` and
  the notice that may be owed (8), and decision 11 in docs/organisations.md.

### Step 4: the authenticator app (M)

- PyOTP, `SECOND_FACTOR_KEY` in Secret Manager and in the self-hosted example, the
  secret and the recovery codes on a row of their own (`second_factors`), and
  `/second-factor` behind its ticket.
- *Authenticator app* in Settings, the code's screen after a sign-in, and the app's
  code as a way to confirm it's you.
- Turning it off, its first seven days and the seven-day wait (10), by the rule
  step 1 built.
- A self-hosted deployment with a provider has the use of it at once. On
  lifepete.com nothing asks for it until step 5, so Settings doesn't show it yet.
- PRIVACY.md and DATA.md: the secret, the recovery codes, the counts. It goes with
  the account, and is in no export.
- **Done when** a passkey sign-in on an account that has it is asked for nothing; a
  code used twice, at the same moment too, works once; a provider's answer gives no
  session without it, in every route that gives one (step 6 adds the email code to
  that test); and a stranger's is turned off by the owner's older way in.

### Step 5: Google (M)

- The `/sign-in` page, with the passkey and the providers. Everything that sends
  a signed-out person to `/` sends them there.
- The question before an account is made, its address confirmed (11), the callback
  for each provider, and `iss`.
- The offer of a passkey, and under it the authenticator app, after a new account.
- Terraform: the providers as one secret and the redirect address, which have to
  arrive in the same revision, since the API won't start with one alone. The
  secret's container first, then its value by hand, then the reference to it.
- **Before the provider is switched on:** PRIVACY.md, DATA.md, the landing page's
  *Passkey-only*, the README, the two legal drafts, and the Play Console's answer
  on how accounts are made (`companion/store/README.md`). Switching it on is a
  setting, so it can be the last thing done.

### Step 6: signing in by email (M)

- The two public routes, the four outcomes above, and the code's screen on
  `/sign-in`.
- A test that a passkey sign-up with the address of an account made by email does
  not reach that account.
- The operator: new accounts by email counted among sign-ups, against the pause
  and the slow-down; how many accounts have only one door, per door, as a total;
  wrong codes in the alert on public routes, which does not count a 400 today.
  When a code was asked for, and which door was used, are not shown.
- **Before the route is switched on:** PRIVACY.md's promise that LifePete *"never
  hands the way in to whoever holds"* an address, its *Authentication* section,
  and DATA.md's short-lived collections.
- A Playwright run from the address to the app, reading the code from the mail
  catcher, as `signing-up.spec.ts` does for a passkey.

### Step 7: GitHub (S) · Step 8: Microsoft (S)

An adapter and a button; a template for the issuer and a button. Each with its
registration by hand, and each a setting to switch on. The button for GitHub sits
apart from the commit integration of the same name, and says which it is.

### Step 9: what proved addresses make possible (S)

- An invitation can be taken by an account that has proved its address as any one
  of its addresses, and not only the main one. An address that is only typed still
  takes it with the link, unless somebody else has proved it: matching proved ones
  alone would strand everyone invited before they confirmed.
- #341, an organisation's own domain, is no longer blocked. It stays the epic's.

### Later, and why not now

- **Apple.** The most work for the fewest people, and nothing asks for it: the
  store's rule on offering an equivalent (4.8) is about apps that sign people in,
  and the companion is paired with a code. Put a sign-in inside it and the rule
  applies.
- **Google's alerts of a hijacked account.** They require ending the sessions
  Google opened, and no session says who opened it.
- **A link beside the code**, for the same browser, with a button to press.

## What must not happen

- **Never sign anybody in to an account by an address it has not proved**, and
  never clear an address, or decide who holds it, by which account is older.
- **Never link by a matching address**, whatever the provider says of it. The
  test `test_the_same_email_does_not_reach_an_existing_account` stays.
- **An organisation's provider is not one of these doors**
  ([organisation_sso.md](organisation_sso.md)). It is never offered on
  `/sign-in`, and it keeps callbacks of its own.
- **No session and no account says which door was used.** #342 rests on it. Three
  short records come near it, and PRIVACY.md names them: the host's log of
  requests (30 days, no account in it), the count of codes per address and day (a
  keyed hash, 48 hours), and the mail provider's log of who was written to.
- **No mail but codes and security notices.** Reminders wait for push
  ([server-push.md](server-push.md)), and an invitation is still a link its
  sender passes on.
- **No address, code or ticket of ours in a URL.** Cloud Run keeps every URL for
  30 days.
- **Never ask for a second step after a passkey, and never send one by email or
  phone.** An email code after an email code is the same step twice.
- **No way to a session may go round the authenticator app** but a passkey. Every
  route that makes one asks `ways_in`, and a test lists them.
- **Do not put a new kind of door in `/api/auth/sso/providers`.** An older web app
  draws a button for everything there. Email is announced by a route of its own,
  and a web app that gets a 404 from it shows no email field.

## Still to find out

- How many accounts share an address but for capitals, and how many rows are
  abandoned sign-ups. Production was not read for this.
- Whether a mail scanner ever presses a button, which matters only to the link.
- Whether GitHub's `iss` really arrives, and how long Cloudflare keeps who
  was written to.

The facts on providers were read on 2026-12-15 from their own pages. The ones
this plan leans on:
[Google on its address claim](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token),
[Microsoft on its own](https://learn.microsoft.com/en-us/entra/identity-platform/id-token-claims-reference),
[GitHub issuing no ID token](https://docs.github.com/en/apps/github-authentication-discovery-endpoints),
[NIST SP 800-63B-4](https://pages.nist.gov/800-63-4/sp800-63b.html),
[accounts hijacked before they are made](https://ar5iv.labs.arxiv.org/html/2205.10174),
Cloudflare on [its prices](https://developers.cloudflare.com/email-service/platform/pricing/),
[limits](https://developers.cloudflare.com/email-service/platform/limits/),
[SMTP](https://developers.cloudflare.com/email-service/api/send-emails/smtp/) and
[what it keeps](https://developers.cloudflare.com/email-service/observability/logs/) (read on 2026-12-16),
[PyOTP's list of what it leaves to its users](https://github.com/pyauth/pyotp),
[RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.txt) and
[the App Store's rule 4.8](https://developer.apple.com/app-store/review/guidelines/).
