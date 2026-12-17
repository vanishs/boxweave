package install

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"strconv"
	"testing"
	"time"

	"github.com/lxc/incus/v7/shared/api"
)

// TestPR304KaLANObservePlanningC measures Ka experiment C1 (single scan):
// B amortize + narrow Ready (one reconstruct → inventory; no second pair).
// Drift between the two historical observations is not covered here.
//
// Env:
//
//	BOXWEAVE_PR304_LAN_OBSERVE_PLANNING=1
//	BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1
//	BOXWEAVE_PR304_LAN_OBSERVE_N=2|8  (default 2)
func TestPR304KaLANObservePlanningC(t *testing.T) {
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
	predicted := NativeLANObservePredictedPlanningCountsC(n)
	NativeLANObserveCountsReset()
	start := time.Now()

	plan, err := nativeLANLifecyclePlanningCaptureNarrow(ctx)
	if err != nil {
		t.Fatalf("narrow planning capture: %v", err)
	}
	if plan.Policy == nil || plan.Inventory == nil || plan.Identity != nativeEgressPolicyTopologyLANV1 {
		t.Fatalf("expected activated topology-lan-v1, got id=%q policy=%v inv=%v",
			plan.Identity, plan.Policy != nil, plan.Inventory != nil)
	}

	bridge, err := nativeLANObservePlanningBridgeFromInventory(plan)
	if err != nil {
		t.Fatalf("bridge from inventory: %v", err)
	}
	target := NativePrepareTarget{
		Project: plan.Policy.Project,
		Network: plan.Policy.Bridge,
		ACL:     "bw-ka-observe-planning-c",
	}
	legacy := api.NetworkACLsPost{
		NetworkACLPost: api.NetworkACLPost{Name: target.ACL},
	}
	subject := NativePeerACLSubject{
		UUID: "00000000-0000-4000-8000-0000000000c1",
		IPv4: "10.249.1.11",
		IPv6: "fd42:0:0:1::c1",
	}
	for i := 0; i < 2*n; i++ {
		_, err := nativePeerScopedACLForLifecycleFromReady(legacy, plan.Identity, plan.Policy, plan.Inventory,
			target, bridge, nil, nil, subject, false)
		if err != nil {
			t.Fatalf("compile[%d]: %v", i, err)
		}
	}
	elapsed := time.Since(start)
	got := NativeLANObserveCounts()

	out := map[string]any{
		"experiment": "C",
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
		"policy_identity": string(plan.Identity),
		"policy_table":    plan.Policy.Table,
		"compiles":        2 * n,
		"narrow":          "single-pass-reconstruct-inventory",
	}
	raw, _ := json.MarshalIndent(out, "", "  ")
	t.Logf("KA_OBSERVE_PLANNING_C=%s", raw)
	dir := "/root/pr304-ka-delivery"
	_ = os.MkdirAll(dir, 0o755)
	path := filepath.Join(dir, "observe-planning-c-n"+strconv.Itoa(n)+".json")
	if err := os.WriteFile(path, append(raw, '\n'), 0o644); err != nil {
		t.Logf("write evidence skipped: %v", err)
	} else {
		t.Logf("KA_OBSERVE_PLANNING_C_JSON=%s", path)
	}

	for k, want := range predicted {
		if int(got[k]) != want {
			t.Errorf("%s: got %d want %d", k, got[k], want)
		}
	}
	if t.Failed() {
		return
	}
	t.Log("KA_OBSERVE_PLANNING_C_PASS")
}
