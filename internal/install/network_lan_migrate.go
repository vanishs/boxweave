package install

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/netip"
	"os"
	"path/filepath"
	"reflect"
	"slices"
	"strings"
	"syscall"
	"time"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostlayout"
	"github.com/vanishs/boxweave/internal/lanpolicy"
	"github.com/vanishs/boxweave/internal/peerscope"
	"github.com/vanishs/boxweave/internal/state"
	"golang.org/x/sys/unix"
)

// Supported LAN policy reverse mode. Downgrade restores legacy ACL shape,
// removes the durable topology policy and deletes the LAN route-guard table.
// Any other mode is refuse-closed.
const (
	nativeLANMigrateReverseRestoreLegacy = "restore-legacy-acls"
	nativeLANMigrateReverseRefuse        = "refuse"
)

// nativeLANMigrateBoxPlan records one owned Box that must rewrite its ACL
// during a reviewed legacy→topology (or reverse) transition.
type nativeLANMigrateBoxPlan struct {
	UUID           string `json:"uuid"`
	Instance       string `json:"instance"`
	ACL            string `json:"acl"`
	IPv4           string `json:"ipv4"`
	IPv6           string `json:"ipv6"`
	Internet       bool   `json:"internet"`
	Active         bool   `json:"active"`
	BeforeDigest   string `json:"before_acl_digest"`
	AfterDigest    string `json:"after_acl_digest"`
	PeerGrantCount int    `json:"peer_grant_count"`
}

// nativeLANTopologyMigratePlan is the root-reviewed migration preimage.
// MCP cannot authorize this path. PlanSHA256 covers identity digests and
// per-Box ACL before/after digests; Ready/Blockers are advisory only.
type nativeLANTopologyMigratePlan struct {
	Schema          int                        `json:"schema"`
	FromIdentity    nativeEgressPolicyIdentity `json:"from_identity"`
	ToIdentity      nativeEgressPolicyIdentity `json:"to_identity"`
	Transition      string                     `json:"transition"`
	Project         string                     `json:"project"`
	Bridge          string                     `json:"bridge"`
	HostSHA256      string                     `json:"host_sha256"`
	InventoryDigest string                     `json:"inventory_digest"`
	ReviewDigest    string                     `json:"review_digest"`
	FenceSHA256     string                     `json:"fence_sha256"`
	GuardSHA256     string                     `json:"guard_sha256"`
	Table           string                     `json:"table"`
	Uplinks         []nativeLANInstalledUplink `json:"uplinks"`
	Boxes           []nativeLANMigrateBoxPlan  `json:"boxes"`
	ReverseMode     string                     `json:"reverse_mode"`
	PlanSHA256      string                     `json:"plan_sha256"`
	Ready           bool                       `json:"ready"`
	Blockers        []string                   `json:"blockers,omitempty"`
}

func nativeLANMigrateACLDigest(put api.NetworkACLPut) string {
	return nativePrepareStateDigest("native-lan-migrate-acl-v1", put.Egress, put.Ingress, put.Description, put.Config)
}

func nativeLANTopologyMigratePlanDigest(p nativeLANTopologyMigratePlan) string {
	type wire struct {
		Schema          int
		FromIdentity    nativeEgressPolicyIdentity
		ToIdentity      nativeEgressPolicyIdentity
		Transition      string
		Project         string
		Bridge          string
		HostSHA256      string
		InventoryDigest string
		ReviewDigest    string
		FenceSHA256     string
		GuardSHA256     string
		Table           string
		Uplinks         []nativeLANInstalledUplink
		Boxes           []nativeLANMigrateBoxPlan
		ReverseMode     string
	}
	return nativePrepareStateDigest("native-lan-topology-migrate-plan-v1", wire{
		Schema: p.Schema, FromIdentity: p.FromIdentity, ToIdentity: p.ToIdentity,
		Transition: p.Transition, Project: p.Project, Bridge: p.Bridge,
		HostSHA256: p.HostSHA256, InventoryDigest: p.InventoryDigest,
		ReviewDigest: p.ReviewDigest, FenceSHA256: p.FenceSHA256,
		GuardSHA256: p.GuardSHA256, Table: p.Table, Uplinks: p.Uplinks,
		Boxes: p.Boxes, ReverseMode: p.ReverseMode,
	})
}

