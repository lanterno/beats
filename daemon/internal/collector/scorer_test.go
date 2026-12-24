package collector

import (
	"math"
	"testing"
	"time"
)

func TestComputeFlowWindow_EmptySamples(t *testing.T) {
	now := time.Now().UTC()
	w := DefaultScorer().ComputeFlowWindow(nil, now, now.Add(time.Minute), "", "")

	if w.CadenceScore != 0.5 {
		t.Errorf("expected cadence 0.5 for empty, got %f", w.CadenceScore)
	}
	if w.CoherenceScore != 0.5 {
		t.Errorf("expected coherence 0.5 for empty, got %f", w.CoherenceScore)
	}
	if w.FlowScore < 0 || w.FlowScore > 1 {
		t.Errorf("flow score out of range: %f", w.FlowScore)
	}
}

func TestComputeFlowWindow_SingleApp_NotIdle(t *testing.T) {
	now := time.Now().UTC()
	samples := make([]Sample, 12)
	for i := range samples {
		samples[i] = Sample{
			CollectedAt: now.Add(time.Duration(i*5) * time.Second),
			BundleID:    "com.microsoft.VSCode",
			AppName:     "Visual Studio Code",
			IdleSeconds: 2.0,
			EventCount:  -1, // no event tap
		}
	}

	w := DefaultScorer().ComputeFlowWindow(samples, now, now.Add(time.Minute), "", "")

	if w.CoherenceScore != 1.0 {
		t.Errorf("expected coherence 1.0 for single app, got %f", w.CoherenceScore)
	}
	if w.IdleFraction != 0.0 {
		t.Errorf("expected idle fraction 0.0, got %f", w.IdleFraction)
	}
	if w.DominantBundleID != "com.microsoft.VSCode" {
		t.Errorf("expected dominant VS Code, got %s", w.DominantBundleID)
	}
	if w.DominantCategory != "coding" {
		t.Errorf("expected category coding, got %s", w.DominantCategory)
	}
	if w.ContextSwitches != 0 {
		t.Errorf("expected 0 context switches, got %d", w.ContextSwitches)
	}
	// No event tap and no timer: the one part measured is the score.
	if math.Abs(w.FlowScore-1.0) > 1e-9 {
		t.Errorf("expected flow score 1.0, got %f", w.FlowScore)
	}
}

func TestComputeFlowWindow_MultipleApps_HighEntropy(t *testing.T) {
	now := time.Now().UTC()
	apps := []string{
		"com.microsoft.VSCode",
		"com.tinyspeck.slackmacgap",
		"com.google.Chrome",
		"com.apple.mail",
	}
	var samples []Sample
	for i := 0; i < 12; i++ {
		samples = append(samples, Sample{
			CollectedAt: now.Add(time.Duration(i*5) * time.Second),
			BundleID:    apps[i%len(apps)],
			AppName:     "app",
			IdleSeconds: 1.0,
			EventCount:  -1,
		})
	}

	w := DefaultScorer().ComputeFlowWindow(samples, now, now.Add(time.Minute), "", "")

	// 4 apps with equal distribution: entropy is maximal, coherence should be low
	if w.CoherenceScore > 0.1 {
		t.Errorf("expected low coherence for 4 equal apps, got %f", w.CoherenceScore)
	}
	// Many context switches
	if w.ContextSwitches < 8 {
		t.Errorf("expected many context switches, got %d", w.ContextSwitches)
	}
}

func TestComputeFlowWindow_WithIdlePenalty(t *testing.T) {
	now := time.Now().UTC()
	var samples []Sample
	for i := 0; i < 10; i++ {
		idle := 1.0
		if i >= 5 { // 50% idle
			idle = 60.0
		}
		samples = append(samples, Sample{
			CollectedAt: now.Add(time.Duration(i*5) * time.Second),
			BundleID:    "com.apple.dt.Xcode",
			AppName:     "Xcode",
			IdleSeconds: idle,
			EventCount:  -1,
		})
	}

	w := DefaultScorer().ComputeFlowWindow(samples, now, now.Add(50*time.Second), "", "")

	if math.Abs(w.IdleFraction-0.5) > 0.01 {
		t.Errorf("expected idle fraction 0.5, got %f", w.IdleFraction)
	}
	// idle_penalty = max(0, 0.5 - 0.2) * 1.25 = 0.375
	// Without penalty: 1.0, coherence being the one part measured.
	if math.Abs(w.FlowScore-0.625) > 0.02 {
		t.Errorf("expected flow score ~0.625 with idle penalty, got %f", w.FlowScore)
	}
}

