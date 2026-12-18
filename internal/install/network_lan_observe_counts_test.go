package install

import "testing"

func TestNativeLANObservePredictedPlanningCounts(t *testing.T) {
	got := NativeLANObservePredictedPlanningCounts(8)
	want := map[string]int{
		"ready_calls": 16, "workload_snapshots": 32,
		"host_snapshots": 32, "guard_readbacks": 16,
	}
	for k, v := range want {
		if got[k] != v {
			t.Fatalf("%s: got %d want %d", k, got[k], v)
		}
	}
}

func TestNativeLANObservePredictedPlanningCountsBIndependentOfN(t *testing.T) {
	// R3-1 sealed Ready prediction (owned-boundary; zero LAN-wide enums).
	// Historical seal-aside 1/2/2/1 is not the sealed Ready claim.
	want := map[string]int{
		"ready_calls": 1, "owned_boundary": 1, "workload_snapshots": 0,
		"host_snapshots": 0, "guard_readbacks": 1,
		"global_projects": 0, "global_networks": 0, "global_instances": 0,
	}
	for _, n := range []int{2, 8, 64} {
		got := NativeLANObservePredictedPlanningCountsB(n)
		for k, v := range want {
			if got[k] != v {
				t.Fatalf("n=%d %s: got %d want %d", n, k, got[k], v)
			}
		}
	}
}

func TestNativeLANObserveCountsToggle(t *testing.T) {
	t.Setenv("BOXWEAVE_PR304_LAN_OBSERVE_COUNTS", "1")
	NativeLANObserveCountsReset()
	if !lanObserveCountsEnabled() {
		t.Fatal("expected counts enabled")
	}
	lanObserveWorkloadSnapshots.Add(1)
	lanObserveHostSnapshots.Add(1)
	lanObserveReadyCalls.Add(1)
	lanObserveGuardReadbacks.Add(1)
	got := NativeLANObserveCounts()
	if got["workload_snapshots"] != 1 || got["host_snapshots"] != 1 ||
		got["ready_calls"] != 1 || got["guard_readbacks"] != 1 {
		t.Fatalf("unexpected counts: %#v", got)
	}
	NativeLANObserveCountsReset()
	got = NativeLANObserveCounts()
	for k, v := range got {
		if v != 0 {
			t.Fatalf("%s not reset: %d", k, v)
		}
	}
}

// TestPR304R2P1ObserveDetectsPerMemberReadyRegression proves the B assertion
// rejects an A-like per-member Ready pattern (required for real-path harness).
func TestPR304R2P1ObserveDetectsPerMemberReadyRegression(t *testing.T) {
	n := 8
	aLike := map[string]uint64{}
	for k, v := range NativeLANObservePredictedPlanningCounts(n) {
		aLike[k] = uint64(v)
	}
	if err := NativeLANObserveAssertPlanningBDelta(aLike, n); err == nil {
		t.Fatal("B assertion accepted per-member Ready regression")
	}
	bOK := map[string]uint64{}
	for k, v := range NativeLANObservePredictedPlanningCountsB(n) {
		bOK[k] = uint64(v)
	}
	if err := NativeLANObserveAssertPlanningBDelta(bOK, n); err != nil {
		t.Fatalf("B assertion rejected valid B delta: %v", err)
	}
}

func TestPR304R2P1ObserveDeltaSubtracts(t *testing.T) {
	before := map[string]uint64{
		"ready_calls": 3, "owned_boundary": 3, "workload_snapshots": 1,
		"host_snapshots": 1, "guard_readbacks": 3,
		"global_projects": 2, "global_networks": 2, "global_instances": 2,
	}
	after := map[string]uint64{
		"ready_calls": 4, "owned_boundary": 4, "workload_snapshots": 1,
		"host_snapshots": 1, "guard_readbacks": 4,
		"global_projects": 2, "global_networks": 2, "global_instances": 2,
	}
	delta := lanObserveDelta(before, after)
	if err := NativeLANObserveAssertPlanningBDelta(delta, 8); err != nil {
		t.Fatal(err)
	}
}