func nativeLANTopologyMigrateFinalize(p *nativeLANTopologyMigratePlan) {
	p.Blockers = nil
	p.Ready = true
	if p.Schema != 1 {
		p.Ready = false
		p.Blockers = append(p.Blockers, "unsupported migrate plan schema")
	}
	if p.Transition == "FORWARD" {
		if p.FromIdentity != nativeEgressPolicyLegacyBlockedRangesV1 ||
			p.ToIdentity != nativeEgressPolicyTopologyLANV1 {
			p.Ready = false
			p.Blockers = append(p.Blockers, "forward migrate requires legacy→topology identities")
		}
		if p.ReverseMode != nativeLANMigrateReverseRestoreLegacy {
			p.Ready = false
			p.Blockers = append(p.Blockers, "forward plan must declare restore-legacy-acls reverse")
		}
	} else if p.Transition == "DOWNGRADE" {
		if p.FromIdentity != nativeEgressPolicyTopologyLANV1 ||
			p.ToIdentity != nativeEgressPolicyLegacyBlockedRangesV1 {
			p.Ready = false
			p.Blockers = append(p.Blockers, "downgrade migrate requires topology→legacy identities")
		}
		if p.ReverseMode != nativeLANMigrateReverseRestoreLegacy {
			p.Ready = false
			p.Blockers = append(p.Blockers, "unsupported LAN reverse mode")
		}
	} else {
		p.Ready = false
		p.Blockers = append(p.Blockers, "unsupported migrate transition")
	}
	for _, digest := range []string{p.HostSHA256, p.InventoryDigest, p.ReviewDigest, p.FenceSHA256, p.GuardSHA256} {
		if !nativePeerGuardSHA256Valid(digest) {
			p.Ready = false
			p.Blockers = append(p.Blockers, "untrusted migrate digest")
			break
		}
	}
	if p.FenceSHA256 == p.GuardSHA256 {
		p.Ready = false
		p.Blockers = append(p.Blockers, "migrate plan missing fence-to-guard delta")
	}
	if nativeLANUplinkReviewDigest(p.Uplinks) != p.ReviewDigest {
		p.Ready = false
		p.Blockers = append(p.Blockers, "uplink review digest mismatch")
	}
	for _, b := range p.Boxes {
		if b.UUID == "" || b.Instance == "" || b.ACL == "" ||
			!nativePeerGuardSHA256Valid(b.BeforeDigest) || !nativePeerGuardSHA256Valid(b.AfterDigest) {
			p.Ready = false
			p.Blockers = append(p.Blockers, "incomplete Box ACL migrate preimage")
			break
		}
		if b.Active {
			p.Ready = false
			p.Blockers = append(p.Blockers, "owned Box NIC active; stop before LAN migrate")
			break
		}
		if b.BeforeDigest == b.AfterDigest {
			p.Ready = false
			p.Blockers = append(p.Blockers, "Box ACL before/after digests identical")
			break
		}
	}
	p.PlanSHA256 = nativeLANTopologyMigratePlanDigest(*p)
}

// nativeLANMigrateScopedPeers filters durable peer bindings to one subject.
func nativeLANMigrateScopedPeers(subject NativePeerACLSubject, active, revoked []nativePeerBinding) ([]nativePeerBinding, []nativePeerBinding, error) {
	v4, e4 := netip.ParseAddr(subject.IPv4)
	v6, e6 := netip.ParseAddr(subject.IPv6)
	if e4 != nil || e6 != nil || !v4.Is4() || !v6.Is6() || v6.Is4In6() {
		return nil, nil, errors.New("migrate subject has untrusted address")
	}
	collect := func(input []nativePeerBinding) ([]nativePeerBinding, error) {
		var out []nativePeerBinding
		for _, pair := range input {
			if pair.SourceUUID != subject.UUID && pair.TargetUUID != subject.UUID {
				continue
			}
			if (pair.SourceUUID == subject.UUID &&
				(pair.SourceIPv4 != v4 || pair.SourceIPv6 != v6)) ||
				(pair.TargetUUID == subject.UUID &&
					(pair.TargetIPv4 != v4 || pair.TargetIPv6 != v6)) {
				return nil, errors.New("migrate peer owner identity/address drift")
			}
			out = append(out, pair)
		}
		return out, nil
	}
	sa, err := collect(active)
	if err != nil {
		return nil, nil, err
	}
	sr, err := collect(revoked)
	if err != nil {
		return nil, nil, err
	}
	return sa, sr, nil
}

// nativeLANTopologyMigrateACLProposal compiles the exact before (legacy) and
// after (topology) owned ACL for one Box under a prospective inventory.
func nativeLANTopologyMigrateACLProposal(
	target NativePrepareTarget,
	bridge *api.Network,
	subject NativePeerACLSubject,
	active, revoked []nativePeerBinding,
	inventory lanpolicy.Inventory,
	reviewDigest string,
	internet bool,
) (before, after api.NetworkACLsPost, beforeDigest, afterDigest string, err error) {
	var zero api.NetworkACLsPost
	scopedActive, scopedRevoked, err := nativeLANMigrateScopedPeers(subject, active, revoked)
	if err != nil {
		return zero, zero, "", "", err
	}
	legacy, err := nativeScopedACLWithDeniedPeers(target, bridge, scopedActive, scopedRevoked)
	if err != nil {
		return zero, zero, "", "", err
	}
	topo, _, err := nativeCompileEgressACL(nativeEgressCompileRequest{
		Identity:          nativeEgressPolicyTopologyLANV1,
		Target:            target,
		Network:           bridge,
		Active:            scopedActive,
		Revoked:           scopedRevoked,
		Inventory:         &inventory,
		ReviewDigest:      reviewDigest,
		InternetRequested: internet,
	})
	if err != nil {
		return zero, zero, "", "", err
	}
	return legacy, topo, nativeLANMigrateACLDigest(legacy.NetworkACLPut), nativeLANMigrateACLDigest(topo.NetworkACLPut), nil
}

func nativeLANMigrateOwnedNICs(target NativePrepareTarget, work nativeLANWorkloadInventory) []nativeLANNIC {
	var out []nativeLANNIC
	for _, nic := range work.NICs {
		if nic.Project == target.Project && nic.Network == target.Network {
			out = append(out, nic)
		}
	}
	slices.SortFunc(out, func(a, b nativeLANNIC) int {
		return strings.Compare(a.UUID, b.UUID)
	})
	return out
}

