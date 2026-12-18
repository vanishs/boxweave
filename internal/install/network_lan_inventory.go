package install

import (
	"context"
	"errors"
	"fmt"
	"net/netip"
	"os"
	"slices"
	"strings"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
)

// nativeLANWorkloadInventory is the native half of the candidate topology
// proof. It is NOT sufficient to relax a native ACL: a separate kernel
// route/link/host-address observation and independently enforced forwarding
// boundary are required. Never accept this inventory from MCP input.
type nativeLANWorkloadInventory struct {
	Own, Foreign []netip.Prefix
	Networks     []nativeLANBridge
	NICs         []nativeLANNIC
}

type nativeLANBridge struct {
	Project, Name string
	Prefixes      []netip.Prefix
	Gateways      []netip.Prefix
}

type nativeLANNIC struct {
	Project, Instance, UUID, Device, NetworkProject, Network string
	Addresses                                                []netip.Addr
	HostPort                                                 string
	Active                                                   bool
}

// nativeLANWorkloadSnapshot is a read-only candidate root observation. The
// all-Project queries are not an atomic snapshot. P2 must install a fence
// before relaxation and revalidate topology across the transaction.
func nativeLANWorkloadSnapshot(ctx context.Context, target NativePrepareTarget) (nativeLANWorkloadInventory, error) {
	if lanObserveCountsEnabled() {
		lanObserveWorkloadSnapshots.Add(1)
	}
	if os.Geteuid() != 0 {
		return nativeLANWorkloadInventory{}, errors.New("native LAN inventory requires local root")
	}
	root, err := prepareClient(ctx)
	if err != nil {
		return nativeLANWorkloadInventory{}, err
	}
	return nativeLANWorkloadRead(ctx, root, target)
}

func nativeLANWorkloadRead(ctx context.Context, root incus.InstanceServer, target NativePrepareTarget) (nativeLANWorkloadInventory, error) {
	var zero nativeLANWorkloadInventory
	if root == nil {
		return zero, errors.New("root native inventory unavailable")
	}
	if err := ctx.Err(); err != nil {
		return zero, err
	}
	if lanObserveCountsEnabled() {
		lanObserveGlobalProjects.Add(1)
	}
	projects, err := root.GetProjects()
	if err != nil {
		return zero, fmt.Errorf("native LAN Project inventory: %w", err)
	}
	if lanObserveCountsEnabled() {
		lanObserveGlobalNetworks.Add(1)
	}
	networks, err := root.GetNetworksAllProjects()
	if err != nil {
		return zero, fmt.Errorf("native LAN all-Project network inventory: %w", err)
	}
	if lanObserveCountsEnabled() {
		lanObserveGlobalInstances.Add(1)
	}
	instances, err := root.GetInstancesAllProjects(api.InstanceTypeAny)
	if err != nil {
		return zero, fmt.Errorf("native LAN all-Project NIC inventory: %w", err)
	}
	if err := ctx.Err(); err != nil {
		return zero, err
	}
	return nativeLANWorkloadFromInventory(target, projects, networks, instances)
}

