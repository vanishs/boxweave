package install

import (
	"context"
	"os"
	"strings"
	"testing"
	"time"
)

// Opt-in nested-lab migrate. Invoked only after a v1.7.1→candidate upgrade
// with reviewed uplink markers and stopped owned Boxes. Never from CI.
func TestPR304P42NativeMigrateForward(t *testing.T) {
	if os.Getenv("BOXWEAVE_PR304_LAN_MIGRATE") != "1" {
		t.Skip("requires dedicated nested LAN migrate fixture")
	}
	if os.Geteuid() != 0 {
		t.Fatal("LAN migrate acceptance requires local root")
	}
	project := os.Getenv("BOXWEAVE_PR304_LAN_PROJECT")
	bridge := os.Getenv("BOXWEAVE_PR304_LAN_BRIDGE")
	uplinkName := os.Getenv("BOXWEAVE_PR304_LAN_UPLINK")
	originalID := os.Getenv("BOXWEAVE_PR304_LAN_ORIGINAL")
	if project == "" {
		project = "user-0"
	}
	if bridge == "" {
		bridge = "incusbr-0"
	}
	if uplinkName == "" {
		uplinkName = "eth0"
	}
	if originalID == "" {
		originalID = "d1e2f304a5b60718293c4d5e6f708192"
	}
	if !strings.HasPrefix(project, "user-") {
		t.Fatal("migrate acceptance requires production-shaped user-* Project")
	}

	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Minute)
	defer cancel()

	if _, err := nativeLANInstalledPolicyLoadAt(nativeLANRouteGuardRootJournalDir, 0); !os.IsNotExist(err) {
		t.Fatalf("migrate requires absent installed policy: %v", err)
	}

	host, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		t.Fatal(err)
	}
	var reviewed []nativeLANLink
	for _, link := range host.Links {
		if link.Name == uplinkName {
			reviewed = append(reviewed, link)
		}
	}
	if len(reviewed) != 1 {
		t.Fatalf("reviewed uplink %q missing or ambiguous", uplinkName)
	}
	if reviewed[0].Group == "" || reviewed[0].Group == "default" || reviewed[0].Group == "0" {
		t.Fatalf("reviewed uplink %q missing exclusive group marker: %+v", uplinkName, reviewed[0])
	}

	target := NativePrepareTarget{Project: project, Network: bridge}
	active, revoked, err := nativeLANMigratePeerPolicy(ctx, project, bridge)
	if err != nil {
		t.Fatal(err)
	}
	plan, err := nativeLANTopologyMigratePlanLive(ctx, target, reviewed, active, revoked)
	if err != nil {
		t.Fatalf("migrate plan refused: %v", err)
	}
	if !plan.Ready {
		t.Fatalf("migrate plan not ready: %v", plan.Blockers)
	}
	policy, err := nativeLANTopologyMigrateApply(ctx, plan, reviewed, originalID, active, revoked)
	if err != nil {
		t.Fatalf("migrate apply refused: %v", err)
	}
	if policy.Identity != nativeEgressPolicyTopologyLANV1 ||
		policy.Project != project || policy.Bridge != bridge {
		t.Fatalf("unexpected installed policy: %+v", policy)
	}
	loaded, err := nativeLANInstalledPolicyLoadAt(nativeLANRouteGuardRootJournalDir, 0)
	if err != nil || loaded.GuardSHA256 != policy.GuardSHA256 {
		t.Fatalf("installed policy durable load mismatch: %+v err=%v", loaded, err)
	}
	_, guard, err := nativeLANReconstructPlans(ctx, loaded)
	if err != nil {
		t.Fatalf("live reconstruct after migrate refused: %v", err)
	}
	if err := nativeLANRouteGuardKernelReadback(ctx, guard); err != nil {
		t.Fatalf("post-migrate guard readback refused: %v", err)
	}
	t.Logf("P4_2_LAN_MIGRATE_FORWARD_PASS boxes=%d guard=%s", len(plan.Boxes), policy.GuardSHA256)
}

// Opt-in nested-lab reverse. Invoked only after topology-lan-v1 is installed
// with reviewed uplink markers and stopped owned Boxes. Never from CI.
func TestPR304P43NativeMigrateReverse(t *testing.T) {
	if os.Getenv("BOXWEAVE_PR304_LAN_REVERSE") != "1" {
		t.Skip("requires dedicated nested LAN reverse fixture")
	}
	if os.Geteuid() != 0 {
		t.Fatal("LAN reverse acceptance requires local root")
	}
	project := os.Getenv("BOXWEAVE_PR304_LAN_PROJECT")
	bridge := os.Getenv("BOXWEAVE_PR304_LAN_BRIDGE")
	if project == "" {
		project = "user-0"
	}
	if bridge == "" {
		bridge = "incusbr-0"
	}
	if !strings.HasPrefix(project, "user-") {
		t.Fatal("reverse acceptance requires production-shaped user-* Project")
	}

	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Minute)
	defer cancel()

	loaded, err := nativeLANInstalledPolicyLoadAt(nativeLANRouteGuardRootJournalDir, 0)
	if err != nil {
		t.Fatalf("reverse requires installed topology policy: %v", err)
	}
	if loaded.Identity != nativeEgressPolicyTopologyLANV1 ||
		loaded.Project != project || loaded.Bridge != bridge {
		t.Fatalf("unexpected installed policy: %+v", loaded)
	}

	active, revoked, err := nativeLANMigratePeerPolicy(ctx, project, bridge)
	if err != nil {
		t.Fatal(err)
	}
	plan, err := nativeLANTopologyMigrateDowngradePlan(ctx, active, revoked)
	if err != nil {
		t.Fatalf("reverse plan refused: %v", err)
	}
	if !plan.Ready {
		t.Fatalf("reverse plan not ready: %v", plan.Blockers)
	}
	if plan.Transition != "DOWNGRADE" ||
		plan.ReverseMode != nativeLANMigrateReverseRestoreLegacy {
		t.Fatalf("unexpected reverse plan: %+v", plan)
	}
	if err := nativeLANTopologyMigrateDowngradeApply(ctx, plan, active, revoked); err != nil {
		t.Fatalf("reverse apply refused: %v", err)
	}
	if _, err := nativeLANInstalledPolicyLoadAt(nativeLANRouteGuardRootJournalDir, 0); !os.IsNotExist(err) {
		t.Fatalf("installed policy must be absent after reverse: %v", err)
	}
	t.Logf("P4_3_LAN_MIGRATE_REVERSE_PASS boxes=%d", len(plan.Boxes))
}
