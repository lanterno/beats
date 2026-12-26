// beatsd is the Beats ambient daemon.
//
// Usage:
//
//	beatsd pair <code>    Exchange a pairing code for a device token
//	    --server <url>    a server of your own, in place of lifepete.com
//	beatsd run            Start the signal collector daemon
//	beatsd version        Print version info
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"os/signal"
	"slices"
	"strings"
	"sync/atomic"
	"syscall"
	"time"

	"github.com/ahmedElghable/beats/daemon/internal/autotimer"
	"github.com/ahmedElghable/beats/daemon/internal/bundle"
	"github.com/ahmedElghable/beats/daemon/internal/client"
	"github.com/ahmedElghable/beats/daemon/internal/collector"
	"github.com/ahmedElghable/beats/daemon/internal/config"
	"github.com/ahmedElghable/beats/daemon/internal/editor"
	"github.com/ahmedElghable/beats/daemon/internal/pair"
	"github.com/ahmedElghable/beats/daemon/internal/shield"
)

var version = "dev"

const (
	// flowRetryBufferCap caps how many failed flow windows we hold in
	// memory for retry. At one window per flush (default 60s) this is
	// ~30 min of backlog — enough to ride out a transient outage without
	// risking unbounded growth on a long one.
	flowRetryBufferCap = 32

	// refusalProbeInterval is how often one call is let through while the
	// API refuses the account or the device (ACCOUNT_SUSPENDED,
	// DEVICE_REVOKED): often enough to notice a lifted suspension soon,
	// rare enough to be no hammering.
	refusalProbeInterval = 10 * time.Minute

	// flowShutdownPostTimeout bounds the final POST attempt(s) made after
	// the run ctx is cancelled, so a hung API can't block process exit.
	flowShutdownPostTimeout = 10 * time.Second
)

// main exists only to turn run's exit code into a process exit. Keeping the
// dispatch in a function that returns rather than calls os.Exit is what lets
// the commands be exercised from tests.
func main() { os.Exit(run(os.Args[1:])) }

