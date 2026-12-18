package install

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"net/netip"
	"regexp"
	"strconv"
	"strings"

	"github.com/vanishs/boxweave/internal/lanpolicy"
)

// This is a candidate plan only. No native writer or boot integration
// may install it before exact kernel readback, transaction ordering,
// interface replacement fencing and real packet acceptance are implemented.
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

// A marker is a nonzero numeric Linux interface group. Root must have
// independently approved and installed it before this candidate is compiled.
// Unknown aliases/duplicates cannot be treated as exclusive markers.
func nativeLANGroup(raw string) (uint32, error) {
	if raw == "default" || raw == "0" {
		return 0, nil
	}
	n, err := strconv.ParseUint(raw, 10, 32)
	if err != nil || n == 0 || strconv.FormatUint(n, 10) != raw {
		return 0, errors.New("unverified numeric interface group")
	}
	return uint32(n), nil
}

func nativeLANGuardGroups(top nativeLANReconciled, host nativeLANHostInventory) (map[string]uint32, error) {
	wanted := append([]nativeLANLink{top.Owner}, top.Uplinks...)
	count := map[uint32]int{}
	for _, l := range host.Links {
		group, err := nativeLANGroup(l.Group)
		if err != nil {
			return nil, err
		}
		count[group]++
	}
	m := make(map[string]uint32, len(wanted))
	for _, l := range wanted {
		group, err := nativeLANGroup(l.Group)
		if err != nil || group == 0 || count[group] != 1 {
			return nil, errors.New("missing or nonexclusive reviewed interface group")
		}
		m[l.Name] = group
	}
	return m, nil
}

func nativeLANRouteGuardCompile(target NativePrepareTarget, w nativeLANWorkloadInventory,
	host nativeLANHostInventory, reviewedUplinks []nativeLANLink) (nativeLANRouteGuardPlan, error) {
	return nativeLANRouteGuardCompileWith(target, w, host, reviewedUplinks, nativeLANReconcileMode{})
}

// nativeLANRouteGuardCompileAllowPortDrift recompiles fence/guard for boot
// restore when ephemeral bridge ports drift from the sealed NIC inventory.
// Uplink and owner identity remain strict; only port inventory is relaxed.
func nativeLANRouteGuardCompileAllowPortDrift(target NativePrepareTarget, w nativeLANWorkloadInventory,
	host nativeLANHostInventory, reviewedUplinks []nativeLANLink) (nativeLANRouteGuardPlan, error) {
	return nativeLANRouteGuardCompileWith(target, w, host, reviewedUplinks, nativeLANReconcileMode{allowUnverifiedBridgePorts: true})
}

func nativeLANRouteGuardCompileWith(target NativePrepareTarget, w nativeLANWorkloadInventory,
	host nativeLANHostInventory, reviewedUplinks []nativeLANLink, mode nativeLANReconcileMode) (nativeLANRouteGuardPlan, error) {
	var zero nativeLANRouteGuardPlan
	top, err := nativeLANReconcileWith(target, w, host, reviewedUplinks, mode)
	if err != nil {
		return zero, err
	}
	if _, err = nativeLANReviewRoutes(w, host, top); err != nil {
		return zero, err
	}
	// Only proved non-bridged inet forwarding is supported at this stage.
	if (host.BridgeNetfilter != "absent" && host.BridgeNetfilter != "disabled") ||
		top.Owner.LinkInfo.Data.NFCallIPv4 == nil || *top.Owner.LinkInfo.Data.NFCallIPv4 != 0 ||
		top.Owner.LinkInfo.Data.NFCallIPv6 == nil || *top.Owner.LinkInfo.Data.NFCallIPv6 != 0 {
		return zero, errors.New("unsupported or unverified bridge-netfilter mode")
	}
	groups, err := nativeLANGuardGroups(top, host)
	if err != nil {
		return zero, err
	}
	ownerGroup := groups[top.Owner.Name]
	if !safePrereqName.MatchString(target.Project) || !nativeLANNFTIfName.MatchString(top.Owner.Name) {
		return zero, errors.New("unverified route guard scope")
	}
	for _, link := range top.Uplinks {
		if !nativeLANNFTIfName.MatchString(link.Name) {
			return zero, errors.New("unmodeled uplink name for guard")
		}
	}
	// Routed packets never receive a Peer carve-out: direct same-bridge
	// Peer authorization remains with the independent existing L2 Guard.
	// Real bridge-netfilter interaction must be tested before activation.
	policy, err := lanpolicy.Compile(lanpolicy.Inventory{Own: w.Own, Foreign: w.Foreign, Host: top.HostAddresses})
	if err != nil {
		return zero, err
	}
	var own4, own6, gw4, gw6 string
	for _, b := range w.Networks {
		if b.Project == "default" && b.Name == top.Owner.Name {
			for _, g := range b.Gateways {
				if g.Addr().Is4() {
					own4, gw4 = g.Masked().String(), g.Addr().String()
				} else {
					own6, gw6 = g.Masked().String(), g.Addr().String()
				}
			}
		}
	}
	if own4 == "" || own6 == "" || gw4 == "" || gw6 == "" {
		return zero, errors.New("missing verified owner gateway")
	}
	id := sha256.Sum256([]byte(target.Project + "\x00" + top.Owner.Name))
	name := "bw_lan_" + hex.EncodeToString(id[:8])
	var b strings.Builder
	line := func(format string, args ...any) { fmt.Fprintf(&b, format+"\n", args...) }
	line("table inet %s {", name)
	line(" chain route_forward {")
	line("  type filter hook forward priority -150; policy accept;")
	// Name, index, marker and prefix dispatch into strict identity checks.
	// Replacement cannot inherit the nonzero group by default; trusted
	// root assignment and durable marker ownership remain P2 requirements.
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
	line("  counter drop")
	line(" }")
	line("}")
	rules := b.String()
	expected, err := nativeLANExpectedKernel(top, policy, groups, own4, own6, gw4, gw6)
	if err != nil {
		return zero, err
	}
	plan := nativeLANRouteGuardPlan{Table: name, Ruleset: rules, ExpectedKernelJSON: expected}
	plan.DigestSHA256 = nativeLANRouteGuardDigest(plan)
	return plan, nil
}
