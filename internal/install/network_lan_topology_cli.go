package install

import (
	"context"
	"errors"
	"fmt"
	"os"
	"strings"
	"time"

	"github.com/vanishs/boxweave/internal/state"
)

// NativeLANTopologyActivatePlan is the root-reviewed preimage for a fresh
// topology LAN activate. PlanSHA256 binds project/bridge/uplink identity and
// live exclusive markers; apply rechecks live state before any durable write.
type NativeLANTopologyActivatePlan struct {
	Schema          int      `json:"schema"`
	Project         string   `json:"project"`
	Bridge          string   `json:"bridge"`
	BridgeGroup     string   `json:"bridge_group"`
	Uplink          string   `json:"uplink"`
	UplinkIndex     int      `json:"uplink_index"`
	UplinkGroup     string   `json:"uplink_group"`
	UplinkAddress   string   `json:"uplink_address"`
	OriginalID      string   `json:"original_id"`
	HostSHA256      string   `json:"host_sha256"`
	InventoryDigest string   `json:"inventory_digest"`
	ReviewDigest    string   `json:"review_digest"`
	PlanSHA256      string   `json:"plan_sha256"`
	Ready           bool     `json:"ready"`
	Blockers        []string `json:"blockers,omitempty"`
}

// NativeLANTopologyStatusReport is a redacted operator observation of Ready
// identity and doctor lan_egress (no Host inventory dump).
type NativeLANTopologyStatusReport struct {
	ReadyIdentity   string              `json:"ready_identity"`
	ReadyOK         bool                `json:"ready_ok"`
	ReadyError      string              `json:"ready_error,omitempty"`
	LANEgress       DiagnosticLANEgress `json:"lan_egress"`
	InventorySealed bool                `json:"inventory_sealed,omitempty"`
	PolicyPresent   bool                `json:"policy_present"`
}

func nativeLANTopologyActivatePlanDigest(p NativeLANTopologyActivatePlan) string {
	type wire struct {
		Schema          int
		Project         string
		Bridge          string
		BridgeGroup     string
		Uplink          string
		UplinkIndex     int
		UplinkGroup     string
		UplinkAddress   string
		OriginalID      string
		HostSHA256      string
		InventoryDigest string
		ReviewDigest    string
	}
	return nativePrepareStateDigest("native-lan-topology-activate-plan-v1", wire{
		Schema: p.Schema, Project: p.Project, Bridge: p.Bridge, BridgeGroup: p.BridgeGroup,
		Uplink: p.Uplink, UplinkIndex: p.UplinkIndex, UplinkGroup: p.UplinkGroup,
		UplinkAddress: p.UplinkAddress, OriginalID: p.OriginalID, HostSHA256: p.HostSHA256,
		InventoryDigest: p.InventoryDigest, ReviewDigest: p.ReviewDigest,
	})
}

func nativeLANTopologyActivateFinalize(p *NativeLANTopologyActivatePlan) {
	p.PlanSHA256 = nativeLANTopologyActivatePlanDigest(*p)
}

// NativeLANTopologyStatus observes Ready + durable policy presence for operators.
func NativeLANTopologyStatus(ctx context.Context) (NativeLANTopologyStatusReport, error) {
	if os.Geteuid() != 0 {
		return NativeLANTopologyStatusReport{}, errors.New("LAN topology status requires local root")
	}
	out := NativeLANTopologyStatusReport{LANEgress: ObserveDiagnosticLANEgress(ctx)}
	if p, err := nativeLANInstalledPolicyLoadAt(nativeLANRouteGuardRootJournalDir, 0); err == nil {
		out.PolicyPresent = true
		out.InventorySealed = p.InventorySealed
	} else if !errors.Is(err, os.ErrNotExist) {
		return out, err
	}
	id, _, _, err := nativeLANLifecycleReady(ctx)
	if err != nil {
		out.ReadyOK = false
		out.ReadyError = err.Error()
		return out, nil
	}
	out.ReadyOK = true
	out.ReadyIdentity = string(id)
	return out, nil
}