func TestComputeFlowWindow_OnlyWhatWasMeasuredCounts(t *testing.T) {
	now := time.Now().UTC()
	cases := []struct {
		name            string
		events          int64
		idle            float64
		project, wanted string
		score           float64
	}{
		{"no timer: cadence and coherence share the whole", 100, 0, "", "", 0.75},
		{"a timer on a matching project", 100, 0, "p1", "coding", 0.8},
		{"a timer on another kind of project", 100, 0, "p1", "design", 0.6},
		{"a project without a category measures no fit", 100, 0, "p1", "", 0.75},
		{"no event tap, but somebody is there", -1, 0, "", "", 1.0},
		{"neither input nor idle time can be told", -1, -1, "", "", 0.6},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			samples := []Sample{{BundleID: "com.apple.dt.Xcode", IdleSeconds: c.idle, EventCount: c.events}}
			w := DefaultScorer().ComputeFlowWindow(samples, now, now.Add(time.Minute), c.project, c.wanted)
			if math.Abs(w.FlowScore-c.score) > 1e-9 {
				t.Errorf("flow score %f, want %f", w.FlowScore, c.score)
			}
		})
	}
}

func TestComputeCadence_LowAndHighRates(t *testing.T) {
	// 12 samples at 5s = 1 minute. The heuristic is 200 events/min = 1.0.
	const epmFull = 200.0
	now := time.Now().UTC()

	build := func(eventsPerSample int64) []Sample {
		s := make([]Sample, 12)
		for i := range s {
			s[i] = Sample{
				CollectedAt: now.Add(time.Duration(i*5) * time.Second),
				BundleID:    "com.apple.dt.Xcode",
				IdleSeconds: 1.0,
				EventCount:  eventsPerSample,
			}
		}
		return s
	}

	// 0 events → cadence = 0
	if got := computeCadence(build(0), time.Minute); got != 0.0 {
		t.Errorf("zero events should give cadence 0.0, got %f", got)
	}
	// Roughly half-full: 100 events/min spread over 12 samples ≈ 8.3
	// per sample → 8 events × 12 samples = 96 events / 1 min ≈ 0.48
	if got := computeCadence(build(8), time.Minute); math.Abs(got-0.48) > 0.05 {
		t.Errorf("8 events/sample should give cadence ~0.48, got %f", got)
	}
	// Beyond full: 50 events/sample × 12 samples = 600/min — clamps to 1.0
	if got := computeCadence(build(50), time.Minute); got != 1.0 {
		t.Errorf("beyond-full rate should clamp to 1.0, got %f", got)
	}
	_ = epmFull // silence unused-const warning if the heuristic ever changes
}

func TestComputeCadence_NormalizesToActualWindowDuration(t *testing.T) {
	// Regression guard: the previous implementation hardcoded
	// "5s samples" so the events-per-minute denominator was
	// `len(samples) * 5 / 60` minutes. A user with
	// PollIntervalSec=10 (samples every 10s) would get a
	// denominator of half real, doubling the cadence score.
	// Now the duration comes from the window's actual span,
	// so the same per-minute event rate produces the same
	// cadence regardless of poll cadence.
	now := time.Now().UTC()
	build := func(numSamples int, eventsPerSample int64) []Sample {
		s := make([]Sample, numSamples)
		for i := range s {
			s[i] = Sample{
				CollectedAt: now.Add(time.Duration(i) * time.Second),
				BundleID:    "com.apple.dt.Xcode",
				EventCount:  eventsPerSample,
			}
		}
		return s
	}
	// Same total event count (96) over a 1-minute window, sampled
	// at two different cadences — cadence score should be identical
	// since the window duration is the same. Old code computed
	// duration as len(samples)*5/60, so 12-sample and 6-sample
	// runs would have produced different denominators.
	medium := computeCadence(build(12, 8), time.Minute) // 12 × 8 = 96
	sparse := computeCadence(build(6, 16), time.Minute) // 6 × 16 = 96
	if math.Abs(medium-sparse) > 0.001 {
		t.Errorf("same total events / same window = same cadence; got %f vs %f", medium, sparse)
	}
}

