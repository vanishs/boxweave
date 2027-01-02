package install

import (
	"context"
	"errors"
	"fmt"
	"reflect"

	"github.com/lxc/incus/v7/shared/api"
)

// A narrow E3c transition: the target owns SET and absent-only DEFAULT
// fields. Everything else stays exactly as observed. Bind both full
// writable endpoint digests, not the release number or a caller map.
type ForwardProjectEvolution struct {
	SourceSHA string                 `json:"source_sha256"`
	TargetSHA string                 `json:"target_sha256"`
	Changes   []ProjectPolicySetting `json:"changes"`
}

func forwardProjectSHA(p api.ProjectPut) string {
	return nativePrepareStateDigest("forward-project-evolution-v1", p)
}

func (e *ForwardProjectEvolution) valid() bool {
	if e == nil {
		return true
	}
	if !validRetirementReviewSHA(e.SourceSHA) || !validRetirementReviewSHA(e.TargetSHA) || e.SourceSHA == e.TargetSHA || len(e.Changes) == 0 {
		return false
	}
	policy := currentProjectPreparationPolicy()
	prev := ""
	for _, c := range e.Changes {
		if c.Key <= prev || !c.Repairable || c.Actual == c.Expected {
			return false
		}
		prev = c.Key
		if v, ok := policy.capabilities[c.Key]; ok {
			if c.Expected != v || !c.Present && c.Actual != "" {
				return false
			}
		} else if v, ok := policy.defaults[c.Key]; !ok || c.Expected != v || c.Present || c.Actual != "" {
			return false
		}
	}
	return true
}

func planForwardProjectEvolution(pre scopedRetirementPreimage, actual api.ProjectPut, bridge string) (*ForwardProjectEvolution, error) {
	if pre.defaultShares() {
		// Fresh default Shares must not be silently converted to the historical
		// managed-only preparation policy. This is an unchanged-policy route.
		if !scopedProjectScopeMatches(actual.Config, bridge) || !reflect.DeepEqual(actual, pre.installedProject()) {
			return nil, errors.New("UPGRADE_SHARES_PROJECT_CHANGED")
		}
		return nil, nil
	}
	settings, drift, unsafe := projectPolicySettings(actual.Config, bridge)
	if unsafe {
		return nil, errors.New("UPGRADE_PROJECT_SCOPE_CHANGED")
	}
	if !drift {
		return nil, nil
	}
	// Keep the original installation identity and existing recognized
	// prepared-source oracle. No new version-pair cases or arbitrary drift
	// adoption. The transform itself is always from the actual Project.
	if !historicalPreparationPolicy(pre, actual) {
		return nil, errors.New("UPGRADE_PROJECT_SOURCE_UNVERIFIED")
	}
	target := nativePrepareProject(actual)
	if !reflect.DeepEqual(target, nativePrepareProject(pre.BeforeProject)) {
		return nil, errors.New("UPGRADE_PROJECT_TARGET_UNVERIFIED")
	}
	e := &ForwardProjectEvolution{SourceSHA: forwardProjectSHA(actual), TargetSHA: forwardProjectSHA(target)}
	for _, c := range settings {
		if c.Repairable {
			e.Changes = append(e.Changes, c)
		}
	}
	if !e.valid() {
		return nil, errors.New("UPGRADE_PROJECT_EVOLUTION_INVALID")
	}
	return e, nil
}

