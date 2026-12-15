package install

import (
	"errors"
	"reflect"
	"slices"

	"github.com/lxc/incus/v7/shared/api"
)

// Closed source/target policy definitions for an explicitly compiled future
// pair. No active production pair is added by the baseline rehearsal. These
// helpers cannot admit an installed receipt or supply a runtime config map.
type forwardProjectPolicyPair struct {
	id             string
	source, target projectPreparationPolicy
}

type forwardProjectPolicyChange struct {
	Key                    string
	From, To               string
	FromPresent, ToPresent bool
}

type forwardProjectPolicySeal struct {
	Pair                 string
	SourceSHA, TargetSHA string
	Changes              []forwardProjectPolicyChange
}

// Both endpoint policies are reconstructed independently from the verified
// immutable original. In particular, a default that B introduced when the
// key was absent from the original can be removed on reverse; an explicit
// original value (including empty) is never reconstructed as absent.
func (p forwardProjectPolicyPair) endpoints(original api.ProjectPut, bridge string) (api.ProjectPut, api.ProjectPut, *forwardProjectPolicySeal, error) {
	var zero api.ProjectPut
	if p.id == "" || !safePrereqName.MatchString(bridge) || !scopedProjectScopeMatches(original.Config, bridge) {
		return zero, zero, nil, errors.New("UPGRADE_PROJECT_POLICY_ORIGINAL_UNVERIFIED")
	}
	src, dst := p.source.prepare(original), p.target.prepare(original)
	if !scopedProjectScopeMatches(src.Config, bridge) || !scopedProjectScopeMatches(dst.Config, bridge) {
		return zero, zero, nil, errors.New("UPGRADE_PROJECT_SCOPE_CHANGED")
	}
	keys := map[string]bool{}
	for k := range src.Config {
		keys[k] = true
	}
	for k := range dst.Config {
		keys[k] = true
	}
	ordered := make([]string, 0, len(keys))
	for k := range keys {
		ordered = append(ordered, k)
	}
	slices.Sort(ordered)
	seal := &forwardProjectPolicySeal{Pair: p.id, SourceSHA: forwardProjectSHA(src), TargetSHA: forwardProjectSHA(dst)}
	for _, k := range ordered {
		a, aOK := src.Config[k]
		b, bOK := dst.Config[k]
		if aOK == bOK && a == b {
			continue
		}
		// Only a key explicitly declared by one of the two definitions
		// can differ. Scope is never mutable in this Project-only pair.
		_, sc := p.source.capabilities[k]
		_, sd := p.source.defaults[k]
		_, tc := p.target.capabilities[k]
		_, td := p.target.defaults[k]
		if _, scope := scopedProjectScope(bridge)[k]; scope || !(sc || sd || tc || td) {
			return zero, zero, nil, errors.New("UPGRADE_PROJECT_POLICY_CHANGE_UNVERIFIED")
		}
		seal.Changes = append(seal.Changes, forwardProjectPolicyChange{k, a, b, aOK, bOK})
	}
	if len(seal.Changes) == 0 {
		return src, dst, nil, nil
	}
	return src, dst, seal, nil
}

func (p forwardProjectPolicyPair) plan(original, actual api.ProjectPut, bridge string) (*forwardProjectPolicySeal, error) {
	src, _, seal, err := p.endpoints(original, bridge)
	if err != nil {
		return nil, err
	}
	if !reflect.DeepEqual(src, actual) {
		return nil, errors.New("UPGRADE_PROJECT_SOURCE_CHANGED")
	}
	return seal, nil
}

func (p forwardProjectPolicyPair) endpoint(original, actual api.ProjectPut, bridge, required string, seal *forwardProjectPolicySeal) (api.ProjectPut, bool, error) {
	var zero api.ProjectPut
	if required != "source" && required != "target" && required != "either" {
		return zero, false, errors.New("UPGRADE_PROJECT_PHASE_UNVERIFIED")
	}
	src, dst, want, err := p.endpoints(original, bridge)
	if err != nil || want == nil || seal == nil || !reflect.DeepEqual(seal, want) {
		return zero, false, errors.New("UPGRADE_PROJECT_POLICY_SEAL_UNVERIFIED")
	}
	if reflect.DeepEqual(actual, src) && required != "target" {
		return dst, true, nil
	}
	if reflect.DeepEqual(actual, dst) && required != "source" {
		return dst, false, nil
	}
	return zero, false, errors.New("UPGRADE_PROJECT_ENDPOINT_UNVERIFIED")
}