// Only managed, dedicated bridge attachment is classified by this initial
// implementation. OVN, unmanaged, routed, macvlan and physical NIC paths
// must be explicitly modeled and independently enforced before admission.
// Unknown topology is a refusal to activate the candidate, not a change to
// the networking of an unrelated Project.
func nativeLANWorkloadFromInventory(target NativePrepareTarget, projects []api.Project, networks []api.Network, instances []api.Instance) (nativeLANWorkloadInventory, error) {
	var zero nativeLANWorkloadInventory
	var out nativeLANWorkloadInventory
	if !safePrereqName.MatchString(target.Project) || target.Project == "default" ||
		!safePrereqName.MatchString(target.Network) || len(projects) == 0 ||
		len(projects) > 512 || len(networks) == 0 || len(networks) > 512 || len(instances) > 4096 {
		return zero, errors.New("incomplete or unbounded native LAN inventory")
	}
	projectNetwork := make(map[string]string)
	for _, p := range projects {
		if p.Name == "" || projectNetwork[p.Name] != "" {
			return zero, errors.New("ambiguous native Project identity")
		}
		switch p.Config["features.networks"] {
		case "true":
			projectNetwork[p.Name] = p.Name
		case "false":
			projectNetwork[p.Name] = "default"
		default:
			return zero, fmt.Errorf("unknown network feature for Project %q", p.Name)
		}
	}
	if projectNetwork["default"] != "default" || projectNetwork[target.Project] != "default" {
		return zero, errors.New("owner Project network namespace not verified")
	}
	ownerKey := [2]string{"default", target.Network}
	byNetwork := map[[2]string]nativeLANBridge{}
	seenNetworks := map[[2]string]bool{}
	for _, nw := range networks {
		if !nw.Managed {
			// An unmanaged NIC attachment is refused below. Arbitrary host
			// link names/routes are assessed by the separate kernel inventory.
			continue
		}
		key := [2]string{nw.Project, nw.Name}
		if nw.Name == "" || nw.Project == "" || projectNetwork[nw.Project] != nw.Project || seenNetworks[key] {
			return zero, errors.New("ambiguous managed native network identity")
		}
		seenNetworks[key] = true
		if nw.Type != "bridge" || nw.Status != "Created" || nw.Config["bridge.external_interfaces"] != "" {
			return zero, fmt.Errorf("unmodeled managed network boundary %q/%q", nw.Project, nw.Name)
		}
		b := nativeLANBridge{Project: nw.Project, Name: nw.Name}
		for _, family := range []struct {
			name string
			v6   bool
		}{{"ipv4", false}, {"ipv6", true}} {
			raw := nw.Config[family.name+".address"]
			if raw != "none" {
				p, err := netip.ParsePrefix(raw)
				if err != nil || p.Bits() == 0 || p.Addr().Is4In6() || p.Addr().Is6() != family.v6 || !p.Addr().IsGlobalUnicast() {
					return zero, fmt.Errorf("unverified managed bridge address %q/%q", nw.Project, nw.Name)
				}
				b.Prefixes = append(b.Prefixes, p.Masked())
				b.Gateways = append(b.Gateways, p)
			}
			// Routed prefixes can include workloads outside the directly
			// connected subnet. The owner bridge must not acquire this
			// authority, and foreign route semantics need a kernel proof.
			if nw.Config[family.name+".routes"] != "" || nw.Config[family.name+".routes.external"] != "" {
				return zero, fmt.Errorf("unmodeled bridge routed prefix %q/%q", nw.Project, nw.Name)
			}
		}
		if len(b.Prefixes) == 0 {
			return zero, fmt.Errorf("addressless managed bridge %q/%q", nw.Project, nw.Name)
		}
		byNetwork[key] = b
		out.Networks = append(out.Networks, b)
		if key == ownerKey {
			out.Own = slices.Clone(b.Prefixes)
		} else {
			out.Foreign = append(out.Foreign, b.Prefixes...)
		}
	}
	if len(out.Own) != 2 {
		return zero, errors.New("missing exact dual-stack owner bridge")
	}
	for _, p := range out.Foreign {
		for _, own := range out.Own {
			if p.Overlaps(own) {
				return zero, errors.New("foreign native bridge overlaps owner bridge")
			}
		}
	}
	seenInstances := map[[2]string]bool{}
	seenUUIDs := map[string]bool{}
	for _, inst := range instances {
		project, ok := projectNetwork[inst.Project]
		key := [2]string{inst.Project, inst.Name}
		uuid := inst.Config["volatile.uuid"]
		if !ok || inst.Name == "" || seenInstances[key] || uuid == "" || seenUUIDs[uuid] || inst.ExpandedDevices == nil {
			return zero, errors.New("ambiguous expanded native instance identity")
		}
		seenInstances[key], seenUUIDs[uuid] = true, true
		for name, dev := range inst.ExpandedDevices {
			if dev["type"] != "nic" {
				continue
			}
			networkKey := [2]string{project, dev["network"]}
			b, exists := byNetwork[networkKey]
			if name == "" || !exists || (dev["nictype"] != "" && dev["nictype"] != "bridged") ||
				(dev["parent"] != "" && dev["parent"] != b.Name) ||
				(inst.Project == target.Project) != (networkKey == ownerKey) {
				return zero, fmt.Errorf("unverified NIC boundary %q/%q/%q", inst.Project, inst.Name, name)
			}
			nic := nativeLANNIC{Project: inst.Project, Instance: inst.Name, UUID: uuid, Device: name, NetworkProject: project, Network: b.Name}
			switch inst.Status {
			case "Running", "Ready":
				nic.Active = true
				nic.HostPort = inst.Config["volatile."+name+".host_name"]
				if !nativePeerGuardHostVethName.MatchString(nic.HostPort) {
					return zero, errors.New("unverified active native NIC host port")
				}
			case "Stopped":
				// The old volatile host name is not a live port claim.
			default:
				return zero, errors.New("uncertain native NIC lifecycle")
			}
			for _, family := range []struct {
				name string
				v6   bool
			}{{"ipv4", false}, {"ipv6", true}} {
				if dev[family.name+".routes"] != "" || dev[family.name+".routes.external"] != "" {
					return zero, errors.New("unmodeled NIC route")
				}
				raw := dev[family.name+".address"]
				if raw == "" || raw == "none" || raw == "auto" {
					continue // dynamic addresses are covered by the bridge boundary
				}
				a, err := netip.ParseAddr(raw)
				if err != nil || a.Is4In6() || a.Is6() != family.v6 || !a.IsGlobalUnicast() ||
					!slices.ContainsFunc(b.Prefixes, func(p netip.Prefix) bool { return p.Contains(a) }) {
					return zero, errors.New("static NIC address outside verified managed bridge")
				}
				nic.Addresses = append(nic.Addresses, a)
			}
			out.NICs = append(out.NICs, nic)
		}
	}
	slices.SortFunc(out.Networks, func(a, b nativeLANBridge) int {
		return strings.Compare(a.Project+"/"+a.Name, b.Project+"/"+b.Name)
	})
	slices.SortFunc(out.NICs, func(a, b nativeLANNIC) int {
		return strings.Compare(a.Project+"/"+a.Instance+"/"+a.Device, b.Project+"/"+b.Instance+"/"+b.Device)
	})
	slices.SortFunc(out.Foreign, func(a, b netip.Prefix) int {
		if c := a.Addr().Compare(b.Addr()); c != 0 {
			return c
		}
		return a.Bits() - b.Bits()
	})
	out.Foreign = slices.Compact(out.Foreign)
	return out, nil
}
