package install

import (
	"context"
	"errors"
	"os"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/lanpolicy"
)

// nativeLANLifecycleAdmit decides which egress identity create/lifecycle may
// use. Topology is admitted only when a durable installed policy is present
// and an independent guard witness has already succeeded. Absent policy keeps
// legacy blocked-range behavior. This does not authorize MCP callers.
func nativeLANLifecycleAdmit(policy *nativeLANInstalledPolicy, guardVerified bool) (nativeEgressPolicyIdentity, error) {
	if policy == nil {
		return nativeEgressPolicyLegacyBlockedRangesV1, nil
	}
	if err := nativeLANInstalledPolicyValid(*policy); err != nil {
		return "", err
	}
	if !guardVerified {
		return "", errors.New("LAN topology lifecycle refused without verified route guard")
	}
	return nativeEgressPolicyTopologyLANV1, nil
}

// nativeLANLifecycleAdmitAt loads the durable installed policy from dir and
// combines it with an independent guardVerified observation. Missing policy
// is legacy. Present but unverified guard fails closed (no silent legacy
// fallback that would diverge from an intended topology install).
func nativeLANLifecycleAdmitAt(dir string, uid uint32, guardVerified bool) (nativeEgressPolicyIdentity, *nativeLANInstalledPolicy, error) {
	p, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if errors.Is(err, os.ErrNotExist) {
		id, e := nativeLANLifecycleAdmit(nil, false)
		return id, nil, e
	}
	if err != nil {
		return "", nil, err
	}
	id, err := nativeLANLifecycleAdmit(&p, guardVerified)
	if err != nil {
		return "", nil, err
	}
	return id, &p, nil
}

// nativeLANLifecyclePlanningInput is one immutable Ready observation reused
// across a planning phase (Ka experiment B). Not a product API; product
// lifecycle still calls nativeLANLifecycleReady per compile today.
type nativeLANLifecyclePlanningInput struct {
	Identity  nativeEgressPolicyIdentity
	Policy    *nativeLANInstalledPolicy
	Inventory *lanpolicy.Inventory
}

// nativeLANLifecyclePlanningCapture observes Ready once for a planning phase.
func nativeLANLifecyclePlanningCapture(ctx context.Context) (nativeLANLifecyclePlanningInput, error) {
	var zero nativeLANLifecyclePlanningInput
	id, policy, inv, err := nativeLANLifecycleReady(ctx)
	if err != nil {
		return zero, err
	}
	return nativeLANLifecyclePlanningInput{Identity: id, Policy: policy, Inventory: inv}, nil
}

// nativeLANLifecyclePlanningCaptureNarrow observes Ready once using the Ka C
// single-pass path (reconstruct inventory reused; no second snapshot pair).
func nativeLANLifecyclePlanningCaptureNarrow(ctx context.Context) (nativeLANLifecyclePlanningInput, error) {
	var zero nativeLANLifecyclePlanningInput
	id, policy, inv, err := nativeLANLifecycleReadyNarrow(ctx)
	if err != nil {
		return zero, err
	}
	return nativeLANLifecyclePlanningInput{Identity: id, Policy: policy, Inventory: inv}, nil
}

// nativeLANLifecycleCompileOwnedACL compiles the subject-scoped owned ACL
// under the admitted identity. Legacy remains byte-compatible with
// nativeScopedACLWithDeniedPeers. Topology requires inventory matching the
// installed policy review/inventory digests and never attaches an unverified
// active policy.
func nativeLANLifecycleCompileOwnedACL(
	identity nativeEgressPolicyIdentity,
	target NativePrepareTarget,
	bridge *api.Network,
	active, revoked []nativePeerBinding,
	policy *nativeLANInstalledPolicy,
	inventory *lanpolicy.Inventory,
	internetRequested bool,
) (api.NetworkACLsPost, nativeEgressPolicyContract, error) {
	var zero api.NetworkACLsPost
	var contract nativeEgressPolicyContract
	req := nativeEgressCompileRequest{
		Identity:          identity,
		Target:            target,
		Network:           bridge,
		Active:            active,
		Revoked:           revoked,
		InternetRequested: internetRequested,
	}
	switch identity {
	case nativeEgressPolicyLegacyBlockedRangesV1:
		return nativeCompileEgressACL(req)
	case nativeEgressPolicyTopologyLANV1:
		if policy == nil || inventory == nil {
			return zero, contract, errors.New("topology lifecycle ACL requires installed policy and inventory")
		}
		if nativeLANInventoryDigest(*inventory) != policy.InventoryDigest {
			return zero, contract, errors.New("topology lifecycle inventory digest drifted from installed policy")
		}
		req.Inventory = inventory
		req.ReviewDigest = policy.ReviewDigest
		return nativeCompileEgressACL(req)
	default:
		return zero, contract, errors.New("unsupported lifecycle egress identity")
	}
}

