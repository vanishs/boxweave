package install

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"net/netip"
	"regexp"
	"slices"
	"strings"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/lanpolicy"
)

// A boundary is a verified input, never a user-supplied nft fragment.
// The installer and lifecycle observer must prove live device ownership,
// exclusive group assignment, routing and bridge netfilter compatibility.
type nativeLANLink struct {
	Name  string
	Index int
	Group uint32
}
type nativeLANBoundary struct {
	Project            string
	Owner              nativeLANLink
	Uplinks            []nativeLANLink
	Gateway4, Gateway6 netip.Prefix
	Protected          []netip.Prefix
	Host               []netip.Addr
}

func (b nativeLANBoundary) inventory() (lanpolicy.Inventory, error) {
	var zero lanpolicy.Inventory
	if !safePrereqName.MatchString(b.Project) || len(b.Uplinks) == 0 || len(b.Uplinks) > 128 {
		return zero, errors.New("missing LAN scope or reviewed uplinks")
	}
	names := map[string]bool{}
	indices := map[int]bool{}
	groups := map[uint32]bool{}
	for _, link := range append([]nativeLANLink{b.Owner}, b.Uplinks...) {
		if !nativeLANNFTIfName.MatchString(link.Name) || link.Name == "lo" || link.Name == "." || link.Name == ".." || link.Index <= 1 || link.Index > 2147483647 || link.Group == 0 || names[link.Name] || indices[link.Index] || groups[link.Group] {
			return zero, errors.New("invalid or ambiguous LAN interface binding")
		}
		names[link.Name], indices[link.Index], groups[link.Group] = true, true, true
	}
	v4, v6 := b.Gateway4, b.Gateway6
	if !v4.IsValid() || !v6.IsValid() || !v4.Addr().Is4() || !v6.Addr().Is6() || v6.Addr().Is4In6() || !v4.Addr().IsGlobalUnicast() || !v6.Addr().IsGlobalUnicast() || v4.Bits() > 30 || v6.Bits() > 126 || v4.Addr() == v4.Masked().Addr() || v6.Addr() == v6.Masked().Addr() {
		return zero, errors.New("invalid LAN gateway pair")
	}
	host := slices.Clone(b.Host)
	for _, a := range []netip.Addr{v4.Addr(), v6.Addr()} {
		if !slices.Contains(host, a) {
			host = append(host, a)
		}
	}
	return lanpolicy.Inventory{Own: []netip.Prefix{v4.Masked(), v6.Masked()}, Foreign: b.Protected, Host: host}, nil
}

// Compile only for the final scoped NIC. Preserve v1 quarantine and the
// per-NIC internet default action. Only replace the two range rejects.
// Active and revoked directional rules remain owned by the scoped compiler.
func (b nativeLANBoundary) acl(t NativePrepareTarget, nw *api.Network, active, revoked []nativePeerBinding) (api.NetworkACLsPost, error) {
	var zero api.NetworkACLsPost
	inv, err := b.inventory()
	if err != nil {
		return zero, err
	}
	if nw == nil || t.ACL == "" || t.Project != b.Project || t.Network != b.Owner.Name || nw.Name != t.Network || nw.Project != "default" || nw.Config["ipv4.address"] != b.Gateway4.String() || nw.Config["ipv6.address"] != b.Gateway6.String() {
		return zero, errors.New("LAN network differs from reviewed boundary")
	}
	base, err := nativeScopedACLWithDeniedPeers(t, nw, active, revoked)
	if err != nil {
		return zero, err
	}
	if len(base.Egress) < 2 || base.Egress[0].Action != "reject" || base.Egress[1].Action != "reject" {
		return zero, errors.New("unexpected scoped ACL base")
	}
	inv.PeerEndpoints = nativeLANPeerEndpoints(active, revoked)
	policy, err := lanpolicy.Compile(inv)
	if err != nil {
		return zero, err
	}
	policy = policy.NICRejects(b.Gateway4.Addr(), b.Gateway6.Addr())
	base.Description = "BoxWeave LAN boundary for " + t.Project
	for i, set := range [][]netip.Prefix{policy.RejectIPv4, policy.RejectIPv6} {
		base.Egress[i] = api.NetworkACLRule{Action: "reject", State: "enabled", Destination: nativeLANJoinPrefixes(set), Description: "BoxWeave protected destinations"}
	}
	return base, nil
}

