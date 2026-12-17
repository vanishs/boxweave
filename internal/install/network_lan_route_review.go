package install

import (
	"encoding/json"
	"errors"
	"fmt"
	"net/netip"
	"slices"
)

// This review classifies every observed output path, not which policy
// rule Linux will select for a given packet. A future guard must enforce
// the effective post-routing/post-DNAT boundary independently for every
// packet, including established flows and route changes.
type nativeLANRoutePath struct {
	Family      int
	Destination netip.Prefix
	Table       string
	Interface   int
	Boundary    string
}

type nativeLANRouteReview struct {
	Paths       []nativeLANRoutePath
	PolicyRules int
}

func nativeLANRouteDestination(raw string, family int) (netip.Prefix, error) {
	if raw == "default" {
		if family == 4 {
			return netip.MustParsePrefix("0.0.0.0/0"), nil
		}
		return netip.MustParsePrefix("::/0"), nil
	}
	p, err := netip.ParsePrefix(raw)
	if err != nil {
		a, e := netip.ParseAddr(raw)
		if e != nil {
			return netip.Prefix{}, err
		}
		p = netip.PrefixFrom(a, a.BitLen())
	}
	if p.Addr().Is4In6() || p.Addr().Zone() != "" || p != p.Masked() || p.Addr().Is4() != (family == 4) {
		return netip.Prefix{}, errors.New("unverified kernel route destination")
	}
	return p, nil
}

func nativeLANRouteObject(raw json.RawMessage, allowed []string) (map[string]json.RawMessage, error) {
	var m map[string]json.RawMessage
	if json.Unmarshal(raw, &m) != nil || len(m) == 0 {
		return nil, errors.New("missing route object")
	}
	for k := range m {
		if !slices.Contains(allowed, k) {
			return nil, fmt.Errorf("unmodeled route or rule attribute %q", k)
		}
	}
	return m, nil
}

func nativeLANRouteString(m map[string]json.RawMessage, key string) (string, error) {
	if m[key] == nil {
		return "", nil
	}
	var v string
	if json.Unmarshal(m[key], &v) != nil || v == "" {
		return "", fmt.Errorf("invalid route attribute %q", key)
	}
	return v, nil
}

func nativeLANRouteTable(raw json.RawMessage) (string, error) {
	if raw == nil {
		return "main", nil
	}
	var name string
	if json.Unmarshal(raw, &name) == nil && name != "" {
		return name, nil
	}
	var id uint32
	if json.Unmarshal(raw, &id) == nil && id > 0 {
		return fmt.Sprint(id), nil
	}
	return "", errors.New("unverified routing table identity")
}

