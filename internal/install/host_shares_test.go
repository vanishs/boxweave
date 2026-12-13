package install

import (
	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostshares"
	"reflect"
	"testing"
)

func TestOperatorSharePolicyPreservesPreparationHistory(t *testing.T) {
	before := api.ProjectPut{Config: api.ConfigMap{"restricted": "true", "features.networks": "false", "restricted.networks.access": "incusbr-1001", hostshares.DiskPathsKey: "/home/boxweave"}}
	baseline := nativePrepareProject(before)
	actual := hostshares.WithOptIn(baseline, api.ConfigMap{"restricted": "true", hostshares.DiskPolicyKey: "allow", hostshares.DiskPathsKey: hostshares.ViewPrefix})
	if !hostshares.Enabled(actual.Config) || !reflect.DeepEqual(operationalProject(actual), actual) {
		t.Fatal("exact operator grant not recognized")
	}
	if hostshares.Enabled(nativePrepareProject(before).Config) || hostshares.Enabled(baseline.Config) {
		t.Fatal("historical policy changed")
	}
	if _, drift, unsafe := projectPolicySettingsFor(actual.Config, "incusbr-1001", operationalProjectPolicy(actual.Config)); drift || unsafe {
		t.Fatal("approved live policy reported as drift")
	}
	if _, drift, _ := projectPolicySettings(actual.Config, "incusbr-1001"); !drift {
		t.Fatal("ordinary Forward would silently adopt live policy")
	}
}
