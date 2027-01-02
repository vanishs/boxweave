package install

import (
	"errors"
	"fmt"
	"maps"
	"reflect"
	"slices"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/native"
)

// Only overlay complete grants on the recorded endpoint. Keep the actual
// Project in both witness hashes and never write the overlay to Incus.
func forwardDeviceProject(base, actual api.ProjectPut, bridge string) error {
	if reflect.DeepEqual(base, actual) {
		return nil
	}
	want := base
	want.Config = maps.Clone(base.Config)
	if want.Config == nil || native.DeviceOptIn(base.Config) {
		return errors.New("UPGRADE_DEVICE_BASELINE_UNVERIFIED")
	}
	for _, kind := range []string{"nic", "unix-char", "unix-block", "unix-hotplug"} {
		mode, ids := "restricted.devices."+kind, "user.boxweave."+kind
		if actual.Config[mode] != "allow" && actual.Config[ids] == "" {
			continue
		}
		if actual.Config[mode] != "allow" || actual.Config[ids] == "" {
			return fmt.Errorf("UPGRADE_DEVICE_GRANT_INCOMPLETE: check %s and %s", mode, ids)
		}
		want.Config[mode], want.Config[ids] = "allow", actual.Config[ids]
		if kind == "nic" {
			want.Config["restricted.networks.access"] = bridge + "," + actual.Config[ids]
		}
	}
	keys := maps.Clone(want.Config)
	maps.Copy(keys, actual.Config)
	for _, key := range slices.Sorted(maps.Keys(keys)) {
		a, exists := actual.Config[key]
		b, expected := want.Config[key]
		if exists != expected || a != b {
			if _, known := base.Config[key]; known || key == "restricted.networks.access" {
				return fmt.Errorf("UPGRADE_SHARES_PROJECT_CHANGED: restore recorded setting %s", key)
			}
			return errors.New("UPGRADE_SHARES_PROJECT_CHANGED: inspect unexpected Project keys")
		}
	}
	if !reflect.DeepEqual(want, actual) {
		return errors.New("UPGRADE_SHARES_PROJECT_CHANGED: inspect Project metadata")
	}
	if !native.DevicePolicy(actual.Config, bridge) {
		return errors.New("UPGRADE_DEVICE_POLICY_INVALID: check device IDs, duplicates, paths and NIC parents")
	}
	return nil
}