func run(args []string) int {
	if len(args) == 0 {
		printUsage()
		return 1
	}

	// Help is recognized BEFORE config loads — a user just looking
	// for usage shouldn't fail because daemon.toml is missing or
	// malformed. Exit 0 because asking for help isn't an error.
	//
	// `--help` / `-h` are recognized in any position so that
	// `beatsd recent --help` and `beatsd run --help` work. The
	// previous implementation only matched the first arg, so per-
	// command help silently fell through to actually executing
	// the command (which then failed on "not paired" or similar).
	if hasHelpFlag(args) {
		printHelp()
		return 0
	}

	cfg, err := config.Load()
	if err != nil {
		fmt.Fprintf(os.Stderr, "error loading config: %v\n", err)
		return 1
	}

	// Handle both SIGINT (Ctrl-C) and SIGTERM (systemctl stop /
	// docker stop / launchd unload) so the run loop unwinds
	// cleanly under any standard shutdown path. Without SIGTERM
	// the in-flight HTTP requests don't get cancelled, the editor
	// listener doesn't Stop(), and the process dies on the
	// service manager's grace-period timeout instead of exiting
	// promptly.
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()

	// --dry-run is accepted in any position, so strip it before dispatch.
	dryRun := false
	for i, arg := range args {
		if arg == "--dry-run" {
			dryRun = true
			args = slices.Delete(args, i, i+1)
			break
		}
	}
	if len(args) == 0 {
		printUsage()
		return 1
	}

	// A dry run sends nothing, so it needs no server.
	if usesServer(args[0]) && !(args[0] == "run" && dryRun) {
		if err := checkServerKnown(cfg, args[0]); err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}
	}

	switch args[0] {
	case "pair":
		target, err := parsePairArgs(args[1:], cfg)
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n%s\n", err, pairUsage)
			return 1
		}
		// Before the code is spent: a file that can't take the address would
		// leave a token nobody knows the server of.
		edit, err := config.PlanServer(config.ConfigPath(), target.API, target.Web)
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}
		deviceName, _ := os.Hostname()

		// Heads-up if we're about to overwrite an existing pairing.
		// pair.Run silently replaces the keychain entry, which is the
		// right behavior for "re-pair to a fresh code" but bites users
		// who run `beatsd pair X` thinking it's an idempotent setup
		// command. A keychain-read failure here isn't fatal — fall
		// through to pair.Run, which will surface the real problem
		// with better context.
		if existing, err := pair.LoadToken(); err == nil && existing != "" {
			fmt.Printf("Replacing existing pairing (previous token: %s…).\n",
				maskToken(existing))
		}

		fmt.Printf("Pairing with %s\n", target.API)
		c := client.New(target.API, "")
		deviceID, err := pair.Run(ctx, c, target.Code, deviceName)
		if err != nil {
			fmt.Fprintf(os.Stderr, "pairing failed: %v\n", err)
			if target.FromFile {
				fmt.Fprintf(os.Stderr, "The address is the one in %s. For another: beatsd pair <code> --server <url>\n",
					config.ConfigPath())
			}
			return 1
		}
		if err := edit.Write(); err != nil {
			// The token belongs to a server the file does not name.
			_ = pair.DeleteToken()
			fmt.Fprintf(os.Stderr, "pairing undone, its server's address can't be saved: %v\n", err)
			return 1
		}
		fmt.Printf("Paired successfully. Device ID: %s\n", deviceID)
		fmt.Printf("Token stored in OS keychain.\n")

	case "run":
		if dryRun {
			fmt.Printf("beatsd %s — DRY RUN (no data will be sent)\n", version)
		} else {
			token, err := pair.LoadToken()
			if err != nil {
				fmt.Fprintf(os.Stderr, "error loading device token: %v\n", err)
				return 1
			}
			if token == "" {
				fmt.Fprintln(os.Stderr, "not paired. Run 'beatsd pair <code>' first.")
				return 1
			}
			cfg.API.DeviceToken = token
		}

		c := client.New(cfg.API.BaseURL, cfg.API.DeviceToken)

		// Once the API refuses the account or the device, retrying is
		// noise: everything pauses behind this gate, one call per ten
		// minutes probes whether the refusal still stands, and windows
		// flushed meanwhile are held in the retry buffer so a short
		// suspension loses nothing. `beatsd status` and `doctor` name
		// the refusal from their own calls.
		gate := client.NewRefusalGate(refusalProbeInterval)

		if !dryRun {
			fmt.Printf("beatsd %s — daemon running (API: %s)\n", version, cfg.API.BaseURL)
			if err := c.PostHeartbeat(ctx); err != nil {
				fmt.Fprintf(os.Stderr, "warning: initial heartbeat failed: %v\n", err)
			}
		}

		tracker := autotimer.NewTracker(c)

		// Editor heartbeat listener — receives beats from integrations like
		// the VS Code extension and exposes the most recent one to the
		// collector via Latest(). Failure to bind (e.g. port already in use)
		// is non-fatal: the collector keeps working without editor context.
		editorListener := editor.New(version, cfg.UI.BaseURL)
		// Wire a SummaryFetcher so editor extensions can probe today's
		// flow stats via the loopback listener without standing up
		// their own auth. Returns the API response bytes verbatim.
		//
		// Skipped in --dry-run: the client has no token in that mode,
		// so every /summary fetch would 401. With no fetcher set,
		// handleSummary returns 503 — which the VS Code extension
		// already handles by falling through to the offline tooltip
		// state. Cleaner than 401-spam in the daemon's stderr.
		if !dryRun {
			editorListener.SetSummaryFetcher(func(fctx context.Context) ([]byte, error) {
				now := time.Now().UTC()
				start := time.Date(now.Year(), now.Month(), now.Day(), 0, 0, 0, 0, time.UTC)
				s, err := c.GetFlowWindowsSummary(fctx, start, now, client.FlowWindowsFilter{})
				if err != nil {
					return nil, err
				}
				return json.Marshal(s)
			})
		}
		if err := editorListener.Start(ctx, editor.DefaultPort); err != nil {
			fmt.Fprintf(os.Stderr, "warning: editor listener: %v\n", err)
		}
		defer func() { _ = editorListener.Stop() }()

		// Distraction shield: detects drift into known time-sink apps while
		// a timer is running and emits a system notification + log. Needs
		// to know whether a timer is running on each sample; we cache that
		// state from the API on a 30s poller (cheap; the user starts/stops
		// timers rarely). The atomic pointer keeps the read on the hot path
		// lock-free. Each flow window takes the project and its category from
		// the same place. Nil until the first answer.
		var timer atomic.Pointer[client.TimerContextResponse]
		running := func() client.TimerContextResponse {
			if tc := timer.Load(); tc != nil && tc.TimerRunning {
				return *tc
			}
			return client.TimerContextResponse{}
		}
		if !dryRun {
			go pollTimerContext(ctx, c, gate, &timer)
		}
		shieldTracker := shield.NewTracker(func(ev shield.DriftEvent) {
			fmt.Printf("drift: %s for %s\n", bundle.ShortLabel(ev.BundleID), ev.Duration.Round(time.Second))
			editorListener.RecordReading(ev.StartedAt, 0)
			if dryRun {
				return
			}
			// Persist the drift to the API so the user has a history
			// to look back at (web UI surface drift events alongside
			// flow windows). Fire-and-forget in a goroutine: this
			// callback runs synchronously on the collector loop, and
			// a slow API call here would stall the next sample. A
			// post failure is logged but never propagated — drift
			// detection still works locally even if the API leg is
			// flaky.
			go func(ev shield.DriftEvent) {
				postCtx, postCancel := context.WithTimeout(ctx, 5*time.Second)
				defer postCancel()
				err := c.PostDriftEvent(postCtx, client.DriftEventRequest{
					StartedAt:       ev.StartedAt,
					DurationSeconds: ev.Duration.Seconds(),
					BundleID:        ev.BundleID,
				})
				if err != nil {
					fmt.Fprintf(os.Stderr, "post drift: %v\n", err)
				}
			}(ev)
		})

		// Scoring tunables from daemon.toml. Zero values are ignored, so a
		// config file without a [scoring] section keeps the shipped defaults.
		scorer := collector.NewScorer(collector.ScoringParams{
			CadenceWeight:    cfg.Scoring.CadenceWeight,
			CoherenceWeight:  cfg.Scoring.CoherenceWeight,
			CategoryWeight:   cfg.Scoring.CategoryWeight,
			IdleThresholdSec: cfg.Scoring.IdleThresholdSec,
		})

		// Bounded retry buffer: a transient POST failure (network blip,
		// brief 5xx) shouldn't permanently lose a flow window — the
		// daemon's core metric. Failed windows are re-tried on the next
		// flush; the cap keeps memory bounded (oldest evicted when full).
		retryBuf := collector.NewRetryBuffer(flowRetryBufferCap)

		// poster maps a FlowWindow to the API request and sends it. It
		// takes an explicit context so the shutdown path can hand it a
		// fresh, non-cancelled one (see the onWindow callback below).
		poster := func(postCtx context.Context, w collector.FlowWindow) error {
			req := client.FlowWindowRequest{
				WindowStart:      w.WindowStart,
				WindowEnd:        w.WindowEnd,
				FlowScore:        w.FlowScore,
				CadenceScore:     w.CadenceScore,
				CoherenceScore:   w.CoherenceScore,
				CategoryFitScore: w.CategoryFitScore,
				IdleFraction:     w.IdleFraction,
				DominantBundleID: w.DominantBundleID,
				DominantCategory: w.DominantCategory,
				ContextSwitches:  w.ContextSwitches,
				ScoringVersion:   collector.ScoringVersion,
				ActiveProjectID:  w.ActiveProjectID,
				EditorRepo:       w.EditorRepo,
				EditorBranch:     w.EditorBranch,
				EditorLanguage:   w.EditorLanguage,
			}
			return c.PostFlowWindow(postCtx, req)
		}

		runErr := collector.Run(ctx, cfg.Collector, scorer, func() (string, string) {
			tc := running()
			return tc.ProjectID, tc.ProjectCategory
		}, func(w collector.FlowWindow) {
			if hb := editorListener.Latest(); hb != nil {
				w.EditorRepo = hb.Repo
				w.EditorBranch = hb.Branch
				w.EditorLanguage = hb.Language
			}

			// app=<friendly label> rather than the raw bundle id —
			// matches the readability of the drift-detected log line
			// and the recent / top tables. The cat= field already
			// carries the category fallback; if the bundle id is
			// empty, ShortLabel returns "" cleanly.
			fmt.Printf("flow: %.2f (coherence=%.2f idle=%.0f%% app=%s cat=%s switches=%d repo=%s)\n",
				w.FlowScore, w.CoherenceScore, w.IdleFraction*100,
				bundle.ShortLabel(w.DominantBundleID), w.DominantCategory, w.ContextSwitches,
				shortRepo(w.EditorRepo))
			editorListener.RecordReading(w.WindowStart, w.FlowScore)

			if dryRun {
				return // Don't send anything in dry-run mode
			}

			// The collector computes a FINAL window on shutdown and
			// invokes this callback while ctx is already cancelled
			// (Run returns ctx.Err()). Posting through that cancelled
			// ctx fails instantly with context.Canceled and silently
			// loses the window. Detect the cancelled case and post the
			// shutdown window through a fresh, short-lived context so it
			// still lands.
			postCtx := ctx
			if ctx.Err() != nil {
				var cancel context.CancelFunc
				postCtx, cancel = context.WithTimeout(context.Background(), flowShutdownPostTimeout)
				defer cancel()
			}

			// Checked once per window: Blocked() hands out the probe,
			// so asking it again for the tracker below would spend a
			// second one.
			blocked := gate.Blocked()
			if blocked {
				retryBuf.Hold(w)
			} else if postErr := retryBuf.Send(postCtx, poster, w); postErr != nil {
				if gate.Note(postErr) {
					// Logged once; everything skipped or probed after
					// this stays silent until the refusal lifts.
					fmt.Fprintf(os.Stderr,
						"uploads paused: %v — probing every %s (buffered=%d)\n",
						postErr, refusalProbeInterval, retryBuf.Len())
				} else if gate.Refusal() == "" {
					fmt.Fprintf(os.Stderr, "post flow window: %v (buffered=%d)\n", postErr, retryBuf.Len())
				}
				// Bump the dropped counter so /health surfaces the
				// asymmetry. A user with windows_emitted=42 and
				// windows_dropped=15 has a producing-but-not-landing
				// pipeline (network, auth, 5xx) — distinct from the
				// "0 emitted on long uptime" diagnostic, which catches
				// the producing-nothing case (Accessibility revoked).
				editorListener.RecordWindowDropped()
			} else {
				if gate.Clear() {
					fmt.Fprintln(os.Stderr, "uploads resumed")
				}
				// Record the success so /health's windows_emitted
				// counter reflects only actually-landed windows.
				editorListener.RecordWindowEmitted()
			}

			if !blocked {
				tracker.OnFlowWindow(postCtx, w)
			}
		}, func(s collector.Sample) {
			shieldTracker.OnSample(s, running().TimerRunning)
		})
		if runErr != nil && runErr != context.Canceled {
			fmt.Fprintf(os.Stderr, "collector error: %v\n", runErr)
			return 1
		}

	case "doctor":
		var asJSON bool
		for i := 1; i < len(args); i++ {
			if args[i] == "--json" {
				asJSON = true
			}
		}
		if err := runDoctor(cfg, asJSON); err != nil {
			return 1
		}

	case "status":
		var asJSON bool
		for i := 1; i < len(args); i++ {
			if args[i] == "--json" {
				asJSON = true
			}
		}
		if err := runStatus(cfg, asJSON); err != nil {
			return 1
		}

	case "recent":
		f, err := applyHereFlag(parseFlowFlags(args))
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}
		if err := runRecent(cfg, f.Minutes, f.Filter, f.AsJSON); err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}

	case "stats":
		f, err := applyHereFlag(parseFlowFlags(args))
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}
		if err := runStats(cfg, f.Minutes, f.Filter, f.AsJSON); err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}

	case "top":
		// `top` honors the same flag set as `recent` / `stats`. Cross-
		// axis filtering is genuinely useful: filter by language and
		// the by-repo / by-app leaderboards still answer "where do I
		// flow best when writing Go?" — same affordance the web cards
		// give when you click a chip.
		f, err := applyHereFlag(parseFlowFlags(args))
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}
		limit := f.Limit
		if limit == 0 {
			limit = DefaultTopLimit
		}
		if err := runTop(cfg, f.Minutes, f.Filter, limit, f.AsJSON); err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}

	case "open":
		// Optional --repo / --language / --bundle to deep-link a
		// filtered view (mirrors the chip filters on the web Insights
		// page; all three AND-compose). --here is shorthand for
		// `--repo $(git rev-parse --show-toplevel)`, useful from any
		// subdir of a paired workspace. --print writes the URL to
		// stdout instead of launching a browser, useful for shell
		// pipelines and headless setups.
		var filter OpenFilter
		var printOnly, useHere bool
		for i := 1; i < len(args); i++ {
			switch args[i] {
			case "--repo":
				if i+1 < len(args) {
					filter.Repo = args[i+1]
				}
			case "--language":
				if i+1 < len(args) {
					filter.Language = args[i+1]
				}
			case "--bundle":
				if i+1 < len(args) {
					filter.Bundle = args[i+1]
				}
			case "--here":
				useHere = true
			case "--print":
				printOnly = true
			}
		}
		if useHere {
			if filter.Repo != "" {
				fmt.Fprintln(os.Stderr, "error: --here and --repo are mutually exclusive")
				return 1
			}
			repo, err := resolveHereRepo()
			if err != nil {
				fmt.Fprintf(os.Stderr, "error: %v\n", err)
				return 1
			}
			filter.Repo = repo
		}
		if err := runOpen(cfg, filter, printOnly); err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}

	case "start":
		if err := runStart(cfg, args); err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}

	case "stop":
		if err := runStop(cfg, args); err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}

	case "note":
		if err := runNote(cfg, args); err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}

	case "mcp":
		if err := runMCP(ctx); err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}

	case "config":
		var asJSON bool
		for i := 1; i < len(args); i++ {
			if args[i] == "--json" {
				asJSON = true
			}
		}
		if err := runConfig(cfg, asJSON); err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}

	case "version":
		var asJSON bool
		for i := 1; i < len(args); i++ {
			if args[i] == "--json" {
				asJSON = true
			}
		}
		v := collectVersionInfo()
		if asJSON {
			out, err := formatVersionJSON(v)
			if err != nil {
				fmt.Fprintf(os.Stderr, "error: %v\n", err)
				return 1
			}
			fmt.Print(out)
		} else {
			fmt.Print(v)
		}

	case "unpair":
		// Check whether there was actually a token to remove so the
		// success message reflects reality. pair.DeleteToken is
		// idempotent (silently no-op if absent), but printing
		// "Device token removed" when nothing was removed reads as
		// either a lie or a bug; both are bad. A LoadToken read
		// failure isn't fatal — fall through and let DeleteToken
		// surface anything serious.
		hadToken := false
		if t, err := pair.LoadToken(); err == nil && t != "" {
			hadToken = true
		}
		if err := pair.DeleteToken(); err != nil {
			fmt.Fprintf(os.Stderr, "error removing token: %v\n", err)
			return 1
		}
		if hadToken {
			fmt.Println("Device token removed from keychain.")
			fmt.Println("Run `beatsd pair <code>` to re-link the daemon.")
		} else {
			fmt.Println("No pairing to remove — nothing was stored in the keychain.")
		}

	default:
		fmt.Fprintf(os.Stderr, "unknown command: %s\n", args[0])
		if suggestion := suggestCommand(args[0]); suggestion != "" {
			fmt.Fprintf(os.Stderr, "did you mean `%s`?\n", suggestion)
		}
		printUsage()
		return 1
	}
	return 0
}