// NativeLANTopologyActivatePlanLive builds a reviewable activate plan from the
// live Host. Ambiguous/missing uplink or missing exclusive groups refuse Ready.
func NativeLANTopologyActivatePlanLive(ctx context.Context, project, bridge, uplink, originalID string) (NativeLANTopologyActivatePlan, error) {
	var zero NativeLANTopologyActivatePlan
	if os.Geteuid() != 0 {
		return zero, errors.New("LAN topology activate plan requires local root")
	}
	if !state.SafeDiagnosticProject(project) || !strings.HasPrefix(project, "user-") {
		return zero, errors.New("LAN topology activate requires production-shaped user-* project")
	}
	if !safePrereqName.MatchString(bridge) || !nativeLANNFTIfName.MatchString(uplink) {
		return zero, errors.New("LAN topology activate untrusted bridge or uplink name")
	}
	if !scopedLifecycleID.MatchString(originalID) {
		return zero, errors.New("LAN topology activate original_id must be 32 lowercase hex")
	}
	if _, err := nativeLANInstalledPolicyLoadAt(nativeLANRouteGuardRootJournalDir, 0); err == nil {
		return zero, errors.New("LAN topology activate refused: installed policy already present (use migrate)")
	} else if !errors.Is(err, os.ErrNotExist) {
		return zero, err
	}
	if residualErr := nativeLANResidualActivationEvidenceAt(nativeLANRouteGuardRootJournalDir); residualErr != nil {
		return zero, residualErr
	}
	anyLAN, err := nativeLANRouteGuardAnyLANTableLive(ctx)
	if err != nil {
		return zero, err
	}
	if err := nativeLANTopologyMigratePartialObserved(false, anyLAN); err != nil {
		return zero, err
	}
	hostID, err := migrationHostDigest()
	if err != nil {
		return zero, err
	}
	host, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		return zero, err
	}
	work, err := nativeLANWorkloadSnapshot(ctx, NativePrepareTarget{Project: project, Network: bridge})
	if err != nil {
		return zero, err
	}
	return nativeLANTopologyActivatePlanFrom(host, work, hostID, project, bridge, uplink, originalID)
}

