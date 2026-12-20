// Package lanpolicy compiles the boundary-based routed egress policy.
// It is deliberately not an authorization or an installed firewall adapter.
// A root-owned, complete, stable native/route inventory and independently
// verified directional Peer guard are prerequisites to using its result.
package lanpolicy

import (
	"errors"
	"net/netip"
	"slices"
)

// Inventory is a reviewed topology snapshot, not caller-supplied MCP input.
// Own contains the exact protected Box bridge prefixes. Foreign contains reviewed
// protected workload prefixes, including globally routed ones.
// Host contains local host addresses (including the bridge gateway).
// PeerEndpoints contains only independently verified same-bridge endpoints
// for the scoped Box's live or retained Peer rules. An endpoint exemption
// removes a reject; it never authorizes a direction or overrides host denies.
type Inventory struct {
	Own           []netip.Prefix
	Foreign       []netip.Prefix
	Host          []netip.Addr
	PeerEndpoints []netip.Addr
}

// Policy is a deterministic set of destination rejects. With internet=true,
// unmatched unicast destinations would use the NIC's normal egress allow.
// With internet=false, unmatched traffic must still default reject.
// Native DHCP/DNS/RA, ingress, link-local Peer and multicast policy must be
// independently enforced; this compiler does not establish those properties.
type Policy struct {
	RejectIPv4 []netip.Prefix
	RejectIPv6 []netip.Prefix
}

// Keep only protocol-local or explicitly unsafe routed destinations here.
// RFC1918, CGNAT, ULA and benchmarking space are NOT workload identities.
// 192.0.0.9 and 192.0.0.10 are globally reachable IANA protocol assignments.
// The IPv6 link-local range is handled by the separate on-link guard, not
// rejected here (otherwise Router Advertisements/ND can break).
var specialDestinations = []string{
	"0.0.0.0/8", "127.0.0.0/8", "169.254.0.0/16",
	"192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24",
	"224.0.0.0/4", "240.0.0.0/4",
	"::/128", "::1/128",
}

// Compile produces a candidate only. A caller may not use this function to
// infer that its inventory is complete, nor to replace existing ACLs without
// the separately reviewed root transaction and runtime packet evidence.
func Compile(in Inventory) (Policy, error) {
	var out Policy
	if len(in.Own) != 2 || len(in.Host) == 0 || len(in.Foreign) > 1024 ||
		len(in.Host) > 1024 || len(in.PeerEndpoints) > 64 {
		return out, errors.New("missing or unbounded reviewed topology")
	}
	var v4, v6 netip.Prefix
	for _, p := range in.Own {
		if !validPrefix(p) || !p.Addr().IsGlobalUnicast() {
			return out, errors.New("invalid owned prefix")
		}
		if p.Addr().Is4() && !v4.IsValid() {
			v4 = p
		} else if p.Addr().Is6() && !v6.IsValid() {
			v6 = p
		} else {
			return out, errors.New("ambiguous owned address family")
		}
	}
	if !v4.IsValid() || !v6.IsValid() || v4.Bits() > 30 || v6.Bits() > 126 {
		return out, errors.New("dual-stack bridge inventory required")
	}
	protected := make([]netip.Prefix, 0, len(in.Foreign)+len(in.Host)+len(specialDestinations))
	for _, p := range in.Foreign {
		if !validPrefix(p) || p.Overlaps(v4) || p.Overlaps(v6) {
			return out, errors.New("invalid or overlapping foreign workload prefix")
		}
		protected = append(protected, p)
	}
	host4, host6 := false, false
	for _, a := range in.Host {
		if !validAddress(a) || (v4.Contains(a) && !UsableHost(v4, a)) || (v6.Contains(a) && !UsableHost(v6, a)) {
			return out, errors.New("invalid host address")
		}
		host4 = host4 || v4.Contains(a)
		host6 = host6 || v6.Contains(a)
		protected = append(protected, netip.PrefixFrom(a, a.BitLen()))
	}
	if !host4 || !host6 {
		return out, errors.New("missing owned bridge gateway addresses")
	}
	for _, raw := range specialDestinations {
		protected = append(protected, netip.MustParsePrefix(raw))
	}
	own := slices.Clone(in.Own)
	seen := make(map[netip.Addr]bool)
	endpoints := slices.Clone(in.PeerEndpoints)
	slices.SortFunc(endpoints, func(a, b netip.Addr) int { return a.Compare(b) })
	for _, a := range endpoints {
		if seen[a] || (!UsableHost(v4, a) && !UsableHost(v6, a)) {
			return out, errors.New("invalid or duplicate scoped peer endpoint")
		}
		for _, p := range protected {
			if p.Contains(a) {
				return out, errors.New("peer endpoint overlaps protected destination")
			}
		}
		seen[a] = true
		next := make([]netip.Prefix, 0, len(own)+a.BitLen())
		for _, p := range own {
			next = append(next, subtractHost(p, a)...)
		}
		own = next
	}
	for _, p := range append(protected, own...) {
		if p.Addr().Is4() {
			out.RejectIPv4 = append(out.RejectIPv4, p)
		} else {
			out.RejectIPv6 = append(out.RejectIPv6, p)
		}
	}
	out.RejectIPv4 = canonical(out.RejectIPv4)
	out.RejectIPv6 = canonical(out.RejectIPv6)
	return out, nil
}