func nativeLANMigrateSubjectFromNIC(nic nativeLANNIC) (NativePeerACLSubject, error) {
	var zero NativePeerACLSubject
	var v4, v6 string
	for _, a := range nic.Addresses {
		if a.Is4() && v4 == "" {
			v4 = a.String()
		}
		if a.Is6() && !a.Is4In6() && v6 == "" {
			v6 = a.String()
		}
	}
	if nic.UUID == "" || v4 == "" || v6 == "" {
		return zero, errors.New("owned NIC missing static dual-stack identity for migrate")
	}
	return NativePeerACLSubject{UUID: nic.UUID, IPv4: v4, IPv6: v6}, nil
}

// nativeLANTopologyMigrateBuildPlan assembles a reviewable plan from already
// verified digests and Box preimages. Callers must refuse when Ready is false.
func nativeLANTopologyMigrateBuildPlan(
	transition string,
	target NativePrepareTarget,
	hostSHA256 string,
	inventoryDigest, reviewDigest, fenceSHA256, guardSHA256, table string,
	uplinks []nativeLANInstalledUplink,
	boxes []nativeLANMigrateBoxPlan,
) nativeLANTopologyMigratePlan {
	p := nativeLANTopologyMigratePlan{
		Schema: 1, Transition: transition,
		Project: target.Project, Bridge: target.Network,
		HostSHA256: hostSHA256, InventoryDigest: inventoryDigest,
		ReviewDigest: reviewDigest, FenceSHA256: fenceSHA256,
		GuardSHA256: guardSHA256, Table: table, Uplinks: slices.Clone(uplinks),
		Boxes: slices.Clone(boxes), ReverseMode: nativeLANMigrateReverseRestoreLegacy,
	}
	switch transition {
	case "FORWARD":
		p.FromIdentity = nativeEgressPolicyLegacyBlockedRangesV1
		p.ToIdentity = nativeEgressPolicyTopologyLANV1
	case "DOWNGRADE":
		p.FromIdentity = nativeEgressPolicyTopologyLANV1
		p.ToIdentity = nativeEgressPolicyLegacyBlockedRangesV1
	default:
		p.FromIdentity = ""
		p.ToIdentity = ""
	}
	nativeLANTopologyMigrateFinalize(&p)
	return p
}

func nativeLANInstalledPolicyRemoveAt(dir string, uid uint32, expected nativeLANInstalledPolicy) error {
	if err := nativeLANInstalledPolicyValid(expected); err != nil {
		return err
	}
	path := nativeLANInstalledPolicyPathAt(dir)
	got, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if err != nil {
		return err
	}
	if !reflect.DeepEqual(got, expected) {
		return errors.New("LAN installed policy remove refused: durable preimage mismatch")
	}
	st, err := os.Lstat(path)
	if err != nil {
		return err
	}
	stat, ok := st.Sys().(*syscall.Stat_t)
	if !ok || !st.Mode().IsRegular() || st.Mode().Perm() != 0600 ||
		st.Mode()&os.ModeSymlink != 0 || stat.Uid != uid || stat.Nlink != 1 {
		return errors.New("LAN installed policy remove refused: inode unverified")
	}
	if err := unix.Unlinkat(unix.AT_FDCWD, path, 0); err != nil {
		return err
	}
	if _, err := nativeLANInstalledPolicyLoadAt(dir, uid); !errors.Is(err, os.ErrNotExist) {
		return errors.New("LAN installed policy still present after remove")
	}
	return nil
}

// nativeLANTopologyMigratePartialObserved refuses apply when a LAN guard
// table appears present without a durable installed policy (interrupted
// prior migrate). Callers pass tableObserved from an independent nft read.
func nativeLANTopologyMigratePartialObserved(policyPresent, tableObserved bool) error {
	if !policyPresent && tableObserved {
		return errors.New("partial LAN migrate observed: guard table without installed policy")
	}
	return nil
}

// nativeLANMigratePeerPolicy loads durable terminal Peer grants for migrate
// plan/apply. Callers must still supply independently reviewed uplinks.
func nativeLANMigratePeerPolicy(ctx context.Context, project, bridge string) (active, revoked []state.PeerGrantBinding, err error) {
	s, err := state.Open(hostlayout.V2Ledger)
	if err != nil {
		return nil, nil, err
	}
	defer s.Close()
	policy, err := s.ReadScopedTerminalPeerPolicy(ctx, project, bridge)
	if err != nil {
		return nil, nil, err
	}
	return policy.Active, policy.Revoked, nil
}

