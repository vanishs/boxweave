package install

import (
	"net/netip"
	"reflect"
	"strings"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/lanpolicy"
)

func pr304TopologyInventory() lanpolicy.Inventory {
	return lanpolicy.Inventory{
		Own:     []netip.Prefix{netip.MustParsePrefix("10.55.8.0/24"), netip.MustParsePrefix("fd55:8::/64")},
		Foreign: []netip.Prefix{netip.MustParsePrefix("10.5.100.0/24"), netip.MustParsePrefix("2001:db8:55::/64")},
		Host: []netip.Addr{
			netip.MustParseAddr("10.55.8.1"),
			netip.MustParseAddr("fd55:8::1"),
			netip.MustParseAddr("192.168.9.252"),
		},
	}
}

func pr304ReviewDigest() string {
	return nativePrepareStateDigest("fixture-uplink-review-v1", "eth0", 2, "physical")
}

func TestPR304P21LegacyCompilerUnchangedAndDigestStable(t *testing.T) {
	target := NativePrepareTarget{Project: "user-1001", Network: "incusbr-1001", ACL: "bw-pr304-legacy"}
	network := s4b2UnitBridge()
	legacy, err := nativePrepareACL(target, network)
	if err != nil {
		t.Fatal(err)
	}
	acl, contract, err := nativeCompileEgressACL(nativeEgressCompileRequest{
		Identity: nativeEgressPolicyLegacyBlockedRangesV1,
		Target:   target,
		Network:  network,
	})
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(acl.Egress, legacy.Egress) || len(acl.Ingress) != 0 {
		t.Fatal("legacy identity changed historical ACL compiler output")
	}
	if contract.Identity != nativeEgressPolicyLegacyBlockedRangesV1 ||
		contract.InventoryDigest != "" || contract.ReviewDigest != "" ||
		contract.CanonicalDigest == "" || contract.CompiledDigest == "" {
		t.Fatalf("legacy contract incomplete: %+v", contract)
	}
	again, againContract, err := nativeCompileEgressACL(nativeEgressCompileRequest{
		Identity: nativeEgressPolicyLegacyBlockedRangesV1,
		Target:   target,
		Network:  network,
	})
	if err != nil || !reflect.DeepEqual(again, acl) || againContract.CanonicalDigest != contract.CanonicalDigest {
		t.Fatal("legacy compile digest not deterministic", err)
	}
	if !nativeEgressPolicyVerifyLegacy(&api.NetworkACL{
		NetworkACLPost: api.NetworkACLPost{Name: acl.Name},
		NetworkACLPut:  acl.NetworkACLPut,
	}, network) {
		t.Fatal("historical nativeACLPrivateEgressSafe verifier failed exact legacy ACL")
	}
	if err := nativeEgressPolicyVerifyCompiled(&api.NetworkACL{
		NetworkACLPost: api.NetworkACLPost{Name: acl.Name},
		NetworkACLPut:  acl.NetworkACLPut,
	}, acl, contract); err != nil {
		t.Fatal(err)
	}
}

func TestPR304P21TopologyAllowsLANRejectsForeignAndHost(t *testing.T) {
	target := NativePrepareTarget{Project: "user-1001", Network: "incusbr-1001", ACL: "bw-pr304-topo"}
	network := s4b2UnitBridge()
	inv := pr304TopologyInventory()
	review := pr304ReviewDigest()
	acl, contract, err := nativeCompileEgressACL(nativeEgressCompileRequest{
		Identity:          nativeEgressPolicyTopologyLANV1,
		Target:            target,
		Network:           network,
		Inventory:         &inv,
		ReviewDigest:      review,
		InternetRequested: true,
	})
	if err != nil {
		t.Fatal(err)
	}
	if contract.Identity != nativeEgressPolicyTopologyLANV1 ||
		contract.ReviewDigest != review ||
		contract.InventoryDigest == "" ||
		!contract.InternetRequested {
		t.Fatalf("topology contract incomplete: %+v", contract)
	}
	if len(acl.Egress) != 2 || len(acl.Ingress) != 0 {
		t.Fatalf("unexpected topology base ACL shape ingress=%d egress=%d", len(acl.Ingress), len(acl.Egress))
	}
	for _, addr := range []string{"192.168.9.230", "8.8.8.8", "10.50.0.2", "100.64.1.2"} {
		if s4b2CIDRMatches(acl.Egress[0].Destination, netip.MustParseAddr(addr)) {
			t.Fatalf("ordinary LAN/WAN destination rejected by topology ACL: %s", addr)
		}
	}
	for _, addr := range []string{"10.5.100.42", "10.55.8.99", "10.55.8.1", "192.168.9.252"} {
		if !s4b2CIDRMatches(acl.Egress[0].Destination, netip.MustParseAddr(addr)) {
			t.Fatalf("protected IPv4 destination missing from topology rejects: %s", addr)
		}
	}
	for _, addr := range []string{"2001:db8:55::2", "fd55:8::99", "fd55:8::1"} {
		if !s4b2CIDRMatches(acl.Egress[1].Destination, netip.MustParseAddr(addr)) {
			t.Fatalf("protected IPv6 destination missing from topology rejects: %s", addr)
		}
	}
	// Historical blocked-range constants must remain untouched.
	if !strings.Contains(nativeACLBlockedIPv4, "192.168.0.0/16") ||
		!strings.Contains(nativeACLBlockedIPv6, "fc00::/7") {
		t.Fatal("legacy blocked-range constants were mutated")
	}
	if nativeEgressPolicyVerifyLegacy(&api.NetworkACL{
		NetworkACLPost: api.NetworkACLPost{Name: acl.Name},
		NetworkACLPut:  acl.NetworkACLPut,
	}, network) {
		t.Fatal("topology ACL incorrectly passed legacy verifier")
	}
	again, againContract, err := nativeCompileEgressACL(nativeEgressCompileRequest{
		Identity:          nativeEgressPolicyTopologyLANV1,
		Target:            target,
		Network:           network,
		Inventory:         &inv,
		ReviewDigest:      review,
		InternetRequested: true,
	})
	if err != nil || !reflect.DeepEqual(again, acl) || againContract.CanonicalDigest != contract.CanonicalDigest {
		t.Fatal("topology compile digest not deterministic", err)
	}
	if err := nativeEgressPolicyVerifyCompiled(&api.NetworkACL{
		NetworkACLPost: api.NetworkACLPost{Name: acl.Name},
		NetworkACLPut:  acl.NetworkACLPut,
	}, acl, contract); err != nil {
		t.Fatal(err)
	}
}