// nativeLANLifecycleReady observes the durable installed policy and, when
// present, reconstructs plans and independently witnesses the live guard.
// Absent policy keeps legacy create/lifecycle behavior. Present policy without
// a verified live guard fails closed.
func nativeLANLifecycleReady(ctx context.Context) (nativeEgressPolicyIdentity, *nativeLANInstalledPolicy, *lanpolicy.Inventory, error) {
	return nativeLANLifecycleReadyAt(ctx, nativeLANRouteGuardRootJournalDir, 0)
}

func nativeLANLifecycleReadyAt(ctx context.Context, dir string, uid uint32) (nativeEgressPolicyIdentity, *nativeLANInstalledPolicy, *lanpolicy.Inventory, error) {
	if lanObserveCountsEnabled() {
		lanObserveReadyCalls.Add(1)
	}
	p, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if errors.Is(err, os.ErrNotExist) {
		id, e := nativeLANLifecycleAdmit(nil, false)
		return id, nil, nil, e
	}
	if err != nil {
		return "", nil, nil, err
	}
	fence, guard, err := nativeLANReconstructPlans(ctx, p)
	if err != nil {
		return "", nil, nil, err
	}
	if err := nativeLANRouteGuardKernelReadback(ctx, guard); err != nil {
		return "", nil, nil, errors.New("LAN topology lifecycle refused: live guard unverified")
	}
	// Fence may still be present mid-transition; prefer exact guard witness.
	_ = fence
	work, err := nativeLANWorkloadSnapshot(ctx, NativePrepareTarget{Project: p.Project, Network: p.Bridge, ACL: "bw-lan-boot"})
	if err != nil {
		return "", nil, nil, err
	}
	host, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		return "", nil, nil, err
	}
	uplinks, err := nativeLANResolveReviewedUplinks(host, p.Uplinks)
	if err != nil {
		return "", nil, nil, err
	}
	top, err := nativeLANReconcile(NativePrepareTarget{Project: p.Project, Network: p.Bridge, ACL: "bw-lan-boot"}, work, host, uplinks)
	if err != nil {
		return "", nil, nil, err
	}
	inv := nativeLANInventoryForPolicy(work, top)
	if nativeLANInventoryDigest(inv) != p.InventoryDigest {
		return "", nil, nil, errors.New("LAN topology lifecycle inventory drifted")
	}
	id, err := nativeLANLifecycleAdmit(&p, true)
	if err != nil {
		return "", nil, nil, err
	}
	return id, &p, &inv, nil
}

// nativeLANLifecycleReadyNarrow is Ka experiment C1 (single scan): one
// reconstruct (1 workload + 1 host snapshot) yields fence/guard/inventory,
// then one guard readback. It skips the historical second snapshot pair.
// Drift between those two observations is not disproved here. Product
// lifecycle still uses nativeLANLifecycleReady; this is lab-only.
func nativeLANLifecycleReadyNarrow(ctx context.Context) (nativeEgressPolicyIdentity, *nativeLANInstalledPolicy, *lanpolicy.Inventory, error) {
	return nativeLANLifecycleReadyNarrowAt(ctx, nativeLANRouteGuardRootJournalDir, 0)
}

func nativeLANLifecycleReadyNarrowAt(ctx context.Context, dir string, uid uint32) (nativeEgressPolicyIdentity, *nativeLANInstalledPolicy, *lanpolicy.Inventory, error) {
	if lanObserveCountsEnabled() {
		lanObserveReadyCalls.Add(1)
	}
	p, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if errors.Is(err, os.ErrNotExist) {
		id, e := nativeLANLifecycleAdmit(nil, false)
		return id, nil, nil, e
	}
	if err != nil {
		return "", nil, nil, err
	}
	fence, guard, inv, err := nativeLANReconstructPlansInventory(ctx, p)
	if err != nil {
		return "", nil, nil, err
	}
	_ = fence
	if err := nativeLANRouteGuardKernelReadback(ctx, guard); err != nil {
		return "", nil, nil, errors.New("LAN topology lifecycle refused: live guard unverified")
	}
	id, err := nativeLANLifecycleAdmit(&p, true)
	if err != nil {
		return "", nil, nil, err
	}
	return id, &p, &inv, nil
}
