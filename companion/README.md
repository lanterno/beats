# Beats Companion

Cross-platform Flutter app — desktop tray icon + mobile companion for the Beats time-tracking system.

The companion is for acting — start, stop, see what's running, get nudged — and the web
is for reflecting: heatmaps, reviews, goals, integrations. It is also the only way health
data from the phone can reach the API, since a browser can't read HealthKit or Health
Connect; that ingestion is still to be built
([#293](https://github.com/lanterno/beats/issues/293), with the companion's other open
work under the *Companion: native & device* milestone).

## What it does

On a Mac it is a window with a sidebar and a menu bar item, drawn in the web
app's sky (afternoon or dusk):

- **Today** — the running timer (Stop, Pause, switch, "Started earlier?", "Stopped earlier?"), today against
  the week's targets, the day's sessions, flow and calendar on one strip, and the
  week, Pete's brief and the body in a card each
- **Flow** — the day's best stretch in a sentence, five-minute flow bars to pick
  through, best repo / language / app, where attention went
- **Pete** (the coach; `Section.coach` in code) — the brief as a letter (rate it; write today's when there is none), where
  each project's week stands, what Pete remembers, and streaming chat
- **Body** — sleep, HRV and resting heart rate over a week, and sleep beside the next
  day's flow, once Google Health is connected in the web app
  ([docs/body-data.md](../docs/body-data.md)); steps and readiness where a client sends them
- **Quick start** (⌘K in the window, ⌃⌥T from any app) — type a project, and a
  time: "kite from 11:00", "spanish 25m ago", "stop at 17:30"
- **Shortcuts from any app** — quick start, start the last project, stop, and add a line
  to the running session's note, each on keys you choose (see [Shortcuts](#shortcuts))
- **Menu bar** — the running time and project, and a popover with Stop, today and
  the week, and one-click starts; closing the window leaves it running there
- **Focus mode** (⇧⌘F) — the running clock, full window, at dusk
- **Log time you forgot** (⌘L) — a past session, refused if it overlaps one already there
- **Time away** (optional) — when the timer ran through ten minutes with no keyboard or
  mouse, asks whether to keep that time or take it off
- **Notifications** — the morning brief, drift nudges, auto-timer suggestions and
  Pete's nudges (`GET /api/coach/nudges`: a goal slipping or met, a day job's balance
  far off, a timer running late), each switchable, and all but the suggestions held
  while you're in flow. A nudge is raised once per key, in the API's words and with
  Pete's face in its mood (the brief's is happy): Android's large icon, a thumbnail
  on iOS and macOS, the icon on Linux, nothing on Windows. A tap on the late timer
  opens Today, any other opens Pete
- **Offline** — the timer, the projects and today's sessions open without a network; a
  start, a stop, a session logged after the fact or a moved start waits on the device and
  syncs, at the time you pressed, once the server answers again. The sidebar says what
  waits, and Today lists anything the server turned down
  ([docs/companion-offline.md](../docs/companion-offline.md))

On a phone (or any window under 720 points) the same four places sit behind a
floating tab bar instead of the sidebar:

- **Tab bar** — Today, Flow, Pete and Body, with a gold start button in the middle;
  away from Today the running timer rides above it as a pill with Stop
- **Today** — the day ring first: today against the target, the running clock inside
  it and the sun where the arc ends, then one big Stop, Pause, Switch, "Started earlier?"
  and "Stopped earlier?", which asks for the time and stops the timer then
- **Start sheet** (the gold button) — the projects as tiles with their week, and the
  quick-start field above them, with a card saying what a typed time will do
- **Focus mode** — a Stop to press, and a tap anywhere leaves
- **Pairing** — type the code from the web's Settings → Daemon; the phone can scan the QR
  the web draws beside the code
- **New versions** — on Android, Today says when Google Play has a newer version for this
  phone, and *Update* installs it through Play without leaving the app
  (`services/app_updates.dart`). *Not now* holds until the version after. A build Play
  didn't install is never told of one
- **Sample data** — "Look around with sample data" on the pairing screen opens every place on
  a made-up account held in memory (`services/sample_api.dart`), for Play's reviewers and the
  curious; nothing is stored and a banner says so

## Shortcuts

On a Mac, four actions answer a key combination pressed in any app:

| Action | Default | What it does |
|--------|---------|--------------|
| Quick start | ⌃⌥T | Opens the palette under the menu bar item |
| Start the last project | ⌃⌥⌘P | Starts what you tracked last, when nothing is running |
| Stop | ⌃⌥⌘. | Stops the running timer |
| Add to the note | ⌃⌥⌘N | A one-line field under the menu bar item; Return adds the line to the running session's note |

Settings → General → *Shortcuts, from any app* changes each one (press the new keys;
Esc cancels), turns it off, or puts its default back. They are kept in
`shared_preferences` on this Mac (`services/shortcuts.dart`).

- **No permission to grant.** They are Carbon hot keys (`GlobalShortcuts.swift`), which
  macOS delivers without Accessibility access, unlike watching every key pressed.