func TestComputeCadence_MixedAvailability_OnlyEventTapSamplesCount(t *testing.T) {
	// Half the samples have EventCount=-1 (no event tap), half are real.
	// The function should still return a sensible cadence based on the
	// real samples — not skew because half the data is "missing".
	now := time.Now().UTC()
	samples := make([]Sample, 12)
	for i := range samples {
		ec := int64(-1)
		if i%2 == 0 {
			ec = 16 // 6 samples × 16 events = 96 over half the window
		}
		samples[i] = Sample{
			CollectedAt: now.Add(time.Duration(i*5) * time.Second),
			BundleID:    "com.apple.dt.Xcode",
			IdleSeconds: 1.0,
			EventCount:  ec,
		}
	}
	c := computeCadence(samples, time.Minute)
	// We don't pin an exact value here (the function divides total by
	// duration computed from len(samples), which includes the missing
	// ones — that's a known quirk worth pinning if changed) but it
	// should be a real number, not the 0.5 fallback.
	if c == 0.5 {
		t.Errorf("expected real cadence value, got fallback 0.5")
	}
	if c < 0 || c > 1 {
		t.Errorf("cadence out of range: %f", c)
	}
}

func TestComputeCoherence_EmptyAndSingleSample(t *testing.T) {
	// No bundle counts at all → 0.5, the same "unknown" the cadence
	// fallback and the empty-window path use.
	//
	// This assertion used to read 1.0, on the reasoning that "nothing
	// happened" reads as "you weren't context switching". That holds
	// looking at coherence alone and breaks looking at the system: the
	// score isn't a question we answer, it's a measurement we persist.
	// A platform whose FrontmostApp always returns empty took this
	// branch on every window and published 0.600 forever — 0.4 cadence
	// fallback plus 0.4 phantom coherence — indistinguishable from a
	// real reading. Absence of evidence has to score as absence, not as
	// evidence of ideal focus.
	if got := computeCoherence(nil); got != 0.5 {
		t.Errorf("no observed apps should give coherence 0.5, got %f", got)
	}
	// Samples that arrived but carried no bundle ID are the same
	// situation as no samples: we saw nothing.
	blind := []Sample{{BundleID: ""}, {BundleID: ""}, {BundleID: ""}}
	if got := computeCoherence(blind); got != 0.5 {
		t.Errorf("blind samples should give coherence 0.5, got %f", got)
	}
	// Single sample, single bundle: definitely focused. One *observed*
	// app is still full coherence — that's the case n == 1 keeps.
	got := computeCoherence([]Sample{{BundleID: "com.apple.dt.Xcode"}})
	if got != 1.0 {
		t.Errorf("single-sample coherence should be 1.0, got %f", got)
	}
}

// TestComputeFlowWindow_BlindWindowIsNotPlausible is the regression
// guard for the defect that motivated the Windows collector work.
//
// The sample shape here is exactly what a platform with no app
// detection and no event tap produces: samples arrive on schedule,
// every field the scorer reads is empty. Before the coherence fix this
// yielded precisely 0.600 on every window forever, which is squarely
// inside the range a real working session produces — so nothing
// downstream could tell it apart from data.
func TestComputeFlowWindow_BlindWindowIsNotPlausible(t *testing.T) {
	start := time.Now().UTC()
	end := start.Add(time.Minute)

	samples := make([]Sample, 0, 12)
	for i := range 12 {
		samples = append(samples, Sample{
			CollectedAt: start.Add(time.Duration(i) * 5 * time.Second),
			BundleID:    "", // app detection unavailable
			AppName:     "",
			IdleSeconds: 0.0, // idle detection unavailable — reads as active
			EventCount:  -1,  // event tap unavailable
		})
	}

	w := DefaultScorer().ComputeFlowWindow(samples, start, end, "", "")

	if w.FlowScore == 0.6 {
		t.Errorf("blind window scored exactly 0.600 again — the phantom-coherence " +
			"regression is back; a window where nothing was observed must not " +
			"land in the middle of the plausible range")
	}
	if w.CoherenceScore != 0.5 {
		t.Errorf("blind window coherence = %f, want 0.5", w.CoherenceScore)
	}
	if w.CadenceScore != 0.5 {
		t.Errorf("blind window cadence = %f, want 0.5 (fallback)", w.CadenceScore)
	}
	if w.FlowScore != unknownScore {
		t.Errorf("blind window flow = %f, want %f", w.FlowScore, unknownScore)
	}
	if w.DominantBundleID != "" {
		t.Errorf("blind window should have no dominant bundle, got %q", w.DominantBundleID)
	}
}

