# beatsd

The Beats ambient daemon. Runs in the background, samples desktop
state, computes a `Flow Score` every minute, and ships windows to the
API.

```
┌─────────────┐     127.0.0.1:37499     ┌─────────────────┐
│  VS Code    │  ─── heartbeat ───────►  │                 │
│  extension  │                          │                 │
└─────────────┘                          │     beatsd      │
                                          │  (this binary)  │  ── flow window ──►  api.lifepete.com
┌─────────────┐                          │                 │
│ OS input    │  ── CGEventTap (macOS) ─► │                 │
│ events      │     Raw Input (windows)  └─────────────────┘
└─────────────┘     (counts only)                ▲
                                                  │
                                                  └─── /api/signals/timer-context  (30s poll)
```

## Quick start

```bash
go build -o beatsd ./cmd/beatsd
./beatsd pair ABC123     # a 6-char code from Settings → Daemon at lifepete.com
./beatsd doctor          # verify every prerequisite
./beatsd run             # foreground; ^C to stop
```

A server of your own is named when you pair: `beatsd pair ABC123 --server
https://beats.example.com`.

For background use, install with [Homebrew](../HomebrewFormula/README.md) —
this repo is the tap — and run it as a service:

```bash
brew tap lanterno/beats https://github.com/lanterno/beats
brew trust --formula lanterno/beats/beatsd
brew install beatsd
brew services start beatsd
```

## Commands