// Return the exact target and whether the source remains. An unreviewed
// intermediate is never treated as an acknowledgement of UpdateProject.
func (e *ForwardProjectEvolution) endpoint(pre scopedRetirementPreimage, actual api.ProjectPut, bridge, required string) (api.ProjectPut, bool, error) {
	var zero api.ProjectPut
	if !e.valid() || e == nil || !scopedProjectScopeMatches(actual.Config, bridge) {
		return zero, false, errors.New("UPGRADE_PROJECT_EVOLUTION_INVALID")
	}
	switch forwardProjectSHA(actual) {
	case e.SourceSHA:
		next, err := planForwardProjectEvolution(pre, actual, bridge)
		if required == "target" || err != nil || !reflect.DeepEqual(e, next) {
			return zero, false, errors.New("UPGRADE_PROJECT_SOURCE_CHANGED")
		}
		return nativePrepareProject(actual), true, nil
	case e.TargetSHA:
		if required == "source" || !reflect.DeepEqual(actual, nativePrepareProject(actual)) || !reflect.DeepEqual(actual, nativePrepareProject(pre.BeforeProject)) {
			return zero, false, errors.New("UPGRADE_PROJECT_TARGET_CHANGED")
		}
		return actual, false, nil
	default:
		return zero, false, errors.New("UPGRADE_PROJECT_ENDPOINT_UNVERIFIED")
	}
}

func forwardProjectRequired(phase string) string {
	switch phase {
	case "DRAINING", "SEALED":
		return "source"
	case "MIGRATING":
		return "either"
	default:
		return "target"
	}
}

// The native daemon validates the complete target Project, including its
// compression executables. Check the distribution prerequisite before
// fencing a live controller, and again before the exact native PUT. This
// does not install packages or claim to replicate all Incus validation.
func verifyForwardProjectCompression(target api.ProjectPut, observe func(string, uint32) string) error {
	for _, key := range []string{"backups.compression_algorithm", "images.compression_algorithm"} {
		if target.Config[key] == "zstd" {
			switch observe("/usr/bin/zstd", 0) {
			case "PRESENT":
				return nil
			case "MISSING":
				return errors.New("UPGRADE_PROJECT_ZSTD_MISSING: install the distribution zstd package, then review or resume the original")
			default:
				return errors.New("UPGRADE_PROJECT_ZSTD_UNVERIFIED: verify the distribution zstd executable before maintenance")
			}
		}
	}
	return nil
}

// Only collect this candidate after the normal installed identity/operation
// review. Full scoped native observation below independently verifies it.
func reviewForwardProjectEvolution(ctx context.Context, p Plan) (*ForwardProjectEvolution, error) {
	return reviewForwardProjectPolicy(ctx, p, nil)
}

func reviewForwardProjectPolicy(ctx context.Context, p Plan, review *ForwardUpgradeReview) (*ForwardProjectEvolution, error) {
	if diagnosticUnitState(diagnosticSystemd(ctx, "incus.service", "LoadState", "ActiveState")) != "ACTIVE" {
		return nil, errors.New("UPGRADE_NATIVE_OR_GUARD_INACTIVE")
	}
	r, _, err := nativePeerFreshVerifiedPlan()
	if err != nil || r.Project != p.Project || nativePeerFreshQuarantineReceipt(r) != nil {
		return nil, errors.New("UPGRADE_NATIVE_ROOT_SCOPE_UNVERIFIED")
	}
	pre, err := scopedForwardPreimageRead(r)
	if err != nil {
		return nil, err
	}
	c, err := prepareClient(ctx)
	if err != nil {
		return nil, err
	}
	pr, tag, err := c.UseProject(p.Project).GetProject(p.Project)
	if err != nil || pr == nil || pr.Name != p.Project || tag == "" {
		return nil, errors.New("UPGRADE_PROJECT_SOURCE_UNVERIFIED")
	}
	if review != nil && review.Transition == "FORWARD" && review.LANMigration == nil && len(review.SchemaRoute) == 0 &&
		pre.defaultShares() && !reflect.DeepEqual(pr.Writable(), pre.installedProject()) {
		if err := forwardDeviceProject(pre.installedProject(), pr.Writable(), r.Bridge); err != nil {
			return nil, err
		}
		review.DeviceProjectSHA = forwardProjectSHA(pr.Writable())
		return nil, nil
	}
	evolution, err := planForwardProjectEvolution(pre, pr.Writable(), r.Bridge)
	if err != nil || evolution == nil {
		return evolution, err
	}
	if err = verifyForwardProjectCompression(nativePrepareProject(pr.Writable()), diagnosticExecutableState); err != nil {
		return evolution, err
	}
	return evolution, nil
}