func nativeLANTopologyActivatePlanFrom(host nativeLANHostInventory, work nativeLANWorkloadInventory,
	hostID, project, bridge, uplink, originalID string) (NativeLANTopologyActivatePlan, error) {
	var zero NativeLANTopologyActivatePlan
	p := NativeLANTopologyActivatePlan{
		Schema: 1, Project: project, Bridge: bridge, Uplink: uplink, OriginalID: originalID, HostSHA256: hostID,
	}
	var blockers []string
	var reviewed []nativeLANLink
	var owner nativeLANLink
	for _, link := range host.Links {
		if link.Name == uplink {
			reviewed = append(reviewed, link)
		}
		if link.Name == bridge {
			owner = link
		}
	}
	if len(reviewed) != 1 {
		blockers = append(blockers, fmt.Sprintf("uplink %q missing or ambiguous", uplink))
	} else {
		p.UplinkIndex = reviewed[0].Index
		p.UplinkGroup = reviewed[0].Group
		p.UplinkAddress = reviewed[0].Address
		if g, err := nativeLANGroup(reviewed[0].Group); err != nil || g == 0 {
			blockers = append(blockers, fmt.Sprintf("uplink %q missing exclusive group marker", uplink))
		}
	}
	if owner.Index == 0 {
		blockers = append(blockers, fmt.Sprintf("bridge %q missing", bridge))
	} else {
		p.BridgeGroup = owner.Group
		if g, err := nativeLANGroup(owner.Group); err != nil || g == 0 {
			blockers = append(blockers, fmt.Sprintf("bridge %q missing exclusive group marker", bridge))
		}
	}
	target := NativePrepareTarget{Project: project, Network: bridge}
	if owned := nativeLANMigrateOwnedNICs(target, work); len(owned) > 0 {
		blockers = append(blockers,
			fmt.Sprintf("%d owned Box(es) present; use native-lan-topology-migrate-plan (activate is empty-install only)", len(owned)))
	}
	if len(blockers) > 0 {
		p.Ready = false
		p.Blockers = blockers
		nativeLANTopologyActivateFinalize(&p)
		return p, nil
	}
	// Exclusive group uniqueness across the Host (same check activate uses).
	topGroups := nativeLANReconciled{Owner: owner, Uplinks: reviewed}
	if _, err := nativeLANGuardGroups(topGroups, host); err != nil {
		p.Ready = false
		p.Blockers = []string{err.Error()}
		nativeLANTopologyActivateFinalize(&p)
		return p, nil
	}
	uplinks, err := nativeLANInstalledUplinksFromLinks(reviewed)
	if err != nil {
		return zero, err
	}
	resolved, err := nativeLANResolveReviewedUplinks(host, uplinks)
	if err != nil {
		return zero, err
	}
	top, err := nativeLANReconcile(target, work, host, resolved)
	if err != nil {
		p.Ready = false
		p.Blockers = []string{err.Error()}
		nativeLANTopologyActivateFinalize(&p)
		return p, nil
	}
	inv := nativeLANInventoryForPolicy(work, top)
	p.ReviewDigest = nativeLANUplinkReviewDigest(uplinks)
	p.InventoryDigest = nativeLANInventoryDigest(inv)
	// Plan binds live inventory + uplink review digests. Apply rechecks both
	// at the write boundary; fence/guard compile happens only under activate.
	p.Ready = true
	nativeLANTopologyActivateFinalize(&p)
	return p, nil
}

// NativeLANTopologyApplyResult is the redacted receipt after activate/migrate.
type NativeLANTopologyApplyResult struct {
	Identity        string `json:"identity"`
	Project         string `json:"project"`
	Bridge          string `json:"bridge"`
	Table           string `json:"table"`
	InventoryDigest string `json:"inventory_digest"`
	InventorySealed bool   `json:"inventory_sealed"`
	GuardSHA256     string `json:"guard_sha256"`
	ReviewDigest    string `json:"review_digest"`
}

func nativeLANTopologyApplyResult(p nativeLANInstalledPolicy) NativeLANTopologyApplyResult {
	return NativeLANTopologyApplyResult{
		Identity: string(p.Identity), Project: p.Project, Bridge: p.Bridge, Table: p.Table,
		InventoryDigest: p.InventoryDigest, InventorySealed: p.InventorySealed,
		GuardSHA256: p.GuardSHA256, ReviewDigest: p.ReviewDigest,
	}
}

