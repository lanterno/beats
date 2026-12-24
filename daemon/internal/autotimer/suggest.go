// Package autotimer detects sustained flow and suggests starting a timer.
package autotimer

import (
	"context"
	"fmt"
	"log"
	"time"

	"github.com/ahmedElghable/beats/daemon/internal/client"
	"github.com/ahmedElghable/beats/daemon/internal/collector"
	"github.com/ahmedElghable/beats/daemon/internal/notify"
)

const (
	// recentWindows is how many of the last windows the offer looks at.
	recentWindows = 10
	// MinHighFlow is how many of those have to be high before a timer is
	// offered: eight of the last ten minutes at one window a minute. Not eight
	// in a row, since a glance at a chat is one low window and no end of work.
	MinHighFlow = 8
	// endedBelow ends a stretch of work once fewer of the recent windows than
	// this are high. The same category may be offered again after that.
	endedBelow = 5
	// FlowThreshold is the minimum flow score to count as "high flow".
	FlowThreshold = 0.7
)

// Suggester is the slice of the API client the tracker actually needs. We
// take an interface (instead of the concrete *client.Client) so tests can
// inject a fake without spinning up an HTTP server. *client.Client already
// satisfies this; nothing changes for callers.
type Suggester interface {
	SuggestTimer(ctx context.Context, w client.FlowWindowRequest) (*client.AutoTimerSuggestion, error)
}

// Notifier is the side-effect side of the tracker — what to do when a
// suggestion fires. Defaults to notify.Send, but tests pass a capturing
// closure to avoid firing real OS notifications.
type Notifier func(title, body string)

// Tracker watches flow windows and suggests timer starts when sustained
// high flow is detected without a running timer.
type Tracker struct {
	client                Suggester
	notify                Notifier
	recent                []recentWindow // oldest first, at most recentWindows
	lastSuggestedCategory string
}

type recentWindow struct {
	start time.Time
	high  bool
}

// NewTracker creates a new auto-timer suggestion tracker that posts to the
// given API client and fires desktop notifications via notify.Send.
func NewTracker(c Suggester) *Tracker {
	return &Tracker{client: c, notify: notify.Send}
}

// NewTrackerWithNotifier is the testable form: lets the caller intercept
// the notification side effect.
func NewTrackerWithNotifier(c Suggester, n Notifier) *Tracker {
	if n == nil {
		n = notify.Send
	}
	return &Tracker{client: c, notify: n}
}

// OnFlowWindow is called after each flow window computation.
// It checks if sustained high flow warrants a timer suggestion.
func (t *Tracker) OnFlowWindow(ctx context.Context, w collector.FlowWindow) {
	if w.ActiveProjectID != "" {
		// A timer runs, so there is nothing to offer, and the minutes under it
		// are no reason to offer one the moment it stops.
		t.recent = nil
		t.lastSuggestedCategory = ""
		return
	}

	high := w.FlowScore >= FlowThreshold
	t.recent = append(t.recent, recentWindow{start: w.WindowStart, high: high})
	if len(t.recent) > recentWindows {
		t.recent = t.recent[1:]
	}
	highCount := 0
	var firstHigh time.Time
	for _, r := range t.recent {
		if !r.high {
			continue
		}
		if highCount == 0 {
			firstHigh = r.start
		}
		highCount++
	}
	if highCount < endedBelow {
		t.lastSuggestedCategory = ""
	}
	if !high || highCount < MinHighFlow {
		return
	}

	// Don't re-suggest for the same category
	if w.DominantCategory == t.lastSuggestedCategory {
		return
	}

	// Ask API if we should suggest
	suggestion, err := t.client.SuggestTimer(ctx, client.FlowWindowRequest{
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
		ActiveProjectID:  w.ActiveProjectID,
		// Editor heartbeat fields. The API's /suggest-timer
		// matches editor_repo against project.autostart_repos
		// before falling back to category — without these
		// forwarded the API can only category-match, defeating
		// the per-repo auto-start design (commit 69da1f5).
		EditorRepo:     w.EditorRepo,
		EditorBranch:   w.EditorBranch,
		EditorLanguage: w.EditorLanguage,
	})
	if err != nil {
		log.Printf("autotimer: suggest API call failed: %v", err)
		return
	}

	if !suggestion.ShouldSuggest {
		return
	}

	t.lastSuggestedCategory = w.DominantCategory
	log.Printf("autotimer: suggesting timer for %q (project: %s)", suggestion.ProjectName, suggestion.ProjectID)

	// Minutes on the clock, not a count of windows: FlushIntervalSec may be
	// something else than a minute.
	elapsedMin := max(1, int(w.WindowEnd.Sub(firstHigh).Minutes()))
	t.notify(
		"Start timer?",
		fmt.Sprintf("You've been focused on %s for %d minutes. Start tracking \"%s\"?",
			w.DominantCategory, elapsedMin, suggestion.ProjectName),
	)
}
