# Pete

LifePete is a play on "life beats", and **Pete** is the product's AI
assistant and mascot (stated by the owner, 2026-12-08). Pete is the coach
grown a name, a face and a voice: the chat, the morning brief and the
weekly memory under `api/src/beats/coach/` are his, and so are the nudges
he raises without being asked. Code keeps saying `coach` (routes, modules,
collections, the SSE protocol, error codes), as it keeps saying `beats`:
those are build identifiers. The MCP server opens his tools to outside
assistants, and gives them a few that are not his ([docs/mcp.md](mcp.md)).

## Decided by the owner, 2026-12-08

1. **The coach becomes Pete** everywhere a person reads it: the web app,
   the companion on every platform, the brief, the landing page, PRIVACY.md.
2. **Pete's voice is warm and a bit playful**: first person, light humour,
   and still every number real.
3. **Pete is drawn**, as an anime clock character.
4. **Pete speaks first**: notifications he raises without being asked.
   Never a dialog that opens itself and never a toast layer: both were
   removed on purpose in 2026-07 and stay removed.

## The name

`shared/brand.json` holds `assistant_name` beside the product's name, and
`scripts/gen_brand.py` stamps it as `ASSISTANT_NAME` (`assistantName` in
Dart) into the SPA's `brand.ts`, the API's `brand.py` and the companion's
`brand.dart`. The two names are separate values, so the product can be
renamed without Pete, or Pete without the product. `--check` fails on the
name written out in a string literal or JSX text anywhere in the code trees;
the `Pete` component and widget, and prose about him, are not text anyone
reads, so they are no hit.

## The voice

