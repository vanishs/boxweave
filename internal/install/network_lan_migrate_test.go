package install

import (
	"net/netip"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/lanpolicy"
)

func pr304MigrateDigests(t *testing.T) (inv lanpolicy.Inventory, review, fenceSHA, guardSHA, hostSHA, table string, uplinks []nativeLANInstalledUplink) {
	t.Helper()
	fence, guard := pr304LANWriterPlans(t)
	target, _, _, reviewed := nativeLANReconcileFixture(t)
	work, _, top := nativeLANRouteFixture(t)
	uplinks, err := nativeLANInstalledUplinksFromLinks(reviewed)
	if err != nil {
		t.Fatal(err)
	}
	inv = nativeLANInventoryForPolicy(work, top)
	_ = target
	return inv, nativeLANUplinkReviewDigest(uplinks), fence.DigestSHA256, guard.DigestSHA256,
		strings.Repeat("a", 64), fence.Table, uplinks
}

func TestPR304P41ForwardPlanReadyAndDigestStable(t *testing.T) {
	inv, review, fenceSHA, guardSHA, hostSHA, table, uplinks := pr304MigrateDigests(t)
	_ = inv
	target, _, _, _ := nativeLANReconcileFixture(t)
	plan := nativeLANTopologyMigrateBuildPlan("FORWARD", target, hostSHA,
		nativeLANInventoryDigest(inv), review, fenceSHA, guardSHA, table, uplinks, nil)
	if !plan.Ready || plan.PlanSHA256 == "" || plan.Transition != "FORWARD" ||
		plan.FromIdentity != nativeEgressPolicyLegacyBlockedRangesV1 ||
		plan.ToIdentity != nativeEgressPolicyTopologyLANV1 ||
		plan.ReverseMode != nativeLANMigrateReverseRestoreLegacy {
		t.Fatalf("forward empty-box plan not ready: %+v", plan)
	}
	again := nativeLANTopologyMigrateBuildPlan("FORWARD", target, hostSHA,
		nativeLANInventoryDigest(inv), review, fenceSHA, guardSHA, table, uplinks, nil)
	if again.PlanSHA256 != plan.PlanSHA256 {
		t.Fatal("forward plan digest not deterministic")
	}
}

func TestPR304P41RefuseActiveBoxAndIdenticalACLDigests(t *testing.T) {
	inv, review, fenceSHA, guardSHA, hostSHA, table, uplinks := pr304MigrateDigests(t)
	target, _, _, _ := nativeLANReconcileFixture(t)
	active := []nativeLANMigrateBoxPlan{{
		UUID: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", Instance: "box-a", ACL: "bw-peer-test",
		IPv4: "10.55.8.11", IPv6: "fd55:8::11", Active: true,
		BeforeDigest: strings.Repeat("1", 64), AfterDigest: strings.Repeat("2", 64),
	}}
	plan := nativeLANTopologyMigrateBuildPlan("FORWARD", target, hostSHA,
		nativeLANInventoryDigest(inv), review, fenceSHA, guardSHA, table, uplinks, active)
	if plan.Ready || !strings.Contains(strings.Join(plan.Blockers, " "), "active") {
		t.Fatalf("active NIC must refuse: %+v", plan)
	}
	same := []nativeLANMigrateBoxPlan{{
		UUID: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", Instance: "box-a", ACL: "bw-peer-test",
		IPv4: "10.55.8.11", IPv6: "fd55:8::11",
		BeforeDigest: strings.Repeat("3", 64), AfterDigest: strings.Repeat("3", 64),
	}}
	plan = nativeLANTopologyMigrateBuildPlan("FORWARD", target, hostSHA,
		nativeLANInventoryDigest(inv), review, fenceSHA, guardSHA, table, uplinks, same)
	if plan.Ready || !strings.Contains(strings.Join(plan.Blockers, " "), "identical") {
		t.Fatalf("identical ACL digests must refuse: %+v", plan)
	}
}

func TestPR304P41StalePlanDigestRefused(t *testing.T) {
	inv, review, fenceSHA, guardSHA, hostSHA, table, uplinks := pr304MigrateDigests(t)
	target, _, _, _ := nativeLANReconcileFixture(t)
	plan := nativeLANTopologyMigrateBuildPlan("FORWARD", target, hostSHA,
		nativeLANInventoryDigest(inv), review, fenceSHA, guardSHA, table, uplinks, nil)
	stale := plan
	stale.InventoryDigest = strings.Repeat("f", 64)
	nativeLANTopologyMigrateFinalize(&stale)
	if stale.PlanSHA256 == plan.PlanSHA256 {
		t.Fatal("stale inventory must change plan digest")
	}
	if !plan.Ready || plan.PlanSHA256 == "" {
		t.Fatal("original plan must remain ready")
	}
}

