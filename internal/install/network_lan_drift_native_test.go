package install

import (
	"context"
	"os"
	"strings"
	"testing"
	"time"
)

// Opt-in nested-lab topology drift. Requires installed topology-lan-v1,
// exclusive uplink/bridge groups, and BOXWEAVE_PR304_LAN_DRIFT=1.
// Never from CI. Witnesses fail-closed reconstruct under uplink/bridge
// group drift and host-address drift, then reviewed restore.
func TestPR304P51NativeTopologyDrift(t *testing.T) {
	if os.Getenv("BOXWEAVE_PR304_LAN_DRIFT") != "1" {
		t.Skip("requires dedicated nested LAN drift fixture")
	}
	if os.Geteuid() != 0 {
		t.Fatal("LAN drift acceptance requires local root")
	}
	project := os.Getenv("BOXWEAVE_PR304_LAN_PROJECT")
	bridge := os.Getenv("BOXWEAVE_PR304_LAN_BRIDGE")
	uplinkName := os.Getenv("BOXWEAVE_PR304_LAN_UPLINK")
	phase := os.Getenv("BOXWEAVE_PR304_LAN_DRIFT_PHASE")
	if project == "" {
		project = "user-0"
	}
	if bridge == "" {
		bridge = "incusbr-0"
	}
	if uplinkName == "" {
		uplinkName = "eth0"
	}
	if !strings.HasPrefix(project, "user-") {
		t.Fatal("drift acceptance requires production-shaped user-* Project")
	}
	if phase == "" {
		t.Fatal("BOXWEAVE_PR304_LAN_DRIFT_PHASE required")
	}

	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()

	loaded, err := nativeLANInstalledPolicyLoadAt(nativeLANRouteGuardRootJournalDir, 0)
	if err != nil {
		t.Fatalf("drift fixture requires installed topology policy: %v", err)
	}
	if loaded.Identity != nativeEgressPolicyTopologyLANV1 ||
		loaded.Project != project || loaded.Bridge != bridge {
		t.Fatalf("unexpected installed policy: %+v", loaded)
	}

	mustReconstruct := func() {
		t.Helper()
		_, guard, err := nativeLANReconstructPlans(ctx, loaded)
		if err != nil {
			t.Fatalf("reconstruct refused: %v", err)
		}
		if err := nativeLANRouteGuardKernelReadback(ctx, guard); err != nil {
			t.Fatalf("guard readback refused: %v", err)
		}
	}
	mustRefuse := func() {
		t.Helper()
		if _, _, err := nativeLANReconstructPlans(ctx, loaded); err == nil {
			t.Fatal("reconstruct accepted drifted topology")
		} else {
			t.Logf("reconstruct refused as expected: %v", err)
		}
	}

	switch phase {
	case "baseline":
		mustReconstruct()
		t.Log("P5_1_BASELINE_RECONSTRUCT_PASS")
	case "uplink-group-drift":
		mustRefuse()
		t.Log("P5_1_UPLINK_GROUP_DRIFT_REFUSE_PASS")
	case "uplink-group-restore":
		mustReconstruct()
		t.Log("P5_1_UPLINK_GROUP_RESTORE_PASS")
	case "bridge-group-drift":
		mustRefuse()
		t.Log("P5_1_BRIDGE_GROUP_DRIFT_REFUSE_PASS")
	case "bridge-group-restore":
		mustReconstruct()
		t.Log("P5_1_BRIDGE_GROUP_RESTORE_PASS")
	case "foreign-overlap":
		mustRefuse()
		t.Log("P5_1_FOREIGN_OVERLAP_REFUSE_PASS")
	case "foreign-overlap-clear":
		mustReconstruct()
		t.Log("P5_1_FOREIGN_OVERLAP_CLEAR_PASS")
	default:
		t.Fatalf("unknown drift phase %q", phase)
	}
	_ = uplinkName
}
