package install

import (
	"reflect"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestProjectCompressionDefaultsAndHistory(t *testing.T) {
	for _, tc := range []struct {
		name, backup, image string
		explicit            bool
	}{
		{name: "absent", backup: "zstd", image: "zstd"},
		{name: "explicit-gzip", backup: "gzip", image: "gzip", explicit: true},
		{name: "explicit-other", backup: "xz", image: "none", explicit: true},
		{name: "explicit-empty", explicit: true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			before := api.ProjectPut{Description: "original", Config: scopedProjectScope("incusbr-1001")}
			before.Config["user.unrelated"] = "keep"
			before.Config["restricted.containers.interception"] = "block"
			if tc.explicit {
				before.Config["backups.compression_algorithm"] = tc.backup
				before.Config["images.compression_algorithm"] = tc.image
			}
			original := projectWithCapabilities(before, nil)
			released := projectWithCapabilities(before, scopedProjectCapabilitiesV120())
			next := nativePrepareProject(before)
			if !reflect.DeepEqual(original, before) || next.Description != before.Description ||
				next.Config["backups.compression_algorithm"] != tc.backup ||
				next.Config["images.compression_algorithm"] != tc.image ||
				next.Config["user.unrelated"] != "keep" || next.Config["restricted.containers.interception"] != "block" {
				t.Fatal("unexpected default preparation", next)
			}
			if !reflect.DeepEqual(next, nativePrepareProject(released)) || !reflect.DeepEqual(next, nativePrepareProject(next)) {
				t.Fatal("fresh, reviewed transition and repeat disagree")
			}
			stages := recordedProjectPolicyStages(before)
			if !reflect.DeepEqual(stages[2], released) || !reflect.DeepEqual(stages[len(stages)-1], next) {
				t.Fatal("historical stage changed", stages)
			}
			wantStages := 4
			if tc.explicit {
				wantStages = 3
			}
			if len(stages) != wantStages || !forwardRecordedProjectValid(before, released) || !forwardRecordedProjectValid(before, next) {
				t.Fatal("incorrect historical compatibility", stages)
			}
			if got := historicalPreparationPolicy(scopedRetirementPreimage{BeforeProject: before, AfterProject: released}, released); got == tc.explicit {
				t.Fatal("incorrect reviewed historical transition", got)
			}
			_, drift, unsafe := projectPolicySettings(next.Config, "incusbr-1001")
			if drift || unsafe {
				t.Fatal("prepared configuration not a no-op")
			}
			if !tc.explicit {
				partial := projectWithCapabilities(released, nil)
				partial.Config["backups.compression_algorithm"] = "zstd"
				if forwardRecordedProjectValid(before, partial) {
					t.Fatal("partial default migration accepted as a historical stage")
				}
				settings, drift, unsafe := projectPolicySettings(released.Config, "incusbr-1001")
				changes := 0
				for _, setting := range settings {
					if setting.Repairable {
						changes++
						if setting.Present || setting.Expected != "zstd" ||
							(setting.Key != "backups.compression_algorithm" && setting.Key != "images.compression_algorithm") {
							t.Fatal("unexpected reviewed default change", setting)
						}
					}
				}
				if !drift || unsafe || changes != 2 {
					t.Fatal("default transition did not remain exact and reviewed", settings)
				}
			}
		})
	}
}