func nativeLANTopologyMigratePlanLive(ctx context.Context, target NativePrepareTarget,
	reviewed []nativeLANLink, active, revoked []state.PeerGrantBinding,
) (nativeLANTopologyMigratePlan, error) {
	var zero nativeLANTopologyMigratePlan
	if os.Geteuid() != 0 {
		return zero, errors.New("LAN topology migrate plan requires local root")
	}
	if _, err := nativeLANInstalledPolicyLoadAt(nativeLANRouteGuardRootJournalDir, 0); !errors.Is(err, os.ErrNotExist) {
		if err == nil {
			return zero, errors.New("LAN topology migrate refused: installed policy already present")
		}
		return zero, err
	}
	// Residual satellite files without policy must refuse before any ACL/nft
	// mutation; do not discover conflicts after rewriting owned ACLs.
	if residualErr := nativeLANResidualActivationEvidenceAt(nativeLANRouteGuardRootJournalDir); residualErr != nil {
		return zero, residualErr
	}
	// Interrupted prior migrate can leave a guard table without durable
	// installed policy. Refuse until retirement/cleanup restores a clean
	// absent pair; do not treat inventory failure as absence.
	anyLANTable, err := nativeLANRouteGuardAnyLANTableLive(ctx)
	if err != nil {
		return zero, err
	}
	if err := nativeLANTopologyMigratePartialObserved(false, anyLANTable); err != nil {
		return zero, err
	}
	hostID, err := migrationHostDigest()
	if err != nil {
		return zero, err
	}
	uplinks, err := nativeLANInstalledUplinksFromLinks(reviewed)
	if err != nil {
		return zero, err
	}
	reviewDigest := nativeLANUplinkReviewDigest(uplinks)
	work, err := nativeLANWorkloadSnapshot(ctx, target)
	if err != nil {
		return zero, err
	}
	host, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		return zero, err
	}
	resolved, err := nativeLANResolveReviewedUplinks(host, uplinks)
	if err != nil {
		return zero, err
	}
	top, err := nativeLANReconcile(target, work, host, resolved)
	if err != nil {
		return zero, err
	}
	inv := nativeLANInventoryForPolicy(work, top)
	inventoryDigest := nativeLANInventoryDigest(inv)
	fence, err := nativeLANRouteGuardFenceCompile(target, work, host)
	if err != nil {
		return zero, err
	}
	guard, err := nativeLANRouteGuardCompile(target, work, host, resolved)
	if err != nil {
		return zero, err
	}
	root, err := prepareClient(ctx)
	if err != nil {
		return zero, err
	}
	bridge, _, err := root.UseProject("default").GetNetwork(target.Network)
	if err != nil || bridge == nil {
		return zero, fmt.Errorf("owned bridge unavailable for migrate plan: %w", err)
	}
	allActive, err := nativePeerBindingsFromSnapshot(active)
	if err != nil {
		return zero, err
	}
	allRevoked, err := nativePeerBindingsFromSnapshot(revoked)
	if err != nil {
		return zero, err
	}
	own := nativeLANMigrateOwnedNICs(target, work)
	boxes := make([]nativeLANMigrateBoxPlan, 0, len(own))
	for _, nic := range own {
		acl, err := peerscope.ACLName(target.Project, target.Network, nic.UUID)
		if err != nil {
			return zero, err
		}
		subject, err := nativeLANMigrateSubjectFromNIC(nic)
		if err != nil {
			return zero, err
		}
		internet, err := nativeLANMigrateInternetFromInstance(root, target.Project, nic.Instance)
		if err != nil {
			return zero, err
		}
		current, _, err := root.UseProject("default").GetNetworkACL(acl)
		if err != nil || current == nil {
			return zero, fmt.Errorf("owned ACL %q unavailable for migrate plan: %w", acl, err)
		}
		_, after, beforeDigest, afterDigest, err := nativeLANTopologyMigrateACLProposal(
			NativePrepareTarget{Project: target.Project, Network: target.Network, ACL: acl},
			bridge, subject, allActive, allRevoked, inv, reviewDigest, internet)
		if err != nil {
			return zero, err
		}
		_ = after
		liveDigest := nativeLANMigrateACLDigest(current.Writable())
		if liveDigest != beforeDigest {
			return zero, fmt.Errorf("owned ACL %q drifted from legacy migrate preimage", acl)
		}
		scopedActive, _, err := nativeLANMigrateScopedPeers(subject, allActive, allRevoked)
		if err != nil {
			return zero, err
		}
		boxes = append(boxes, nativeLANMigrateBoxPlan{
			UUID: nic.UUID, Instance: nic.Instance, ACL: acl,
			IPv4: subject.IPv4, IPv6: subject.IPv6, Internet: internet,
			Active: nic.Active, BeforeDigest: beforeDigest, AfterDigest: afterDigest,
			PeerGrantCount: len(scopedActive),
		})
	}
	return nativeLANTopologyMigrateBuildPlan("FORWARD", target, hostID,
		inventoryDigest, reviewDigest, fence.DigestSHA256, guard.DigestSHA256, guard.Table,
		uplinks, boxes), nil
}

func nativeLANMigrateInternetFromInstance(root incus.InstanceServer, project, name string) (bool, error) {
	inst, _, err := root.UseProject(project).GetInstance(name)
	if err != nil || inst == nil {
		return false, fmt.Errorf("owned instance unavailable for migrate: %w", err)
	}
	dev := inst.ExpandedDevices["eth0"]
	if len(dev) == 0 {
		dev = inst.Devices["eth0"]
	}
	switch dev["security.acls.default.egress.action"] {
	case "allow":
		return true, nil
	case "reject", "":
		return false, nil
	default:
		return false, errors.New("untrusted internet egress action on owned NIC")
	}
}