- **A combination holds ⌃, ⌥ or ⌘.** A key alone, or with ⇧ alone, is typing: taken from
  every app, it could be typed in none. Settings refuses such a combination, and keys
  another action already has.
- **Another app's keys are refused, not shared.** Each is registered exclusively, so when
  another app has registered the combination macOS says no and Settings shows it, rather
  than both apps firing on one press.
- **The last project** is the one running, else the last session's as the API's timer status
  names it, unless that project has since been archived. Start and Stop take the same
  path as the window's buttons, so offline they wait in the queue like any other start or
  stop; with nothing to start or stop, or when the change fails, the Mac beeps.
- **The note** is read and written whole: the line goes after what the note already says,
  joined with "; ", or with a space when the note ends in punctuation, on one line and
  within the API's 2,000 characters. It needs a connection, since appending to a note this
  device has not seen could overwrite one written elsewhere; offline, the field says so. On
  an organisation's project it says who can read the note, as the session editor does.

## Platforms

Supported by `flutter_platform_channels`, but actively used on:

- **macOS** desktop (tray + notifications)
- **iOS** mobile (HealthKit bridge)
- **Android** mobile (Health Connect bridge)

The Linux and Windows desktop builds compile but tray-icon support is best-effort.

## Publishing

Google Play: see [store/README.md](store/README.md) — the listing, the signed-bundle
workflow, and the console's answers.

## Running

The Flutter it builds with is the one in `.fvmrc`, which every CI job installs and
`pubspec.lock` is resolved on; a local SDK should be the same. CI never takes
`channel: stable` instead: a new stable can stop the locked packages compiling with
nothing in the repo changed. Flutter 3.50 did, on 2026-11-11, because the `nativeapi`
that `tray_manager` 0.8 locked called VM APIs that Dart 3.14 removed, while its own
constraint let 3.14 in. So the version moves only in an update of its own (Renovate's fvm
manager makes one, which reaches main once CI passes on its branch), and `pubspec.yaml`'s `flutter:` floor rises with it when a
package needs the newer SDK.

A build names the server it pairs with, from `config/`: `local.json` (the API on
:7999, the web app on :8080) or `lifepete.json` (lifepete.com). A build
given neither has no server of its own, and pairing asks for one.

```bash
flutter pub get
flutter run -d macos --dart-define-from-file=config/local.json      # desktop dev run
flutter run -d <device> --dart-define-from-file=config/local.json   # mobile

# What ships: the store's bundle (the Release Android workflow does this), the Mac app
flutter build appbundle --release --dart-define-from-file=config/lifepete.json
flutter build macos --release --dart-define-from-file=config/lifepete.json

flutter analyze             # zero issues expected
flutter test                # widget + unit tests (469)

# A debug build opens on any surface, for looking at one without clicking:
open --env LIFEPETE_SECTION=flow   build/macos/Build/Products/Debug/beats_companion.app
open --env LIFEPETE_ROUTE=settings build/macos/Build/Products/Debug/beats_companion.app   # or focus
open --env LIFEPETE_POPOVER=panel  build/macos/Build/Products/Debug/beats_companion.app   # or palette
open --env LIFEPETE_PHONE=1          build/macos/Build/Products/Debug/beats_companion.app   # phone-sized (or store: 9:16)
open --env LIFEPETE_SAMPLE=1         build/macos/Build/Products/Debug/beats_companion.app   # sample data (quiet: no banner)
```

## Architecture

```
lib/
├── main.dart               Entry points: the window (main) and the menu bar popover (popoverMain)
├── screens/
│   ├── shell.dart                 The window: sidebar, menus and shortcuts, routes
│   ├── today_screen.dart, flow_screen.dart, coach_screen.dart, body_screen.dart
│   ├── settings_screen.dart, focus_screen.dart, palette.dart
│   ├── pairing_screen.dart, qr_pairing_screen.dart (phones)
│   └── timer_actions.dart         Start / stop / switch with the same confirmation and Undo everywhere
├── popover/popover_app.dart The menu bar popover's app (a second Flutter engine)
├── state/
│   ├── timer_controller.dart      The timer and projects, shared by every surface
│   ├── week_controller.dart       The week per project, read off each project's ledger: its own
│   │                              hours, and those its contract counts
│   ├── prefs.dart, hour.dart      Settings, and afternoon / dusk / follow macOS
├── services/               API client and the pure logic each screen tells its story with
│   ├── api_client.dart            HTTP client → API (and decodeSse for chat)
│   ├── offline_api.dart           The client the app runs on: kept answers, queued writes, replay
│   ├── offline_queue.dart, offline_view.dart, local_store.dart, sqlite_store.dart
│   ├── *_story.dart, day_ribbon.dart, quick_parse.dart, time_format.dart
│   ├── tray_service.dart, status_menu.dart, mac_ambient.dart   Menu bar, Dock, login item
│   ├── shortcuts.dart             The global shortcuts' keys: defaults, what Settings stores and refuses
│   └── ...
├── theme/sky.dart          The web's tokens and faces (ui/client/global.css), in two hours
├── ui/kit.dart             Panels, pill buttons, rings, the sky backdrop
└── ui/sync_note.dart       The sync line and the note of changes the server refused
macos/Runner/
├── StatusItemController.swift     Menu bar item, popover engine, what each shortcut does
├── GlobalShortcuts.swift          The shortcuts' registration with macOS, and recording new keys
└── MacAmbientBridge.swift         Dock badge and icon, open at login
```