func nativeLANJoinPrefixes(prefixes []netip.Prefix) string {
	parts := make([]string, 0, len(prefixes))
	for _, p := range prefixes {
		parts = append(parts, p.String())
	}
	return strings.Join(parts, ",")
}

func nativeLANPeerEndpoints(active, revoked []nativePeerBinding) []netip.Addr {
	seen := map[netip.Addr]bool{}
	var out []netip.Addr
	for _, p := range append(slices.Clone(active), revoked...) {
		for _, a := range []netip.Addr{p.SourceIPv4, p.TargetIPv4, p.SourceIPv6, p.TargetIPv6} {
			if seen[a] {
				continue
			}
			seen[a] = true
			out = append(out, a)
		}
	}
	slices.SortFunc(out, func(a, b netip.Addr) int { return a.Compare(b) })
	return out
}

type nativeLANRouteGuardPlan struct {
	Table, Ruleset, ExpectedKernelJSON, DigestSHA256 string
}

var nativeLANNFTIfName = regexp.MustCompile(`^[A-Za-z0-9_.-]{1,15}$`)

func nativeLANGuardPrefixes(p []netip.Prefix) string {
	raw := make([]string, len(p))
	for i, v := range p {
		raw[i] = v.String()
	}
	return "{ " + strings.Join(raw, ", ") + " }"
}