// pollTimerContext keeps `timer` in sync with whether the user has an
// active timer on the API side. Runs until ctx is cancelled. Failures (API
// down, bad token) are logged once per minute at most so a flaky network
// doesn't flood stderr.
func pollTimerContext(ctx context.Context, c *client.Client, gate *client.RefusalGate, timer *atomic.Pointer[client.TimerContextResponse]) {
	const interval = 30 * time.Second
	tick := time.NewTicker(interval)
	defer tick.Stop()

	var lastErrLog time.Time

	check := func() {
		if gate.Blocked() {
			return // paused with the rest; a probe elsewhere reopens it
		}
		ctx2, cancel := context.WithTimeout(ctx, 5*time.Second)
		defer cancel()
		tc, err := c.GetTimerContext(ctx2)
		if err != nil {
			if gate.Note(err) {
				fmt.Fprintf(os.Stderr, "uploads paused: %v — probing every %s\n", err, refusalProbeInterval)
			} else if gate.Refusal() == "" && time.Since(lastErrLog) > time.Minute {
				fmt.Fprintf(os.Stderr, "timer-context poll: %v\n", err)
				lastErrLog = time.Now()
			}
			return
		}
		if gate.Clear() {
			fmt.Fprintln(os.Stderr, "uploads resumed")
		}
		timer.Store(tc)
	}

	check() // immediate so we don't wait 30s for the first signal
	for {
		select {
		case <-ctx.Done():
			return
		case <-tick.C:
			check()
		}
	}
}

