package install

import (
	"errors"
	"fmt"
	"net/netip"
	"reflect"
	"slices"
)

// nativeLANReconciled is a candidate read-only relationship between the
// native and kernel observations, never permission to relax an ACL. The
// caller still needs an independent guard and a drift-safe transaction.
type nativeLANReconciled struct {
	Owner           nativeLANLink
	WorkloadBridges []nativeLANLink
	WorkloadPorts   []nativeLANLink
	Uplinks         []nativeLANLink
	HostAddresses   []netip.Addr
}

// nativeLANReconcileMode controls boot-only port strictness. Activation and
// migrate keep exact NIC/port inventory; boot nft restore may allow ephemeral
// bridge-port drift because fence/guard rules encode owner+uplink only.
type nativeLANReconcileMode struct {
	allowUnverifiedBridgePorts bool
}

// The review input must be an independently approved root deployment
// boundary, NOT an MCP input, an automatic complement of the workload
// bridges, or an inferred default-route device. There is intentionally
// no persisted review format or activation caller yet.
func nativeLANReconcile(target NativePrepareTarget, workload nativeLANWorkloadInventory,
	host nativeLANHostInventory, reviewedUplinks []nativeLANLink) (nativeLANReconciled, error) {
	return nativeLANReconcileWith(target, workload, host, reviewedUplinks, nativeLANReconcileMode{})
}

