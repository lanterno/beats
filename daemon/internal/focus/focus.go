// Package focus answers whether the person is concentrating right now, from
// the last ten minutes this daemon measured and nothing else.
package focus

import (
	"slices"
	"sync"
	"time"
)

// The rule is the API's `in_flow` (api/src/beats/domain/flow.py) and the
// companion's `inFlow` (companion/lib/state/prefs.dart).
const (
	lookback = 10 * time.Minute
	enough   = 5
	inFlow   = 0.7
)

// Now is the answer. InFlow is nil under five readings, which is too few to
// say and says nothing either way. LastReadingAt is nil without one.
type Now struct {
	InFlow        *bool      `json:"in_flow"`
	LastReadingAt *time.Time `json:"last_reading_at"`
}

type reading struct {
	start time.Time
	score float64
}

// Recent keeps the readings of the last ten minutes in memory. The zero value
// is ready to use, and it is safe for concurrent use.
type Recent struct {
	mu       sync.Mutex
	readings []reading
}

// Add notes a reading by when its minute began. A distraction is one with a
// score of 0, as it is for the API.
func (r *Recent) Add(start time.Time, score float64) {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.drop(time.Now())
	// Round(0) leaves the wall clock alone. The other one stands still while
	// the computer sleeps, and would call this morning's readings recent.
	r.readings = append(r.readings, reading{start.Round(0), score})
}

// At answers as of `now`.
func (r *Recent) At(now time.Time) Now {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.drop(now)
	if len(r.readings) == 0 {
		return Now{}
	}
	last, sum := r.readings[0].start, 0.0
	for _, one := range r.readings {
		sum += one.score
		if one.start.After(last) {
			last = one.start
		}
	}
	answer := Now{LastReadingAt: &last}
	if len(r.readings) >= enough {
		yes := sum/float64(len(r.readings)) >= inFlow
		answer.InFlow = &yes
	}
	return answer
}

func (r *Recent) drop(now time.Time) {
	since := now.Round(0).Add(-lookback)
	r.readings = slices.DeleteFunc(r.readings, func(one reading) bool {
		// One from later than now is from before the clock was set back.
		return one.start.Before(since) || one.start.After(now)
	})
}