func nativeLANReviewRoutes(work nativeLANWorkloadInventory, host nativeLANHostInventory,
	topo nativeLANReconciled) (nativeLANRouteReview, error) {
	var zero, out nativeLANRouteReview
	if topo.Owner.Index == 0 || len(host.Routes4) == 0 || len(host.Routes6) == 0 ||
		len(host.Rules4) == 0 || len(host.Rules6) == 0 || host.Nexthops == nil {
		return zero, errors.New("incomplete route review inputs")
	}
	// Referenced named nexthop groups/objects, VRF or encapsulated
	// routes need a recursive effective-path model. Do not skip their
	// semantics or pretend the main-table default proves egress.
	if len(host.Nexthops) != 0 {
		return zero, errors.New("unmodeled kernel nexthop objects")
	}
	known := map[string]nativeLANLink{}
	bridges := map[int]nativeLANBridge{}
	uplinks := map[int]bool{}
	for _, link := range host.Links {
		known[link.Name] = link
	}
	for _, b := range work.Networks {
		bridges[known[b.Name].Index] = b
	}
	for _, link := range topo.Uplinks {
		uplinks[link.Index] = true
	}
	protected := append(slices.Clone(work.Own), work.Foreign...)
	for _, group := range []struct {
		family        int
		routes, rules []json.RawMessage
	}{{4, host.Routes4, host.Rules4}, {6, host.Routes6, host.Rules6}} {
		for _, rr := range group.rules {
			// These are lookup selectors, not egress authorizations.
			// The later guard does not assume the main table wins.
			m, err := nativeLANRouteObject(rr, []string{"priority", "src", "dst", "table", "iif", "oif", "fwmark", "fwmask", "ipproto", "sport", "dport", "tos", "uidrange", "protocol", "flags"})
			if err != nil {
				return zero, err
			}
			if m["table"] == nil {
				return zero, errors.New("unmodeled non-lookup routing rule")
			}
			if _, err = nativeLANRouteTable(m["table"]); err != nil {
				return zero, err
			}
			out.PolicyRules++
		}
		for _, raw := range group.routes {
			m, err := nativeLANRouteObject(raw, []string{"type", "dst", "dev", "gateway", "table", "protocol", "scope", "prefsrc", "metric", "flags", "expires", "metrics", "pref", "nexthops"})
			if err != nil {
				return zero, err
			}
			dst, err := nativeLANRouteString(m, "dst")
			if err != nil {
				return zero, err
			}
			prefix, err := nativeLANRouteDestination(dst, group.family)
			if err != nil {
				return zero, err
			}
			table, err := nativeLANRouteTable(m["table"])
			if err != nil {
				return zero, err
			}
			typ, err := nativeLANRouteString(m, "type")
			if err != nil {
				return zero, err
			}
			if typ == "" {
				typ = "unicast"
			}
			if typ == "blackhole" || typ == "unreachable" || typ == "prohibit" || typ == "throw" {
				if m["dev"] != nil || m["gateway"] != nil || m["nexthops"] != nil {
					return zero, errors.New("ambiguous non-forwarding route")
				}
				out.Paths = append(out.Paths, nativeLANRoutePath{group.family, prefix, table, 0, "NON_FORWARDING"})
				continue
			}
			if typ == "anycast" {
				protocol, e := nativeLANRouteString(m, "protocol")
				if e != nil || group.family != 6 || prefix.Bits() != 128 || table != "local" || protocol != "kernel" || m["gateway"] != nil || m["nexthops"] != nil {
					return zero, errors.New("unverified IPv6 subnet-router anycast route")
				}
			} else if typ != "unicast" && typ != "local" && typ != "broadcast" && typ != "multicast" {
				return zero, fmt.Errorf("unmodeled kernel route type %q", typ)
			}
			var paths []map[string]json.RawMessage
			if m["nexthops"] != nil {
				if m["dev"] != nil || m["gateway"] != nil || typ != "unicast" {
					return zero, errors.New("ambiguous multipath route")
				}
				n, err := nativeLANDecodeArray[json.RawMessage](m["nexthops"])
				if err != nil || len(n) == 0 || len(n) > 128 {
					return zero, errors.New("unverified multipath route")
				}
				for _, hop := range n {
					h, err := nativeLANRouteObject(hop, []string{"dev", "gateway", "weight", "flags"})
					if err != nil {
						return zero, err
					}
					paths = append(paths, h)
				}
			} else {
				paths = append(paths, m)
			}
			for _, path := range paths {
				dev, err := nativeLANRouteString(path, "dev")
				if err != nil || known[dev].Index == 0 {
					return zero, errors.New("unresolved effective route interface")
				}
				link := known[dev]
				gateway, err := nativeLANRouteString(path, "gateway")
				if err != nil {
					return zero, err
				}
				if gateway != "" {
					a, e := netip.ParseAddr(gateway)
					if e != nil || a.Is4In6() || a.Zone() != "" || a.Is4() != (group.family == 4) || a.IsUnspecified() || a.IsMulticast() {
						return zero, errors.New("unverified route gateway")
					}
				}
				boundary := "FENCED"
				switch typ {
				case "local", "broadcast", "multicast", "anycast":
					// Host-local and protocol paths never act as uplink
					// authority. The INPUT/L2 guard covers them separately.
					boundary = "PROTOCOL_LOCAL"
				case "unicast":
					if b, ok := bridges[link.Index]; ok {
						if gateway != "" || (!slices.ContainsFunc(b.Prefixes, func(p netip.Prefix) bool { return p.Bits() <= prefix.Bits() && p.Contains(prefix.Addr()) }) &&
							!(group.family == 6 && prefix.Bits() >= 10 && netip.MustParsePrefix("fe80::/10").Contains(prefix.Addr()))) {
							return zero, errors.New("unmodeled route through workload bridge")
						}
						boundary = "WORKLOAD"
					} else if uplinks[link.Index] {
						if prefix.Bits() != 0 && slices.ContainsFunc(protected, func(p netip.Prefix) bool { return p.Overlaps(prefix) }) {
							return zero, errors.New("uplink route overlaps managed workload")
						}
						boundary = "REVIEWED_UPLINK"
					}
				}
				out.Paths = append(out.Paths, nativeLANRoutePath{group.family, prefix, table, link.Index, boundary})
			}
		}
	}
	return out, nil
}
