package install

import (
	"reflect"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestHistoricalPreparationPolicyExactOnly(t *testing.T) {
	before := api.ProjectPut{Description: "original", Config: api.ConfigMap{"restricted": "true", "features.networks": "false", "restricted.networks.access": "incusbr-1001"}}
	current := nativePrepareProject(before)
	released := projectWithCapabilities(before, scopedProjectCapabilitiesV120())
	middle := projectWithCapabilities(before, scopedProjectCapabilitiesV120())
	middle.Config["restricted.devices.gpu"] = "block"
	old := projectWithCapabilities(before, scopedProjectCapabilitiesV120())
	old.Config["restricted.devices.gpu"] = "block"
	delete(old.Config, "restricted.snapshots")
	delete(old.Config, "restricted.backups")
	stages := []api.ProjectPut{old, middle, released, compressionOnlyProjectPreparationPolicy().prepare(before), current}
	for i, recorded := range stages {
		p := scopedRetirementPreimage{BeforeProject: before, AfterProject: recorded}
		for j, actual := range stages {
			want := i < len(stages)-1 && j >= i
			if got := historicalPreparationPolicy(p, actual); got != want {
				t.Errorf("original stage %d, live stage %d: got %v, want %v", i, j, got, want)
			}
		}
	}
	p := scopedRetirementPreimage{BeforeProject: before, AfterProject: old}
	// L0 regression: the pre-RC18 record is untouched, while the RC21
	// live Project has already enabled both snapshots and backups.
	if !historicalPreparationPolicy(p, middle) {
		t.Fatal("previously migrated backup/snapshot policy refused")
	}
	for _, edit := range []func(*api.ProjectPut){
		func(v *api.ProjectPut) { v.Config["restricted.devices.pci"] = "allow" },
		func(v *api.ProjectPut) { delete(v.Config, "restricted.snapshots") },
		func(v *api.ProjectPut) { delete(v.Config, "restricted.backups") },
		func(v *api.ProjectPut) { v.Config["restricted.devices.gpu"] = "invalid" },
		func(v *api.ProjectPut) { v.Config["restricted.networks.access"] = "foreign" },
		func(v *api.ProjectPut) { v.Description = "changed" },
	} {
		drift := nativePrepareProject(before)
		drift.Config["restricted.devices.gpu"] = "block"
		edit(&drift)
		if historicalPreparationPolicy(p, drift) {
			t.Fatal("unrelated or partial drift accepted")
		}
		bad := scopedRetirementPreimage{BeforeProject: before, AfterProject: drift}
		if historicalPreparationPolicy(bad, current) {
			t.Fatal("invalid original accepted")
		}
	}
	if !reflect.DeepEqual(stages, recordedProjectPolicyStages(before)) || len(before.Config) != 3 {
		t.Fatal("original or stages mutated")
	}
}

// Keep an independent literal witness for the released v1.2.0 policy.
// Later defaults must not enter the historical stage through a shared map.
func TestV120HistoricalPolicyPreservesOptionalSettings(t *testing.T) {
	before := api.ProjectPut{Description: "original", Config: api.ConfigMap{
		"restricted": "true", "features.networks": "false", "restricted.networks.access": "incusbr-1001",
		"restricted.containers.interception": "block", "backups.compression_algorithm": "gzip",
		"images.compression_algorithm": "xz", "images.remote_cache_expiry": "17", "images.auto_update_cached": "false",
	}}
	want := api.ProjectPut{Description: "original", Config: api.ConfigMap{
		"restricted": "true", "features.networks": "false", "restricted.networks.access": "incusbr-1001",
		"restricted.containers.interception": "block", "backups.compression_algorithm": "gzip",
		"images.compression_algorithm": "xz", "images.remote_cache_expiry": "17", "images.auto_update_cached": "false",
		"restricted.containers.nesting": "allow", "restricted.devices.proxy": "allow",
		"restricted.snapshots": "allow", "restricted.backups": "allow",
		"restricted.devices.disk": "managed", "restricted.devices.gpu": "allow",
	}}
	stages := recordedProjectPolicyStages(before)
	if len(stages) < 3 || !reflect.DeepEqual(stages[2], want) || !forwardRecordedProjectValid(before, want) {
		t.Fatal("released Project policy changed", stages)
	}
	prepared := nativePrepareProject(before)
	for _, key := range []string{"restricted.containers.interception", "backups.compression_algorithm", "images.compression_algorithm", "images.remote_cache_expiry", "images.auto_update_cached"} {
		if prepared.Config[key] != before.Config[key] {
			t.Fatalf("operator setting overwritten: %s", key)
		}
	}
	if len(before.Config) != 8 || !reflect.DeepEqual(prepared, nativePrepareProject(prepared)) {
		t.Fatal("original mutated or preparation is not idempotent")
	}
	_, drift, unsafe := projectPolicySettings(prepared.Config, "incusbr-1001")
	if drift || unsafe {
		t.Fatal("performance preference misclassified as required capability drift")
	}
	bad := projectWithCapabilities(before, scopedProjectCapabilitiesV120())
	bad.Config["images.remote_cache_expiry"] = "31"
	if forwardRecordedProjectValid(before, bad) {
		t.Fatal("unrecorded Project preimage accepted")
	}
}
