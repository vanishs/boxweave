package install

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"strconv"
	"testing"
	"time"
)

// TestPR304KaLANObservePlanningA measures Ready/snapshot/readback counts for
// N subjects under activated topology (Ka experiment A).
//
// Env:
//
//	BOXWEAVE_PR304_LAN_OBSERVE_PLANNING=1
//	BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1
//	BOXWEAVE_PR304_LAN_OBSERVE_N=2|8  (default 2)
//
// Runs 2N nativeLANLifecycleReady calls to mirror before+after compile per
// member in nativePeerScopedRootTransitionWithACL. Records JSON under
// /root/pr304-ka-delivery/ when writable.
func TestPR304KaLANObservePlanningA(t *testing.T) {
	if os.Getenv("BOXWEAVE_PR304_LAN_OBSERVE_PLANNING") != "1" {
		t.Skip("BOXWEAVE_PR304_LAN_OBSERVE_PLANNING not set")
	}
	if os.Getenv("BOXWEAVE_PR304_LAN_OBSERVE_COUNTS") != "1" {
		t.Fatal("BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1 required")
	}
	if os.Geteuid() != 0 {
		t.Fatal("root required")
	}
	n := 2
	if raw := os.Getenv("BOXWEAVE_PR304_LAN_OBSERVE_N"); raw != "" {
		v, err := strconv.Atoi(raw)
		if err != nil || v < 1 || v > 64 {
			t.Fatalf("invalid BOXWEAVE_PR304_LAN_OBSERVE_N: %q", raw)
		}
		n = v
	}

	ctx := context.Background()
	id, policy, _, err := nativeLANLifecycleReady(ctx)
	if err != nil {
		t.Fatalf("lifecycle ready: %v", err)
	}
	if policy == nil || id != nativeEgressPolicyTopologyLANV1 {
		t.Fatalf("expected activated topology-lan-v1, got id=%q policy=%v", id, policy != nil)
	}

	predicted := NativeLANObservePredictedPlanningCounts(n)
	NativeLANObserveCountsReset()
	start := time.Now()
	// 2N Ready calls: before+after compile for each of N members.
	for i := 0; i < 2*n; i++ {
		if _, _, _, err := nativeLANLifecycleReady(ctx); err != nil {
			t.Fatalf("ready[%d]: %v", i, err)
		}
	}
	elapsed := time.Since(start)
	got := NativeLANObserveCounts()

	out := map[string]any{
		"experiment": "A",
		"n":          n,
		"predicted":  predicted,
		"observed":   got,
		"elapsed_ns": elapsed.Nanoseconds(),
		"elapsed_ms": elapsed.Milliseconds(),
		"match": map[string]bool{
			"ready_calls":        int(got["ready_calls"]) == predicted["ready_calls"],
			"workload_snapshots": int(got["workload_snapshots"]) == predicted["workload_snapshots"],
			"host_snapshots":     int(got["host_snapshots"]) == predicted["host_snapshots"],
			"guard_readbacks":    int(got["guard_readbacks"]) == predicted["guard_readbacks"],
		},
		"policy_identity": string(id),
		"policy_table":    policy.Table,
	}
	raw, _ := json.MarshalIndent(out, "", "  ")
	t.Logf("KA_OBSERVE_PLANNING_A=%s", raw)
	dir := "/root/pr304-ka-delivery"
	_ = os.MkdirAll(dir, 0o755)
	path := filepath.Join(dir, "observe-planning-a-n"+strconv.Itoa(n)+".json")
	if err := os.WriteFile(path, append(raw, '\n'), 0o644); err != nil {
		t.Logf("write evidence skipped: %v", err)
	} else {
		t.Logf("KA_OBSERVE_PLANNING_A_JSON=%s", path)
	}

	for k, want := range predicted {
		if int(got[k]) != want {
			t.Errorf("%s: got %d want %d", k, got[k], want)
		}
	}
	if t.Failed() {
		return
	}
	t.Log("KA_OBSERVE_PLANNING_A_PASS")
}
