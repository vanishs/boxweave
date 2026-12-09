package install

import (
	"reflect"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestProjectInterceptionDefaultAndExactHistory(t *testing.T) {
	const key = "restricted.containers.interception"
	for _, tc := range []struct {
		name, value string
		present     bool
	}{
		{name: "absent"},
		{name: "explicit-block", value: "block", present: true},
		{name: "explicit-allow", value: "allow", present: true},
		{name: "explicit-full", value: "full", present: true},
		{name: "explicit-empty", present: true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			before := api.ProjectPut{Description: "original", Config: scopedProjectScope("incusbr-1001")}
			before.Config["user.unrelated"] = "keep"
			if tc.present {
				before.Config[key] = tc.value
			}
			saved := projectWithCapabilities(before, nil)
			v120 := projectWithCapabilities(before, scopedProjectCapabilitiesV120())
			p3 := projectWithCapabilities(v120, api.ConfigMap{
				"backups.compression_algorithm": "zstd",
				"images.compression_algorithm":  "zstd",
			})
			want := projectWithCapabilities(p3, nil)
			if !tc.present {
				want.Config[key] = "allow"
			}
			got := nativePrepareProject(before)
			if !reflect.DeepEqual(got, want) || !reflect.DeepEqual(before, saved) ||
				!reflect.DeepEqual(got, nativePrepareProject(got)) ||
				!reflect.DeepEqual(got, nativePrepareProject(p3)) {
				t.Fatal("unexpected preparation or mutation", got)
			}
			stages := recordedProjectPolicyStages(before)
			count := 5
			if tc.present {
				count = 4
			}
			if len(stages) != count || !reflect.DeepEqual(stages[2], v120) ||
				!reflect.DeepEqual(stages[3], p3) ||
				!reflect.DeepEqual(stages[len(stages)-1], want) ||
				!forwardRecordedProjectValid(before, p3) {
				t.Fatal("exact historical policy changed", stages)
			}
			settings, drift, unsafe := projectPolicySettings(p3.Config, "incusbr-1001")
			changes := 0
			for _, s := range settings {
				if s.Repairable {
					changes++
					if s.Key != key || s.Present || s.Expected != "allow" {
						t.Fatal("unexpected repair", s)
					}
				}
			}
			wantChanges := 1
			if tc.present {
				wantChanges = 0
			}
			if changes != wantChanges || drift != !tc.present || unsafe {
				t.Fatal("wrong repair classification", settings)
			}
			if historicalPreparationPolicy(scopedRetirementPreimage{BeforeProject: before, AfterProject: p3}, p3) != !tc.present {
				t.Fatal("historical preparation eligibility mismatch")
			}
			if !tc.present {
				partial := projectWithCapabilities(v120, api.ConfigMap{key: "allow"})
				if forwardRecordedProjectValid(before, partial) {
					t.Fatal("unrecorded partial stage accepted")
				}
			}
		})
	}
}