// nativeLANTopologyMigrateApply installs fence→guard, rewrites owned ACLs to
// topology, then stores the durable installed policy. Empty Box inventory is
// activate-equivalent after plan digest verification. Active NICs refuse.
func nativeLANTopologyMigrateApply(ctx context.Context, plan nativeLANTopologyMigratePlan,
	reviewed []nativeLANLink, originalID string,
	active, revoked []state.PeerGrantBinding,
) (nativeLANInstalledPolicy, error) {
	var zero nativeLANInstalledPolicy
	if os.Geteuid() != 0 {
		return zero, errors.New("LAN topology migrate apply requires local root")
	}
	if plan.Transition != "FORWARD" {
		return zero, errors.New("LAN topology migrate apply requires FORWARD plan")
	}
	nativeLANTopologyMigrateFinalize(&plan)
	if !plan.Ready || plan.PlanSHA256 == "" {
		return zero, fmt.Errorf("LAN topology migrate plan not ready: %s", strings.Join(plan.Blockers, "; "))
	}
	fresh, err := nativeLANTopologyMigratePlanLive(ctx,
		NativePrepareTarget{Project: plan.Project, Network: plan.Bridge},
		reviewed, active, revoked)
	if err != nil {
		return zero, err
	}
	if fresh.PlanSHA256 != plan.PlanSHA256 {
		return zero, errors.New("LAN topology migrate apply refused: stale plan digest")
	}
	if len(plan.Boxes) == 0 {
		return nativeLANTopologyActivate(ctx,
			NativePrepareTarget{Project: plan.Project, Network: plan.Bridge},
			reviewed, originalID)
	}
	hostID, err := migrationHostDigest()
	if err != nil {
		return zero, err
	}
	uplinks, err := nativeLANInstalledUplinksFromLinks(reviewed)
	if err != nil {
		return zero, err
	}
	work, err := nativeLANWorkloadSnapshot(ctx, NativePrepareTarget{Project: plan.Project, Network: plan.Bridge})
	if err != nil {
		return zero, err
	}
	host, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		return zero, err
	}
	resolved, err := nativeLANResolveReviewedUplinks(host, uplinks)
	if err != nil {
		return zero, err
	}
	top, err := nativeLANReconcile(NativePrepareTarget{Project: plan.Project, Network: plan.Bridge}, work, host, resolved)
	if err != nil {
		return zero, err
	}
	inv := nativeLANInventoryForPolicy(work, top)
	fence, err := nativeLANRouteGuardFenceCompile(NativePrepareTarget{Project: plan.Project, Network: plan.Bridge}, work, host)
	if err != nil {
		return zero, err
	}
	guard, err := nativeLANRouteGuardCompile(NativePrepareTarget{Project: plan.Project, Network: plan.Bridge}, work, host, resolved)
	if err != nil {
		return zero, err
	}
	if fence.DigestSHA256 != plan.FenceSHA256 || guard.DigestSHA256 != plan.GuardSHA256 ||
		nativeLANInventoryDigest(inv) != plan.InventoryDigest ||
		nativeLANUplinkReviewDigest(uplinks) != plan.ReviewDigest {
		return zero, errors.New("LAN topology migrate apply refused: live digests drifted")
	}
	scope := nativeLANRouteGuardJournalScope{
		OriginalID: originalID, Project: plan.Project, Bridge: plan.Bridge,
		PolicyIdentity:  nativeEgressPolicyTopologyLANV1,
		InventoryDigest: plan.InventoryDigest, ReviewDigest: plan.ReviewDigest,
		FenceSHA256: fence.DigestSHA256, GuardSHA256: guard.DigestSHA256,
	}
	observe, witness, write := nativeLANRouteGuardLiveAdapters(fence, guard)
	receipt, err := nativeLANRouteGuardJournaledInstallOnce(ctx, nativeLANRouteGuardRootJournalDir, 0,
		scope, fence, guard, observe, witness, write, nil)
	if err != nil || !receipt.GuardStepVerified {
		return zero, fmt.Errorf("LAN topology migrate guard install refused: %w", err)
	}
	root, err := prepareClient(ctx)
	if err != nil {
		return zero, err
	}
	bridge, _, err := root.UseProject("default").GetNetwork(plan.Bridge)
	if err != nil || bridge == nil {
		return zero, fmt.Errorf("owned bridge unavailable during migrate apply: %w", err)
	}
	allActive, err := nativePeerBindingsFromSnapshot(active)
	if err != nil {
		return zero, err
	}
	allRevoked, err := nativePeerBindingsFromSnapshot(revoked)
	if err != nil {
		return zero, err
	}
	for _, box := range plan.Boxes {
		subject := NativePeerACLSubject{UUID: box.UUID, IPv4: box.IPv4, IPv6: box.IPv6}
		_, after, beforeDigest, afterDigest, err := nativeLANTopologyMigrateACLProposal(
			NativePrepareTarget{Project: plan.Project, Network: plan.Bridge, ACL: box.ACL},
			bridge, subject, allActive, allRevoked, inv, plan.ReviewDigest, box.Internet)
		if err != nil {
			return zero, err
		}
		if beforeDigest != box.BeforeDigest || afterDigest != box.AfterDigest {
			return zero, fmt.Errorf("Box %s ACL migrate preimage drifted", box.UUID)
		}
		current, etag, err := root.UseProject("default").GetNetworkACL(box.ACL)
		if err != nil || current == nil {
			return zero, fmt.Errorf("owned ACL %q unavailable during migrate apply: %w", box.ACL, err)
		}
		if nativeLANMigrateACLDigest(current.Writable()) != box.BeforeDigest {
			return zero, fmt.Errorf("owned ACL %q no longer matches legacy preimage", box.ACL)
		}
		if err := root.UseProject("default").UpdateNetworkACL(box.ACL, after.NetworkACLPut, etag); err != nil {
			return zero, fmt.Errorf("owned ACL %q topology rewrite refused (fence/guard retained): %w", box.ACL, err)
		}
		readback, _, err := root.UseProject("default").GetNetworkACL(box.ACL)
		if err != nil || readback == nil ||
			nativeLANMigrateACLDigest(readback.Writable()) != box.AfterDigest {
			return zero, fmt.Errorf("owned ACL %q topology rewrite readback mismatch", box.ACL)
		}
	}
	policy := nativeLANInstalledPolicy{
		Schema: 1, Identity: nativeEgressPolicyTopologyLANV1,
		Project: plan.Project, Bridge: plan.Bridge, BridgeGroup: top.Owner.Group,
		HostSHA256: hostID,
		InventoryDigest: plan.InventoryDigest, InventorySealed: true,
		ReviewDigest: plan.ReviewDigest,
		FenceSHA256:  fence.DigestSHA256, GuardSHA256: guard.DigestSHA256,
		Table: guard.Table, Uplinks: uplinks,
	}
	if err := nativeLANInstalledPolicyStoreAt(nativeLANRouteGuardRootJournalDir, 0, policy); err != nil {
		return zero, fmt.Errorf("LAN topology migrate ACLs rewritten but policy store refused: %w", err)
	}
	if err := nativeLANInstalledPlansStoreAt(nativeLANRouteGuardRootJournalDir, 0, policy, fence, guard); err != nil {
		return zero, fmt.Errorf("LAN topology migrate ACLs rewritten but plan store refused: %w", err)
	}
	if err := nativeLANInstalledWorkloadStoreAt(nativeLANRouteGuardRootJournalDir, 0, work); err != nil {
		return zero, fmt.Errorf("LAN topology migrate ACLs rewritten but workload store refused: %w", err)
	}
	if err := nativeLANInstalledInventoryStoreAt(nativeLANRouteGuardRootJournalDir, 0, inv, plan.InventoryDigest); err != nil {
		return zero, fmt.Errorf("LAN topology migrate ACLs rewritten but inventory seal refused: %w", err)
	}
	if err := nativeLANRouteGuardKernelReadback(ctx, guard); err != nil {
		return zero, fmt.Errorf("LAN topology migrate poststate guard unverified: %w", err)
	}
	return policy, nil
}