// NativeLANTopologyActivateApply installs topology after exact plan recheck.
func NativeLANTopologyActivateApply(ctx context.Context, project, bridge, uplink, originalID, wantPlanSHA string, approved bool) (NativeLANTopologyApplyResult, error) {
	var zero NativeLANTopologyApplyResult
	if os.Geteuid() != 0 {
		return zero, errors.New("LAN topology activate requires local root")
	}
	if !approved {
		return zero, errors.New("LAN topology activate requires -approve-local")
	}
	if wantPlanSHA == "" || !nativePeerGuardSHA256Valid(wantPlanSHA) {
		return zero, errors.New("LAN topology activate requires exact -lan-topology-plan-sha256")
	}
	ctx, cancel := context.WithTimeout(ctx, 2*time.Minute)
	defer cancel()
	plan, err := NativeLANTopologyActivatePlanLive(ctx, project, bridge, uplink, originalID)
	if err != nil {
		return zero, err
	}
	if !plan.Ready {
		return zero, fmt.Errorf("LAN topology activate plan not ready: %s", strings.Join(plan.Blockers, "; "))
	}
	if plan.PlanSHA256 != wantPlanSHA {
		return zero, errors.New("LAN topology activate plan digest drifted from reviewed sha256")
	}
	hostID, err := migrationHostDigest()
	if err != nil {
		return zero, err
	}
	if hostID != plan.HostSHA256 {
		return zero, errors.New("LAN topology activate refused: host identity drifted before write")
	}
	host, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		return zero, err
	}
	work, err := nativeLANWorkloadSnapshot(ctx, NativePrepareTarget{Project: project, Network: bridge})
	if err != nil {
		return zero, err
	}
	fresh, err := nativeLANTopologyActivatePlanFrom(host, work, hostID, project, bridge, uplink, originalID)
	if err != nil {
		return zero, err
	}
	if !fresh.Ready || fresh.PlanSHA256 != wantPlanSHA || fresh.InventoryDigest != plan.InventoryDigest {
		return zero, errors.New("LAN topology activate refused: live inventory/plan drifted before write (nft/ACL/files unchanged)")
	}
	var reviewed []nativeLANLink
	for _, link := range host.Links {
		if link.Name == uplink {
			reviewed = append(reviewed, link)
		}
	}
	if len(reviewed) != 1 {
		return zero, fmt.Errorf("LAN topology activate uplink %q missing or ambiguous at apply", uplink)
	}
	if owned := nativeLANMigrateOwnedNICs(NativePrepareTarget{Project: project, Network: bridge}, work); len(owned) > 0 {
		return zero, errors.New("LAN topology activate refused: owned Boxes present; use migrate")
	}
	policy, err := nativeLANTopologyActivate(ctx, NativePrepareTarget{Project: project, Network: bridge}, reviewed, originalID)
	if err != nil {
		return zero, err
	}
	if policy.InventoryDigest != plan.InventoryDigest {
		return zero, errors.New("LAN topology activate poststate inventory digest drifted from reviewed plan")
	}
	return nativeLANTopologyApplyResult(policy), nil
}

// NativeLANTopologyMigratePlanReport is the operator-visible migrate plan.
type NativeLANTopologyMigratePlanReport struct {
	Schema          int      `json:"schema"`
	Transition      string   `json:"transition"`
	Project         string   `json:"project"`
	Bridge          string   `json:"bridge"`
	InventoryDigest string   `json:"inventory_digest"`
	ReviewDigest    string   `json:"review_digest"`
	PlanSHA256      string   `json:"plan_sha256"`
	Ready           bool     `json:"ready"`
	Blockers        []string `json:"blockers,omitempty"`
	BoxCount        int      `json:"box_count"`
}

func nativeLANTopologyMigratePlanReport(p nativeLANTopologyMigratePlan) NativeLANTopologyMigratePlanReport {
	return NativeLANTopologyMigratePlanReport{
		Schema: p.Schema, Transition: p.Transition, Project: p.Project, Bridge: p.Bridge,
		InventoryDigest: p.InventoryDigest, ReviewDigest: p.ReviewDigest, PlanSHA256: p.PlanSHA256,
		Ready: p.Ready, Blockers: p.Blockers, BoxCount: len(p.Boxes),
	}
}

// NativeLANTopologyMigratePlanLive builds a reviewed forward migrate plan for
// legacy→topology when no installed policy is present yet.
func NativeLANTopologyMigratePlanLive(ctx context.Context, project, bridge, uplink string) (NativeLANTopologyMigratePlanReport, error) {
	var zero NativeLANTopologyMigratePlanReport
	plan, err := nativeLANTopologyMigratePlanLiveCLI(ctx, project, bridge, uplink)
	if err != nil {
		return zero, err
	}
	return nativeLANTopologyMigratePlanReport(plan), nil
}

