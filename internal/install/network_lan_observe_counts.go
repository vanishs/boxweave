package install

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sync/atomic"
	"time"
)

// Test-only observation counters for Ka A/B scan-cost experiments.
// Enabled when BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1. Not a product API.

var (
	lanObserveWorkloadSnapshots atomic.Uint64
	lanObserveHostSnapshots     atomic.Uint64
	lanObserveReadyCalls        atomic.Uint64
	lanObserveGuardReadbacks    atomic.Uint64
	lanObserveOwnedBoundary     atomic.Uint64
	lanObserveGlobalProjects    atomic.Uint64
	lanObserveGlobalNetworks    atomic.Uint64
	lanObserveGlobalInstances   atomic.Uint64
)

func lanObserveCountsEnabled() bool {
	return os.Getenv("BOXWEAVE_PR304_LAN_OBSERVE_COUNTS") == "1"
}

func lanObserveReset() {
	lanObserveWorkloadSnapshots.Store(0)
	lanObserveHostSnapshots.Store(0)
	lanObserveReadyCalls.Store(0)
	lanObserveGuardReadbacks.Store(0)
	lanObserveOwnedBoundary.Store(0)
	lanObserveGlobalProjects.Store(0)
	lanObserveGlobalNetworks.Store(0)
	lanObserveGlobalInstances.Store(0)
}

func lanObserveSnapshot() map[string]uint64 {
	return map[string]uint64{
		"workload_snapshots": lanObserveWorkloadSnapshots.Load(),
		"host_snapshots":     lanObserveHostSnapshots.Load(),
		"ready_calls":        lanObserveReadyCalls.Load(),
		"guard_readbacks":    lanObserveGuardReadbacks.Load(),
		"owned_boundary":     lanObserveOwnedBoundary.Load(),
		"global_projects":    lanObserveGlobalProjects.Load(),
		"global_networks":    lanObserveGlobalNetworks.Load(),
		"global_instances":   lanObserveGlobalInstances.Load(),
	}
}

func lanObserveDelta(before, after map[string]uint64) map[string]uint64 {
	out := make(map[string]uint64, len(after))
	for k, v := range after {
		out[k] = v - before[k]
	}
	return out
}

// NativeLANObserveCountsReset clears Ka A/B observation counters (lab harness).
func NativeLANObserveCountsReset() { lanObserveReset() }

// NativeLANObserveCounts returns Ka A/B observation counters (lab harness).
func NativeLANObserveCounts() map[string]uint64 { return lanObserveSnapshot() }

// NativeLANObservePredictedPlanningCounts documents the static planning-phase
// prediction for N ACL subjects (before+after compile each) under path A.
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

// NativeLANObservePredictedPlanningCountsB documents sealed/scoped Ready under
// R3-1: one Ready per planning phase using owned-boundary observation only.
// LAN-wide GetProjects / GetNetworksAllProjects / GetInstancesAllProjects stay
// at zero. Snapshot/readback counts are constant in N.
//
// Historical R2-P1.2 seal-aside runs forced full Ready (reconstruct+live) and
// observed 1/2/2/1; that harness remains valid only with the seal temporarily
// aside. Do not treat microbenchmark seal-aside counts as sealed Ready proof.
func NativeLANObservePredictedPlanningCountsB(n int) map[string]int {
	_ = n
	return map[string]int{
		"ready_calls":        1,
		"owned_boundary":     1,
		"workload_snapshots": 0,
		"host_snapshots":     0,
		"guard_readbacks":    1,
		"global_projects":    0,
		"global_networks":    0,
		"global_instances":   0,
	}
}

// NativeLANObserveAssertPlanningBDelta fails unless delta matches B prediction.
// Used by lab harnesses to detect a per-member Ready regression.
func NativeLANObserveAssertPlanningBDelta(delta map[string]uint64, n int) error {
	want := NativeLANObservePredictedPlanningCountsB(n)
	for k, w := range want {
		if int(delta[k]) != w {
			return fmt.Errorf("planning B %s: got %d want %d (n=%d)", k, delta[k], w, n)
		}
	}
	return nil
}

func lanObserveLogPath() string {
	path := os.Getenv("BOXWEAVE_PR304_LAN_OBSERVE_LOG")
	if path == "" {
		path = "/root/pr304-ka-delivery/observe-planning-realpath.jsonl"
	}
	return path
}

func lanObserveServiceTag() string {
	s := os.Getenv("BOXWEAVE_PR304_LAN_OBSERVE_SERVICE")
	if s == "" {
		return "unknown"
	}
	return s
}

func nativeLANObserveAppendRow(row map[string]any) {
	if !lanObserveCountsEnabled() {
		return
	}
	path := lanObserveLogPath()
	raw, err := json.Marshal(row)
	if err != nil {
		return
	}
	_ = os.MkdirAll(filepath.Dir(path), 0o755)
	f, err := os.OpenFile(path, os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o600)
	if err != nil {
		return
	}
	defer f.Close()
	_, _ = f.Write(append(raw, '\n'))
}

// nativeLANObserveRecordPlanningPhase appends one JSON line correlating a Peer
// original_id to in-process Ready/snapshot/guard deltas for that planning phase.
// planningPhase must be "apply" or "execute" for Peer grant/revoke harnesses
// (duplicate phase labels cannot replace a missing phase). Lab-only; enabled
// with BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1. Path override:
// BOXWEAVE_PR304_LAN_OBSERVE_LOG (default under /root/pr304-ka-delivery/).
func nativeLANObserveRecordPlanningPhase(originalID, planningPhase string, before, after map[string]uint64) {
	if !lanObserveCountsEnabled() || originalID == "" {
		return
	}
	if planningPhase != "apply" && planningPhase != "execute" && planningPhase != "other" {
		planningPhase = "other"
	}
	delta := lanObserveDelta(before, after)
	nativeLANObserveAppendRow(map[string]any{
		"kind":           "peer_planning",
		"service":        lanObserveServiceTag(),
		"ts_unix_ns":     time.Now().UnixNano(),
		"original_id":    originalID,
		"planning_phase": planningPhase,
		"delta":          delta,
		"cumulative":     after,
		"match_b":        NativeLANObserveAssertPlanningBDelta(delta, 0) == nil,
	})
}

// nativeLANObserveRecordReadyPhase records one Ready admission window for
// Create/Start/Stop/Delete/Peer lifecycle matrix rows (lab-only).
func nativeLANObserveRecordReadyPhase(before, after map[string]uint64) {
	if !lanObserveCountsEnabled() {
		return
	}
	delta := lanObserveDelta(before, after)
	nativeLANObserveAppendRow(map[string]any{
		"kind":       "ready",
		"service":    lanObserveServiceTag(),
		"ts_unix_ns": time.Now().UnixNano(),
		"delta":      delta,
		"cumulative": after,
		"match_b":    NativeLANObserveAssertPlanningBDelta(delta, 0) == nil,
	})
}
