package install

import (
	"os"
	"sync/atomic"
)

// Test-only observation counters for Ka A/B scan-cost experiments.
// Enabled when BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1. Not a product API.

var (
	lanObserveWorkloadSnapshots atomic.Uint64
	lanObserveHostSnapshots     atomic.Uint64
	lanObserveReadyCalls        atomic.Uint64
	lanObserveGuardReadbacks    atomic.Uint64
)

func lanObserveCountsEnabled() bool {
	return os.Getenv("BOXWEAVE_PR304_LAN_OBSERVE_COUNTS") == "1"
}

func lanObserveReset() {
	lanObserveWorkloadSnapshots.Store(0)
	lanObserveHostSnapshots.Store(0)
	lanObserveReadyCalls.Store(0)
	lanObserveGuardReadbacks.Store(0)
}

func lanObserveSnapshot() map[string]uint64 {
	return map[string]uint64{
		"workload_snapshots": lanObserveWorkloadSnapshots.Load(),
		"host_snapshots":     lanObserveHostSnapshots.Load(),
		"ready_calls":        lanObserveReadyCalls.Load(),
		"guard_readbacks":    lanObserveGuardReadbacks.Load(),
	}
}

// NativeLANObserveCountsReset clears Ka A/B observation counters (lab harness).
func NativeLANObserveCountsReset() { lanObserveReset() }

// NativeLANObserveCounts returns Ka A/B observation counters (lab harness).
func NativeLANObserveCounts() map[string]uint64 { return lanObserveSnapshot() }

// NativeLANObservePredictedPlanningCounts documents the static planning-phase
// prediction for N ACL subjects (before+after compile each).
func NativeLANObservePredictedPlanningCounts(n int) map[string]int {
	if n < 0 {
		n = 0
	}
	return map[string]int{
		"ready_calls":        2 * n,
		"workload_snapshots": 4 * n,
		"host_snapshots":     4 * n,
		"guard_readbacks":    2 * n,
	}
}

// NativeLANObservePredictedPlanningCountsB documents experiment B: one Ready
// (immutable planning input) per phase, then 2N compiles from that cache.
// Snapshot/readback counts are constant in N.
func NativeLANObservePredictedPlanningCountsB(n int) map[string]int {
	_ = n
	return map[string]int{
		"ready_calls":        1,
		"workload_snapshots": 2,
		"host_snapshots":     2,
		"guard_readbacks":    1,
	}
}

// NativeLANObservePredictedPlanningCountsC documents experiment C1 (single
// scan): B amortize plus narrow Ready (one reconstruct; no second snapshot
// pair). Does not prove the second observation is redundant under drift.
func NativeLANObservePredictedPlanningCountsC(n int) map[string]int {
	_ = n
	return map[string]int{
		"ready_calls":        1,
		"workload_snapshots": 1,
		"host_snapshots":     1,
		"guard_readbacks":    1,
	}
}
