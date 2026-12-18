package install

import (
	"context"
	"errors"
	"fmt"
	"os"
	"path/filepath"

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
// across a single independent read-only planning phase (Ka revision B).
// Do not reuse across writes, requests or recovery; capture again per phase.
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
	before := lanObserveSnapshot()
	if lanObserveCountsEnabled() {
		lanObserveReadyCalls.Add(1)
	}
	id, policy, inv, err := nativeLANLifecycleReadyBodyAt(ctx, dir, uid)
	nativeLANObserveRecordReadyPhase(before, lanObserveSnapshot())
	return id, policy, inv, err
}

func nativeLANLifecycleReadyBodyAt(ctx context.Context, dir string, uid uint32) (nativeEgressPolicyIdentity, *nativeLANInstalledPolicy, *lanpolicy.Inventory, error) {
	p, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if errors.Is(err, os.ErrNotExist) {
		// Residual activation evidence without installed policy is damaged
		// state (interrupted activate/migrate or partial delete) — refuse
		// legacy admission. Do not rely on a single seal file alone.
		if residualErr := nativeLANResidualActivationEvidenceAt(dir); residualErr != nil {
			return "", nil, nil, residualErr
		}
		id, e := nativeLANLifecycleAdmit(nil, false)
		return id, nil, nil, e
	}
	if err != nil {
		return "", nil, nil, err
	}
	// R2-P2: when activate/migrate sealed inventory is present, use scoped Ready
	// (no full Host Foreign equality). Tampered/mismatched seals refuse.
	// InventorySealed marks a required seal from activate/migrate transaction
	// evidence; missing required seals refuse. Historically unsealed policies
	// omit the marker and keep the full Ready path (never lazy-recapture).
	if _, sealErr := nativeLANInstalledInventoryLoadAt(dir, uid, p.InventoryDigest); sealErr == nil {
		return nativeLANLifecycleReadyScopedAt(ctx, dir, uid, p)
	} else if !errors.Is(sealErr, os.ErrNotExist) {
		return "", nil, nil, sealErr
	}
	if p.InventorySealed {
		return "", nil, nil, errors.New("LAN topology Ready refused: required inventory seal missing after activation")
	}
	return nativeLANLifecycleReadyFullAt(ctx, dir, uid)
}

// nativeLANResidualActivationEvidenceAt reports durable residue that proves an
// interrupted or damaged activation when installed-policy-v1.json is absent.
func nativeLANResidualActivationEvidenceAt(dir string) error {
	for _, path := range []string{
		nativeLANInstalledInventoryPathAt(dir),
		nativeLANInstalledFencePlanPathAt(dir),
		nativeLANInstalledGuardPlanPathAt(dir),
		nativeLANInstalledWorkloadPathAt(dir),
	} {
		st, err := os.Lstat(path)
		if err == nil {
			return fmt.Errorf("LAN topology Ready refused: residual activation evidence %q without installed policy", filepath.Base(path))
		}
		if !errors.Is(err, os.ErrNotExist) {
			return fmt.Errorf("LAN topology Ready refused: residual evidence inspect %q: %w", filepath.Base(path), err)
		}
		_ = st
	}
	return nil
}

// nativeLANLifecycleReadyFullAt is the historical full Host inventory Ready
// path (policy A). Used when no sealed inventory is present, and by the
// explicit lab reseal helper — never as a silent fallback from a tampered seal.
func nativeLANLifecycleReadyFullAt(ctx context.Context, dir string, uid uint32) (nativeEgressPolicyIdentity, *nativeLANInstalledPolicy, *lanpolicy.Inventory, error) {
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
