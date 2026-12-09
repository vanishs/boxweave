package install

import (
	"reflect"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestProjectPreparationDefaultsReviewMatchesTarget(t *testing.T) {
	// Synthetic policy: exercise the transition mechanism without adopting
	// unvalidated production defaults.
	policy := projectPreparationPolicy{
		capabilities: scopedProjectCapabilitiesV120(),
		defaults: api.ConfigMap{
			"restricted.containers.interception": "allow",
			"images.remote_cache_expiry":         "30",
			"images.auto_update_cached":          "true",
		},
	}
	base := api.ProjectPut{Description: "original", Config: scopedProjectScope("incusbr-1001")}
	base.Config["restricted.containers.interception"] = "block"
	base.Config["images.auto_update_cached"] = "false"
	base.Config["user.unrelated"] = "keep"
	base = projectWithCapabilities(base, scopedProjectCapabilitiesV120())
	before := projectWithCapabilities(base, nil)
	target := policy.prepare(base)
	if !reflect.DeepEqual(base, before) || target.Description != base.Description ||
		target.Config["restricted.containers.interception"] != "block" ||
		target.Config["images.auto_update_cached"] != "false" ||
		target.Config["images.remote_cache_expiry"] != "30" ||
		target.Config["user.unrelated"] != "keep" {
		t.Fatal("preparation changed explicit settings or failed to fill missing default", target)
	}
	settings, drift, unsafe := projectPolicySettingsFor(base.Config, "incusbr-1001", policy)
	if !drift || unsafe {
		t.Fatal("expected reviewed default addition, not unsafe scope drift")
	}
	changes := 0
	for _, setting := range settings {
		if setting.Repairable {
			changes++
			if setting.Key != "images.remote_cache_expiry" || setting.Present || setting.Expected != target.Config[setting.Key] {
				t.Fatal("review and target disagree", setting)
			}
		}
	}
	if changes != 1 {
		t.Fatal("unexpected changes", settings)
	}
	_, drift, unsafe = projectPolicySettingsFor(target.Config, "incusbr-1001", policy)
	if drift || unsafe || !reflect.DeepEqual(target, policy.prepare(target)) {
		t.Fatal("repeat preparation is not a no-op")
	}
	target.Config["restricted.networks.access"] = "foreign"
	settings, drift, unsafe = projectPolicySettingsFor(target.Config, "incusbr-1001", policy)
	if !drift || !unsafe {
		t.Fatal("scope drift not detected")
	}
	for _, setting := range settings {
		if setting.Key == "restricted.networks.access" && setting.Repairable {
			t.Fatal("scope drift became repairable")
		}
	}
}

func TestProjectPreparationVersionedDefaultsExactStage(t *testing.T) {
	original := api.ProjectPut{Description: "original", Config: scopedProjectScope("incusbr-1001")}
	policy := projectPreparationPolicy{
		capabilities: scopedProjectCapabilitiesV120(),
		defaults:     api.ConfigMap{"images.remote_cache_expiry": "30"},
	}
	releasedPolicy := projectPreparationPolicy{capabilities: scopedProjectCapabilitiesV120()}
	released := recordedProjectPolicyStagesFor(original, releasedPolicy)
	stages := recordedProjectPolicyStagesFor(original, policy)
	if len(released) != 3 || len(stages) != 4 || !reflect.DeepEqual(released, stages[:3]) {
		t.Fatal("new defaults changed historical stages", stages)
	}
	next := policy.prepare(original)
	if !reflect.DeepEqual(next, stages[3]) || stages[2].Config["images.remote_cache_expiry"] != "" {
		t.Fatal("current exact stage missing", stages)
	}
	if !reflect.DeepEqual(next, policy.prepare(stages[2])) {
		t.Fatal("fresh preparation and upgrade target differ")
	}
	// An explicit choice, including an explicit empty value, is preserved
	// byte-for-byte. Do not invent a migration stage if no value changes.
	for _, value := range []string{"17", ""} {
		explicit := projectWithCapabilities(original, nil)
		explicit.Config["images.remote_cache_expiry"] = value
		history := recordedProjectPolicyStagesFor(explicit, policy)
		if len(history) != 3 || history[2].Config["images.remote_cache_expiry"] != value {
			t.Fatal("explicit preference was changed", history)
		}
	}
	if !reflect.DeepEqual(released, recordedProjectPolicyStagesFor(original, releasedPolicy)) {
		t.Fatal("history mutated by candidate evaluation")
	}
}
