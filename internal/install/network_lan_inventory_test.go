package install

import (
	"net/netip"
	"reflect"
	"slices"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func nativeLANInventoryFixture() (NativePrepareTarget, []api.Project, []api.Network, []api.Instance) {
	target := NativePrepareTarget{Project: "user-1001", Network: "incusbr-1001"}
	projects := []api.Project{
		{Name: "default", ProjectPut: api.ProjectPut{Config: api.ConfigMap{"features.networks": "true"}}},
		{Name: "user-1001", ProjectPut: api.ProjectPut{Config: api.ConfigMap{"features.networks": "false"}}},
		{Name: "other", ProjectPut: api.ProjectPut{Config: api.ConfigMap{"features.networks": "true"}}},
	}
	networks := []api.Network{
		{Name: target.Network, Project: "default", Type: "bridge", Managed: true, Status: "Created", NetworkPut: api.NetworkPut{Config: api.ConfigMap{"ipv4.address": "10.83.0.1/24", "ipv6.address": "fd83::1/64"}}},
		{Name: "foreign", Project: "other", Type: "bridge", Managed: true, Status: "Created", NetworkPut: api.NetworkPut{Config: api.ConfigMap{"ipv4.address": "11.22.33.1/24", "ipv6.address": "2001:4860:1::1/64"}}},
		{Name: "lan0", Type: "physical", Managed: false},
	}
	instances := []api.Instance{
		{Name: "owner", Project: "user-1001", Status: "Stopped", InstancePut: api.InstancePut{Config: api.ConfigMap{"volatile.uuid": "owner-id"}}, ExpandedDevices: api.DevicesMap{"eth0": {"type": "nic", "network": target.Network}}},
		{Name: "foreign", Project: "other", Status: "Stopped", InstancePut: api.InstancePut{Config: api.ConfigMap{"volatile.uuid": "foreign-id"}}, ExpandedDevices: api.DevicesMap{"eth0": {"type": "nic", "network": "foreign", "ipv4.address": "11.22.33.7"}}},
	}
	return target, projects, networks, instances
}

func TestNativeLANWorkloadInventory(t *testing.T) {
	target, projects, networks, instances := nativeLANInventoryFixture()
	got, err := nativeLANWorkloadFromInventory(target, projects, networks, instances)
	if err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(got.Foreign, []netip.Prefix{netip.MustParsePrefix("11.22.33.0/24"), netip.MustParsePrefix("2001:4860:1::/64")}) {
		t.Fatalf("global-addressed foreign network missing: %+v", got.Foreign)
	}
	if len(got.Own) != 2 || len(got.NICs) != 2 || len(got.Networks) != 2 {
		t.Fatalf("incomplete inventory: %+v", got)
	}
	slices.Reverse(projects)
	slices.Reverse(networks)
	slices.Reverse(instances)
	reordered, err := nativeLANWorkloadFromInventory(target, projects, networks, instances)
	if err != nil || !reflect.DeepEqual(reordered, got) {
		t.Fatalf("input order changed inventory: %+v %v", reordered, err)
	}
}

func TestNativeLANWorkloadInventoryRefusesUnknown(t *testing.T) {
	tests := []struct {
		name   string
		change func([]api.Project, []api.Network, []api.Instance)
	}{
		{"unknown project feature", func(p []api.Project, n []api.Network, i []api.Instance) { delete(p[2].Config, "features.networks") }},
		{"foreign managed OVN", func(p []api.Project, n []api.Network, i []api.Instance) { n[1].Type = "ovn" }},
		{"foreign physical bridge port", func(p []api.Project, n []api.Network, i []api.Instance) {
			n[1].Config["bridge.external_interfaces"] = "lan0"
		}},
		{"foreign unparseable range", func(p []api.Project, n []api.Network, i []api.Instance) { n[1].Config["ipv4.address"] = "auto" }},
		{"foreign overlap", func(p []api.Project, n []api.Network, i []api.Instance) { n[1].Config["ipv4.address"] = "10.83.0.3/24" }},
		{"foreign IPv6 overlap", func(p []api.Project, n []api.Network, i []api.Instance) { n[1].Config["ipv6.address"] = "fd83::5/64" }},
		{"foreign route", func(p []api.Project, n []api.Network, i []api.Instance) {
			n[1].Config["ipv4.routes"] = "192.168.9.0/24"
		}},
		{"foreign NIC unmanaged", func(p []api.Project, n []api.Network, i []api.Instance) {
			i[1].ExpandedDevices["eth0"] = map[string]string{"type": "nic", "nictype": "macvlan", "parent": "lan0"}
		}},
		{"foreign NIC routed", func(p []api.Project, n []api.Network, i []api.Instance) {
			i[1].ExpandedDevices["eth0"]["ipv4.routes"] = "192.168.9.0/24"
		}},
		{"foreign NIC outside bridge", func(p []api.Project, n []api.Network, i []api.Instance) {
			i[1].ExpandedDevices["eth0"]["ipv4.address"] = "192.168.9.230"
		}},
		{"foreign NIC owner bridge", func(p []api.Project, n []api.Network, i []api.Instance) {
			p[2].Config["features.networks"] = "false"
			i[1].ExpandedDevices["eth0"]["network"] = "incusbr-1001"
		}},
		{"uncertain lifecycle", func(p []api.Project, n []api.Network, i []api.Instance) { i[1].Status = "Starting" }},
		{"running port missing", func(p []api.Project, n []api.Network, i []api.Instance) { i[1].Status = "Running" }},
		{"missing expanded devices", func(p []api.Project, n []api.Network, i []api.Instance) { i[1].ExpandedDevices = nil }},
		{"duplicate instance identity", func(p []api.Project, n []api.Network, i []api.Instance) { i[1].Config["volatile.uuid"] = "owner-id" }},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			target, p, n, i := nativeLANInventoryFixture()
			tc.change(p, n, i)
			got, err := nativeLANWorkloadFromInventory(target, p, n, i)
			if err == nil || !reflect.DeepEqual(got, nativeLANWorkloadInventory{}) {
				t.Fatalf("unverified topology accepted: %+v %v", got, err)
			}
		})
	}
}