func TestPR304P41PartialMigrationObservation(t *testing.T) {
	if err := nativeLANTopologyMigratePartialObserved(false, true); err == nil ||
		!strings.Contains(err.Error(), "partial") {
		t.Fatalf("guard without policy must refuse: %v", err)
	}
	if err := nativeLANTopologyMigratePartialObserved(true, true); err != nil {
		t.Fatal(err)
	}
	if err := nativeLANTopologyMigratePartialObserved(false, false); err != nil {
		t.Fatal(err)
	}
	orphan := "bw_lan_" + strings.Repeat("c", 16)
	rawPresent := []byte(`{"nftables":[{"metainfo":{"version":"1.0.9","release_name":"","json_schema_version":1}},{"table":{"family":"inet","name":"` + orphan + `","handle":3}}]}`)
	got, err := nativeLANRouteGuardAnyLANTablePresent(rawPresent)
	if err != nil || !got {
		t.Fatalf("orphan bw_lan must be observed: got=%v err=%v", got, err)
	}
	rawAbsent := []byte(`{"nftables":[{"metainfo":{"version":"1.0.9","release_name":"","json_schema_version":1}},{"table":{"family":"inet","name":"incus","handle":1}}]}`)
	got, err = nativeLANRouteGuardAnyLANTablePresent(rawAbsent)
	if err != nil || got {
		t.Fatalf("unrelated tables must not count as LAN guard: got=%v err=%v", got, err)
	}
	if err := nativeLANTopologyMigratePartialObserved(false, got); err != nil {
		t.Fatal(err)
	}
}

func TestPR304P41ACLProposalLegacyToTopology(t *testing.T) {
	target := NativePrepareTarget{Project: "user-1001", Network: "incusbr-1001", ACL: "bw-pr304-migrate"}
	bridge := s4b2UnitBridge()
	inv := pr304TopologyInventory()
	review := pr304ReviewDigest()
	subject := NativePeerACLSubject{
		UUID: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
		IPv4: "10.55.8.11",
		IPv6: "fd55:8::11",
	}
	pair := nativePeerBinding{
		SourceUUID: subject.UUID, TargetUUID: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
		SourceIPv4: netip.MustParseAddr(subject.IPv4),
		TargetIPv4: netip.MustParseAddr("10.55.8.12"),
		SourceIPv6: netip.MustParseAddr(subject.IPv6),
		TargetIPv6: netip.MustParseAddr("fd55:8::12"),
	}
	legacy, topo, before, after, err := nativeLANTopologyMigrateACLProposal(
		target, bridge, subject, []nativePeerBinding{pair}, nil, inv, review, true)
	if err != nil {
		t.Fatal(err)
	}
	if before == "" || after == "" || before == after {
		t.Fatalf("ACL digests missing or identical: before=%s after=%s", before, after)
	}
	wantLegacy, err := nativeScopedACLWithDeniedPeers(target, bridge, []nativePeerBinding{pair}, nil)
	if err != nil || !reflect.DeepEqual(legacy, wantLegacy) {
		t.Fatal("legacy migrate proposal diverged from scoped compiler", err)
	}
	wantTopo, contract, err := nativeCompileEgressACL(nativeEgressCompileRequest{
		Identity: nativeEgressPolicyTopologyLANV1, Target: target, Network: bridge,
		Active: []nativePeerBinding{pair}, Inventory: &inv, ReviewDigest: review, InternetRequested: true,
	})
	if err != nil || contract.Identity != nativeEgressPolicyTopologyLANV1 ||
		!reflect.DeepEqual(topo, wantTopo) {
		t.Fatal("topology migrate proposal diverged", err)
	}
	if nativeLANMigrateACLDigest(legacy.NetworkACLPut) != before ||
		nativeLANMigrateACLDigest(topo.NetworkACLPut) != after {
		t.Fatal("proposal digests disagree with ACL content")
	}
}

func TestPR304P41DowngradePlanRequiresRestoreMode(t *testing.T) {
	inv, review, fenceSHA, guardSHA, hostSHA, table, uplinks := pr304MigrateDigests(t)
	target, _, _, _ := nativeLANReconcileFixture(t)
	plan := nativeLANTopologyMigrateBuildPlan("DOWNGRADE", target, hostSHA,
		nativeLANInventoryDigest(inv), review, fenceSHA, guardSHA, table, uplinks, nil)
	if !plan.Ready || plan.FromIdentity != nativeEgressPolicyTopologyLANV1 ||
		plan.ToIdentity != nativeEgressPolicyLegacyBlockedRangesV1 ||
		plan.ReverseMode != nativeLANMigrateReverseRestoreLegacy {
		t.Fatalf("downgrade empty plan: %+v", plan)
	}
	plan.ReverseMode = nativeLANMigrateReverseRefuse
	nativeLANTopologyMigrateFinalize(&plan)
	if plan.Ready || !strings.Contains(strings.Join(plan.Blockers, " "), "reverse") {
		t.Fatalf("refuse reverse mode must not be ready: %+v", plan)
	}
}