// nativeLANTopologyMigrateDowngradePlan builds a reviewed reverse plan from
// the durable installed policy. Unsafe conditions set Ready=false.
func nativeLANTopologyMigrateDowngradePlan(ctx context.Context, active, revoked []state.PeerGrantBinding) (nativeLANTopologyMigratePlan, error) {
	var zero nativeLANTopologyMigratePlan
	if os.Geteuid() != 0 {
		return zero, errors.New("LAN topology downgrade plan requires local root")
	}
	policy, err := nativeLANInstalledPolicyLoadAt(nativeLANRouteGuardRootJournalDir, 0)
	if errors.Is(err, os.ErrNotExist) {
		return zero, errors.New("LAN topology downgrade refused: installed policy absent")
	}
	if err != nil {
		return zero, err
	}
	fence, guard, err := nativeLANReconstructPlans(ctx, policy)
	if err != nil {
		return zero, err
	}
	if err := nativeLANRouteGuardKernelReadback(ctx, guard); err != nil {
		return zero, errors.New("LAN topology downgrade refused: live guard unverified")
	}
	target := NativePrepareTarget{Project: policy.Project, Network: policy.Bridge}
	work, err := nativeLANWorkloadSnapshot(ctx, target)
	if err != nil {
		return zero, err
	}
	host, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		return zero, err
	}
	resolved, err := nativeLANResolveReviewedUplinks(host, policy.Uplinks)
	if err != nil {
		return zero, err
	}
	top, err := nativeLANReconcile(target, work, host, resolved)
	if err != nil {
		return zero, err
	}
	inv := nativeLANInventoryForPolicy(work, top)
	if nativeLANInventoryDigest(inv) != policy.InventoryDigest {
		return zero, errors.New("LAN topology downgrade refused: inventory digest drifted")
	}
	root, err := prepareClient(ctx)
	if err != nil {
		return zero, err
	}
	bridge, _, err := root.UseProject("default").GetNetwork(policy.Bridge)
	if err != nil || bridge == nil {
		return zero, fmt.Errorf("owned bridge unavailable for downgrade plan: %w", err)
	}
	allActive, err := nativePeerBindingsFromSnapshot(active)
	if err != nil {
		return zero, err
	}
	allRevoked, err := nativePeerBindingsFromSnapshot(revoked)
	if err != nil {
		return zero, err
	}
	own := nativeLANMigrateOwnedNICs(target, work)
	boxes := make([]nativeLANMigrateBoxPlan, 0, len(own))
	for _, nic := range own {
		acl, err := peerscope.ACLName(policy.Project, policy.Bridge, nic.UUID)
		if err != nil {
			return zero, err
		}
		subject, err := nativeLANMigrateSubjectFromNIC(nic)
		if err != nil {
			return zero, err
		}
		internet, err := nativeLANMigrateInternetFromInstance(root, policy.Project, nic.Instance)
		if err != nil {
			return zero, err
		}
		// Proposal returns legacy then topology; downgrade swaps for
		// before=topology (live) → after=legacy (restore target).
		legacyACL, topoACL, legacyDigest, topoDigest, err := nativeLANTopologyMigrateACLProposal(
			NativePrepareTarget{Project: policy.Project, Network: policy.Bridge, ACL: acl},
			bridge, subject, allActive, allRevoked, inv, policy.ReviewDigest, internet)
		if err != nil {
			return zero, err
		}
		_ = legacyACL
		_ = topoACL
		current, _, err := root.UseProject("default").GetNetworkACL(acl)
		if err != nil || current == nil {
			return zero, fmt.Errorf("owned ACL %q unavailable for downgrade plan: %w", acl, err)
		}
		live := nativeLANMigrateACLDigest(current.Writable())
		if live != topoDigest {
			return zero, fmt.Errorf("owned ACL %q drifted from topology migrate preimage", acl)
		}
		scopedActive, _, err := nativeLANMigrateScopedPeers(subject, allActive, allRevoked)
		if err != nil {
			return zero, err
		}
		boxes = append(boxes, nativeLANMigrateBoxPlan{
			UUID: nic.UUID, Instance: nic.Instance, ACL: acl,
			IPv4: subject.IPv4, IPv6: subject.IPv6, Internet: internet,
			Active: nic.Active, BeforeDigest: topoDigest, AfterDigest: legacyDigest,
			PeerGrantCount: len(scopedActive),
		})
	}
	return nativeLANTopologyMigrateBuildPlan("DOWNGRADE", target, policy.HostSHA256,
		policy.InventoryDigest, policy.ReviewDigest, fence.DigestSHA256, guard.DigestSHA256, policy.Table,
		policy.Uplinks, boxes), nil
}

