package native

import (
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestMissingRequiredHotplugEvidence(t *testing.T) {
	no := false
	d := map[string]string{"type": "unix-hotplug", "required": "true", "vendorid": "1a86", "productid": "7523"}
	b := BoxState{Name: "usb-test", UUID: "owned", Project: "lab", NativeState: "Stopped", Type: "container",
		Stateful: &no, Ephemeral: &no, GPUConfigState: "NONE", DeviceInventory: map[string]map[string]string{"usb": d}}
	op := api.Operation{ID: "task", Class: api.OperationClassTask, Description: "Starting instance", StatusCode: api.Failure,
		Resources: map[string][]string{"instances": {"/1.0/instances/usb-test?project=lab"}},
		Err:       "Failed to start device \"bwdev-usb\": Required Unix Hotplug device not found"}
	if !MissingRequiredHotplug(&op, "task", b, b) {
		t.Fatal("exact missing device failure was not recognized")
	}
	for _, mutate := range []func(*BoxState){
		func(x *BoxState) { x.UUID = "foreign" },
		func(x *BoxState) { x.NativeState = "Running" },
		func(x *BoxState) { x.DeviceInventory = nil },
		func(x *BoxState) { x.Stateful = nil },
		func(x *BoxState) { x.HasProxy = true },
	} {
		after := b
		mutate(&after)
		if MissingRequiredHotplug(&op, "task", b, after) {
			t.Fatal("accepted uncertain poststate")
		}
	}
	for _, mutate := range []func(*api.Operation){
		func(x *api.Operation) { x.ID = "other" },
		func(x *api.Operation) { x.StatusCode = api.Success },
		func(x *api.Operation) { x.Resources = nil },
		func(x *api.Operation) { x.Err = "unrelated failure" },
	} {
		other := op
		mutate(&other)
		if MissingRequiredHotplug(&other, "task", b, b) {
			t.Fatal("accepted unrelated receipt")
		}
	}
	d["required"] = "false"
	if MissingRequiredHotplug(&op, "task", b, b) {
		t.Fatal("optional device")
	}
}

func TestRevokedPowerGrant(t *testing.T) {
	d := map[string]string{"type": "unix-char", "source": "/dev/null"}
	c := map[string]string{"restricted": "true", "restricted.devices.unix-char": "allow", "user.boxweave.unix-char": "/dev/null"}
	if !granted(c, "br0", d) {
		t.Fatal("expected grant")
	}
	delete(c, "user.boxweave.unix-char")
	if granted(c, "br0", d) || CapabilityDenialClass(errDeviceGrant) != "DEVICE_GRANT_DENIED" {
		t.Fatal("revoked source")
	}
}
