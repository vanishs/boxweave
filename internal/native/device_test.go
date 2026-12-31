package native

import (
	"encoding/json"
	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostshares"
	"io"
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
	if err := uplink.checkAdmission(BoxState{DeviceInventory: inv, ManagedBridge: "br0"}, blocked); err != errDeviceConflict {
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

func TestDevicePolicyAllowsScopedIdmap(t *testing.T) {
	base := map[string]string{"restricted": "true", "features.networks": "false", "restricted.networks.access": "br0", "restricted.devices.unix-char": "allow", "user.boxweave.unix-char": "/dev/pts/1", "restricted.idmap.uid": "1001", "restricted.idmap.gid": "990", "restricted.devices.disk": "allow", "restricted.devices.disk.paths": hostshares.ViewPrefix}
	if !DevicePolicy(base, "br0") {
		t.Fatal("confined Project idmap and supported disk policy must remain valid after device opt-in")
	}
}

func TestDevicePolicyRejectsDrift(t *testing.T) {
	base := map[string]string{"restricted": "true", "features.networks": "false", "restricted.networks.access": "br0,eno2", "restricted.devices.nic": "allow", "user.boxweave.nic": "eno2", "restricted.devices.unix-char": "allow", "user.boxweave.unix-char": "/dev/ttyUSB0", "restricted.devices.unix-hotplug": "allow", "user.boxweave.unix-hotplug": "1a86:7523"}
	if !DevicePolicy(base, "br0") {
		t.Fatal("valid combined opt-in")
	}
	for key, value := range map[string]string{"restricted": "false", "restricted.devices.nic": "managed", "user.boxweave.nic": "eno2,eno2", "user.boxweave.unix-hotplug": "1A86:7523", "restricted.devices.unix-char": "block", "user.boxweave.unix-char": "", "restricted.devices.usb": "allow", "restricted.containers.privilege": "allow", "restricted.devices.disk": "allow", "restricted.devices.unix-block": "allow"} {
		c := maps.Clone(base)
		c[key] = value
		if DevicePolicy(c, "br0") {
			t.Fatal(key)
		}
	}
}

func TestDeviceRefusalClasses(t *testing.T) {
	i := deviceFixture()
	d := map[string]string{"type": "unix-char", "source": "/dev/ttyUSB0"}
	p := DeviceChange{Action: "add", Name: "serial", Config: d}
	w := i.InstancePut
	for _, status := range []string{"Running", "Frozen", "Stopped"} {
		i.Status = status
		i.Stateful = status == "Stopped"
		if e := p.apply(i, &w, nil); CapabilityDenialClass(e) != "DEVICE_STOPPED_CONTAINER_REQUIRED" {
			t.Fatal(status, e)
		}
	}
	i.Stateful = false
	if e := p.apply(i, &w, nil); CapabilityDenialClass(e) != "DEVICE_GRANT_DENIED" {
		t.Fatal(e)
	}
	i.Devices["bwdev-serial"] = d
	if e := p.apply(i, &w, nil); e != errDeviceObservation {
		t.Fatal(e)
	}
	i.ExpandedDevices["bwdev-serial"] = d
	if e := p.apply(i, &w, nil); e != errDeviceConflict {
		t.Fatal(e)
	}
	for _, tc := range []struct {
		p    DeviceChange
		want string
	}{
		{DeviceChange{Name: "root", Action: "add", Config: d}, "name"},
		{DeviceChange{Name: "serial", Action: "set", Config: d}, "before"},
		{DeviceChange{Name: "serial", Action: "unset", Before: d, Keys: []string{"source"}}, "keys"},
		{DeviceChange{Name: "serial", Action: "remove", Before: d, Config: map[string]string{}}, "config"},
		{DeviceChange{Name: "serial", Action: "add", Config: map[string]string{"unknown": "true"}}, "config"},
		{DeviceChange{Name: "serial", Action: "remove", Before: d}, ""},
	} {
		if got := tc.p.InvalidField(); got != tc.want {
			t.Fatal(tc, got)
		}
	}
}

func TestFivePhysicalNICsStaySeparate(t *testing.T) {
	i := deviceFixture()
	for _, name := range []string{"p1", "p2", "p3", "p4", "p5"} {
		i.Devices["bwdev-"+name] = map[string]string{"type": "nic", "nictype": "physical", "parent": name, "name": "wan" + name}
	}
	i.ExpandedDevices = maps.Clone(i.Devices)
	for range 20 {
		out, e := ownedPrivateNICEgress(i.Devices, i.ExpandedDevices, true)
		if e != nil || len(out) != 6 || out["eth0"]["security.acls.default.egress.action"] != "allow" {
			t.Fatal(e)
		}
		for name, d := range i.Devices {
			if name != "eth0" && !maps.Equal(d, out[name]) {
				t.Fatal(name)
			}
		}
	}
	delete(i.Devices, "bwdev-p5")
	if _, e := ownedPrivateNICEgress(i.Devices, i.ExpandedDevices, true); e == nil {
		t.Fatal("inherited physical accepted")
	}
}

type deviceProjectFixture struct {
	incus.InstanceServer
	current  *api.Project
	siblings []api.Instance
}

func (f deviceProjectFixture) GetProject(string) (*api.Project, string, error) {
	return f.current, "tag", nil
}
func (f deviceProjectFixture) GetInstances(api.InstanceType) ([]api.Instance, error) {
	return f.siblings, nil
}

func TestDispatchEvidence(t *testing.T) {
	i := deviceFixture()
	i.Name = "box"
	p := &api.Project{Name: "lab"}
	p.Config = api.ConfigMap{"features.networks": "false", "restricted": "true", "restricted.devices.disk": "managed", "restricted.networks.access": "br0", "restricted.devices.unix-char": "allow", "user.boxweave.unix-char": "/dev/null"}
	client := deviceProjectFixture{current: p}
	inv := map[string]map[string]string{"a": {"type": "unix-char", "source": "/dev/null"}}
	ids, e := sourceIDs(inv)
	if e != nil {
		t.Fatal(e)
	}
	verify := func() error { return verifyDeviceDispatch(client, "lab", i, inv, ids) }
	if e := verify(); e != nil {
		t.Fatal(e)
	}
	ids["a"]++
	if e := verify(); e != errDeviceConflict {
		t.Fatal(e)
	}
	ids["a"]--
	delete(p.Config, "user.boxweave.unix-char")
	if e := verify(); e != errDeviceGrant {
		t.Fatal(e)
	}
	inv["a"] = map[string]string{"type": "nic", "nictype": "physical", "name": "wan", "parent": "eno1"}
	other := deviceFixture()
	other.Name = "sibling"
	other.ExpandedDevices["foreign"] = inv["a"]
	client.siblings = []api.Instance{*other}
	if e := verify(); e != errDeviceConflict {
		t.Fatal(e)
	}
}

func TestDeviceWriteOutcome(t *testing.T) {
	if e := deviceWriteError(api.StatusErrorf(412, "stale")); CapabilityDenialClass(e) != "DEVICE_CONFLICT" {
		t.Fatal(e)
	}
	if e := deviceWriteError(io.ErrUnexpectedEOF); e != io.ErrUnexpectedEOF || CapabilityDenialClass(e) != "" {
		t.Fatal(e)
	}
}