func TestComputeContextSwitches_IgnoresEmptyBundles(t *testing.T) {
	// The frontmost-app helper occasionally returns an empty bundle ID
	// (briefly, e.g. during a Spaces switch). A naive switch counter
	// would over-count those as "context switches"; the real impl
	// skips transitions involving empty IDs.
	now := time.Now().UTC()
	samples := []Sample{
		{CollectedAt: now, BundleID: "A"},
		{CollectedAt: now.Add(5 * time.Second), BundleID: ""},
		{CollectedAt: now.Add(10 * time.Second), BundleID: "B"},
		{CollectedAt: now.Add(15 * time.Second), BundleID: "B"},
	}
	if got := computeContextSwitches(samples); got != 0 {
		t.Errorf("empty-bundle transitions should not count, got %d switches", got)
	}
}

func TestComputeIdleFraction_BoundaryConditions(t *testing.T) {
	// Idle threshold is 30s. A sample at exactly 30 should NOT count as
	// idle (the impl uses strict >, not >=). One above does.
	at30 := []Sample{{IdleSeconds: 30.0}}
	if DefaultScorer().computeIdleFraction(at30) != 0.0 {
		t.Errorf("exactly 30s idle should not count as idle")
	}
	above := []Sample{{IdleSeconds: 30.5}}
	if DefaultScorer().computeIdleFraction(above) != 1.0 {
		t.Errorf("30.5s should fully count as idle")
	}
	if DefaultScorer().computeIdleFraction(nil) != 0.0 {
		t.Errorf("empty samples should give 0.0 idle fraction")
	}
}

func TestClamp(t *testing.T) {
	cases := []struct {
		v, lo, hi, want float64
	}{
		{0.5, 0.0, 1.0, 0.5},
		{-0.1, 0.0, 1.0, 0.0},
		{1.5, 0.0, 1.0, 1.0},
		{0.0, 0.0, 1.0, 0.0},
		{1.0, 0.0, 1.0, 1.0},
	}
	for _, c := range cases {
		if got := clamp(c.v, c.lo, c.hi); got != c.want {
			t.Errorf("clamp(%v, %v, %v) = %v, want %v", c.v, c.lo, c.hi, got, c.want)
		}
	}
}

func TestComputeFlowWindow_CategoryFit(t *testing.T) {
	now := time.Now().UTC()
	samples := []Sample{{
		CollectedAt: now,
		BundleID:    "com.apple.dt.Xcode",
		AppName:     "Xcode",
		IdleSeconds: 0,
		EventCount:  -1,
	}}

	// Timer running on a coding project
	w := DefaultScorer().ComputeFlowWindow(samples, now, now.Add(5*time.Second), "proj-123", "coding")
	if w.CategoryFitScore != 1.0 {
		t.Errorf("expected category fit 1.0 for coding match, got %f", w.CategoryFitScore)
	}

	// Timer running on a design project (mismatch)
	w = DefaultScorer().ComputeFlowWindow(samples, now, now.Add(5*time.Second), "proj-456", "design")
	if w.CategoryFitScore != 0.0 {
		t.Errorf("expected category fit 0.0 for mismatch, got %f", w.CategoryFitScore)
	}

	// No timer running
	w = DefaultScorer().ComputeFlowWindow(samples, now, now.Add(5*time.Second), "", "")
	if w.CategoryFitScore != 0.0 {
		t.Errorf("expected category fit 0.0 with no timer, got %f", w.CategoryFitScore)
	}
}