// nativeLANTopologyMigrateDowngradeApply restores legacy ACL shape, removes
// the durable topology policy and deletes the LAN route-guard table.
func nativeLANTopologyMigrateDowngradeApply(ctx context.Context, plan nativeLANTopologyMigratePlan,
	active, revoked []state.PeerGrantBinding,
) error {
	if os.Geteuid() != 0 {
		return errors.New("LAN topology downgrade apply requires local root")
	}
	if plan.Transition != "DOWNGRADE" {
		return errors.New("LAN topology downgrade apply requires DOWNGRADE plan")
	}
	nativeLANTopologyMigrateFinalize(&plan)
	if !plan.Ready {
		return fmt.Errorf("LAN topology downgrade plan not ready: %s", strings.Join(plan.Blockers, "; "))
	}
	fresh, err := nativeLANTopologyMigrateDowngradePlan(ctx, active, revoked)
	if err != nil {
		return err
	}
	if fresh.PlanSHA256 != plan.PlanSHA256 {
		return errors.New("LAN topology downgrade apply refused: stale plan digest")
	}
	policy, err := nativeLANInstalledPolicyLoadAt(nativeLANRouteGuardRootJournalDir, 0)
	if err != nil {
		return err
	}
	if policy.GuardSHA256 != plan.GuardSHA256 || policy.FenceSHA256 != plan.FenceSHA256 ||
		policy.InventoryDigest != plan.InventoryDigest || policy.ReviewDigest != plan.ReviewDigest {
		return errors.New("LAN topology downgrade apply refused: installed policy digests drifted")
	}
	if _, _, err := nativeLANReconstructPlans(ctx, policy); err != nil {
		return err
	}
	root, err := prepareClient(ctx)
	if err != nil {
		return err
	}
	bridge, _, err := root.UseProject("default").GetNetwork(plan.Bridge)
	if err != nil || bridge == nil {
		return fmt.Errorf("owned bridge unavailable during downgrade apply: %w", err)
	}
	host, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		return err
	}
	work, err := nativeLANWorkloadSnapshot(ctx, NativePrepareTarget{Project: plan.Project, Network: plan.Bridge})
	if err != nil {
		return err
	}
	resolved, err := nativeLANResolveReviewedUplinks(host, policy.Uplinks)
	if err != nil {
		return err
	}
	top, err := nativeLANReconcile(NativePrepareTarget{Project: plan.Project, Network: plan.Bridge}, work, host, resolved)
	if err != nil {
		return err
	}
	inv := nativeLANInventoryForPolicy(work, top)
	allActive, err := nativePeerBindingsFromSnapshot(active)
	if err != nil {
		return err
	}
	allRevoked, err := nativePeerBindingsFromSnapshot(revoked)
	if err != nil {
		return err
	}
	// Keep the live topology guard while restoring legacy ACLs, then remove
	// the guard table. Deleting the guard first would relax host protection
	// while ACLs still permit topology LAN destinations.
	for _, box := range plan.Boxes {
		subject := NativePeerACLSubject{UUID: box.UUID, IPv4: box.IPv4, IPv6: box.IPv6}
		legacy, topo, legacyDigest, topoDigest, err := nativeLANTopologyMigrateACLProposal(
			NativePrepareTarget{Project: plan.Project, Network: plan.Bridge, ACL: box.ACL},
			bridge, subject, allActive, allRevoked, inv, plan.ReviewDigest, box.Internet)
		if err != nil {
			return err
		}
		_ = topo
		if topoDigest != box.BeforeDigest || legacyDigest != box.AfterDigest {
			return fmt.Errorf("Box %s downgrade ACL preimage drifted", box.UUID)
		}
		current, etag, err := root.UseProject("default").GetNetworkACL(box.ACL)
		if err != nil || current == nil {
			return fmt.Errorf("owned ACL %q unavailable during downgrade apply: %w", box.ACL, err)
		}
		if nativeLANMigrateACLDigest(current.Writable()) != box.BeforeDigest {
			return fmt.Errorf("owned ACL %q no longer matches topology preimage", box.ACL)
		}
		if err := root.UseProject("default").UpdateNetworkACL(box.ACL, legacy.NetworkACLPut, etag); err != nil {
			return fmt.Errorf("owned ACL %q legacy restore refused: %w", box.ACL, err)
		}
		readback, _, err := root.UseProject("default").GetNetworkACL(box.ACL)
		if err != nil || readback == nil ||
			nativeLANMigrateACLDigest(readback.Writable()) != box.AfterDigest {
			return fmt.Errorf("owned ACL %q legacy restore readback mismatch", box.ACL)
		}
	}
	if err := nativeLANRouteGuardFixedNftBatch(ctx, "delete table inet "+policy.Table+"\n"); err != nil {
		return fmt.Errorf("LAN downgrade guard table delete refused after ACL restore: %w", err)
	}
	if err := nativeLANInstalledPolicyRemoveAt(nativeLANRouteGuardRootJournalDir, 0, policy); err != nil {
		return fmt.Errorf("LAN downgrade policy remove refused after guard delete: %w", err)
	}
	// Retire satellite fence/guard/workload/inventory as one recoverable audit
	// set so residual Ready refuse and recreate do not collide.
	if err := nativeLANInstalledTopologyRetireSatellitesAt(nativeLANRouteGuardRootJournalDir, 0, policy); err != nil {
		return fmt.Errorf("LAN downgrade policy removed but satellite retire refused: %w", err)
	}
	return nil
}