// Called only by the existing root coordinator while its durable MIGRATING
// receipt, exclusive request/lifetime locks and cold ledger proof hold.
func applyForwardProjectEvolution(ctx context.Context, p Plan, r ForwardUpgradeReceipt) error {
	e := r.Review.ProjectEvolution
	if e == nil {
		return nil
	}
	if r.Phase != "MIGRATING" {
		return errors.New("UPGRADE_PROJECT_PHASE_UNVERIFIED")
	}
	if err := validateForwardReceipt(r); err != nil {
		return err
	}
	if err := scopedRetirementInactive(ctx, serviceName, scopedLifecycleUnitName); err != nil {
		return err
	}
	origin, _, err := nativePeerFreshVerifiedPlan()
	if err != nil || origin.Project != p.Project || nativePeerFreshQuarantineReceipt(origin) != nil {
		return errors.New("UPGRADE_NATIVE_ROOT_SCOPE_UNVERIFIED")
	}
	pre, err := scopedForwardPreimageRead(origin)
	if err != nil {
		return err
	}
	c, err := prepareClient(ctx)
	if err != nil {
		return err
	}
	// The actual writer is shared by the private adjacent-policy rehearsal.
	// Installed authorization, locks, and route validation remain above.
	return reconcileForwardProjectPut(c.UseProject(p.Project), p.Project,
		func(actual api.ProjectPut) (api.ProjectPut, bool, error) {
			return e.endpoint(pre, actual, origin.Bridge, "either")
		}, diagnosticExecutableState)
}

// This private SDK boundary performs only GET, operation inventory, and
// an ETag-bound PUT of the exact reviewed Project. Never an arbitrary
// controller/native resource mutation endpoint.
type forwardProjectPutClient interface {
	GetProject(string) (*api.Project, string, error)
	UpdateProject(string, api.ProjectPut, string) error
	GetOperations() ([]api.Operation, error)
}

func reconcileForwardProjectPut(own forwardProjectPutClient, project string,
	endpoint func(api.ProjectPut) (api.ProjectPut, bool, error),
	observe func(string, uint32) string) error {
	pr, tag, err := own.GetProject(project)
	if err != nil || pr == nil || pr.Name != project || tag == "" {
		return errors.New("UPGRADE_PROJECT_SOURCE_UNVERIFIED")
	}
	target, source, err := endpoint(pr.Writable())
	if err != nil {
		return err
	}
	if source {
		if err := verifyForwardProjectCompression(target, observe); err != nil {
			return err
		}
		ops, err := own.GetOperations()
		if err != nil {
			return err
		}
		if err := forwardOperationInventoryError(ops); err != nil {
			return err
		}
		// Reuse the exact ETag-bound Incus API. No destructive operation or
		// arbitrary policy patch. On lost acknowledgement, keep MIGRATING.
		if err := own.UpdateProject(project, target, tag); err != nil {
			for _, code := range []int{400, 403, 404, 409, 412, 500, 503} {
				if api.StatusErrorCheck(err, code) {
					return fmt.Errorf("UPGRADE_PROJECT_EFFECT_UNCERTAIN: native HTTP %d; inspect original upgrade status and resume", code)
				}
			}
			return errors.New("UPGRADE_PROJECT_EFFECT_UNCERTAIN: inspect original upgrade status and resume")
		}
	}
	var targetTag string
	for n := 0; n < 2; n++ {
		after, tag, err := own.GetProject(project)
		if err != nil || after == nil || after.Name != project || tag == "" ||
			(n != 0 && tag != targetTag) || !reflect.DeepEqual(after.Writable(), target) {
			return errors.New("UPGRADE_PROJECT_POSTSTATE_UNVERIFIED")
		}
		targetTag = tag
	}
	return nil
}
