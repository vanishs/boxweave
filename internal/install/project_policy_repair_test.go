package install

import (
	"reflect"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestPR211ProjectPolicySharedAndMinimal(t *testing.T) {
	base := api.ProjectPut{Description: "unchanged", Config: scopedProjectScope("incusbr-1001")}
	base.Config["user.unrelated"] = "keep"
	for k, v := range scopedProjectCapabilities() {
		base.Config[k] = v
	}
	delete(base.Config, "restricted.snapshots")
	delete(base.Config, "restricted.backups")
	settings, drift, unsafe := projectPolicySettings(base.Config, "incusbr-1001")
	if !drift || unsafe || len(settings) != 9 {
		t.Fatal(settings, drift, unsafe)
	}
	count := 0
	for _, s := range settings {
		if s.Repairable {
			count++
			if s.Present || s.Expected != "allow" {
				t.Fatal(s)
			}
		}
	}
	if count != 2 {
		t.Fatal(count)
	}
	after := nativePrepareProject(base)
	if after.Description != base.Description || after.Config["user.unrelated"] != "keep" || base.Config["restricted.snapshots"] != "" {
		t.Fatal(after)
	}
	_, drift, unsafe = projectPolicySettings(after.Config, "incusbr-1001")
	if drift || unsafe || !reflect.DeepEqual(after, nativePrepareProject(after)) {
		t.Fatal(after)
	}
	after.Config["restricted.networks.access"] = "foreign-bridge"
	_, drift, unsafe = projectPolicySettings(after.Config, "incusbr-1001")
	if !drift || !unsafe {
		t.Fatal("scope drift not distinguished")
	}
}