// TestScoringWeights_ShiftFlowScore verifies the weights actually reach the
// formula. Identical samples under different weights must produce different
// scores — otherwise the wiring is broken and the defaults are still in use.
//
// No cleanup needed: each Scorer owns its own weights, so a test that tunes
// them cannot leak into the next one. That was not true of the package-level
// vars this replaced.
func TestScoringWeights_ShiftFlowScore(t *testing.T) {
	// Full coherence (a single app) and a cadence of 0.5.
	now := time.Now().UTC()
	samples := []Sample{
		{CollectedAt: now, BundleID: "com.apple.Xcode", IdleSeconds: 0, EventCount: 50},
		{CollectedAt: now, BundleID: "com.apple.Xcode", IdleSeconds: 0, EventCount: 50},
	}

	wDefault := DefaultScorer().ComputeFlowWindow(samples, now, now.Add(time.Minute), "", "")

	// All-coherence config: tiny weight on cadence/category, full on
	// coherence. Score should rise (default 0.75, tuned ~1.0).
	tuned := NewScorer(ScoringParams{
		CadenceWeight:    0.001, // zero means "keep the default" — tiny positive.
		CoherenceWeight:  1.0,
		CategoryWeight:   0.001,
		IdleThresholdSec: 30.0,
	})
	wTuned := tuned.ComputeFlowWindow(samples, now, now.Add(time.Minute), "", "")

	if wTuned.FlowScore <= wDefault.FlowScore {
		t.Errorf(
			"tuned weights should boost coherence-dominated score: default=%.3f tuned=%.3f",
			wDefault.FlowScore, wTuned.FlowScore,
		)
	}
	if wTuned.FlowScore < 0.95 {
		t.Errorf(
			"with coherence weight=1.0 on a single-app window, expected near-1.0 score; got %.3f",
			wTuned.FlowScore,
		)
	}
}

// TestNewScorer_IgnoresZeros: a zero field means "keep the shipped default".
// That lets the daemon pass a partially-populated ScoringConfig straight
// through — e.g. a toml setting only idle_threshold_sec — without zeroing the
// weights it did not mention.
func TestNewScorer_IgnoresZeros(t *testing.T) {
	sc := NewScorer(ScoringParams{IdleThresholdSec: 60.0})

	if sc.cadenceWeight != defaultCadenceWeight {
		t.Errorf("cadence weight clobbered by zero: got %f, want %f",
			sc.cadenceWeight, defaultCadenceWeight)
	}
	if sc.coherenceWeight != defaultCoherenceWeight {
		t.Errorf("coherence weight clobbered by zero: got %f, want %f",
			sc.coherenceWeight, defaultCoherenceWeight)
	}
	if sc.categoryWeight != defaultCategoryWeight {
		t.Errorf("category weight clobbered by zero: got %f, want %f",
			sc.categoryWeight, defaultCategoryWeight)
	}
	if sc.idleThresholdSec != 60.0 {
		t.Errorf("idle threshold not applied: got %f, want 60", sc.idleThresholdSec)
	}
}

// TestScorers_AreIndependent pins what the struct bought: two Scorers with
// different tunables coexist. With package-level vars the second construction
// silently rewrote the first one's weights.
func TestScorers_AreIndependent(t *testing.T) {
	now := time.Now().UTC()
	samples := []Sample{
		{CollectedAt: now, BundleID: "com.apple.Xcode", IdleSeconds: 0, EventCount: 50},
		{CollectedAt: now, BundleID: "com.apple.Xcode", IdleSeconds: 0, EventCount: 50},
	}

	lenient := NewScorer(ScoringParams{CoherenceWeight: 1.0, CadenceWeight: 0.001, CategoryWeight: 0.001})
	strict := DefaultScorer()

	first := lenient.ComputeFlowWindow(samples, now, now.Add(time.Minute), "", "")
	second := strict.ComputeFlowWindow(samples, now, now.Add(time.Minute), "", "")
	third := lenient.ComputeFlowWindow(samples, now, now.Add(time.Minute), "", "")

	if first.FlowScore != third.FlowScore {
		t.Errorf("lenient scorer changed after another was used: %.3f then %.3f",
			first.FlowScore, third.FlowScore)
	}
	if second.FlowScore >= first.FlowScore {
		t.Errorf("expected the default scorer to score lower here: default=%.3f lenient=%.3f",
			second.FlowScore, first.FlowScore)
	}
}