The popover is a second `FlutterEngine` that `StatusItemController` starts on the
first click, running `popoverMain`. It reads the same token and keeps its own
`TimerController`; when either side changes the timer it tells the other over
`companion/menubar` and `companion/popover`. Offline, it queues into the window's
store and leaves the replay to the window.

## API

Connects to the Beats API via `ApiClient` (`lib/services/api_client.dart`), with the same
device-token auth as the Go daemon. Pairing flow:

1. The web's Settings → Daemon generates a 6-char code (`POST /api/device/pair/code`),
   asking the person to confirm it's them if they signed in more than ten minutes ago
2. The app sends it to `POST /api/device/pair/exchange` (public) and receives a long-lived
   device token. Phones can scan a QR instead of typing; `parseQrPairingPayload` takes a bare
   code, a `beats://pair/CODE` link or `{"code", "api", "web"}` JSON, and the web's Settings → Daemon draws
   that QR beside the code. A QR naming another server than the one the app would use asks
   first, showing its host (`qrChangesServer`): everything the device records afterwards goes
   there. A QR naming a server but no web app clears the stored web address, so the app does
   not keep linking into lifepete.com (`webUrlAfterScan`)
3. The token sits in OS secure storage via `flutter_secure_storage` (Keychain, Android's
   EncryptedSharedPreferences, libsecret, DPAPI), behind a `SecureStore` interface tests can
   replace. API URLs stay in `shared_preferences`: not secrets, and they should survive a
   Keychain wipe

All subsequent requests carry `Authorization: Bearer <device_token>`. A device token only
reaches the routes in `DEVICE_ALLOWED_PREFIXES` (`api/src/server.py`), matched by prefix — so
`/api/projects` admits each project's `/ledger`, which is where the week and the day-job
balance on Today come from; append to it when the companion needs a new route. The error envelope `{detail, code, fields?}` is parsed into `ApiException` with a `code` field that callers can branch on (mirrors the daemon Go client and UI's `ApiError`).

A paired app talks to the API through `OfflineApi` (`lib/services/offline_api.dart`), an
`ApiClient` that keeps the timer, the projects, recent days' sessions and ledgers in SQLite
as it reads them, and queues a timer start or stop, a logged session and an edit when the
server can't be reached. Each queued write carries its own `X-Client-Id`, the key the API's
idempotency middleware answers a repeat from, and a stop or an edit names the session it
was made against (`expected`), so the API refuses it with 409 `TIMER_CHANGED` or
`BEAT_CHANGED` rather than stop or rewrite what another device changed meanwhile. The
decisions are in [docs/companion-offline.md](../docs/companion-offline.md).

Read-only analytics methods (`getHeatmap`, `getFlowWindows`, `getBiometrics`) throw `ApiException` on non-200 — callers wrap in try/catch where graceful degradation is desired. `getFlowWindowsSummary` deliberately returns `Map?` for the empty-state render path. `getTodayBrief` returns null only for a day without a brief and throws like the rest, so Pete's section keeps the brief it shows when a read fails.

Fitbit and Oura can't be connected any more. Settings names them only to whoever still has a
token kept from before, with a button that removes it. `postBiometricDay` (`POST /api/biometrics/daily`) is
wired, and nothing calls it: Google Health's days are read by the API.

## Testing

```bash
flutter test
```

Tests cover the logic, not the widgets:
- The timer's switch, stop and undo against a scripted API (a switch closes one
  session and opens the next at the same instant; undo reopens the same session)
- The offline queue against a scripted server that can lose the network or an answer:
  writes replay in order with the time they were made, a lost answer is replayed once
  under its key, a timer started on another device survives this one's stop, a refusal
  is kept to read while a failure worth waiting out keeps the write, and undo and a
  moved start reach a write still queued; the kept answers with the queue on top
- The week read off ledgers, today's running total, and overlapping reloads
- What each screen says: the day strip's geometry, Flow's best stretch and shares,
  the Coach's week standings and chat stream fold, the Body's recovery and
  sleep-beside-flow lines, Settings' readings
- What the palette reads from what you type, and the SSE decoder across chunk cuts
- The global shortcuts' keys as Settings stores, reads back and refuses them; which
  project is the last one; and a line added to the running session's note, which is
  never queued offline
- API error envelope parsing, notification preferences and dedupe, which of Pete's
  nudges are raised, the Insights URL
- Bundle labels, repo paths and status-bar formatting, with parity tests against
  the daemon (Go) and the VS Code extension (TypeScript)
- The pairing screen renders and refuses a short code

## Style

- Dart analyzer (`flutter analyze`) with no extra linter config — runs as a pre-commit hook via lefthook
- The look is the web app's: `theme/sky.dart` carries `ui/client/global.css`'s tokens; change one, change both
- No state management library — `ChangeNotifier` controllers (`state/`) shared through the window