func nativeLANTopologyMigratePlanLiveCLI(ctx context.Context, project, bridge, uplink string) (nativeLANTopologyMigratePlan, error) {
	var zero nativeLANTopologyMigratePlan
	if os.Geteuid() != 0 {
		return zero, errors.New("LAN topology migrate plan requires local root")
	}
	if !state.SafeDiagnosticProject(project) || !strings.HasPrefix(project, "user-") {
		return zero, errors.New("LAN topology migrate requires production-shaped user-* project")
	}
	if !safePrereqName.MatchString(bridge) || !nativeLANNFTIfName.MatchString(uplink) {
		return zero, errors.New("LAN topology migrate untrusted bridge or uplink name")
	}
	host, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		return zero, err
	}
	var reviewed []nativeLANLink
	for _, link := range host.Links {
		if link.Name == uplink {
			reviewed = append(reviewed, link)
		}
	}
	if len(reviewed) != 1 {
		return zero, fmt.Errorf("LAN topology migrate uplink %q missing or ambiguous", uplink)
	}
	if g, err := nativeLANGroup(reviewed[0].Group); err != nil || g == 0 {
		return zero, fmt.Errorf("LAN topology migrate uplink %q missing exclusive group marker", uplink)
	}
	if residualErr := nativeLANResidualActivationEvidenceAt(nativeLANRouteGuardRootJournalDir); residualErr != nil {
		return zero, residualErr
	}
	active, revoked, err := nativeLANMigratePeerPolicy(ctx, project, bridge)
	if err != nil {
		return zero, fmt.Errorf("LAN topology migrate Peer policy read failed: %w", err)
	}
	return nativeLANTopologyMigratePlanLive(ctx, NativePrepareTarget{Project: project, Network: bridge}, reviewed, active, revoked)
}

// NativeLANTopologyMigrateApplyLive applies a reviewed forward migrate plan.
func NativeLANTopologyMigrateApplyLive(ctx context.Context, project, bridge, uplink, originalID, wantPlanSHA string, approved bool) (NativeLANTopologyApplyResult, error) {
	var zero NativeLANTopologyApplyResult
	if os.Geteuid() != 0 {
		return zero, errors.New("LAN topology migrate requires local root")
	}
	if !approved {
		return zero, errors.New("LAN topology migrate requires -approve-local")
	}
	if wantPlanSHA == "" || !nativePeerGuardSHA256Valid(wantPlanSHA) {
		return zero, errors.New("LAN topology migrate requires exact -lan-topology-plan-sha256")
	}
	if !scopedLifecycleID.MatchString(originalID) {
		return zero, errors.New("LAN topology migrate original_id must be 32 lowercase hex")
	}
	ctx, cancel := context.WithTimeout(ctx, 3*time.Minute)
	defer cancel()
	plan, err := nativeLANTopologyMigratePlanLiveCLI(ctx, project, bridge, uplink)
	if err != nil {
		return zero, err
	}
	if !plan.Ready {
		return zero, fmt.Errorf("LAN topology migrate plan not ready: %s", strings.Join(plan.Blockers, "; "))
	}
	if plan.PlanSHA256 != wantPlanSHA {
		return zero, errors.New("LAN topology migrate plan digest drifted from reviewed sha256")
	}
	host, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		return zero, err
	}
	var reviewed []nativeLANLink
	for _, link := range host.Links {
		if link.Name == uplink {
			reviewed = append(reviewed, link)
		}
	}
	if len(reviewed) != 1 {
		return zero, fmt.Errorf("LAN topology migrate uplink %q missing or ambiguous at apply", uplink)
	}
	if residualErr := nativeLANResidualActivationEvidenceAt(nativeLANRouteGuardRootJournalDir); residualErr != nil {
		return zero, residualErr
	}
	active, revoked, err := nativeLANMigratePeerPolicy(ctx, project, bridge)
	if err != nil {
		return zero, fmt.Errorf("LAN topology migrate Peer policy read failed: %w", err)
	}
	policy, err := nativeLANTopologyMigrateApply(ctx, plan, reviewed, originalID, active, revoked)
	if err != nil {
		return zero, err
	}
	return nativeLANTopologyApplyResult(policy), nil
}
