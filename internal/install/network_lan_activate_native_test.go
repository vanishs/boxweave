package install

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// Opt-in nested-lab activate + boot restore. Invoked only by
// scripts/pr304_lan_activate.sh on the disposable Incus fixture after
// root-reviewed uplink markers are applied. Never run from ordinary CI.
func TestPR304P23NativeActivateBoot(t *testing.T) {
	if os.Getenv("BOXWEAVE_PR304_LAN_ACTIVATE") != "1" {
		t.Skip("requires dedicated nested LAN activate fixture")
	}
	if os.Geteuid() != 0 {
		t.Fatal("LAN activate acceptance requires local root")
	}
	project := os.Getenv("BOXWEAVE_PR304_LAN_PROJECT")
	bridge := os.Getenv("BOXWEAVE_PR304_LAN_BRIDGE")
	uplinkName := os.Getenv("BOXWEAVE_PR304_LAN_UPLINK")
	originalID := os.Getenv("BOXWEAVE_PR304_LAN_ORIGINAL")
	if project == "" {
		project = "user-0"
	}
	if bridge == "" {
		bridge = "pr304-own"
	}
	if uplinkName == "" {
		uplinkName = "eth0"
	}
	if originalID == "" {
		originalID = "a1b2c3d4e5f60718293a4b5c6d7e8f90"
	}
	if !strings.HasPrefix(project, "user-") {
		t.Fatal("activate acceptance requires production-shaped user-* Project")
	}

	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()

	if _, err := nativeLANInstalledPolicyLoadAt(nativeLANRouteGuardRootJournalDir, 0); !os.IsNotExist(err) {
		t.Fatalf("activate requires absent installed policy: %v", err)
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
	owner := nativeLANLink{}
	for _, link := range host.Links {
		if link.Name == bridge {
			owner = link
			break
		}
	}
	if owner.Index == 0 || owner.Group == "" || owner.Group == "default" || owner.Group == "0" {
		t.Fatalf("owner bridge %q missing exclusive group marker: %+v", bridge, owner)
	}

	target := NativePrepareTarget{Project: project, Network: bridge}
	policy, err := nativeLANTopologyActivate(ctx, target, reviewed, originalID)
	if err != nil {
		t.Fatalf("activate refused: %v", err)
	}
	if policy.Identity != nativeEgressPolicyTopologyLANV1 || policy.Project != project || policy.Bridge != bridge {
		t.Fatalf("unexpected installed policy: %+v", policy)
	}
	loaded, err := nativeLANInstalledPolicyLoadAt(nativeLANRouteGuardRootJournalDir, 0)
	if err != nil || loaded.GuardSHA256 != policy.GuardSHA256 {
		t.Fatalf("installed policy durable load mismatch: %+v err=%v", loaded, err)
	}
	fence, guard, err := nativeLANReconstructPlans(ctx, loaded)
	if err != nil {
		t.Fatalf("live reconstruct after activate refused: %v", err)
	}
	if fence.DigestSHA256 != loaded.FenceSHA256 || guard.DigestSHA256 != loaded.GuardSHA256 {
		t.Fatalf("reconstruct digests drifted from installed policy")
	}
	if err := nativeLANRouteGuardKernelReadback(ctx, guard); err != nil {
		t.Fatalf("post-activate guard readback refused: %v", err)
	}

	// Boot restore: remove the live table, then restore from durable policy.
	if err := nativeLANRouteGuardFixedNftBatch(ctx, "delete table inet "+policy.Table+"\n"); err != nil {
		t.Fatalf("failed to clear guard for boot restore: %v", err)
	}
	live, err := nativeLANRouteGuardTableLive(ctx, policy.Table)
	if err != nil || live {
		t.Fatalf("expected cleared LAN table before boot restore: live=%v err=%v", live, err)
	}
	if err := scopedLANGuardBootAfterPeer(ctx); err != nil {
		t.Fatalf("boot restore refused: %v", err)
	}
	if err := nativeLANRouteGuardKernelReadback(ctx, guard); err != nil {
		t.Fatalf("post-boot-restore guard readback refused: %v", err)
	}
	id, readyPolicy, inv, err := nativeLANLifecycleReady(ctx)
	if err != nil || id != nativeEgressPolicyTopologyLANV1 || readyPolicy == nil || inv == nil {
		t.Fatalf("lifecycle readiness after activate/boot: id=%s policy=%v inv=%v err=%v", id, readyPolicy, inv != nil, err)
	}
	diag := ObserveDiagnosticLANEgress(ctx)
	if diag.Identity != string(nativeEgressPolicyTopologyLANV1) || diag.State != "OBSERVED" || diag.Kernel != "OBSERVED" {
		t.Fatalf("doctor lan_egress did not observe verified topology: %+v", diag)
	}
	t.Logf("P23_NESTED_ACTIVATE_BOOT_PASS policy=%s table=%s journal=%s",
		policy.Identity, policy.Table, filepath.Clean(nativeLANRouteGuardRootJournalDir))
}
