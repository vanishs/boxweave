package install

import (
	"github.com/lxc/incus/v7/shared/api"
	"testing"
)

func TestLANManagedBridge(t *testing.T) {
	b := lanTestBoundary()
	nw := api.Network{Name: b.Owner.Name, Project: "default", Managed: true, Type: "bridge", Status: "Created"}
	nw.Config = api.ConfigMap{"ipv4.address": b.Gateway4.String(), "ipv6.address": b.Gateway6.String()}
	if !b.matchesBridge(&nw) {
		t.Fatal("valid bridge refused")
	}
	for _, key := range []string{"bridge.external_interfaces", "ipv4.routes", "ipv6.routes", "ipv4.routes.external", "ipv6.routes.external"} {
		nw.Config[key] = "unexpected"
		if b.matchesBridge(&nw) {
			t.Fatal("adopted", key)
		}
		delete(nw.Config, key)
	}
	nw.Project = b.Project
	if b.matchesBridge(&nw) {
		t.Fatal("wrong network namespace accepted")
	}
}

func TestLANOwnedNICs(t *testing.T) {
	b := lanTestBoundary()
	instance := func(name, ip4, ip6 string) api.Instance {
		var i api.Instance
		i.Name = name
		i.Project = b.Project
		i.Type = "container"
		i.Config = api.ConfigMap{"volatile.uuid": "uuid-" + name}
		i.ExpandedDevices = api.DevicesMap{"eth0": {"type": "nic", "network": b.Owner.Name, "ipv4.address": ip4, "ipv6.address": ip6}}
		return i
	}
	a := instance("a", "10.83.0.2", "fd83::2")
	other := func() api.Instance { return instance("b", "10.83.0.3", "fd83::3") }
	if names, e := b.ownedNames([]api.Instance{a, other()}); e != nil || len(names) != 2 {
		t.Fatalf("valid pair refused: %v", e)
	}
	for _, change := range []func(*api.Instance){
		func(i *api.Instance) { i.Project = "unrelated" },
		func(i *api.Instance) { i.Config["volatile.uuid"] = a.Config["volatile.uuid"] },
		func(i *api.Instance) { i.ExpandedDevices["eth1"] = api.ConfigMap{"type": "nic"} },
		func(i *api.Instance) { i.ExpandedDevices["eth0"]["ipv4.address"] = "10.83.0.2" },
		func(i *api.Instance) { i.ExpandedDevices["eth0"]["ipv6.address"] = "fd84::3" },
		func(i *api.Instance) { i.ExpandedDevices["eth0"]["ipv6.address"] = "fd83::1" },
		func(i *api.Instance) { i.ExpandedDevices["eth0"]["ipv6.routes.external"] = "fd94::/64" },
		func(i *api.Instance) { i.ExpandedDevices["eth0"]["parent"] = "foreign" },
	} {
		i := other()
		change(&i)
		if _, err := b.ownedNames([]api.Instance{a, i}); err == nil {
			t.Fatalf("accepted ambiguous NIC %v", i.ExpandedDevices)
		}
	}
}