// The fence uses exactly the same scope but admits no routed egress.
func (top nativeLANBoundary) compileGuard(fence bool) (nativeLANRouteGuardPlan, error) {
	var zero nativeLANRouteGuardPlan
	inv, err := top.inventory()
	if err != nil {
		return zero, err
	}
	policy, err := lanpolicy.Compile(inv)
	if err != nil {
		return zero, err
	}
	if fence {
		top.Uplinks = nil
	}
	groups := map[string]uint32{top.Owner.Name: top.Owner.Group}
	for _, link := range top.Uplinks {
		groups[link.Name] = link.Group
	}
	ownerGroup := top.Owner.Group
	own4, own6 := top.Gateway4.Masked().String(), top.Gateway6.Masked().String()
	gw4, gw6 := top.Gateway4.Addr().String(), top.Gateway6.Addr().String()
	id := sha256.Sum256([]byte(top.Project + "\x00" + top.Owner.Name))
	name := "bw_lan_" + hex.EncodeToString(id[:8])
	var b strings.Builder
	line := func(format string, args ...any) { fmt.Fprintf(&b, format+"\n", args...) }
	line("table inet %s {", name)
	line(" chain route_forward {")
	line("  type filter hook forward priority -150; policy accept;")
	// Name, index, marker and prefix dispatch into strict identity checks.
	// Replacement cannot inherit the nonzero group by default; trusted
	// root assignment and durable marker ownership must be verified by the caller.
	line("  meta iif %d jump from_owner", top.Owner.Index)
	line("  meta iifname %q jump from_owner", top.Owner.Name)
	line("  meta iifgroup %d jump from_owner", ownerGroup)
	line("  meta oif %d jump to_owner", top.Owner.Index)
	line("  meta oifname %q jump to_owner", top.Owner.Name)
	line("  meta oifgroup %d jump to_owner", ownerGroup)
	// Prefix anchors catch a recreated/renamed bridge whose name AND index
	// changed, while the reviewed owner addresses remain pinned. They are
	// not an incarnation proof when both fields are reused by a replacement.
	line("  ip saddr %s jump from_owner", own4)
	line("  ip6 saddr %s jump from_owner", own6)
	line("  ip daddr %s jump to_owner", own4)
	line("  ip6 daddr %s jump to_owner", own6)
	line(" }")
	line(" chain from_owner {")
	line("  meta iif != %d counter drop", top.Owner.Index)
	line("  meta iifname != %q counter drop", top.Owner.Name)
	line("  meta iifgroup != %d counter drop", ownerGroup)
	line("  ct status dnat counter drop")
	line("  ip saddr != %s counter drop", own4)
	line("  ip6 saddr != %s counter drop", own6)
	line("  ip daddr %s counter drop", nativeLANGuardPrefixes(policy.RejectIPv4))
	line("  ip6 daddr %s counter drop", nativeLANGuardPrefixes(policy.RejectIPv6))
	line("  ip6 daddr { fe80::/10, ff00::/8 } counter drop")
	for _, link := range top.Uplinks {
		line("  meta oif %d meta oifname %q meta oifgroup %d ct direction original ct state { new, established } accept", link.Index, link.Name, groups[link.Name])
	}
	line("  counter drop")
	line(" }")
	line(" chain to_owner {")
	line("  meta oif != %d counter drop", top.Owner.Index)
	line("  meta oifname != %q counter drop", top.Owner.Name)
	line("  meta oifgroup != %d counter drop", ownerGroup)
	line("  ct status dnat counter drop")
	line("  ip daddr != %s counter drop", own4)
	line("  ip6 daddr != %s counter drop", own6)
	line("  ip saddr %s counter drop", nativeLANGuardPrefixes(policy.RejectIPv4))
	line("  ip6 saddr %s counter drop", nativeLANGuardPrefixes(policy.RejectIPv6))
	for _, link := range top.Uplinks {
		line("  meta iif %d meta iifname %q meta iifgroup %d ct direction reply ct state established accept", link.Index, link.Name, groups[link.Name])
		// Related ICMP errors (including PMTU) are not authority for a
		// separate TCP/UDP flow. Keep these narrow and packet-test them.
		line("  meta iif %d meta iifname %q meta iifgroup %d ct direction reply ct state related icmp type { destination-unreachable, time-exceeded, parameter-problem } accept", link.Index, link.Name, groups[link.Name])
		line("  meta iif %d meta iifname %q meta iifgroup %d ct direction reply ct state related icmpv6 type { destination-unreachable, packet-too-big, time-exceeded, parameter-problem } accept", link.Index, link.Name, groups[link.Name])
	}
	line("  counter drop")
	line(" }")
	line(" chain host_input {")
	line("  type filter hook input priority -150; policy accept;")
	line("  meta iif %d jump from_owner_local", top.Owner.Index)
	line("  meta iifname %q jump from_owner_local", top.Owner.Name)
	line("  meta iifgroup %d jump from_owner_local", ownerGroup)
	// A local request to the Host's own bridge IP arrives over Linux
	// loopback with a gateway source. Only skip the prefix fallback after
	// checking all owner selectors, and bind both the reserved index and name.
	line("  meta iif 1 meta iifname %q accept", "lo")
	line("  ip saddr %s jump from_owner_local", own4)
	line("  ip6 saddr %s jump from_owner_local", own6)
	line(" }")
	line(" chain from_owner_local {")
	line("  meta iif != %d counter drop", top.Owner.Index)
	line("  meta iifname != %q counter drop", top.Owner.Name)
	line("  meta iifgroup != %d counter drop", ownerGroup)
	line("  ct status dnat counter drop")
	// No broad gateway or established-state allowance for host services
	// (including Incus non-NAT proxy listeners). Incus/native service
	// and anti-spoof policies still apply after our base chain accepts.
	line("  ip daddr { %s, 255.255.255.255 } udp sport 68 udp dport 67 accept", gw4)
	line("  ip6 daddr { %s, ff02::1:2 } udp sport 546 udp dport 547 accept", gw6)
	line("  ip6 hoplimit 255 icmpv6 type { nd-router-solicit, nd-neighbor-solicit, nd-neighbor-advert } accept")
	line("  ip saddr %s ip daddr %s udp dport 53 accept", own4, gw4)
	line("  ip saddr %s ip daddr %s tcp dport 53 accept", own4, gw4)
	line("  ip6 saddr %s ip6 daddr %s udp dport 53 accept", own6, gw6)
	line("  ip6 saddr %s ip6 daddr %s tcp dport 53 accept", own6, gw6)
	// The NIC default still denies echo with internet off. No Host transport
	// listener is opened. A link-local router is scoped to the verified iif.
	line("  ip saddr %s ip daddr %s icmp type echo-request accept", own4, gw4)
	line("  ip6 saddr %s ip6 daddr %s icmpv6 type echo-request accept", own6, gw6)
	line("  ip6 saddr fe80::/10 ip6 daddr fe80::/10 icmpv6 type echo-request accept")
	line("  counter drop")
	line(" }")
	line("}")
	rules := b.String()
	expected, err := nativeLANExpectedKernel(top, policy, groups, own4, own6, gw4, gw6)
	if err != nil {
		return zero, err
	}
	plan := nativeLANRouteGuardPlan{Table: name, Ruleset: rules, ExpectedKernelJSON: expected}
	if len(rules) > 1<<20 || len(expected) > 1<<20 {
		return zero, errors.New("LAN guard exceeds bounded readback")
	}
	plan.DigestSHA256 = nativeLANRouteGuardDigest(plan)
	return plan, nil
}