`COACH_PERSONA` (`coach/prompts.py`) makes the model Pete, from the two
brand constants: warm, first person ("I noticed…"), a phrase of humour at
most, no emoji, no pile of exclamation marks, no cheerleading. The warmth is
in how a figure is said, never in rounding it off; every constraint the
coach had stays (no invented data, the contract-aware and biometric-aware
rules, the brief's 120–180 words). Durations are written as the SPA writes
them, "2h 15m", whole minutes rounded half up (`fmt_minutes`, the twin of
`formatDuration`).

## Pete's tools

Pete answers a question about the person's time by calling tools: small reads
over their own data (projects with their kind and id, sessions, the score,
patterns, a search, this week against each goal or contract, today with the
running timer, the nudges he would raise now, a project's past weeks, the
week's plan, vacation, holidays and days off, flow and focus, the person's own
timesheets and requests in an organisation, and the notes outside assistants
left), run by the chat loop inside the API. Past weeks, the plan, vacation,
other weeks' days off, focus scores, approvals and assistants' notes are not in
the context he is given with a question, so he looks them up. The weeks and the
nudges are the project page's figures, read the way the nudges read them, so
the chat, the page and a notification never disagree. Each is defined once, in
a registry (`coach/tools.py`, the handlers in `coach/reads/`), with the
**doors** that offer it: Pete's chat loop, and the MCP server that opens the
same tools to assistants outside LifePete ([docs/mcp.md](mcp.md)). One
definition serves both, so a tool both doors offer answers both with the same
figures; a tool its door does not offer answers as unknown to whoever names it
there. **Pete changes nothing**: every tool of his is a read. The tools that
start, switch and stop the timer, leave a note, and ask for a past session, a
day off or a plan are for an outside assistant the person lets do it (decision
46 in mcp.md). He reads such notes as the next assistant does, with `get_notes`
and beside the sessions they are on, and his instructions call them, like all
stored text, records to report on: a next step an assistant proposed is the
person's to confirm. `resolve_project`, which finds the project of a directory,
is not his either: he does not run in one. Nor are the two that read billing,
which PRIVACY.md promises he is never sent (decision 101 in mcp.md). A tool
also says whether its figures are a project's own: the score, the patterns, the
nudges and focus are not, and an outside assistant limited to some projects is
not offered them. Pete is never limited. The server's resources and prompts are
for outside assistants only. One of them gives what no tool of his does, a day
job's month day by day.

Each answer is built as figures and worded from them. Pete is given the words;
an outside assistant is given both. What mcp.md says of lists and of text
somebody wrote holds for his tools too: a list of sessions stops at 50, or 20
for a search, and gives a cursor for the rest; a note is quoted, kept to one
line and cut at 500 characters, and so is the reason given with a decision; a
session someone in the organisation entered says so, without a name; and a
project name that matches nothing, a range that ends before it starts, an empty
search or more weeks than a tool gives is refused with what was wrong, so that
he asks again and does not report an empty week.

Pete calls his tools directly and never through the MCP server (decided by
the owner, 2026-12-13). Going through it would send each call out to
Anthropic and back to the API, hand a token over on every chat turn, put a
beta in the chat's path and leave behind the chat loop's cap on tool calls
per turn and its per-account budget, for nothing Pete lacks. Pete does not
run outside the app, which is the one case MCP would be his way in.

## The character

A chibi alarm clock in the logo's colours, so the mascot and the logo are
one brand rather than two.

- **The body is the day ring**: a navy rim with the logo's track and its
  gold arc from twelve to eight, ending in the sun dot, round a cream face
  with the hour marks as faint dots.
- **An anime face**: tall navy eyes with blue irises and two highlights, a
  lash that flicks outward, blush, a small mouth. The face carries the mood;
  the body never changes.
- **Alarm bells as two buns** and an ahoge between them; stubby arms with
  cream mittens and two navy feet, which the avatar crop drops.
- **A cream sticker outline**, which keeps the navy readable on the dusk sky
  as on the afternoon one. It is drawn as shapes, not an SVG filter, because
  `flutter_svg` draws no filters.

Five moods, each tied to what Pete is doing, so the face is information:

| Mood | When |
|------|------|
| happy | at rest; the default |
| thinking | a chat reply streaming, a brief being written |
| joy | a goal met |
| worried | a goal slipping, a balance far off, a failed reply |
| sleepy | a timer running late, the month's budget used up, Pete paused or not set up, no brief yet |

`scripts/gen_pete.py` draws him, in code rather than in an editor, so a
change to the eyes lands in every mood and crop: `pete-<mood>.svg` (the
figure) and `avatar-<mood>.svg` (the head, square, legible at 20 px) into
`shared/brand/pete/`, copied to `ui/public/pete/` and
`companion/assets/pete/`; `--check` runs in pre-push and the Brand
workflow. `scripts/gen_icons.py` renders each avatar as a 256 px PNG beside
them, for notification icons, which take rasters.

**Where he appears.** On the web (`shared/ui/pete.tsx`): beside each reply
on the chat page, his face following it (`pages/coach/replyMood.ts`), the
whole figure on the empty chat, the brief card, the navigation, the landing
page. In the companion (`lib/ui/pete.dart`): the chat the same way
(`chatMood`), the brief, Today's "From Pete" card. The companion's
navigation keeps its line icon, since its items are tinted to show which is
selected and a drawing cannot be.

## Pete speaks first: nudges

`GET /api/coach/nudges?tz=` answers what Pete would tell the person right
now (api/src/beats/coach/README.md, *Pete speaks first*, has the contract
and the thresholds): a weekly goal slipping or met, a day job's week closing
more than 10 h over or owed, a timer still running late in the evening.

- **Decided on the server, by rules, never by a model**: the same on every
  device, testable, free of the coach's budget, and never a sentence nobody
  checked. The words are templates in Pete's voice over the project page's
  own figures.
- **Raised on the device that shows it**, as every notification is until
  server push exists (roadmaps/server-push.md): each device polls every five
  minutes and raises a nudge once per `key`.
- **The person controls what they get, kind by kind**: four switches (goal
  slipping, goal met, balance far off, timer running late), on each device.
  - The companion's are on by default, held while the person is in flow, as
    the brief is. Pete's face, in the nudge's mood, is the large icon on
    Android, an attachment on Apple's platforms and the icon on Linux; a tap
    opens Today for a late timer, else Pete.
  - The web app's are off by default and live in Settings → Notifications,
    because a browser notification needs a permission prompt and the prompt
    should come from the person turning a switch on, never from a page
    loading. An open tab raises them while it is visible, with the face as
    the icon; two tabs raise one nudge once (a Web Lock over the raised
    keys, the notification's `tag` as the backstop). A click opens Today for
    a late timer, the project for one about a project, else Pete.
- **The brief being ready is not a nudge**: the companion raises it from its
  own poll of the brief, in Pete's name.
- **Not raised**: anything the model writes unprompted, and anything about
  an organisation's record.
