# The browser extension

> A timer in the toolbar of Chrome, Edge and Firefox for somebody who has never heard of
> LifePete. It works from the first click, with no account. Whoever wants their time on
> another device connects one, and brings in what they have tracked so far.

It is a product of its own and a way to meet the bigger one (decided 2026-12-22: apps people
find in a store, where signing in is optional and the timer works regardless). That order
settles most of what follows: the timer comes first, the account is offered and never pressed.

It is in [Chrome's store](https://chromewebstore.google.com/detail/time-tracker-for-work-hou/pbhpjmjpeigafngofialnidghmpjfkki)
and in [Firefox's](https://addons.mozilla.org/firefox/addon/lifepete/). What it does, for whoever uses it, is
[site/docs/browser-timer.md](../site/docs/browser-timer.md): a change to a label or a rule here changes that page too.

The code is in `browser-extension/`; its [README](../browser-extension/README.md) says how to
build, test and publish it.

---

## Decisions

1. **One place keeps the time, and it is never both.** With no account it is the browser's
   storage (`src/tracker/local.ts`). Once one is connected it is the account, as it is for the
   companion, and the popup is a window onto it. Nothing is merged between the two in the
   background, so there is no conflict to explain. The browser's own sessions stay where they
   are, out of sight, and are back if the account is disconnected or revokes the browser.

2. **A session belongs to the local day it started on, and the week starts on Monday**, with or
   without an account, so connecting one moves no figure. Local colours are the web app's ten.

3. **Installing asks for nothing.** `storage`, `alarms` and `identity` show no warning. The API's
   address is an *optional* host permission, asked for when somebody presses Connect. A permission
   that warns, added to the required list later, would turn the extension off in every browser until
   its owner accepts it, so a feature that wants one asks for it when it is used.

4. **It connects with a pairing code, and nobody has to type it.** The code is the one the daemon and
   the companion use (`/api/device/pair/exchange`). Connect opens the web app's `/connect-browser` in
   a window the browser makes for it (`identity.launchWebAuthFlow`), the person signs in there if they
   have to and says yes, and the page sends the window to the extension's own address with the code
   behind the `#`. The browser gives that address to the one extension and closes the window. The page
   answers only the addresses it lists (`ui/client/pages/connect-browser/extension.ts`), since any
   other extension could open it and name its own. A code can still be typed, which is what a build
   with another id needs. A device token reaches the timer, the sessions and the projects
   its person tracks on, an organisation's among them, but no billing and nothing under
   `/api/organisations`. It takes a fresh sign-in to make, and can be revoked in Settings. Pairing
   also means no password or passkey is ever typed into an extension.

5. **Connecting happens in a tab, not in the popup.** A popup closes when the window for the answer
   opens, and in some browsers when the permission question appears.

6. **A running timer is stopped before connecting**, by its person. Carried along, it could meet
   one already running in the account; left behind, it would run unseen until the browser was
   disconnected.

7. **What was tracked before is brought in only when asked, and said first.** The settings page
   lists each project with its sessions and where they would go: into the account's project of the
   same name, or a new one. **Never into an organisation's project**, whatever it is called: an
   employer reads the hours on those (docs/organisations.md), and a shared name is not consent.

8. **Bringing it in can stop anywhere and go on.** Sessions go one at a time through
   `POST /api/beats/` under the session's own id as `X-Client-Id`, and each is forgotten here only
   when the account has it. A lost answer is therefore no second session, for the 72 hours the API
   keeps the id (docs/companion-offline.md, *Limits accepted*). A 429 is waited out at the pace it
   names. A session the account refuses stays in the browser, and the page says why.

9. **The background is the only writer.** The popup asks and draws: it closes on the first click
   elsewhere and would take a request in flight with it. Changes run one after another; reading
   an account does not wait in that line, and an answer a change has overtaken is dropped
   (`src/tracker/keeper.ts`).

10. **A stop names the timer it stops** (`expected`, as the companion's does), so a popup that has
    not heard of a timer started on another device cannot end it. **Pause is that same stop**, remembered in this browser
    alone, so that the popup offers to go on for the rest of the day. No server knows of pauses:
    the gap between two sessions is the break.

11. **A connected browser asks for the timer every five minutes**, and for everything when the
    popup opens. Browsers stay open all day, and each open one would otherwise be a constant
    caller.

12. **No analytics, not even an install ping.** PRIVACY.md promises none, and the stores count
    installs. The typefaces are in the package because fetching them would tell Google of every
    popup opened.

13. **It follows the system's light or dark**, as the afternoon and the dusk. The web app lets a
    person choose the hour; a popup open for three seconds is no place for that setting. The
    colours are copied from `ui/client/global.css`, as the companion's are.

14. **Only a project has a name to type.** No notes, tags or descriptions, as everywhere else in
    the product. A forgotten timer is put right by sliding its end back, never by writing a time,
    and only ever earlier: later would be time nobody measured. A timer started late is put right
    the same way: its start slides back, by four hours at most and never into the session before
    it. After twelve hours the popup says
    that the timer is still on.

15. **The Firefox build says what it sends** in `data_collection_permissions`: nothing required,
    two kinds optional, asked for in the same question as the API's address. That consent is in
    Firefox from 140, which is why nothing older is supported.

16. **Correcting and looking back are the same with an account and without.** This week stands beside
    the last, with the hours of each project, and a day opens to its sessions. In an account an end
    slides earlier through `PUT /api/beats/` with the session as this browser last saw it
    (`expected`), so one changed on another device is refused and read again, and what an
    organisation has approved is refused in the API's words.

17. **A connected browser asks for the sessions of this week and the last, and no older ones.**
    With the projects and the timer they are what PRIVACY.md names. One exception is named there
    too: the timer's own answer does not say which session it is, so correcting one looks it up on
    the day it began, whenever that was. The API cuts the day and the week to the person's own
    timezone (`date_filter`, `week_of` and `tz` on `GET /api/beats/`), because days of UTC would
    bring others along. The answers are the ones any paired device gets, so more comes with them, such as a project's
    description, goals, GitHub repository and autostart paths, a day job's contract, the sessions'
    notes and tags, and when the last session ended. The extension keeps what the popup shows and
    drops the rest.

18. **The popup is wide, not tall** (asked for by the owner on 2026-12-25). It opens on a laptop, where
    a phone's column was mostly scrolling: the timer lies across the top, and the projects, today and the
    week stand side by side under it, each scrolling by itself. 760 px, where browsers stop at 800 by 600.
    Before the first project it is one question, and narrower. It is measured in Firefox too, which sizes
    a field and a grid in its own way: the first Start button stood outside its panel there and nowhere else.

## Limits accepted

- A connected browser does not track offline: a start or a stop without a network fails and says
  so. The companion's queue is the model if that turns out to matter.
- Self-hosting takes a build of one's own, since the address is in the manifest. Letting anybody
  type one would mean asking for access to every site.
- Deleting a session has no undo; it asks first.
- Disconnecting forgets the token here and does not revoke it, which a device token may not do.
  The page says where to.