func TestPR304P21TopologyPeerCarveAndDirectionalAllows(t *testing.T) {
	target := NativePrepareTarget{Project: "user-1001", Network: "incusbr-1001", ACL: "bw-pr304-peer"}
	network := s4b2UnitBridge()
	inv := pr304TopologyInventory()
	pair := s4b2TestPair()
	acl, _, err := nativeCompileEgressACL(nativeEgressCompileRequest{
		Identity:     nativeEgressPolicyTopologyLANV1,
		Target:       target,
		Network:      network,
		Inventory:    &inv,
		ReviewDigest: pr304ReviewDigest(),
		Active:       []nativePeerBinding{pair},
	})
	if err != nil {
		t.Fatal(err)
	}
	if len(acl.Ingress) != 2 || len(acl.Egress) != 4 {
		t.Fatalf("topology peer ACL shape ingress=%d egress=%d", len(acl.Ingress), len(acl.Egress))
	}
	for i, addr := range []netip.Addr{pair.TargetIPv4, pair.TargetIPv6} {
		if s4b2CIDRMatches(acl.Egress[i].Destination, addr) {
			t.Fatalf("peer endpoint remained in topology reject: %s", addr)
		}
	}
	if !s4b2CIDRMatches(acl.Egress[0].Destination, netip.MustParseAddr("10.55.8.99")) {
		t.Fatal("unrelated same-bridge address carved from topology reject")
	}
	revoked, _, err := nativeCompileEgressACL(nativeEgressCompileRequest{
		Identity:     nativeEgressPolicyTopologyLANV1,
		Target:       target,
		Network:      network,
		Inventory:    &inv,
		ReviewDigest: pr304ReviewDigest(),
		Revoked:      []nativePeerBinding{pair},
	})
	if err != nil {
		t.Fatal(err)
	}
	if len(revoked.Ingress) != 4 {
		t.Fatalf("revoked topology peer missing dual-stack drops: %d", len(revoked.Ingress))
	}
	for _, rule := range revoked.Ingress {
		if rule.Action != "drop" {
			t.Fatal("revoked topology peer produced non-drop ingress", rule)
		}
	}
}