| Command | What it does |
|---|---|
| `beatsd pair <code> [--server URL] [--web URL]` | Exchange a pairing code (from the web UI's Settings → Daemon page) for a device token, stored in the OS keychain, and write the server's addresses into `daemon.toml`. Without `--server` it pairs with the server the file names, else with lifepete.com. `--web` names the web app where it has another address, as in local work: `--server http://localhost:7999 --web http://localhost:8080`. |
| `beatsd run` | Start the collector loop. Polls desktop state every 5 s, flushes a flow window every 60 s. |
| `beatsd doctor [--json]` | Diagnostics — checks pairing, API reachability, editor-listener port, Accessibility permission, and (informational) flow-data flow ("N windows · avg X (last hour)"). The editor-port check passes whether the port is free OR is already held by *our own* `beatsd run` (probed via the `/health` JSON endpoint), so running `doctor` on a healthy install no longer misreports a conflict — it only flags a port held by something else. The flow check never fails the command since a freshly-paired daemon has zero windows; it just surfaces the count so you can spot a daemon that's paired but not collecting. Exit 1 on any other failure, suitable for `beatsd doctor && beatsd run` startup scripts. With `--json` emits the report as a JSON object — `{all_passed: bool, checks: [{name, ok, detail, error?}, ...]}` — for monitoring scripts; the canonical guard pattern is `beatsd doctor --json \| jq -e '.all_passed'`, which propagates the same exit-1-on-failure semantics. |
| `beatsd status [--json]` | Snapshot of right-now state — pair, daemon-running probe (with this-process emitted-window count + uptime when reachable), current timer state from the API, and a one-line flow summary for the last hour ("N windows · avg X · peak Y") so you can confirm at a glance the flow pipeline is producing results. When the daemon's been up for ≥90s with zero windows emitted, an additional warning line flags the canonical "Accessibility permission revoked mid-session" pattern — same diagnostic the VS Code extension's tooltip surfaces, kept in lockstep so both surfaces flag the condition at the same moment. A non-zero `windows_dropped` count surfaces a separate warning ("⚠ N windows dropped — check API reachability") so a producing-but-not-landing pipeline gets flagged distinctly from a producing-nothing one. With `--json` emits a stable-shape JSON object — `{paired, daemon: {…}, api: {…}, timer: {…}, flow: {…}}` — so jq scripts and the companion's status widget don't have to guard against missing keys; the same exit-1-on-failure semantics apply, so `beatsd status --json \| jq -e '.paired and .api.reachable'` is a clean health predicate. |
| `beatsd recent [--minutes N] [--repo P \| --here] [--language L] [--bundle B] [--json]` | Print the last hour (default) of flow windows in a small terminal-friendly table — time, score, dominant app, repo. Optional filters mirror the web Insights chips: `--repo` matches the editor workspace path, `--language` matches a VS Code language id, `--bundle` matches a macOS bundle id. Filters AND-compose. `--here` is shorthand for `--repo $(git rev-parse --show-toplevel)` — useful from any subdir of a paired workspace; mutually exclusive with `--repo`. `--json` emits the raw windows as a JSON array instead of the table, intended for shell scripting (`beatsd recent --language go --json \| jq '.[] \| select(.flow_score > 0.7)'`). Useful for "what was the daemon seeing the last hour, on this repo / in Go / inside Xcode?" without opening the web UI. |
| `beatsd top [--minutes N] [--repo P \| --here] [--language L] [--bundle B] [--limit N] [--json]` | Print top-N leaderboards by repo / language / app for the recent window — terminal mirror of the FlowByRepo / FlowByLanguage / FlowByApp cards on the web Insights page. Each row shows the bucket label, average flow score (out of 100), and tracked minutes (count of 1-minute windows). Sorted by minutes, ties broken by avg score so higher-quality buckets surface first. `--limit` overrides the default cap of 5 rows per axis (e.g. `--limit 10`); positive integers only. The same filter flags as `recent` / `stats` (including `--here`) narrow the slice the leaderboards are computed from — `beatsd top --language go` answers "in my Go time, which repos and apps win?". `--json` emits the three leaderboards as a single object (`{by_repo: [...], by_language: [...], by_app: [...]}`) for piping into jq — JSON output uses raw bundle ids on the by_app axis instead of the human "coding" / "browser" category labels the table uses. |
| `beatsd stats [--minutes N] [--repo P \| --here] [--language L] [--bundle B] [--json]` | Print a one-line headline summary: count · avg · peak (with HH:MM) · best repo. Hits the API's `/flow-windows/summary` endpoint so it costs one round-trip — designed for shell prompts and status bars. `--here` is shorthand for `--repo $(git rev-parse --show-toplevel)`. `--json` emits the raw FlowWindowSummary object instead of the line. |
| `beatsd open [--repo PATH \| --here] [--language ID] [--bundle ID] [--print]` | Open the Beats web UI Insights page in the system browser. The three filter flags AND-compose into the same `?repo=…&language=…&bundle=…` URL scheme the page uses for click-to-filter chip persistence (so a deep-link from the CLI lands on the exact view a chip click would). `--here` is shorthand for `--repo $(git rev-parse --show-toplevel)`, so `cd ~/code/myproject && beatsd open --here` opens Insights filtered to that workspace from any subdir; falls back to the bare cwd when not inside a git work tree. `--here` and `--repo` are mutually exclusive. With `--print` writes the URL to stdout instead of launching, useful for shell pipelines (`beatsd open --here --print \| pbcopy`) and headless setups. Mirrors the VS Code extension's "Beats: Open Insights" command. The address is `[ui] base_url` in `daemon.toml`, which pairing writes. |
| `beatsd start <name> [--json]` | Start a timer for the project matching `<name>`. Resolution tiers, looser by step: exact name (case-insensitive) → unique prefix → unique substring; archived projects are ignored, an ambiguous tier lists the candidates, and no match suggests the nearest by edit distance. Hits `POST /api/projects/{id}/start` with the device token (already authorized), so the start time is server-stamped. `--json` emits `{action, project_id, project_name}`. Designed as the single binary that Raycast / Alfred / Spotlight / Shortcuts shell out to. |
| `beatsd stop [--json]` | Stop the running timer and print the logged duration (computed from the returned beat's span). `--json` emits `{action, duration_minutes}`. |
| `beatsd note <text> [--json]` | Add a line to the running session's note, after what it already says: joined with "; ", or a space when the note ends in punctuation, kept on one line, within the API's 2,000 characters (the rule the Mac app's *Add to the note* shortcut uses, `appendToNote` in the companion, with the same test cases). The note is read and written whole, so the write names the session as it was read, and one another device changed meanwhile is refused (`BEAT_CHANGED`) rather than overwritten; nothing is queued. On an organisation's project the line says the organisation can read the note. Words are joined like `start`'s, so quoting is optional. `--json` emits `{action, project_id, project_name, note, organisation}`, `organisation` null on a personal project. |
| `beatsd mcp` | Answer an AI assistant on this computer. The assistant starts it itself; see [An assistant on this computer](#an-assistant-on-this-computer). |
| `beatsd version [--json]` | Print version, git SHA (with `-dirty` marker if built off uncommitted changes), build date, Go version, OS/arch, and cgo flag. With `--json` emits the same fields as a JSON object — `{version, git_sha, git_dirty, build_date, go_version, os_arch, cgo_build}` — designed for CI release pipelines (`beatsd version --json \| jq -r .git_sha`) and bug-report tooling that would otherwise have to regex-parse the human form. |
| `beatsd config [--json]` | Print the loaded daemon configuration: API + UI URLs, collector intervals, and the path to `daemon.toml`. The device token is intentionally NOT printed — output is meant to be pasteable into bug reports without leaking credentials. With `--json` emits the same data as a JSON object: `beatsd config --json \| jq -r .ui.base_url`. |
| `beatsd unpair` | Remove the device token from the keychain. |

`--dry-run` works on `run` to skip API posts and just print computed flow windows to stdout.

## What gets collected

Each 1-minute window contains:

- **flow_score** (composite, 0–1) = 40% cadence + 40% coherence + 20% category fit, less a
  penalty for idle time. A part nobody measured carries no weight and the others share it
- **cadence_score** — input event rate, from CGEventTap on macOS and Raw
  Input on Windows; 0.5 fallback where neither is available (currently Linux)
- **coherence_score** — how concentrated the user was on a single app vs
  context-switching. A window in which *no* app was observed scores 0.5
  ("unknown"), not 1.0 — see the note under Platform support
- **category_fit_score** — does the dominant app category match the running timer's project
  category? 0 while no timer runs or its project has no category, and then not counted
- **idle_fraction** — share of samples where no input was detected
- **dominant_bundle_id** + **dominant_category** — which app was most active
- **context_switches** — how many times the frontmost app changed in the window
- **active_project_id** — the running timer's project, which the daemon asks the API for
  every 30 seconds
- **scoring_version** — which formula made the score. 2 since beatsd 0.12: before it an
  unmeasured part counted as half or as nothing, so the same work reads higher now
- **editor_repo / branch / language** — set when the VS Code extension's heartbeat covered the window

No keystrokes, no mouse coordinates, no file paths beyond the workspace root.

## Configuration

`~/.config/beats/daemon.toml`. `beatsd pair` writes the two addresses into it and leaves the
rest of the file as it is. For lifepete.com:

```toml
[api]
base_url = "https://api.lifepete.com"

[ui]
base_url = "https://lifepete.com"
```

A server of your own (`compose.selfhost.yml`) has one address, and it goes in both places.

Up to v0.9.1 pairing wrote nothing here: the daemon talked to `http://localhost:7999` unless you
had named another server in this file yourself. If a computer was paired like that, every command
that would send or open something refuses until it is paired again, since its server is known
nowhere and must not become lifepete.com by an update.

Everything else is optional; these are the defaults:

```toml
[collector]
poll_interval_sec = 5     # how often to sample
flush_interval_sec = 60   # how often to compute + send a flow window; from 120 up, whether you
                          # are concentrating now is never known: it takes five in ten minutes

[scoring]
# Weights for the composite flow_score. Defaults sum to 1.0; the
# final score clamps to [0,1] so weights summing higher just
# compress the scale. All four fields are optional — omitting a
# field (or leaving it at 0) keeps the shipped default for that
# field, so partial overrides work.
cadence_weight = 0.4
coherence_weight = 0.4
category_weight = 0.2
idle_threshold_sec = 30   # samples with IdleSeconds > this count as idle
```

Device token lives in the OS keychain (macOS: Keychain Access; Linux:
libsecret; Windows: Credential Manager), not the config file.

## Platform support

| Signal | macOS | Windows | Linux |
|---|---|---|---|
| Frontmost app | `lsappinfo` | `GetForegroundWindow` + `QueryFullProcessImageName` | `xdotool`/`xprop`, or `swaymsg` |
| Idle time | `ioreg` HIDIdleTime | `GetLastInputInfo` | `xprintidle` |
| Input cadence | CGEventTap (needs Accessibility) | Raw Input (no permission needed) | — not measured |

Windows app identity is the extension-less executable basename —
`C:\…\Code.exe` becomes `Code`. The extension is stripped at the source
because `bundle.ShortLabel` splits unknown ids on the final dot, so
`Code.exe` would surface as "exe" everywhere it's displayed. The window
title is deliberately never read: titles carry document names and full
paths, which would break the "no file paths beyond the workspace root"
guarantee below.

On Linux, install `xprintidle` too. Where the daemon can tell neither input nor idle time,
one app in front all minute is no sign that anybody is at the machine, so the parts it
cannot measure keep their weight, a score without a timer stays at 0.60 or under, and no
timer is offered.

**Why a blind window scores 0.5.** If app detection returns
nothing for a whole window, `coherence` reports 0.5 ("unknown") rather
than 1.0. It used to report 1.0, on the reading that "no apps seen" means
"no context switching" — which meant a platform with no app detection
published a flow score of exactly 0.600 on every window forever,
indistinguishable from a real measurement. `beatsd doctor`'s
**Desktop signal sources** check is the loud guard against that state;
the unknown score is the quiet one that still holds if detection
breaks after startup.

## Architecture

```
daemon/
├── cmd/beatsd/         Entry point + command dispatch (pair, run, doctor, …)
├── internal/
│   ├── autotimer/      Detects sustained high flow and asks the API for a
│   │                    timer suggestion; fires native notifications.
│   ├── client/         HTTP client — pairing exchange, flow window POST,
│   │                    timer-context, suggest-timer endpoints. Parses
│   │                    the API's unified `{detail, code}` error
│   │                    envelope so failures surface as readable
│   │                    sentences ("flow-windows GET failed (HTTP 401):
│   │                    Device token expired [UNAUTHORIZED]") instead
│   │                    of bare status codes.
│   ├── collector/      Sample loop, flow score computation, per-platform
│   │                    cadence probes (cadence_darwin.go = CGEventTap,
│   │                    cadence_windows.go = Raw Input, cadence.go = stub).
│   ├── config/         TOML config loading.
│   ├── editor/         Loopback HTTP listener (127.0.0.1:37499) for editor
│   │                    heartbeats from the VS Code extension.
│   ├── focus/          The last ten minutes' scores, in memory, and whether they
│   │                    mean "in flow"; what `beatsd mcp` asks for.
│   ├── notify/         Cross-platform native notifications (osascript /
│   │                    notify-send / PowerShell toast).
│   ├── pair/           Pairing-code exchange + keychain token storage.
│   ├── places/         Which project a folder or a GitHub repository belongs to.
│   └── shield/         Detects drift into known time-sink apps while a
│                        timer is running, fires drift notifications.
└── go.mod / go.sum
```

## CGEventTap (cadence) — Accessibility permission

For real input-event counting on macOS, the binary needs Accessibility
access in System Settings → Privacy & Security → Accessibility. Without
it, `CGEventTapCreate` returns NULL and the daemon logs:

```
collector: input event tap not available, scores leave cadence out
```

Cadence is 40 % of the flow score, so this is meaningful but not fatal:
the score is then made of coherence and category fit alone.
`beatsd doctor` reports this clearly:

```
✓  Input event tap (cadence) — available
```
or
```
✗  Input event tap (cadence)
   event tap not available — grant via System Settings → Privacy & Security → Accessibility
```

The implementation lives in `internal/collector/cadence_darwin.go`
(real `CGEventTapCreate`) with a fallback in `cadence.go`.

## Raw Input (cadence) — Windows

Windows needs no permission grant. `cadence_windows.go` creates a
message-only window (parented to `HWND_MESSAGE`, so it is never visible
and never enumerated), registers for keyboard and mouse HID usages with
`RIDEV_INPUTSINK` so input arrives even when unfocused, and counts
`WM_INPUT` messages on a dedicated `runtime.LockOSThread`'d goroutine
running its own message pump.

Raw Input rather than the `WH_KEYBOARD_LL` / `WH_MOUSE_LL` hooks most
examples reach for, because low-level hooks put this process on the
synchronous delivery path for every input event in the session — a slow
callback stalls the desktop, and Windows silently evicts hooks that
exceed `LowLevelHooksTimeout`. Global input hooks are also a well-known
antivirus heuristic. Raw Input has none of those properties and needs a
message pump either way.

Privacy: we never call `GetRawInputData`, so the keycode, the mouse
delta and the device handle are never read into the process at all —
the event's *existence* is the entire payload. That's a stronger
guarantee than the macOS tap, whose callback is handed the event
regardless. `TranslateMessage` is likewise absent from the pump, since
its whole job is turning key events into character messages.

## The timer offer

With no timer running, `beatsd` asks the API whether to offer one once eight of the last ten
windows score 0.70 or more, and shows its answer as a notification; the web app and the
companion show the same offer with a button. The project is the one whose *auto-start paths*
hold the editor's workspace, else one with the category of the app in front, else, while
that app is for coding, design or writing, the project tracked last. The same kind of work is
offered once, and again only after a break long enough that fewer than five of ten windows
are high. Minutes under a running timer never count towards an offer.

## An assistant on this computer

`beatsd mcp` is a small MCP server over stdio, for an assistant that runs on the same
computer. It has two tools, and neither changes anything:

- **`get_focus_now`**: whether you're concentrating, so that an assistant that works by itself
  can keep a question that can wait. Yes, no or not known, from the last ten minutes, by the rule
  the companion holds its notifications back with. The running daemon answers from its own memory
  and asks no server, so it answers offline too, and for the first five minutes after it starts it
  is *not known*.
- **`get_project_here`**: which project the folder the assistant works in belongs to, by the
  folders and the GitHub repository set on each project. The list of projects is read from your
  server with the daemon's token; the folder is compared on this computer and not sent.

In Claude Code, once for all your projects:

```bash
claude mcp add --scope user beatsd -- beatsd mcp
```

Any other assistant that starts local servers takes the command `beatsd` with the argument `mcp`.
Hours, balances, the timer and notes are the API's own server's
([Connect an assistant](https://lifepete.com/docs/connect-an-assistant.html)); the two go side by side.

## Editor heartbeats

The daemon binds `127.0.0.1:37499` for editor heartbeats — see the
[VS Code extension](../integrations/vscode-beats/). Heartbeats are
loopback-only (the listener rejects non-127.0.0.1 peers, and whatever a web
page in the browser sends) and carry only workspace path + branch + active language; never file content.

The collector merges the most recent fresh heartbeat (≤ 90 s old) into
each flow window's `editor_repo` / `editor_branch` / `editor_language`
fields.

## Build + test

```bash
go test ./...                                   # run all unit tests
go build ./...                                  # native build
GOOS=linux go build ./...                       # cross-compile for linux
GOOS=windows CGO_ENABLED=0 go build ./...       # cross-compile for windows
GOOS=windows CGO_ENABLED=0 go vet ./...         # vet the windows-tagged files
```

Windows cross-compiles from any host with `CGO_ENABLED=0` — the Raw
Input collector goes through `golang.org/x/sys/windows`, which is pure
Go syscall wrappers, so no mingw toolchain is involved. Note that a
plain `go vet ./...` only ever sees the host's build tags, so the
`_windows.go` files need the explicit `GOOS=windows` vet above; CI runs
it for the same reason.

For tagged releases, `.github/workflows/release-daemon.yml` builds
darwin + linux × arm64 + amd64 tarballs plus a windows/amd64 zip and
uploads them to the GitHub release. For a release tag (not a prerelease
such as `v1.0.0-rc.1`), the same workflow then points the
[Homebrew formula](../HomebrewFormula/) at the release's version and
checksums, install-tests it and commits it to `main`, so `brew upgrade
beatsd` picks it up with nothing done by hand.

## Troubleshooting

| Symptom | First thing to check |
|---|---|
| Flow score stuck at 0.5 cadence | `beatsd doctor` — did the Accessibility prompt appear (macOS)? On Windows, did the Raw Input row pass? |
| Flow score is the same number every window | `beatsd doctor` — the **Desktop signal sources** row. A constant score means no app was detected, so coherence is reporting "unknown" every time. |
| Windows: every app shows as "other" | The category map keys off the extension-less exe basename (`Code`, not `Code.exe`). Run `beatsd recent --json` and read `dominant_bundle_id` to see what the collector actually recorded, then add the name to `internal/collector/categories.go`. |
| API errors on `run` | `beatsd doctor` — does the heartbeat row pass? `beatsd config` shows the address it uses. |
| "paired by an older beatsd" | Pair again with a new code: [Configuration](#configuration) says why. |
| "port in use" on startup | Another `beatsd run` is already up. `beatsd status` reports `daemon: running`. |
| Editor context not appearing on flow windows | `beatsd doctor` confirms 37499 is bound. Check that the VS Code extension is installed and focused. |
| Notifications not firing on linux | `apt install libnotify-bin` — the daemon falls through to a log line otherwise. |

If something else is off, please attach the output of `beatsd version`
and `beatsd doctor` to the bug report.
