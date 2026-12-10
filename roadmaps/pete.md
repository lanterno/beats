# Pete

LifePete is a play on "life beats", and **Pete** is the product's AI
assistant and mascot (stated by the owner, 2026-12-08). Pete is the coach
grown a name, a face and a voice: the chat, the morning brief and the
weekly memory under `api/src/beats/coach/` are Pete's, and so is anything
Pete says on its own. Code keeps saying `coach` (routes, modules,
collections, the SSE protocol), as it keeps saying `beats`: those are build
identifiers, and the name people see comes from `shared/brand.json`.

Nothing blocks this file's work but the owner's eye on the art. The product
name around Pete is still open (roadmaps/marketing.md, *The two names*);
Pete's name is independent of it, held apart in brand.json for that reason.

## Decided by the owner, 2026-12-08

1. **The coach becomes Pete** everywhere a person reads it: the web app,
   the companion on every platform, the brief, the landing page, PRIVACY.md.
2. **Pete's voice is warm and a bit playful**: first person, light humour,
   and still every number real. The constraints in `COACH_PERSONA` stay:
   no invented data, the contract-aware and biometric-aware rules, the
   brief's length.
3. **Pete is drawn**, as an anime clock character: the owner's image,
   developed in *The character* below.
4. **Pete speaks on its own**: notifications Pete raises without being
   asked (*Pete speaks first*, below). Never a dialog that opens itself
   and never a toast layer: both were removed on purpose in 2026-07 and
   stay removed.
5. **An MCP server for LifePete that Pete talks to**, later: after 1–4 are
   done (*Later*, below).

## The character

A chibi alarm clock, drawn in the logo's colours so the mascot and the
logo are one brand rather than two.

- **The body is the day ring.** A navy rim with the logo's track and its
  gold arc running from twelve to eight, ending in the sun dot, around a
  cream face with the twelve hour marks as faint dots.
- **Anime face**: tall navy eyes with blue irises and two white highlights,
  a lash that flicks outward, soft blush, a small mouth. The face carries
  the mood; the body never changes.
- **Alarm bells as the two "buns"** on top, gold with a highlight, and an
  ahoge (the single springy curl of anime hair) between them.
- **Stubby arms with round cream mittens and two navy feet**, dropped in
  the avatar crop.
- **A cream sticker outline** round the whole figure, which keeps the navy
  parts readable on the dusk sky as well as the afternoon one.

Five moods, each tied to what Pete is doing, so the face is information
rather than decoration:

| Mood | When |
|------|------|
| happy | at rest; the default |
| thinking | a chat reply is streaming, a brief is being written (eyes up, a hand raised, thought bubbles) |
| joy | a goal met, a streak kept (^ ^ eyes, arms up, sparkles) |
| worried | a goal slipping, a balance far over, a very long day (raised inner brows, a sweat drop) |
| sleepy | dusk, a rest day, a nudge to stop (closed eyes, z's) |

The avatar is the head alone, cropped square, for the chat's speaker mark
and the notification icon; it reads down to 20 px.

Its source is a generator, `scripts/gen_pete.py`, not a hand-edited file,
so a change to the eyes is made once and lands in every mood and crop.

## Pete speaks first

Every notification today is raised on the device that shows it
(roadmaps/server-push.md, *What is there now*): the companion from a poll,
the daemon from the desktop, the web app from an open tab. Pete's start the
same way and move to push when push exists.

- **What Pete says is decided on the server**, by rules over figures the
  API already has, never by a model call: cheap, testable, and the same on
  every device. A read under `/api/coach` answers today's things worth
  saying, each with a kind, a mood, a line in Pete's voice and a key that
  says when it is new, and the devices raise them.
- **The person controls what they get**, kind by kind, as server-push.md
  decided for push.
- **First kinds**, all from reads that exist:
  - the brief is ready (exists; now in Pete's voice);
  - a weekly goal slipping: behind the pace the week needs by a day the
    person can still catch up;
  - a goal met (joy);
  - a day job's balance well over, or owed, by Sunday's projection;
  - a timer still running late in the evening (sleepy).
- **Not in the first cut**: anything the coach's model writes unprompted
  (cost, and a model's sentence in a notification is one nobody checked),
  and anything about an organisation's record.

## Work

The rename shipped on 2026-12-08: `assistant_name` in brand.json, stamped
as `ASSISTANT_NAME` by `scripts/gen_brand.py`, every surface's "coach", and
`COACH_PERSONA` in Pete's voice. The art shipped on 2026-12-11:
`scripts/gen_pete.py` draws the five moods and the avatar into
`shared/brand/pete/` and copies them to the SPA and the companion, whose
`Pete` component and widget show him on the chat (his face following the
reply), the brief, Today's card, the web app's navigation and the landing
page.

1. **Pete speaks first**: the read shipped on 2026-12-11 (`GET
   /api/coach/nudges`, api/src/beats/coach/README.md § *Pete speaks first*)
   with four of the first kinds, and the companion raises them, with a
   switch per kind in Settings (companion/README.md, *Notifications*). The
   brief being ready is not a nudge: the companion already raises it from
   its own poll of the brief, in Pete's name. Still owed: the web app
   raising the nudges, with its own switches; and Pete's avatar as the
   companion's notification icon, which needs a PNG of it written beside
   the others `gen_icons.py` rasterizes.
2. **Later: the MCP server** (decision 5): what it exposes, and whether Pete
   reaches the API through it or the server is for other assistants too.
   Not started until 1 is done.
