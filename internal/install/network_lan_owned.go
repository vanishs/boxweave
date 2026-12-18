package install

import (
	"errors"
	"net/netip"

	"github.com/lxc/incus/v7/shared/api"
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
			if d["type"] == "nic" && name != "eth0" {
				return nil, errors.New("unexpected additional LAN NIC")
			}
		}
		d := inst.ExpandedDevices["eth0"]
		if d["type"] != "nic" || d["network"] != b.Owner.Name || d["parent"] != "" && d["parent"] != b.Owner.Name || d["nictype"] != "" && d["nictype"] != "bridged" || lanHasExtraRoutes(d) {
			return nil, errors.New("unreviewed LAN NIC or route")
		}
		for _, family := range []struct {
			key    string
			prefix netip.Prefix
		}{{"ipv4.address", b.Gateway4}, {"ipv6.address", b.Gateway6}} {
			a, err := netip.ParseAddr(d[family.key])
			if err != nil || a.Is4In6() || !a.IsGlobalUnicast() || !family.prefix.Contains(a) || a == family.prefix.Masked().Addr() || addresses[a] {
				return nil, errors.New("missing, duplicate or out-of-scope LAN address")
			}
			addresses[a] = true
		}
	}
	return names, nil
}