// nativeLANInstalledTopologyRetireSatellitesAt archives fence/guard/workload/
// inventory files that belong to the just-removed installed policy into a
// recoverable audit directory, then unlinks the live paths. Missing files are
// allowed (interrupted prior write); foreign digests refuse.
func nativeLANInstalledTopologyRetireSatellitesAt(dir string, uid uint32, expected nativeLANInstalledPolicy) error {
	if err := nativeLANInstalledPolicyValid(expected); err != nil {
		return err
	}
	stamp := time.Now().UTC().Format("20060102T150405Z")
	auditDir := filepath.Join(dir, "retired-"+stamp+"-"+expected.Table)
	if err := os.Mkdir(auditDir, 0700); err != nil {
		return err
	}
	type item struct {
		name string
		path string
		ok   func() error
	}
	items := []item{
		{nativeLANInstalledFencePlanName, nativeLANInstalledFencePlanPathAt(dir), func() error {
			_, err := nativeLANInstalledPlanLoadAt(nativeLANInstalledFencePlanPathAt(dir), uid, expected.FenceSHA256, expected.Table)
			return err
		}},
		{nativeLANInstalledGuardPlanName, nativeLANInstalledGuardPlanPathAt(dir), func() error {
			_, err := nativeLANInstalledPlanLoadAt(nativeLANInstalledGuardPlanPathAt(dir), uid, expected.GuardSHA256, expected.Table)
			return err
		}},
		{nativeLANInstalledWorkloadName, nativeLANInstalledWorkloadPathAt(dir), func() error {
			_, err := nativeLANInstalledWorkloadLoadAt(dir, uid)
			return err
		}},
		{nativeLANInstalledInventoryName, nativeLANInstalledInventoryPathAt(dir), func() error {
			_, err := nativeLANInstalledInventoryLoadAt(dir, uid, expected.InventoryDigest)
			return err
		}},
	}
	receipt := map[string]any{
		"schema": 1, "table": expected.Table, "guard_sha256": expected.GuardSHA256,
		"fence_sha256": expected.FenceSHA256, "inventory_digest": expected.InventoryDigest,
		"retired_at": stamp, "files": []string{},
	}
	var retired []string
	for _, it := range items {
		st, err := os.Lstat(it.path)
		if errors.Is(err, os.ErrNotExist) {
			continue
		}
		if err != nil {
			return err
		}
		if !st.Mode().IsRegular() {
			return fmt.Errorf("LAN topology retire refused: %s not a regular file", it.name)
		}
		if err := it.ok(); err != nil {
			return fmt.Errorf("LAN topology retire refused: %s not owned by removed policy: %w", it.name, err)
		}
		dest := filepath.Join(auditDir, it.name)
		if err := os.Rename(it.path, dest); err != nil {
			return err
		}
		retired = append(retired, it.name)
	}
	receipt["files"] = retired
	raw, err := json.Marshal(receipt)
	if err != nil {
		return err
	}
	raw = append(raw, '\n')
	receiptPath := filepath.Join(auditDir, "retire-receipt-v1.json")
	if err := os.WriteFile(receiptPath, raw, 0600); err != nil {
		return err
	}
	if err := nativeLANResidualActivationEvidenceAt(dir); err != nil {
		return fmt.Errorf("LAN topology retire incomplete: %w", err)
	}
	return nil
}
