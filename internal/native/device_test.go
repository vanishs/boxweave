package native

import (
	"encoding/json"
	"github.com/lxc/incus/v7/shared/api"
	"maps"
	"testing"
)

func deviceFixture() *api.Instance {
	i := &api.Instance{Type: "container", Status: "Stopped"}
	i.Devices = api.DevicesMap{"eth0": {"type": "nic", "name": "eth0", "network": "br0", "security.acls": "a", "security.acls.default.ingress.action": "reject", "security.ipv4_filtering": "true", "security.ipv6_filtering": "true", "security.mac_filtering": "true"}}
	i.ExpandedDevices = maps.Clone(i.Devices)
	return i
}
func TestDeviceRoundTrip(t *testing.T) {
	for _, d := range []map[string]string{
		{"type": "unix-char", "source": "/dev/ttyUSB0"},
		{"type": "unix-block", "source": "/dev/disk/by-id/lab"},
		{"type": "unix-hotplug", "vendorid": "1a86", "productid": "7523"},
		{"type": "nic", "parent": "eno2", "name": "wan", "nictype": "physical"},
	} {
		t.Run(d["type"], func(t *testing.T) {
			i := deviceFixture()
			c := map[string]string{"restricted": "true", "restricted.devices." + d["type"]: "allow", "restricted.networks.access": "br0,eno2"}
			p := DeviceChange{Action: "add", Name: "ext", Config: d}
			w := i.InstancePut
			if p.apply(i, &w, c) == nil {
				t.Fatal("missing grant")
			}
			c["user.boxweave."+d["type"]] = deviceIdentity(d)
			run := func() {
				t.Helper()
				if err := p.apply(i, &w, c); err != nil {
					t.Fatal(err)
				}
				raw, _ := json.Marshal(InstanceChanges{Device: &p})
				var intent InstanceChanges
				if json.Unmarshal(raw, &intent) != nil {
					t.Fatal("intent")
				}
				i.Devices = w.Devices
				i.ExpandedDevices = maps.Clone(w.Devices)
				b := observedBoxState("project", "box", "uuid", i)
				if !InstanceChangesMatch(intent, b) || !nicPrivate(i.ExpandedDevices) {
					t.Fatal("postcondition")
				}
				b.DeviceInventory = nil
				if InstanceChangesMatch(intent, b) {
					t.Fatal("unverified observation")
				}
			}
			run()
			if p.apply(i, &w, c) == nil {
				t.Fatal("duplicate")
			}
			key := "mode"
			value := "0660"
			if d["type"] == "nic" {
				key = "name"
				value = "wan2"
				out, e := ownedPrivateNICEgress(i.Devices, i.ExpandedDevices, true)
				if e != nil || !maps.Equal(out["bwdev-ext"], d) || out["eth0"]["security.acls.default.egress.action"] != "allow" {
					t.Fatal("egress")
				}
			}
			p = DeviceChange{Action: "set", Name: "ext", Before: d, Config: map[string]string{key: value}}
			run()
			if p.apply(i, &w, c) == nil {
				t.Fatal("stale update")
			}
			if key == "mode" {
				p = DeviceChange{Action: "unset", Name: "ext", Before: i.Devices["bwdev-ext"], Keys: []string{key}}
				run()
			}
			p = DeviceChange{Action: "remove", Name: "ext", Before: i.Devices["bwdev-ext"]}
			delete(c, "user.boxweave."+d["type"])
			run()
		})
	}
}
func TestDeviceRestrictions(t *testing.T) {
	for _, d := range []map[string]string{
		{"type": "unix-char", "source": "/dev/../etc"},
		{"type": "unix-block", "source": "/dev/sda", "major": "1"},
		{"type": "unix-hotplug", "vendorid": "0000"},
		{"type": "nic", "nictype": "physical", "name": "eth0", "parent": "eno1"},
		{"type": "nic", "nictype": "physical", "name": "wan", "parent": "eno1", "network": "br0"},
		{"type": "nic", "nictype": "bridged", "name": "wan", "parent": "eno1"},
		{"type": "proxy"}, {"type": "disk"}, {"type": "pci"},
	} {
		if deviceIdentity(d) != "" {
			t.Fatal(d)
		}
	}
	c := map[string]string{"restricted.devices.nic": "allow", "restricted.networks.access": "br0,eno2", "user.boxweave.nic": "eno1"}
	if ProjectNICPolicy(c, "br0") {
		t.Fatal("grant mismatch")
	}
	i := deviceFixture()
	i.ExpandedDevices["bwdev-wan"] = map[string]string{"type": "nic", "name": "wan", "parent": "eno1", "nictype": "physical"}
	if _, ok := deviceInventory(i); ok || nicProfilePrivate(i.ExpandedDevices) {
		t.Fatal("inherited")
	}
}

func TestDeviceAdmissionRefusesDuplicateNameAndManagementParent(t *testing.T) {
	inv := map[string]map[string]string{
		"wan0": {"type": "nic", "nictype": "physical", "parent": "eno2", "name": "wan"},
	}
	blocked := map[string]bool{"eth0": true, "br0": true, "eno0": true}
	dup := DeviceChange{Action: "add", Name: "wan1", Config: map[string]string{"type": "nic", "nictype": "physical", "parent": "eno3", "name": "wan"}}
	if err := dup.checkAdmission(BoxState{DeviceInventory: inv, ManagedBridge: "br0"}, blocked); err != ErrInvalidDevice {
		t.Fatalf("duplicate guest name: %v", err)
	}
	uplink := DeviceChange{Action: "add", Name: "wan1", Config: map[string]string{"type": "nic", "nictype": "physical", "parent": "eth0", "name": "wan1"}}
	if err := uplink.checkAdmission(BoxState{DeviceInventory: inv, ManagedBridge: "br0"}, blocked); err != ErrInvalidDevice {
		t.Fatalf("management parent: %v", err)
	}
	ok := DeviceChange{Action: "add", Name: "wan1", Config: map[string]string{"type": "nic", "nictype": "physical", "parent": "eno3", "name": "wan1"}}
	if err := ok.checkAdmission(BoxState{DeviceInventory: inv, ManagedBridge: "br0"}, blocked); err != nil {
		t.Fatal(err)
	}
	if err := dup.checkAdmission(BoxState{}, blocked); err != ErrUnverified {
		t.Fatalf("unverified inventory: %v", err)
	}
}

func TestUnixCharUserNSBlocked(t *testing.T) {
	if unixCharUserNSBlocked(map[string]string{"type": "unix-char", "source": "/dev/pts/1"}) {
		t.Fatal("plain unix-char blocked")
	}
	if !unixCharUserNSBlocked(map[string]string{"type": "unix-char", "source": "/dev/pts/1", "mode": "0660"}) {
		t.Fatal("mode allowed")
	}
	if unixCharUserNSBlocked(map[string]string{"type": "unix-block", "source": "/dev/loop0", "mode": "0660"}) {
		t.Fatal("unix-block product change")
	}
}
