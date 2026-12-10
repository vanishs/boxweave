package install

import (
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestHistoricalProjectDefaultsOnly(t *testing.T) {
	const bridge = "incusbr-1001"
	before := api.ProjectPut{Config: scopedProjectScope(bridge)}
	before.Config["images.compression_algorithm"] = "gzip"
	before.Config["restricted.containers.interception"] = "block"
	before.Config["user.keep"] = "value"
	v120 := projectWithCapabilities(before, scopedProjectCapabilitiesV120())
	pre := scopedRetirementPreimage{BeforeProject: before, AfterProject: v120}
	if !historicalProjectDefaultsOnly(pre, v120, bridge) {
		t.Fatal("exact v1.2.0 absent default refused")
	}
	current := nativePrepareProject(v120)
	if historicalProjectDefaultsOnly(pre, current, bridge) {
		t.Fatal("current policy incorrectly needs migration")
	}
	for _, change := range []struct{ key, value string }{
		{"restricted.devices.gpu", "block"},
		{"restricted.networks.access", "other"},
		{"images.compression_algorithm", "zstd"},
		{"user.keep", "changed"},
	} {
		bad := projectWithCapabilities(v120, nil)
		bad.Config[change.key] = change.value
		if historicalProjectDefaultsOnly(pre, bad, bridge) {
			t.Fatal("unreviewed change accepted", change)
		}
	}
}
