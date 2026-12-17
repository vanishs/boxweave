package install

import (
	"reflect"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/state"
)

// TestPR304R2P1FromReadyMatchesLifecycleAbsent proves B's FromReady path is
// byte-equivalent to the historical snapshot compiler when Ready admits legacy.
func TestPR304R2P1FromReadyMatchesLifecycleAbsent(t *testing.T) {
	proof, network, evidence := pr178FourRootScopedFixture(t)
	want, err := NativePeerScopedRootTransitionFromEvidence(proof, network, evidence)
	if err != nil {
		t.Fatal(err)
	}
	plan := nativeLANLifecyclePlanningInput{Identity: nativeEgressPolicyLegacyBlockedRangesV1}
	got, err := nativePeerScopedRootTransitionWithACL(proof, network, evidence,
		func(target NativePrepareTarget, network *api.Network,
			active, revoked []state.PeerGrantBinding, subject NativePeerACLSubject) (api.NetworkACLsPost, error) {
			legacy, e := NativePeerScopedACLFromPolicySnapshot(target, network, active, revoked, subject)
			if e != nil {
				return api.NetworkACLsPost{}, e
			}
			return nativePeerScopedACLForLifecycleFromReady(legacy, plan.Identity, plan.Policy, plan.Inventory,
				target, network, active, revoked, subject, false)
		})
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(got, want) {
		t.Fatal("FromReady legacy planning diverged from historical compiler")
	}
}

// TestPR304R2P1FromReadyRefusesDriftedInventory keeps invalid topology inputs refused.
func TestPR304R2P1FromReadyRefusesDriftedInventory(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	p := pr304LANInstalledPolicy(t, fence, guard)
	target := NativePrepareTarget{Project: p.Project, Network: p.Bridge, ACL: "bw-r2p1"}
	bridge := s4b2UnitBridge()
	subject := NativePeerACLSubject{
		UUID: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
		IPv4: "10.55.8.11",
		IPv6: "fd55:8::11",
	}
	legacy, err := NativePeerScopedACLFromPolicySnapshot(target, bridge, nil, nil, subject)
	if err != nil {
		t.Fatal(err)
	}
	work, _, top := nativeLANRouteFixture(t)
	inv := nativeLANInventoryForPolicy(work, top)
	bad := inv
	bad.Own = nil
	if _, err := nativePeerScopedACLForLifecycleFromReady(legacy, nativeEgressPolicyTopologyLANV1, &p, &bad,
		target, bridge, nil, nil, subject, false); err == nil {
		t.Fatal("FromReady accepted drifted inventory")
	}
}