// shortRepo returns the basename of a repo path for the log line so a
// 60-char workspace doesn't blow out the terminal.
func shortRepo(p string) string {
	if p == "" {
		return "-"
	}
	if i := lastSlash(p); i >= 0 && i < len(p)-1 {
		return p[i+1:]
	}
	return p
}

// lastSlash reports the index of the final path separator, either kind, so a
// Windows path shortens the same way a POSIX one does.
func lastSlash(s string) int {
	return strings.LastIndexAny(s, `/\`)
}

// maskToken returns a 6-char prefix of the device token, suitable
// for log lines and "replacing existing pairing" notices. The
// token itself is a credential — never print the full value.
// Empty input returns empty so callers can format unconditionally.
func maskToken(token string) string {
	const prefixLen = 6
	if len(token) <= prefixLen {
		return token
	}
	return token[:prefixLen]
}

// hasHelpFlag reports whether any of the args is `--help`, `-h`, or
// the bare `help` subcommand. Recognized in any position so per-
// command help (e.g. `beatsd recent --help`) routes to the same
// usage text the global form prints — without it, the recent
// dispatch arm would just execute, ignore the unknown flag, and
// fail with "not paired" or similar, leaving the user wondering.
func hasHelpFlag(args []string) bool {
	for _, a := range args {
		if a == "--help" || a == "-h" || a == "help" {
			return true
		}
	}
	return false
}

// knownCommands is the canonical list of dispatch arms recognized
// by main(). Kept in sync by hand — adding a command here without
// also adding a switch case is harmless (suggestCommand just
// returns the name and the user gets "unknown command" anyway).
var knownCommands = []string{
	"pair", "run", "doctor", "status",
	"recent", "stats", "top", "open",
	"start", "stop", "note", "mcp",
	"version", "config", "unpair",
}

// suggestCommand returns the closest known command name to [input]
// if the edit distance is small enough to be a plausible typo.
// Returns "" when no good match exists.
//
// Two rules:
//
//  1. Hard cap at distance ≤ 2 (catches the realistic typos:
//     "dotcor", "recnet", transposed pairs).
//  2. Distance must be strictly less than len(input) — short
//     inputs need short edits to qualify. Without this rule a
//     2-char input like "do" would suggest "top" (distance 2),
//     which feels like a wild guess rather than a useful nudge.
//
// On ties, prefer the candidate whose length is closest to the
// input — "stauts" (len 6) gets "status" (also 6, distance 2)
// over "stats" (len 5, distance 1) because the equal-length
// match is the more likely intent.
func suggestCommand(input string) string {
	const maxDistance = 2
	if input == "" {
		return ""
	}
	best := ""
	bestDist := maxDistance + 1
	bestLenDiff := 0
	for _, cmd := range knownCommands {
		d := levenshtein(input, cmd)
		if d > maxDistance || d >= len(input) {
			continue
		}
		lenDiff := absInt(len(cmd) - len(input))
		// Prefer lower distance; tie-break on smaller length
		// difference (more likely the intended command).
		if d < bestDist || (d == bestDist && lenDiff < bestLenDiff) {
			best = cmd
			bestDist = d
			bestLenDiff = lenDiff
		}
	}
	return best
}

func absInt(x int) int {
	if x < 0 {
		return -x
	}
	return x
}

// levenshtein computes the edit distance between two strings using
// the standard dynamic-programming recurrence — minimal allocs,
// O(len(a)*len(b)) time. Pure stdlib so we don't pull in a
// fuzzy-match dep just for the typo-suggestion path.
func levenshtein(a, b string) int {
	ra := []rune(a)
	rb := []rune(b)
	if len(ra) == 0 {
		return len(rb)
	}
	if len(rb) == 0 {
		return len(ra)
	}
	prev := make([]int, len(rb)+1)
	curr := make([]int, len(rb)+1)
	for j := range prev {
		prev[j] = j
	}
	for i := 1; i <= len(ra); i++ {
		curr[0] = i
		for j := 1; j <= len(rb); j++ {
			cost := 1
			if ra[i-1] == rb[j-1] {
				cost = 0
			}
			curr[j] = min(
				prev[j]+1,      // deletion
				curr[j-1]+1,    // insertion
				prev[j-1]+cost, // substitution
			)
		}
		prev, curr = curr, prev
	}
	return prev[len(rb)]
}

// printUsage writes the help text to stderr — used by error paths
// (no command, unknown command). For an explicit help request use
// printHelp, which writes to stdout so a `beatsd --help | grep` works.
func printUsage() { writeUsage(os.Stderr) }
func printHelp()  { writeUsage(os.Stdout) }

func writeUsage(out *os.File) {
	fmt.Fprintln(out, `Usage: beatsd <command> [flags]

Commands:
  pair <code>   Exchange a pairing code for a device token, with lifepete.com
                  --server URL     pair with a server of your own instead
                  --web URL        its web app, where that has another address
  run           Start the signal collector daemon
                  --dry-run        print computed flow windows without posting to the API
  doctor        Check pairing, API reachability, Accessibility permission, ports
                  --json           emit the report as a JSON object (for piping into jq)
  status        Print whether a daemon is running, timer state, and API reachability
                  --json           emit the report as a JSON object (for piping into jq)
  recent        Print the last hour of flow windows in a small table
                  --minutes N      override the window (default 60)
                  --repo PATH      narrow to a specific editor workspace
                  --here           shorthand for --repo $(git rev-parse --show-toplevel)
                  --language ID    narrow to a VS Code language id (e.g. go, dart)
                  --bundle ID      narrow to a macOS bundle id (e.g. com.microsoft.VSCode)
                  --json           emit raw windows as a JSON array (for piping into jq)
  top           Print top-5 leaderboards by repo / language / app for the recent window
                  --minutes N      override the window (default 60)
                  --repo PATH      narrow to a specific editor workspace
                  --here           shorthand for --repo $(git rev-parse --show-toplevel)
                  --language ID    narrow to a VS Code language id (e.g. go, dart)
                  --bundle ID      narrow to a macOS bundle id (e.g. com.microsoft.VSCode)
                  --limit N        cap each axis at N rows (default 5)
                  --json           emit the three leaderboards as a JSON object (for piping into jq)
  open          Open the Beats web UI Insights page in the system browser
                  --repo PATH      deep-link by editor workspace (?repo=…)
                  --here           shorthand for --repo $(git rev-parse --show-toplevel)
                  --language ID    deep-link by VS Code language id (?language=…)
                  --bundle ID      deep-link by macOS bundle id (?bundle=…)
                  --print          print the URL to stdout instead of launching
  stats         Print a one-line headline summary (count · avg · peak · best repo)
                  --minutes N      override the window (default 60)
                  --repo PATH      narrow to a specific editor workspace
                  --here           shorthand for --repo $(git rev-parse --show-toplevel)
                  --language ID    narrow to a VS Code language id
                  --bundle ID      narrow to a macOS bundle id
                  --json           emit the FlowWindowSummary object as JSON
  start <name>  Start a timer for the project matching <name> (exact/prefix/substring)
                  --json           emit {action, project_id, project_name} as JSON
  stop          Stop the running timer and print the logged duration
                  --json           emit {action, duration_minutes} as JSON
  note <text>   Add a line to the running session's note
                  --json           emit {action, project_id, project_name, note, organisation} as JSON
  mcp           Answer an AI assistant on this computer, which starts it itself:
                  claude mcp add --scope user beatsd -- beatsd mcp
  unpair        Remove the device token from the keychain
  version       Print version info
                  --json           emit version + build info as a JSON object (for piping into jq)
  config        Print the loaded daemon config (API + UI URLs, collector intervals)
                  --json           emit as a JSON object (for piping into jq)`)
}
