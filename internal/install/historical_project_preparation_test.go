package install

import (
	"reflect"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestHistoricalPreparationPolicyExactOnly(t *testing.T) {
	before := api.ProjectPut{Description: "original", Config: api.ConfigMap{"restricted": "true", "features.networks": "false", "restricted.networks.access": "incusbr-1001"}}
	current := nativePrepareProject(before)
	middle := nativePrepareProject(before)
	middle.Config["restricted.devices.gpu"] = "block"
	old := nativePrepareProject(before)
	old.Config["restricted.devices.gpu"] = "block"
	delete(old.Config, "restricted.snapshots")
	delete(old.Config, "restricted.backups")
	stages := []api.ProjectPut{old, middle, current}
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
