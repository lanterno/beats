package focus

import (
	"testing"
	"time"
)

func recent(now time.Time, scores ...float64) *Recent {
	r := &Recent{}
	for i, score := range scores {
		r.Add(now.Add(-time.Duration(len(scores)-i)*time.Minute), score)
	}
	return r
}

func TestAt(t *testing.T) {
	yes, no := true, false
	for name, c := range map[string]struct {
		scores []float64
		want   *bool
	}{
		"nothing measured":          {nil, nil},
		"four are too few":          {[]float64{1, 1, 1, 1}, nil},
		"five that are high":        {[]float64{0.8, 0.8, 0.8, 0.8, 0.8}, &yes},
		"at the mark exactly":       {[]float64{0.75, 0.75, 0.75, 0.75, 0.5}, &yes},
		"just under it":             {[]float64{0.75, 0.75, 0.75, 0.75, 0.49}, &no},
		"a distraction counts as 0": {[]float64{0.8, 0.8, 0.8, 0.8, 0.8, 0}, &no},
	} {
		t.Run(name, func(t *testing.T) {
			now := time.Now()
			got := recent(now, c.scores...).At(now)
			if (got.InFlow == nil) != (c.want == nil) || (got.InFlow != nil && *got.InFlow != *c.want) {
				t.Errorf("in flow: got %v, want %v", got.InFlow, c.want)
			}
			if (got.LastReadingAt == nil) != (len(c.scores) == 0) {
				t.Errorf("last reading: got %v for %d readings", got.LastReadingAt, len(c.scores))
			}
		})
	}
}

func TestAt_LeavesOutReadingsFromBeforeTheClockWasSetBack(t *testing.T) {
	now := time.Now()
	r := recent(now, 0.5, 0.5, 0.5, 0.5, 0.5)
	for i := range 9 {
		r.readings = append(r.readings, reading{now.Add(2*time.Hour - time.Duration(i)*time.Minute), 1})
	}
	got := r.At(now)
	if got.InFlow == nil || *got.InFlow || got.LastReadingAt.After(now) {
		t.Errorf("got in flow %v, last %v; want no, and nothing from later", got.InFlow, got.LastReadingAt)
	}
}

func TestAt_ForgetsWhatIsOlderThanTenMinutes(t *testing.T) {
	now := time.Now()
	r := recent(now, 1, 1, 1, 1, 1)
	if got := r.At(now.Add(5 * time.Minute)); got.InFlow == nil || !*got.InFlow {
		t.Fatalf("all five are within ten minutes: got %v", got.InFlow)
	}
	if got := r.At(now.Add(6 * time.Minute)); got.InFlow != nil || got.LastReadingAt == nil {
		t.Errorf("four are left, too few to say: got %+v", got)
	}
	if got := r.At(now.Add(time.Hour)); got.InFlow != nil || got.LastReadingAt != nil {
		t.Errorf("nothing is left after an hour: got %+v", got)
	}
}
