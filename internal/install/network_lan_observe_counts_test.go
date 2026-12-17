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
	for _, n := range []int{2, 8, 64} {
		got := NativeLANObservePredictedPlanningCountsB(n)
		want := map[string]int{
			"ready_calls": 1, "workload_snapshots": 2,
			"host_snapshots": 2, "guard_readbacks": 1,
		}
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
