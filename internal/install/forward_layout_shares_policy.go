package install

import (
	"errors"
	"maps"
	"reflect"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostshares"
)

// ForwardLayoutSharesDefault binds the exact immutable schema-1 preparation
// and the only allowed policy endpoints. It is a narrow part of a reviewed
// v1.6.0 layout transition, not a standalone administrator enable operation.
// No arbitrary configuration map or Host path can enter the review.
type ForwardLayoutSharesDefault struct {
	Contract       string `json:"contract"`
	OriginalSHA256 string `json:"original_sha256"`
	SourceSHA256   string `json:"source_sha256"`
	TargetSHA256   string `json:"target_sha256"`
}

func (e *ForwardLayoutSharesDefault) valid() bool {
	return e != nil && e.Contract == freshSharesDefaultContract &&
		validRetirementReviewSHA(e.OriginalSHA256) &&
		validRetirementReviewSHA(e.SourceSHA256) &&
		validRetirementReviewSHA(e.TargetSHA256) &&
		e.SourceSHA256 != e.TargetSHA256
}

// Derive both full writable endpoints from the verified immutable
// preparation. Only the fixed disk policy and prefix may differ. The
// original is not updated, and no current config drift is adopted.
func layoutSharesDefaultEndpoints(pre scopedRetirementPreimage) (api.ProjectPut, api.ProjectPut, error) {
	var zero api.ProjectPut
	if pre.Schema != 1 || !scopedHistoricalPreimageValid(pre, pre.Origin) {
		return zero, zero, errors.New("UPGRADE_SHARES_HISTORICAL_PREIMAGE_UNVERIFIED")
	}
	source := nativePrepareProject(pre.BeforeProject)
	if source.Config[hostshares.DiskPolicyKey] != "managed" ||
		!scopedProjectScopeMatches(source.Config, pre.Origin.Bridge) {
		return zero, zero, errors.New("UPGRADE_SHARES_SOURCE_POLICY_UNVERIFIED")
	}
	target := source
	target.Config = maps.Clone(source.Config)
	target.Config[hostshares.DiskPolicyKey] = "allow"
	target.Config[hostshares.DiskPathsKey] = hostshares.ViewPrefix
	if !hostshares.Enabled(target.Config) ||
		!reflect.DeepEqual(target, freshSharesProject(pre.BeforeProject)) {
		return zero, zero, errors.New("UPGRADE_SHARES_TARGET_POLICY_UNVERIFIED")
	}
	return source, target, nil
}

func planLayoutSharesDefault(pre scopedRetirementPreimage, actual api.ProjectPut) (*ForwardLayoutSharesDefault, error) {
	source, target, err := layoutSharesDefaultEndpoints(pre)
	if err != nil {
		return nil, err
	}
	if !reflect.DeepEqual(actual, source) {
		return nil, errors.New("UPGRADE_SHARES_HISTORICAL_SOURCE_CHANGED")
	}
	e := &ForwardLayoutSharesDefault{
		Contract:       freshSharesDefaultContract,
		OriginalSHA256: nativePrepareStateDigest("layout-shares-original-v1", pre),
		SourceSHA256:   forwardProjectSHA(source),
		TargetSHA256:   forwardProjectSHA(target),
	}
	if !e.valid() {
		return nil, errors.New("UPGRADE_SHARES_TRANSITION_INVALID")
	}
	return e, nil
}

// Classification never dispatches. Source is allowed only before or during
// the durable migration; target is allowed during or after it. Intermediate
// or unrelated configuration is neither endpoint even if Shares is enabled.
func (e *ForwardLayoutSharesDefault) endpoint(pre scopedRetirementPreimage, actual api.ProjectPut, required string) (api.ProjectPut, bool, error) {
	var zero api.ProjectPut
	if !e.valid() || (required != "source" && required != "either" && required != "target") {
		return zero, false, errors.New("UPGRADE_SHARES_TRANSITION_INVALID")
	}
	source, target, err := layoutSharesDefaultEndpoints(pre)
	if err != nil {
		return zero, false, err
	}
	want, err := planLayoutSharesDefault(pre, source)
	if err != nil || !reflect.DeepEqual(e, want) {
		return zero, false, errors.New("UPGRADE_SHARES_REVIEW_CHANGED")
	}
	switch {
	case reflect.DeepEqual(actual, source) && required != "target":
		return target, true, nil
	case reflect.DeepEqual(actual, target) && required != "source":
		return target, false, nil
	default:
		return zero, false, errors.New("UPGRADE_SHARES_ENDPOINT_UNVERIFIED")
	}
}
