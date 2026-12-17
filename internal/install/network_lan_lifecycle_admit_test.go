package install

import (
	"context"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
)

func TestPR304P24AdmitAbsentKeepsLegacy(t *testing.T) {
	id, err := nativeLANLifecycleAdmit(nil, false)
	if err != nil || id != nativeEgressPolicyLegacyBlockedRangesV1 {
		t.Fatalf("absent policy must admit legacy: %v %v", id, err)
	}
	id, err = nativeLANLifecycleAdmit(nil, true)
	if err != nil || id != nativeEgressPolicyLegacyBlockedRangesV1 {
		t.Fatalf("guard without policy must not invent topology: %v %v", id, err)
	}
}

func TestPR304P24AdmitPresentRequiresVerifiedGuard(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	p := pr304LANInstalledPolicy(t, fence, guard)
	if _, err := nativeLANLifecycleAdmit(&p, false); err == nil {
		t.Fatal("present topology policy admitted without verified guard")
	}
	id, err := nativeLANLifecycleAdmit(&p, true)
	if err != nil || id != nativeEgressPolicyTopologyLANV1 {
		t.Fatalf("verified topology admit failed: %v %v", id, err)
	}
}

func TestPR304P24AdmitAtMissingAndFailClosed(t *testing.T) {
	uid := uint32(os.Geteuid())
	id, p, err := nativeLANLifecycleAdmitAt(filepath.Join(t.TempDir(), "missing"), uid, false)
	if err != nil || id != nativeEgressPolicyLegacyBlockedRangesV1 || p != nil {
		t.Fatalf("missing installed policy: id=%v p=%v err=%v", id, p, err)
	}
	fence, guard := pr304LANWriterPlans(t)
	dir := filepath.Join(t.TempDir(), "lan-admit")
	installed := pr304LANInstalledPolicy(t, fence, guard)
	if err := nativeLANInstalledPolicyStoreAt(dir, uid, installed); err != nil {
		t.Fatal(err)
	}
	if _, _, err := nativeLANLifecycleAdmitAt(dir, uid, false); err == nil ||
		!strings.Contains(err.Error(), "without verified route guard") {
		t.Fatalf("expected fail-closed admit: %v", err)
	}
	id, got, err := nativeLANLifecycleAdmitAt(dir, uid, true)
	if err != nil || id != nativeEgressPolicyTopologyLANV1 || got == nil ||
		got.ReviewDigest != installed.ReviewDigest {
		t.Fatalf("verified admitAt failed: id=%v got=%+v err=%v", id, got, err)
	}
}

func TestPR304P24LifecycleCompileLegacyMatchesScoped(t *testing.T) {
	target := NativePrepareTarget{Project: "user-1001", Network: "incusbr-1001", ACL: "bw-pr304-life"}
	bridge := s4b2UnitBridge()
	want, err := nativeScopedACLWithDeniedPeers(target, bridge, nil, nil)
	if err != nil {
		t.Fatal(err)
	}
	got, contract, err := nativeLANLifecycleCompileOwnedACL(
		nativeEgressPolicyLegacyBlockedRangesV1, target, bridge, nil, nil, nil, nil, false)
	if err != nil || contract.Identity != nativeEgressPolicyLegacyBlockedRangesV1 {
		t.Fatalf("legacy lifecycle compile failed: %+v %v", contract, err)
	}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("legacy lifecycle ACL diverged from scoped compiler")
	}
}

func TestPR304P24CreateLifecycleAbsentMatchesSnapshot(t *testing.T) {
	target := NativePrepareTarget{Project: "user-1001", Network: "incusbr-1001", ACL: "bw-pr304-create"}
	bridge := s4b2UnitBridge()
	subject := NativePeerACLSubject{
		UUID: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
		IPv4: "10.55.8.11",
		IPv6: "fd55:8::11",
	}
	want, err := NativePeerScopedACLFromPolicySnapshot(target, bridge, nil, nil, subject)
	if err != nil {
		t.Fatal(err)
	}
	// Absent installed policy: ready keeps legacy and create-lifecycle must
	// match the historical pure snapshot compiler.
	id, policy, inv, err := nativeLANLifecycleReadyAt(context.Background(), filepath.Join(t.TempDir(), "absent"), 0)
	if err != nil || id != nativeEgressPolicyLegacyBlockedRangesV1 || policy != nil || inv != nil {
		t.Fatalf("absent ready: id=%v policy=%v inv=%v err=%v", id, policy, inv, err)
	}
	got, contract, err := nativeLANLifecycleCompileOwnedACL(id, target, bridge, nil, nil, policy, inv, true)
	if err != nil || !reflect.DeepEqual(got, want) || contract.Identity != nativeEgressPolicyLegacyBlockedRangesV1 {
		t.Fatalf("create lifecycle legacy diverged: %+v %v", contract, err)
	}
}

func TestPR304P24LifecycleCompileTopologyRequiresMatchingInventory(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	p := pr304LANInstalledPolicy(t, fence, guard)
	target := NativePrepareTarget{Project: p.Project, Network: p.Bridge, ACL: "bw-pr304-topo"}
	bridge := s4b2UnitBridge()
	if _, _, err := nativeLANLifecycleCompileOwnedACL(
		nativeEgressPolicyTopologyLANV1, target, bridge, nil, nil, &p, nil, true); err == nil {
		t.Fatal("topology compile accepted nil inventory")
	}
	work, _, top := nativeLANRouteFixture(t)
	inv := nativeLANInventoryForPolicy(work, top)
	bad := inv
	bad.Own = nil
	if _, _, err := nativeLANLifecycleCompileOwnedACL(
		nativeEgressPolicyTopologyLANV1, target, bridge, nil, nil, &p, &bad, true); err == nil {
		t.Fatal("inventory digest drift accepted")
	}
	// Matching inventory still requires a bridge whose gateway/prefixes agree
	// with Own; fixture Own is 10.83/24 while s4b2UnitBridge is 10.55/24.
	if _, _, err := nativeLANLifecycleCompileOwnedACL(
		nativeEgressPolicyTopologyLANV1, target, bridge, nil, nil, &p, &inv, true); err == nil {
		t.Fatal("topology compile must refuse bridge/inventory disagreement")
	}
}