func TestPR304P41PolicyRemoveRequiresExactPreimage(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	dir := filepath.Join(t.TempDir(), "lan-migrate-remove")
	uid := uint32(os.Geteuid())
	p := pr304LANInstalledPolicy(t, fence, guard)
	if err := nativeLANInstalledPolicyStoreAt(dir, uid, p); err != nil {
		t.Fatal(err)
	}
	wrong := p
	wrong.InventoryDigest = strings.Repeat("b", 64)
	if err := nativeLANInstalledPolicyRemoveAt(dir, uid, wrong); err == nil {
		t.Fatal("mismatched preimage remove accepted")
	}
	if _, err := nativeLANInstalledPolicyLoadAt(dir, uid); err != nil {
		t.Fatal("policy must remain after refused remove", err)
	}
	if err := nativeLANInstalledPolicyRemoveAt(dir, uid, p); err != nil {
		t.Fatal(err)
	}
	if _, err := nativeLANInstalledPolicyLoadAt(dir, uid); !os.IsNotExist(err) {
		t.Fatalf("policy must be absent after remove: %v", err)
	}
}

func TestPR304P41UnsupportedTransitionRefused(t *testing.T) {
	inv, review, fenceSHA, guardSHA, hostSHA, table, uplinks := pr304MigrateDigests(t)
	target, _, _, _ := nativeLANReconcileFixture(t)
	plan := nativeLANTopologyMigrateBuildPlan("SIDEWAYS", target, hostSHA,
		nativeLANInventoryDigest(inv), review, fenceSHA, guardSHA, table, uplinks, nil)
	if plan.Ready || !strings.Contains(strings.Join(plan.Blockers, " "), "transition") {
		t.Fatalf("unsupported transition must refuse: %+v", plan)
	}
}

func TestPR304R2P4MigratePolicyStoresBridgeGroup(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	p := pr304LANInstalledPolicy(t, fence, guard)
	_, _, top := nativeLANRouteFixture(t)
	p.BridgeGroup = top.Owner.Group
	if p.BridgeGroup == "" {
		t.Fatal("fixture bridge group empty")
	}
	if err := nativeLANInstalledPolicyValid(p); err != nil {
		t.Fatal(err)
	}
	dir := filepath.Join(t.TempDir(), "lan-bridge-group")
	uid := uint32(os.Geteuid())
	if err := nativeLANInstalledPolicyStoreAt(dir, uid, p); err != nil {
		t.Fatal(err)
	}
	got, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if err != nil || got.BridgeGroup != p.BridgeGroup {
		t.Fatalf("BridgeGroup not retained: %+v %v", got, err)
	}
}

func TestPR304R2P4SatelliteRetireClearsResidual(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	dir := filepath.Join(t.TempDir(), "lan-retire")
	uid := uint32(os.Geteuid())
	p := pr304LANInstalledPolicy(t, fence, guard)
	if err := nativeLANInstalledPolicyStoreAt(dir, uid, p); err != nil {
		t.Fatal(err)
	}
	if err := nativeLANInstalledPlansStoreAt(dir, uid, p, fence, guard); err != nil {
		t.Fatal(err)
	}
	work, _, top := nativeLANRouteFixture(t)
	inv := nativeLANInventoryForPolicy(work, top)
	if err := nativeLANInstalledWorkloadStoreAt(dir, uid, work); err != nil {
		t.Fatal(err)
	}
	if err := nativeLANInstalledInventoryStoreAt(dir, uid, inv, p.InventoryDigest); err != nil {
		t.Fatal(err)
	}
	if err := nativeLANInstalledPolicyRemoveAt(dir, uid, p); err != nil {
		t.Fatal(err)
	}
	if err := nativeLANResidualActivationEvidenceAt(dir); err == nil {
		t.Fatal("satellites must still be residual before retire")
	}
	if err := nativeLANInstalledTopologyRetireSatellitesAt(dir, uid, p); err != nil {
		t.Fatal(err)
	}
	if err := nativeLANResidualActivationEvidenceAt(dir); err != nil {
		t.Fatalf("retire must clear residual: %v", err)
	}
	entries, err := os.ReadDir(dir)
	if err != nil {
		t.Fatal(err)
	}
	foundAudit := false
	for _, e := range entries {
		if e.IsDir() && strings.HasPrefix(e.Name(), "retired-") {
			foundAudit = true
			receipt := filepath.Join(dir, e.Name(), "retire-receipt-v1.json")
			if _, err := os.Stat(receipt); err != nil {
				t.Fatal("missing retire receipt", err)
			}
		}
	}
	if !foundAudit {
		t.Fatal("expected recoverable retired audit directory")
	}
}
