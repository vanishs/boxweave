package native

import (
	"context"
	"fmt"
	"maps"
	"strings"

	"github.com/lxc/incus/v7/shared/api"
)

// CheckPowerDeviceGrants runs before the broader root LAN audit. The
// dispatch path independently checks fresh grants and source identities.
func (r Reader) CheckPowerDeviceGrants(ctx context.Context, b BoxState) error {
	if len(b.DeviceInventory) == 0 {
		return nil
	}
	c, i, _, err := r.confinedExactBox(ctx, b.Name, b.UUID)
	if err != nil {
		return errDeviceObservation
	}
	inv, ok := deviceInventory(i)
	if !ok || !maps.EqualFunc(inv, b.DeviceInventory, maps.Equal[map[string]string, map[string]string]) {
		return errDeviceObservation
	}
	p, _, err := c.GetProject(r.Project)
	if err != nil || p == nil || p.Name != r.Project {
		return errDeviceObservation
	}
	for _, d := range inv {
		if !granted(p.Config, i.ExpandedDevices["eth0"]["network"], d) {
			return errDeviceGrant
		}
	}
	return nil
}

// MissingRequiredHotplug recognizes the Incus device-start failure only
// for a plain stopped container with unchanged, USB-only passthrough.
func MissingRequiredHotplug(op *api.Operation, id string, before, after BoxState) bool {
	if !safeName.MatchString(before.Name) || before.UUID == "" || before.UUID != after.UUID ||
		before.Project != after.Project || before.Name != after.Name ||
		!nativeTaskWithStatus(op, id, before.Project, "Starting instance", "instances", "/1.0/instances/"+before.Name, api.Failure) {
		return false
	}
	for _, b := range []BoxState{before, after} {
		if b.Type != "container" || b.NativeState != "Stopped" || b.HasProxy ||
			b.Stateful == nil || *b.Stateful || b.Ephemeral == nil || *b.Ephemeral ||
			b.GPUConfigState != "NONE" || len(b.DeviceInventory) != 1 {
			return false
		}
	}
	for name, d := range before.DeviceInventory {
		if d["type"] != "unix-hotplug" || d["required"] != "true" || !maps.Equal(d, after.DeviceInventory[name]) {
			return false
		}
		msg := fmt.Sprintf("Failed to start device %q: Required Unix Hotplug device not found", devicePrefix+name)
		return op.Err == msg || strings.HasSuffix(op.Err, ": "+msg)
	}
	return false
}
