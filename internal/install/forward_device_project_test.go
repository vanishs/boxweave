package install

import (
	"maps"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/native"
)

func TestForwardDeviceProject(t *testing.T) {
	base := api.ProjectPut{Config: api.ConfigMap{
		"restricted": "true", "features.networks": "false", "restricted.networks.access": "br0",
	}}
	live := base
	live.Config = maps.Clone(base.Config)
	for kind, ids := range map[string]string{
		"nic": "bwtest0", "unix-char": "/dev/null,/dev/zero",
		"unix-block": "/dev/loop6", "unix-hotplug": "1a86:7523",
	} {
		live.Config["restricted.devices."+kind] = "allow"
		live.Config["user.boxweave."+kind] = ids
	}
	live.Config["restricted.networks.access"] = "br0,bwtest0"
	if err := forwardDeviceProject(base, live, "br0"); err != nil {
		t.Fatal(err)
	}
	if len(base.Config) != 3 || base.Config["restricted.networks.access"] != "br0" {
		t.Fatal("recorded baseline mutated")
	}
	for key, value := range map[string]string{
		"restricted.devices.unix-char": "block", "user.boxweave.unix-block": "",
		"user.boxweave.unix-hotplug": "invalid", "restricted.networks.access": "br0,bwtest0,extra",
		"restricted.devices.disk.paths": "/", "user.unrelated": "changed",
	} {
		bad := live
		bad.Config = maps.Clone(live.Config)
		bad.Config[key] = value
		if forwardDeviceProject(base, bad, "br0") == nil {
			t.Errorf("accepted drift in %s", key)
		}
	}
	i := new(api.Instance)
	i.Devices = api.DevicesMap{"bwdev-usb": {
		"type": "unix-hotplug", "vendorid": "1a86", "productid": "7523", "required": "true",
	}}
	i.ExpandedDevices = maps.Clone(i.Devices)
	if !native.UpgradeGrantsMatch(i, live.Config, "br0") {
		t.Fatal("valid device rejected")
	}
	live.Config["user.boxweave.unix-hotplug"] = "058f:6387"
	if native.UpgradeGrantsMatch(i, live.Config, "br0") {
		t.Fatal("revoked USB grant accepted")
	}
	live.Config["user.boxweave.unix-hotplug"] = "1a86:7523"
	delete(i.ExpandedDevices, "bwdev-usb")
	if native.UpgradeGrantsMatch(i, live.Config, "br0") {
		t.Fatal("missing expanded assignment accepted")
	}
}

func TestForwardDeviceDigestBindsBothWitnesses(t *testing.T) {
	r := ForwardUpgradeReview{DeviceProjectSHA: "project", DeviceStructureSHA: "devices"}
	digest := forwardReviewDigest(r)
	r.DeviceProjectSHA = "changed"
	if forwardReviewDigest(r) == digest {
		t.Fatal("project drift not bound")
	}
	r.DeviceProjectSHA, r.DeviceStructureSHA = "project", "changed"
	if forwardReviewDigest(r) == digest {
		t.Fatal("assignment drift not bound")
	}
}