func nativeLANReconcileWith(target NativePrepareTarget, workload nativeLANWorkloadInventory,
	host nativeLANHostInventory, reviewedUplinks []nativeLANLink, mode nativeLANReconcileMode) (nativeLANReconciled, error) {
	var out, zero nativeLANReconciled
	if len(workload.Own) != 2 || len(workload.Networks) == 0 || len(host.Links) == 0 ||
		len(workload.Networks) > 512 || len(workload.NICs) > 16384 || len(host.Links) > 16384 || len(reviewedUplinks) > 128 {
		return zero, errors.New("incomplete or unbounded LAN reconciliation")
	}
	byName := map[string]nativeLANLink{}
	byIndex := map[int]nativeLANLink{}
	for _, link := range host.Links {
		if link.Index <= 0 || link.Name == "" || byName[link.Name].Index != 0 || byIndex[link.Index].Index != 0 {
			return zero, errors.New("ambiguous kernel link identity")
		}
		byName[link.Name], byIndex[link.Index] = link, link
	}
	byNetwork := map[[2]string]nativeLANBridge{}
	bridgeByIndex := map[int]nativeLANBridge{}
	bridgeByName := map[string]nativeLANBridge{}
	var foreign []netip.Prefix
	for _, b := range workload.Networks {
		key := [2]string{b.Project, b.Name}
		link := byName[b.Name]
		if b.Project == "" || b.Name == "" || byNetwork[key].Name != "" || bridgeByName[b.Name].Name != "" ||
			link.Index == 0 || link.LinkInfo.Kind != "bridge" || link.Master != "" || len(b.Prefixes) == 0 || len(b.Gateways) != len(b.Prefixes) {
			return zero, fmt.Errorf("unverified managed Linux bridge %q/%q", b.Project, b.Name)
		}
		for i, gateway := range b.Gateways {
			if !gateway.IsValid() || !gateway.Addr().IsGlobalUnicast() || gateway.Addr().Is4In6() ||
				gateway.Masked() != b.Prefixes[i] || !slices.ContainsFunc(host.Addresses, func(a nativeLANHostAddress) bool {
				return a.Interface == link.Index && a.Address == gateway.Addr() && a.PrefixLength == gateway.Bits() && a.Scope == "global"
			}) {
				return zero, fmt.Errorf("managed bridge gateway not pinned in kernel %q/%q", b.Project, b.Name)
			}
		}
		byNetwork[key], bridgeByIndex[link.Index], bridgeByName[link.Name] = b, b, b
		out.WorkloadBridges = append(out.WorkloadBridges, link)
		if key == ([2]string{"default", target.Network}) {
			if !slices.Equal(b.Prefixes, workload.Own) {
				return zero, errors.New("owner bridge prefix drift")
			}
			out.Owner = link
		} else {
			foreign = append(foreign, b.Prefixes...)
		}
	}
	if out.Owner.Index == 0 {
		return zero, errors.New("owner bridge not reconciled")
	}
	// All protected bridge ranges must agree with the native inventory.
	// Refuse overlapping ranges between independent bridges; identical
	// routes across different L3 boundaries need a separate model.
	all := append(slices.Clone(workload.Own), foreign...)
	for i, a := range all {
		for _, b := range all[i+1:] {
			if a.Overlaps(b) {
				return zero, errors.New("ambiguous overlapping managed bridge ranges")
			}
		}
	}
	sortPrefixes := func(p []netip.Prefix) {
		slices.SortFunc(p, func(a, b netip.Prefix) int {
			if c := a.Addr().Compare(b.Addr()); c != 0 {
				return c
			}
			return a.Bits() - b.Bits()
		})
	}
	sortPrefixes(foreign)
	expectedForeign := slices.Clone(workload.Foreign)
	sortPrefixes(expectedForeign)
	if !slices.Equal(foreign, expectedForeign) {
		return zero, errors.New("foreign workload prefix inventory differs")
	}
	expectedPorts := map[string]string{}
	if !mode.allowUnverifiedBridgePorts {
		for _, nic := range workload.NICs {
			b, ok := byNetwork[[2]string{nic.NetworkProject, nic.Network}]
			if !ok || (nic.Project == target.Project) != (b.Name == out.Owner.Name) {
				return zero, errors.New("uncertain native NIC bridge ownership")
			}
			if !nic.Active {
				if nic.HostPort != "" {
					return zero, errors.New("inactive NIC claims live port")
				}
				continue
			}
			link := byName[nic.HostPort]
			if !nativePeerGuardHostVethName.MatchString(nic.HostPort) || expectedPorts[nic.HostPort] != "" ||
				link.Index == 0 || link.Master != b.Name || link.LinkInfo.Kind != "veth" || link.LinkNetNSID == nil ||
				link.LinkIndex <= 0 {
				return zero, errors.New("native active NIC and kernel veth boundary differ")
			}
			expectedPorts[nic.HostPort] = b.Name
			out.WorkloadPorts = append(out.WorkloadPorts, link)
		}
		for _, link := range host.Links {
			if bridgeByName[link.Master].Name != "" && expectedPorts[link.Name] != link.Master {
				return zero, fmt.Errorf("unverified live port on managed bridge %q", link.Master)
			}
		}
	}
	seenUplink := map[int]bool{}
	for _, review := range reviewedUplinks {
		link := byIndex[review.Index]
		// A nested host's external veth is relative to its own namespace.
		// A bridge, tunnel, VLAN, bond, local veth pair or an unreviewed
		// device must not silently become a trusted physical uplink.
		physical := link.LinkInfo.Kind == "" && link.LinkType == "ether" && link.LinkIndex == 0 && link.LinkNetNSID == nil
		relative := link.LinkInfo.Kind == "veth" && link.LinkNetNSID != nil && link.LinkIndex > 0
		if link.Index == 0 || seenUplink[link.Index] || !reflect.DeepEqual(link, review) ||
			link.Master != "" || bridgeByName[link.Name].Name != "" || expectedPorts[link.Name] != "" ||
			link.Address == "" || (!physical && !relative) {
			return zero, errors.New("unverified reviewed uplink identity")
		}
		seenUplink[link.Index] = true
		out.Uplinks = append(out.Uplinks, link)
	}
	for _, a := range host.Addresses {
		link := byIndex[a.Interface]
		if link.Index == 0 || !a.Address.IsValid() || a.Address.Is4In6() || a.Address.Zone() != "" ||
			a.PrefixLength < 0 || a.PrefixLength > a.Address.BitLen() {
			return zero, errors.New("unverified kernel host address identity")
		}
		if !a.Address.IsGlobalUnicast() {
			// Link-local and loopback are separately protected by the
			// future INPUT guard, not by the compiler's GUA address list.
			continue
		}
		if b, ok := bridgeByIndex[a.Interface]; ok {
			if !slices.Contains(b.Gateways, netip.PrefixFrom(a.Address, a.PrefixLength)) {
				return zero, errors.New("unexpected global address on managed bridge")
			}
		} else if expectedPorts[link.Name] != "" || slices.ContainsFunc(all, func(p netip.Prefix) bool { return p.Contains(a.Address) }) {
			return zero, errors.New("host address overlaps workload boundary")
		}
		out.HostAddresses = append(out.HostAddresses, a.Address)
	}
	sortLinks := func(links []nativeLANLink) {
		slices.SortFunc(links, func(a, b nativeLANLink) int { return a.Index - b.Index })
	}
	sortLinks(out.WorkloadBridges)
	sortLinks(out.WorkloadPorts)
	sortLinks(out.Uplinks)
	slices.SortFunc(out.HostAddresses, func(a, b netip.Addr) int { return a.Compare(b) })
	out.HostAddresses = slices.Compact(out.HostAddresses)
	return out, nil
}
