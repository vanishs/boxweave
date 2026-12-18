package install

import (
	"context"
	"net/netip"
	"os"
	"path/filepath"
	"slices"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestNativeLANOwnedBridgeFromNetwork(t *testing.T) {
	target := NativePrepareTarget{Project: "user-1001", Network: "incusbr-1001"}
	nw := api.Network{
		Name: target.Network, Project: "default", Type: "bridge", Managed: true, Status: "Created",
		NetworkPut: api.NetworkPut{Config: api.ConfigMap{
			"ipv4.address": "10.83.0.1/24",
			"ipv6.address": "fd83::1/64",
		}},
	}
	got, err := nativeLANOwnedBridgeFromNetwork(target, nw)
	if err != nil {
		t.Fatal(err)
	}
	want := []netip.Prefix{netip.MustParsePrefix("10.83.0.0/24"), netip.MustParsePrefix("fd83::/64")}
	if !slices.Equal(got.Prefixes, want) {
		t.Fatalf("owned prefixes: got %+v want %+v", got.Prefixes, want)
	}
}

func TestNativeLANOwnedBridgeFromNetworkRefuses(t *testing.T) {
	target := NativePrepareTarget{Project: "user-1001", Network: "incusbr-1001"}
	base := api.Network{
		Name: target.Network, Project: "default", Type: "bridge", Managed: true, Status: "Created",
		NetworkPut: api.NetworkPut{Config: api.ConfigMap{
			"ipv4.address": "10.83.0.1/24",
			"ipv6.address": "fd83::1/64",
		}},
	}
	tests := []struct {
		name   string
		change func(*api.Network)
	}{
		{"wrong project", func(n *api.Network) { n.Project = "other" }},
		{"unmanaged", func(n *api.Network) { n.Managed = false }},
		{"ovn", func(n *api.Network) { n.Type = "ovn" }},
		{"external iface", func(n *api.Network) { n.Config["bridge.external_interfaces"] = "eth0" }},
		{"missing v6", func(n *api.Network) { delete(n.Config, "ipv6.address") }},
		{"routes", func(n *api.Network) { n.Config["ipv4.routes"] = "192.168.9.0/24" }},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			nw := base
			nw.Config = api.ConfigMap{}
			for k, v := range base.Config {
				nw.Config[k] = v
			}
			tc.change(&nw)
			if _, err := nativeLANOwnedBridgeFromNetwork(target, nw); err == nil {
				t.Fatal("expected refuse")
			}
		})
	}
}

func TestNativeLANOwnedNICsFromInstances(t *testing.T) {
	target := NativePrepareTarget{Project: "user-1001", Network: "incusbr-1001"}
	bridge := nativeLANBridge{
		Project: "default", Name: target.Network,
		Prefixes: []netip.Prefix{netip.MustParsePrefix("10.83.0.0/24"), netip.MustParsePrefix("fd83::/64")},
	}
	instances := []api.Instance{
		{
			Name: "a", Project: "user-1001", Status: "Stopped",
			InstancePut:     api.InstancePut{Config: api.ConfigMap{"volatile.uuid": "aaaa"}},
			ExpandedDevices: api.DevicesMap{"eth0": {"type": "nic", "network": target.Network}},
		},
		{
			Name: "b", Project: "user-1001", Status: "Running",
			InstancePut: api.InstancePut{Config: api.ConfigMap{
				"volatile.uuid":          "bbbb",
				"volatile.eth0.host_name": "vethABCDEF",
			}},
			ExpandedDevices: api.DevicesMap{"eth0": {
				"type": "nic", "network": target.Network, "ipv4.address": "10.83.0.10",
			}},
		},
	}
	nics, err := nativeLANOwnedNICsFromInstances(target, bridge, instances)
	if err != nil {
		t.Fatal(err)
	}
	if len(nics) != 2 || !nics[1].Active || nics[1].HostPort != "vethABCDEF" {
		t.Fatalf("nics=%+v", nics)
	}
}

func TestNativeLANOwnedNICsRefuseForeignAttachment(t *testing.T) {
	target := NativePrepareTarget{Project: "user-1001", Network: "incusbr-1001"}
	bridge := nativeLANBridge{
		Project: "default", Name: target.Network,
		Prefixes: []netip.Prefix{netip.MustParsePrefix("10.83.0.0/24"), netip.MustParsePrefix("fd83::/64")},
	}
	instances := []api.Instance{{
		Name: "leak", Project: "user-1001", Status: "Stopped",
		InstancePut:     api.InstancePut{Config: api.ConfigMap{"volatile.uuid": "leak"}},
		ExpandedDevices: api.DevicesMap{"eth0": {"type": "nic", "network": "foreign"}},
	}}
	if _, err := nativeLANOwnedNICsFromInstances(target, bridge, instances); err == nil {
		t.Fatal("expected foreign attachment refuse")
	}
}

func TestNativeLANOwnedBoundaryKernelPortsExact(t *testing.T) {
	root := t.TempDir()
	bridge := "incusbr-1001"
	brif := filepath.Join(root, bridge, "brif")
	if err := os.MkdirAll(brif, 0o755); err != nil {
		t.Fatal(err)
	}
	mustSymlink := func(name string) {
		t.Helper()
		if err := os.Symlink("../"+name, filepath.Join(brif, name)); err != nil {
			t.Fatal(err)
		}
	}
	mustSymlink("vethOWNED01")
	nics := []nativeLANNIC{{
		Project: "user-1001", Instance: "b", Device: "eth0",
		NetworkProject: "default", Network: bridge,
		Active: true, HostPort: "vethOWNED01",
	}}
	if err := nativeLANOwnedBoundaryKernelPortsExactAt(context.Background(), root, bridge, nics); err != nil {
		t.Fatal(err)
	}

	t.Run("foreign port", func(t *testing.T) {
		mustSymlink("vethFOREIGN")
		if err := nativeLANOwnedBoundaryKernelPortsExactAt(context.Background(), root, bridge, nics); err == nil {
			t.Fatal("expected foreign live port refuse")
		}
		_ = os.Remove(filepath.Join(brif, "vethFOREIGN"))
	})

	t.Run("missing owned port", func(t *testing.T) {
		_ = os.Remove(filepath.Join(brif, "vethOWNED01"))
		if err := nativeLANOwnedBoundaryKernelPortsExactAt(context.Background(), root, bridge, nics); err == nil {
			t.Fatal("expected missing owned port refuse")
		}
		mustSymlink("vethOWNED01")
	})

	t.Run("same-name replacement host port", func(t *testing.T) {
		_ = os.Remove(filepath.Join(brif, "vethOWNED01"))
		mustSymlink("vethREPLACED")
		if err := nativeLANOwnedBoundaryKernelPortsExactAt(context.Background(), root, bridge, nics); err == nil {
			t.Fatal("expected host-port rename refuse")
		}
	})

	t.Run("normal stopped without live port", func(t *testing.T) {
		_ = os.RemoveAll(brif)
		if err := os.MkdirAll(brif, 0o755); err != nil {
			t.Fatal(err)
		}
		stopped := []nativeLANNIC{{
			Project: "user-1001", Instance: "a", Device: "eth0",
			NetworkProject: "default", Network: bridge,
			Active: false, HostPort: "vethOLDSTOP",
		}}
		if err := nativeLANOwnedBoundaryKernelPortsExactAt(context.Background(), root, bridge, stopped); err != nil {
			t.Fatal(err)
		}
	})
}
