package install

import (
	"context"
	"errors"
	"fmt"
	"net/netip"
	"os"
	"path/filepath"
	"slices"
	"strings"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
)

// nativeLANOwnedBoundary is the exact owned Project/bridge observation used by
// scoped Ready for Own-prefix checks. It must not enumerate other Projects'
// networks or instances. Foreign/Host catalogs remain on the sealed inventory.
type nativeLANOwnedBoundary struct {
	Own  []netip.Prefix
	NICs []nativeLANNIC
}

// nativeLANOwnedBoundaryObserve reads only the owner Project, its network
// namespace Project (default), the exact owned bridge and owned-Project
// instances. Packet rules are unchanged; this is an observation swap.
func nativeLANOwnedBoundaryObserve(ctx context.Context, target NativePrepareTarget) (nativeLANOwnedBoundary, error) {
	if lanObserveCountsEnabled() {
		lanObserveOwnedBoundary.Add(1)
	}
	var zero nativeLANOwnedBoundary
	if os.Geteuid() != 0 {
		return zero, errors.New("native LAN owned boundary requires local root")
	}
	if !safePrereqName.MatchString(target.Project) || target.Project == "default" ||
		!safePrereqName.MatchString(target.Network) {
		return zero, errors.New("incomplete native LAN owned boundary target")
	}
	root, err := prepareClient(ctx)
	if err != nil {
		return zero, err
	}
	return nativeLANOwnedBoundaryRead(ctx, root, target)
}

func nativeLANOwnedBoundaryRead(ctx context.Context, root incus.InstanceServer, target NativePrepareTarget) (nativeLANOwnedBoundary, error) {
	var zero nativeLANOwnedBoundary
	if root == nil {
		return zero, errors.New("root native owned boundary unavailable")
	}
	if err := ctx.Err(); err != nil {
		return zero, err
	}
	defProj, _, err := root.GetProject("default")
	if err != nil || defProj == nil {
		return zero, fmt.Errorf("native LAN default Project: %w", err)
	}
	if defProj.Config["features.networks"] != "true" {
		return zero, errors.New("default Project network namespace not verified")
	}
	ownProj, _, err := root.GetProject(target.Project)
	if err != nil || ownProj == nil {
		return zero, fmt.Errorf("native LAN owner Project: %w", err)
	}
	if ownProj.Config["features.networks"] != "false" {
		return zero, errors.New("owner Project network namespace not verified")
	}
	if err := ctx.Err(); err != nil {
		return zero, err
	}
	nw, _, err := root.UseProject("default").GetNetwork(target.Network)
	if err != nil || nw == nil {
		return zero, fmt.Errorf("owned bridge unavailable: %w", err)
	}
	bridge, err := nativeLANOwnedBridgeFromNetwork(target, *nw)
	if err != nil {
		return zero, err
	}
	if err := ctx.Err(); err != nil {
		return zero, err
	}
	instances, err := root.UseProject(target.Project).GetInstances(api.InstanceTypeAny)
	if err != nil {
		return zero, fmt.Errorf("owned Project NIC inventory: %w", err)
	}
	if len(instances) > 4096 {
		return zero, errors.New("owned Project NIC inventory unbounded")
	}
	nics, err := nativeLANOwnedNICsFromInstances(target, bridge, instances)
	if err != nil {
		return zero, err
	}
	bound := nativeLANOwnedBoundary{Own: slices.Clone(bridge.Prefixes), NICs: nics}
	// Project NIC enumeration alone does not prove the kernel bridge port
	// set. Reuse the local brif inventory check (same pattern as Peer
	// nativePeerGuardKernelPortsExactAt) without LAN-wide scans.
	if err := nativeLANOwnedBoundaryKernelPortsExactAt(ctx, "/sys/class/net", target.Network, bound.NICs); err != nil {
		return zero, err
	}
	return bound, nil
}

// nativeLANOwnedBoundaryKernelPortsExactAt verifies live kernel bridge ports
// match active owned HostPorts from the owned-Project NIC observation.
// Stopped Boxes must not hold a live brif entry. Foreign/raw ports refuse.
// This is independent of Peer ACL claims; Ready uses it so Own-prefix match
// cannot hide an incomplete kernel membership set.
func nativeLANOwnedBoundaryKernelPortsExactAt(ctx context.Context, sysClassNet, bridge string, nics []nativeLANNIC) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	if !safePrereqName.MatchString(bridge) ||
		bridge == "." || bridge == ".." || strings.ContainsAny(bridge, "/\\") {
		return errors.New("untrusted owned bridge name for kernel port audit")
	}
	expected := make(map[string]string, len(nics))
	for _, nic := range nics {
		if nic.Network != bridge || nic.NetworkProject != "default" {
			return errors.New("owned NIC network identity drifted before kernel port audit")
		}
		switch {
		case nic.Active:
			if !nativePeerGuardHostVethName.MatchString(nic.HostPort) || expected[nic.HostPort] != "" {
				return errors.New("untrusted or duplicate active owned NIC host port")
			}
			expected[nic.HostPort] = nic.Instance + "/" + nic.Device
		case nic.HostPort != "":
			if !nativePeerGuardHostVethName.MatchString(nic.HostPort) {
				return errors.New("stopped owned NIC retains untrusted host port name")
			}
		}
	}
	dir := filepath.Join(sysClassNet, bridge, "brif")
	first, err := os.ReadDir(dir)
	if err != nil {
		return fmt.Errorf("owned bridge kernel port inventory unavailable: %w", err)
	}
	if len(first) != len(expected) {
		return fmt.Errorf("owned bridge has %d live ports, expected %d exact owned NICs", len(first), len(expected))
	}
	names := make([]string, 0, len(first))
	for _, port := range first {
		name := port.Name()
		if expected[name] == "" || !nativePeerGuardHostVethName.MatchString(name) ||
			(port.Type()&os.ModeSymlink) == 0 {
			return fmt.Errorf("foreign or uncertain live owned bridge port %q", name)
		}
		names = append(names, name)
	}
	slices.Sort(names)
	if err := ctx.Err(); err != nil {
		return err
	}
	second, err := os.ReadDir(dir)
	if err != nil {
		return fmt.Errorf("owned bridge port inventory changed during review: %w", err)
	}
	names2 := make([]string, 0, len(second))
	for _, port := range second {
		if (port.Type() & os.ModeSymlink) == 0 {
			return errors.New("owned bridge port is no longer a native veth symlink")
		}
		names2 = append(names2, port.Name())
	}
	slices.Sort(names2)
	if !slices.Equal(names, names2) {
		return errors.New("owned bridge port inventory changed between kernel reads")
	}
	return nil
}