// UsableHost excludes the subnet identifier and IPv4 directed broadcast.
// IsGlobalUnicast alone does not exclude a subnet's last IPv4 address.
func UsableHost(p netip.Prefix, a netip.Addr) bool {
	if !validAddress(a) || !p.Contains(a) || a == p.Masked().Addr() {
		return false
	}
	return !a.Is4() || p.Contains(a.Next())
}

func validAddress(a netip.Addr) bool {
	return a.IsValid() && !a.Is4In6() && a.Zone() == "" && a.IsGlobalUnicast()
}
func validPrefix(p netip.Prefix) bool {
	return p.IsValid() && !p.Addr().Is4In6() && p == p.Masked() && p.Bits() > 0
}

// NICRejects leaves only the two reviewed gateway addresses to the
// independent Host INPUT filter and the NIC default egress action. Forward
// rules must retain the original rejects, including both gateway addresses.
func (p Policy) NICRejects(v4, v6 netip.Addr) Policy {
	except := func(prefixes []netip.Prefix, gw netip.Addr) []netip.Prefix {
		var result []netip.Prefix
		for _, prefix := range prefixes {
			result = append(result, subtractHost(prefix, gw)...)
		}
		return canonical(result)
	}
	return Policy{RejectIPv4: except(p.RejectIPv4, v4), RejectIPv6: except(p.RejectIPv6, v6)}
}

func subtractHost(p netip.Prefix, a netip.Addr) []netip.Prefix {
	if !p.Contains(a) {
		return []netip.Prefix{p}
	}
	var out []netip.Prefix
	for p.Bits() < a.BitLen() {
		bit := p.Bits()
		left := netip.PrefixFrom(p.Addr(), bit+1).Masked()
		raw := p.Addr().AsSlice()
		raw[bit/8] ^= 1 << uint(7-bit%8)
		other, ok := netip.AddrFromSlice(raw)
		if !ok {
			panic("validated IP address has invalid length")
		}
		right := netip.PrefixFrom(other, bit+1).Masked()
		if left.Contains(a) {
			out = append(out, right)
			p = left
		} else {
			out = append(out, left)
			p = right
		}
	}
	return out
}
func canonical(prefixes []netip.Prefix) []netip.Prefix {
	slices.SortFunc(prefixes, func(a, b netip.Prefix) int {
		if a.Bits() != b.Bits() {
			return a.Bits() - b.Bits()
		}
		return a.Addr().Compare(b.Addr())
	})
	out := make([]netip.Prefix, 0, len(prefixes))
	for _, p := range prefixes {
		covered := false
		for _, q := range out {
			if q.Contains(p.Addr()) {
				covered = true
				break
			}
		}
		if !covered {
			out = append(out, p)
		}
	}
	return out
}