func TestPR304P21RefuseMixedAndUnsupportedIdentity(t *testing.T) {
	target := NativePrepareTarget{Project: "user-1001", Network: "incusbr-1001", ACL: "bw-pr304-refuse"}
	network := s4b2UnitBridge()
	inv := pr304TopologyInventory()
	review := pr304ReviewDigest()
	cases := []nativeEgressCompileRequest{
		{Identity: "unknown-policy", Target: target, Network: network},
		{Identity: nativeEgressPolicyLegacyBlockedRangesV1, Target: target, Network: network, Inventory: &inv},
		{Identity: nativeEgressPolicyLegacyBlockedRangesV1, Target: target, Network: network, ReviewDigest: review},
		{Identity: nativeEgressPolicyTopologyLANV1, Target: target, Network: network},
		{Identity: nativeEgressPolicyTopologyLANV1, Target: target, Network: network, Inventory: &inv},
		{Identity: nativeEgressPolicyTopologyLANV1, Target: target, Network: network, ReviewDigest: review},
		{Identity: nativeEgressPolicyTopologyLANV1, Target: target, Network: network, Inventory: &inv, ReviewDigest: "not-hex"},
	}
	for i, req := range cases {
		if _, _, err := nativeCompileEgressACL(req); err == nil {
			t.Fatalf("case %d accepted unsupported or mixed policy identity", i)
		}
	}
	// Tampered canonical digest must fail verification.
	acl, contract, err := nativeCompileEgressACL(nativeEgressCompileRequest{
		Identity:     nativeEgressPolicyTopologyLANV1,
		Target:       target,
		Network:      network,
		Inventory:    &inv,
		ReviewDigest: review,
	})
	if err != nil {
		t.Fatal(err)
	}
	bad := contract
	bad.CanonicalDigest = strings.Repeat("0", 64)
	if err := nativeEgressPolicyVerifyCompiled(&api.NetworkACL{
		NetworkACLPost: api.NetworkACLPost{Name: acl.Name},
		NetworkACLPut:  acl.NetworkACLPut,
	}, acl, bad); err == nil {
		t.Fatal("tampered canonical digest accepted")
	}
	mixed := contract
	mixed.Identity = nativeEgressPolicyLegacyBlockedRangesV1
	mixed.CanonicalDigest = nativeEgressPolicyCanonicalDigest(mixed)
	if err := nativeEgressPolicyVerifyCompiled(&api.NetworkACL{
		NetworkACLPost: api.NetworkACLPost{Name: acl.Name},
		NetworkACLPut:  acl.NetworkACLPut,
	}, acl, mixed); err == nil {
		t.Fatal("topology ACL accepted under relabeled legacy identity")
	}
}

func TestPR304P21QuarantineIndependentOfIdentity(t *testing.T) {
	target := NativePrepareTarget{Project: "user-1001", Network: "incusbr-1001", ACL: "bw-peer-quarantine"}
	network := s4b2UnitBridge()
	inv := pr304TopologyInventory()
	legacy, c1, err := nativeCompileEgressACL(nativeEgressCompileRequest{
		Identity:   nativeEgressPolicyLegacyBlockedRangesV1,
		Target:     target,
		Network:    network,
		Quarantine: true,
	})
	if err != nil {
		t.Fatal(err)
	}
	topo, c2, err := nativeCompileEgressACL(nativeEgressCompileRequest{
		Identity:     nativeEgressPolicyTopologyLANV1,
		Target:       target,
		Network:      network,
		Inventory:    &inv,
		ReviewDigest: pr304ReviewDigest(),
		Quarantine:   true,
	})
	if err != nil {
		t.Fatal(err)
	}
	if !c1.Quarantine || !c2.Quarantine {
		t.Fatal("quarantine flag missing from contract")
	}
	for _, acl := range []api.NetworkACLsPost{legacy, topo} {
		if len(acl.Ingress) != 1 || len(acl.Egress) != 1 ||
			acl.Ingress[0].Action != "reject" || acl.Egress[0].Action != "reject" ||
			acl.Egress[0].Destination != "0.0.0.0/0,::/0" {
			t.Fatalf("quarantine ACL not catch-all deny: %+v", acl)
		}
	}
	// Internet flag must not alter quarantine ACL bytes; only the digest.
	withNet, c3, err := nativeCompileEgressACL(nativeEgressCompileRequest{
		Identity:          nativeEgressPolicyLegacyBlockedRangesV1,
		Target:            target,
		Network:           network,
		Quarantine:        true,
		InternetRequested: true,
	})
	if err != nil || !reflect.DeepEqual(withNet.Egress, legacy.Egress) || c3.CanonicalDigest == c1.CanonicalDigest {
		t.Fatal("internet flag must not relax quarantine ACL and must change digest", err)
	}
}

func TestPR304P21LegacyPeersStillUseHistoricalBlockedRanges(t *testing.T) {
	target := NativePrepareTarget{Project: "user-1001", ACL: "bw-pr304-legacy-peer"}
	network := s4b2UnitBridge()
	pair := s4b2TestPair()
	direct, err := nativeACLForVerifiedPeers(target, network, []nativePeerBinding{pair})
	if err != nil {
		t.Fatal(err)
	}
	via, _, err := nativeCompileEgressACL(nativeEgressCompileRequest{
		Identity: nativeEgressPolicyLegacyBlockedRangesV1,
		Target:   target,
		Network:  network,
		Active:   []nativePeerBinding{pair},
	})
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(via, direct) {
		t.Fatal("versioned legacy peer compile diverged from nativeACLForVerifiedPeers")
	}
	if !s4b2CIDRMatches(via.Egress[0].Destination, netip.MustParseAddr("192.168.9.230")) {
		t.Fatal("legacy peer path unexpectedly stopped rejecting RFC1918 LAN")
	}
}