func nativeLANOwnedBridgeFromNetwork(target NativePrepareTarget, nw api.Network) (nativeLANBridge, error) {
	var zero nativeLANBridge
	if !nw.Managed || nw.Project != "default" || nw.Name != target.Network ||
		nw.Type != "bridge" || nw.Status != "Created" || nw.Config["bridge.external_interfaces"] != "" {
		return zero, fmt.Errorf("unverified owned bridge identity %q/%q", nw.Project, nw.Name)
	}
	b := nativeLANBridge{Project: nw.Project, Name: nw.Name}
	for _, family := range []struct {
		name string
		v6   bool
	}{{"ipv4", false}, {"ipv6", true}} {
		raw := nw.Config[family.name+".address"]
		if raw == "none" || raw == "" {
			continue
		}
		p, err := netip.ParsePrefix(raw)
		if err != nil || p.Bits() == 0 || p.Addr().Is4In6() || p.Addr().Is6() != family.v6 || !p.Addr().IsGlobalUnicast() {
			return zero, fmt.Errorf("unverified owned bridge address %q/%q", nw.Project, nw.Name)
		}
		b.Prefixes = append(b.Prefixes, p.Masked())
		b.Gateways = append(b.Gateways, p)
		if nw.Config[family.name+".routes"] != "" || nw.Config[family.name+".routes.external"] != "" {
			return zero, fmt.Errorf("unmodeled owned bridge routed prefix %q/%q", nw.Project, nw.Name)
		}
	}
	if len(b.Prefixes) != 2 {
		return zero, errors.New("missing exact dual-stack owner bridge")
	}
	return b, nil
}

func nativeLANOwnedNICsFromInstances(target NativePrepareTarget, bridge nativeLANBridge, instances []api.Instance) ([]nativeLANNIC, error) {
	out := make([]nativeLANNIC, 0, len(instances))
	seenInstances := map[string]bool{}
	seenUUIDs := map[string]bool{}
	for _, inst := range instances {
		if inst.Project != "" && inst.Project != target.Project {
			return nil, errors.New("owned Project NIC inventory leaked foreign Project")
		}
		uuid := inst.Config["volatile.uuid"]
		if inst.Name == "" || seenInstances[inst.Name] || uuid == "" || seenUUIDs[uuid] || inst.ExpandedDevices == nil {
			return nil, errors.New("ambiguous expanded owned instance identity")
		}
		seenInstances[inst.Name], seenUUIDs[uuid] = true, true
		for name, dev := range inst.ExpandedDevices {
			if dev["type"] != "nic" {
				continue
			}
			if name == "" || (dev["nictype"] != "" && dev["nictype"] != "bridged") ||
				(dev["parent"] != "" && dev["parent"] != bridge.Name) ||
				dev["network"] != bridge.Name {
				return nil, fmt.Errorf("unverified owned NIC boundary %q/%q", inst.Name, name)
			}
			nic := nativeLANNIC{
				Project: target.Project, Instance: inst.Name, UUID: uuid, Device: name,
				NetworkProject: "default", Network: bridge.Name,
			}
			switch inst.Status {
			case "Running", "Ready":
				nic.Active = true
				nic.HostPort = inst.Config["volatile."+name+".host_name"]
				if !nativePeerGuardHostVethName.MatchString(nic.HostPort) {
					return nil, errors.New("unverified active owned NIC host port")
				}
			case "Stopped":
			default:
				return nil, errors.New("uncertain owned NIC lifecycle")
			}
			for _, family := range []struct {
				name string
				v6   bool
			}{{"ipv4", false}, {"ipv6", true}} {
				if dev[family.name+".routes"] != "" || dev[family.name+".routes.external"] != "" {
					return nil, errors.New("unmodeled owned NIC route")
				}
				raw := dev[family.name+".address"]
				if raw == "" || raw == "none" || raw == "auto" {
					continue
				}
				a, err := netip.ParseAddr(raw)
				if err != nil || a.Is4In6() || a.Is6() != family.v6 || !a.IsGlobalUnicast() ||
					!slices.ContainsFunc(bridge.Prefixes, func(p netip.Prefix) bool { return p.Contains(a) }) {
					return nil, errors.New("static owned NIC address outside verified managed bridge")
				}
				nic.Addresses = append(nic.Addresses, a)
			}
			out = append(out, nic)
		}
	}
	slices.SortFunc(out, func(a, b nativeLANNIC) int {
		return strings.Compare(a.Instance+"/"+a.Device, b.Instance+"/"+b.Device)
	})
	return out, nil
}
