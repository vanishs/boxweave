package install

import (
	"errors"
	"github.com/vanishs/boxweave/internal/native"
	"maps"
	"net/netip"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/lanpolicy"
	"github.com/vanishs/boxweave/internal/networklimits"
)

// Incus can route extra prefixes both on the bridge and on individual NICs.
// The installed guard was reviewed for exactly one pair of prefixes.
func lanHasExtraRoutes(config map[string]string) bool {
	for _, k := range []string{"ipv4.routes", "ipv6.routes", "ipv4.routes.external", "ipv6.routes.external"} {
		if config[k] != "" {
			return true
		}
	}
	return false
}

func (b nativeLANBoundary) matchesBridge(nw *api.Network) bool {
	return nw != nil && nw.Managed && nw.Project == "default" && nw.Name == b.Owner.Name && nw.Type == "bridge" && nw.Status == "Created" && nw.Config["bridge.external_interfaces"] == "" && !lanHasExtraRoutes(nw.Config) && nw.Config["ipv4.address"] == b.Gateway4.String() && nw.Config["ipv6.address"] == b.Gateway6.String()
}

// The local device and the profile-expanded device can change independently.
// A local override must not hide a tagged or separately routed NIC.
func lanNICOverride(inst *api.Instance) bool {
	for name, dev := range inst.Devices {
		if name != "eth0" && dev["type"] == "nic" && (!native.PhysicalDevice(name, dev) || !maps.Equal(dev, inst.ExpandedDevices[name])) {
			return true
		}
		if name == "eth0" && (dev["vlan"] != "" || dev["vlan.tagged"] != "" || lanHasExtraRoutes(dev)) {
			return true
		}
	}
	return false
}

func (b nativeLANBoundary) ownedNames(owned []api.Instance) (map[string]string, error) {
	if len(owned) > networklimits.MaxProjectBoxes {
		return nil, errors.New("unbounded LAN project inventory")
	}
	names := map[string]string{}
	seen := map[string]bool{}
	addresses := map[netip.Addr]bool{b.Gateway4.Addr(): true, b.Gateway6.Addr(): true}
	for _, inst := range owned {
		uuid := inst.Config["volatile.uuid"]
		if inst.Type != "container" || inst.Project != b.Project || !safePrereqName.MatchString(inst.Name) || uuid == "" || names[inst.Name] != "" || seen[uuid] {
			return nil, errors.New("ambiguous LAN bridge consumer")
		}
		seen[uuid] = true
		names[inst.Name] = uuid
		for name, d := range inst.ExpandedDevices {
			if d["type"] == "nic" && name != "eth0" && (!native.PhysicalDevice(name, d) || !maps.Equal(d, inst.Devices[name])) {
				return nil, errors.New("unexpected additional LAN NIC")
			}
		}
		d := inst.ExpandedDevices["eth0"]
		if lanNICOverride(&inst) || d["type"] != "nic" || d["network"] != b.Owner.Name || d["parent"] != "" && d["parent"] != b.Owner.Name || d["nictype"] != "" && d["nictype"] != "bridged" || lanHasExtraRoutes(d) || d["vlan"] != "" || d["vlan.tagged"] != "" {
			return nil, errors.New("unreviewed LAN NIC or route")
		}
		for _, family := range []struct {
			key    string
			prefix netip.Prefix
		}{{"ipv4.address", b.Gateway4}, {"ipv6.address", b.Gateway6}} {
			a, err := netip.ParseAddr(d[family.key])
			if err != nil || !lanpolicy.UsableHost(family.prefix, a) || addresses[a] {
				return nil, errors.New("missing, duplicate or out-of-scope LAN address")
			}
			addresses[a] = true
		}
	}
	return names, nil
}

// Network UsedBy contains names, not incarnations or effective NIC policy.
// Compare two validated inventories without depending on Incus list ordering.
func (b nativeLANBoundary) stableConsumers(first, last []api.Instance) error {
	if len(first) != len(last) {
		return errors.New("LAN instance count changed during observation")
	}
	if _, err := b.ownedNames(last); err != nil {
		return err
	}
	before := make(map[string]*api.Instance, len(first))
	for i := range first {
		before[first[i].Name] = &first[i]
	}
	for _, inst := range last {
		prev := before[inst.Name]
		if prev == nil || prev.StatusCode != inst.StatusCode || prev.Status != inst.Status ||
			!maps.Equal(prev.Devices["eth0"], inst.Devices["eth0"]) ||
			!maps.Equal(prev.ExpandedDevices["eth0"], inst.ExpandedDevices["eth0"]) {
			return errors.New("LAN instance or effective NIC changed during observation")
		}
		for _, key := range []string{"volatile.uuid", "volatile.eth0.host_name", "volatile.eth0.hwaddr"} {
			if prev.Config[key] != inst.Config[key] {
				return errors.New("LAN instance or port identity changed during observation")
			}
		}
	}
	return nil
}
