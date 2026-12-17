package install

import (
	"errors"
	"fmt"
	"net/netip"
	"reflect"
	"slices"
	"strings"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/lanpolicy"
)

// nativeEgressCompileRequest selects an explicit policy identity. Legacy
// verification must not receive topology inventory evidence. Topology
// compilation refuses missing inventory or review digests.
//
// InternetRequested is recorded in the contract digest only. Per-NIC default
// egress remains the internet switch; this compiler does not rewrite it.
// Quarantine forces catch-all reject regardless of identity.
type nativeEgressCompileRequest struct {
	Identity          nativeEgressPolicyIdentity
	Target            NativePrepareTarget
	Network           *api.Network
	Active            []nativePeerBinding
	Revoked           []nativePeerBinding
	Inventory         *lanpolicy.Inventory
	ReviewDigest      string
	Quarantine        bool
	InternetRequested bool
}

// nativeCompileEgressACL is the versioned ACL compiler. It does not mutate
// production create/lifecycle callers. Legacy constants and
// nativePrepareACL / nativeACLPrivateEgressSafe remain historical verifiers.
func nativeCompileEgressACL(req nativeEgressCompileRequest) (api.NetworkACLsPost, nativeEgressPolicyContract, error) {
	var zero api.NetworkACLsPost
	var contract nativeEgressPolicyContract
	if !nativeEgressPolicyIdentitySupported(req.Identity) {
		return zero, contract, errors.New("unsupported native egress policy identity")
	}
	if req.Network == nil || req.Target.ACL == "" {
		return zero, contract, errors.New("egress compile target or network missing")
	}
	contract.Identity = req.Identity
	contract.Quarantine = req.Quarantine
	contract.InternetRequested = req.InternetRequested

	switch req.Identity {
	case nativeEgressPolicyLegacyBlockedRangesV1:
		if err := nativeEgressPolicyAdmitLegacy(req.Inventory, req.ReviewDigest); err != nil {
			return zero, contract, err
		}
		acl, err := nativeCompileLegacyEgressACL(req)
		if err != nil {
			return zero, contract, err
		}
		contract.CompiledDigest = nativePrepareStateDigest("native-egress-compiled-legacy-v1", acl.Egress, acl.Ingress)
		contract.CanonicalDigest = nativeEgressPolicyCanonicalDigest(contract)
		return acl, contract, nil

	case nativeEgressPolicyTopologyLANV1:
		if err := nativeEgressPolicyAdmitTopology(req.Inventory, req.ReviewDigest); err != nil {
			return zero, contract, err
		}
		normalized, err := nativeLANNormalizeInventoryPeers(*req.Inventory, req.Active, req.Revoked)
		if err != nil {
			return zero, contract, err
		}
		req.Inventory = &normalized
		contract.InventoryDigest = nativeLANInventoryDigest(normalized)
		contract.ReviewDigest = req.ReviewDigest
		acl, policy, err := nativeCompileTopologyEgressACL(req)
		if err != nil {
			return zero, contract, err
		}
		contract.CompiledDigest = nativePrepareStateDigest("native-egress-compiled-topology-v1", policy, acl.Egress, acl.Ingress)
		contract.CanonicalDigest = nativeEgressPolicyCanonicalDigest(contract)
		return acl, contract, nil
	default:
		return zero, contract, errors.New("unsupported native egress policy identity")
	}
}

func nativeCompileLegacyEgressACL(req nativeEgressCompileRequest) (api.NetworkACLsPost, error) {
	if req.Quarantine {
		return nativeCompileQuarantineACL(req.Target, req.Network)
	}
	return nativeScopedACLWithDeniedPeers(req.Target, req.Network, req.Active, req.Revoked)
}

func nativeCompileQuarantineACL(t NativePrepareTarget, nw *api.Network) (api.NetworkACLsPost, error) {
	// Preserve gateway/protocol handling from the historical prepare path,
	// then replace rules with catch-all deny so an overridden internet
	// action cannot unquarantine a pending NIC.
	acl, err := nativePrepareACL(t, nw)
	if err != nil {
		return acl, err
	}
	acl.Description = "BoxWeave scoped v2 quarantine only"
	acl.Ingress = []api.NetworkACLRule{{Action: "reject", State: "enabled", Source: "0.0.0.0/0,::/0"}}
	acl.Egress = []api.NetworkACLRule{{Action: "reject", State: "enabled", Destination: "0.0.0.0/0,::/0"}}
	return acl, nil
}

func nativeLANNormalizeInventoryPeers(inv lanpolicy.Inventory, active, revoked []nativePeerBinding) (lanpolicy.Inventory, error) {
	if len(inv.PeerEndpoints) == 0 {
		inv.PeerEndpoints = nativeLANPeerEndpoints(active, revoked)
		return inv, nil
	}
	if err := nativeLANPeerEndpointsMatch(inv.PeerEndpoints, active, revoked); err != nil {
		return lanpolicy.Inventory{}, err
	}
	return inv, nil
}

func nativeCompileTopologyEgressACL(req nativeEgressCompileRequest) (api.NetworkACLsPost, lanpolicy.Policy, error) {
	var zero api.NetworkACLsPost
	var zeroPolicy lanpolicy.Policy
	if req.Quarantine {
		acl, err := nativeCompileQuarantineACL(req.Target, req.Network)
		return acl, zeroPolicy, err
	}
	inv := *req.Inventory
	policy, err := lanpolicy.Compile(inv)
	if err != nil {
		return zero, zeroPolicy, err
	}
	if err := nativeLANTopologyBridgeMatches(req.Network, inv); err != nil {
		return zero, zeroPolicy, err
	}
	base := api.NetworkACLsPost{
		NetworkACLPost: api.NetworkACLPost{Name: req.Target.ACL},
		NetworkACLPut: api.NetworkACLPut{
			Description: "BoxWeave topology-lan-v1 exclusive to " + req.Target.Project,
			Ingress:     []api.NetworkACLRule{},
			Egress: []api.NetworkACLRule{
				{Action: "reject", State: "enabled", Destination: nativeLANJoinPrefixes(policy.RejectIPv4),
					Description: "Deny topology-protected IPv4 destinations; LAN/WAN use NIC internet switch"},
				{Action: "reject", State: "enabled", Destination: nativeLANJoinPrefixes(policy.RejectIPv6),
					Description: "Deny topology-protected IPv6 destinations; preserve independent RA/ND controls"},
			},
			Config: api.ConfigMap{},
		},
	}
	if len(req.Active) == 0 && len(req.Revoked) == 0 {
		return base, policy, nil
	}
	// Reuse the legacy peer validation and directional allow/drop shaping
	// against the topology reject base. nativeACLForVerifiedPeers cannot be
	// called here: it rewrites the first two rules from legacy blocked ranges.
	validated, err := nativeACLForVerifiedPeers(req.Target, req.Network, append(slices.Clone(req.Active), req.Revoked...))
	if err != nil {
		return zero, zeroPolicy, err
	}
	// Keep topology reject destinations; copy only the peer allow rules
	// that nativeACLForVerifiedPeers appended after the two base rejects.
	if len(validated.Egress) < 2 {
		return zero, zeroPolicy, errors.New("peer compiler lost base reject rules")
	}
	base.Ingress = append(base.Ingress, validated.Ingress...)
	base.Egress = append(base.Egress, validated.Egress[2:]...)
	if len(req.Revoked) == 0 {
		return base, policy, nil
	}
	withDrops, err := nativeTopologyApplyRevokedDrops(base, req.Active, req.Revoked)
	if err != nil {
		return zero, zeroPolicy, err
	}
	return withDrops, policy, nil
}

func nativeTopologyApplyRevokedDrops(base api.NetworkACLsPost, active, revoked []nativePeerBinding) (api.NetworkACLsPost, error) {
	live := map[string]bool{}
	for _, p := range active {
		live[p.SourceUUID+"/"+p.TargetUUID] = true
	}
	removed := map[string]bool{}
	drops := map[string]api.NetworkACLRule{}
	for _, p := range revoked {
		for _, f := range []struct {
			x, y netip.Addr
			bits int
		}{{p.SourceIPv4, p.TargetIPv4, 32}, {p.SourceIPv6, p.TargetIPv6, 128}} {
			removed[exactPeerRuleKey(f.x, f.y, f.bits)] = true
			if live[p.TargetUUID+"/"+p.SourceUUID] {
				continue
			}
			for _, q := range [][2]netip.Addr{{f.x, f.y}, {f.y, f.x}} {
				k := exactPeerRuleKey(q[0], q[1], f.bits)
				drops[k] = api.NetworkACLRule{
					Action: "drop", State: "enabled",
					Source:      fmt.Sprintf("%s/%d", q[0], f.bits),
					Destination: fmt.Sprintf("%s/%d", q[1], f.bits),
					Description: "BoxWeave scoped pair inactive; exact guard independently enforced",
				}
			}
		}
	}
	filter := func(rules []api.NetworkACLRule) []api.NetworkACLRule {
		out := make([]api.NetworkACLRule, 0, len(rules))
		for _, r := range rules {
			if r.Action != "allow" || !removed[r.Source+"|"+r.Destination] {
				out = append(out, r)
			}
		}
		keys := make([]string, 0, len(drops))
		for k := range drops {
			keys = append(keys, k)
		}
		slices.SortFunc(keys, strings.Compare)
		for _, k := range keys {
			out = append(out, drops[k])
		}
		return out
	}
	base.Ingress = filter(base.Ingress)
	base.Egress = filter(base.Egress)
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

func nativeLANPeerEndpointsMatch(endpoints []netip.Addr, active, revoked []nativePeerBinding) error {
	want := nativeLANPeerEndpoints(active, revoked)
	got := slices.Clone(endpoints)
	slices.SortFunc(got, func(a, b netip.Addr) int { return a.Compare(b) })
	if !slices.Equal(got, want) {
		return errors.New("topology peer endpoints disagree with scoped bindings")
	}
	return nil
}

func nativeLANTopologyBridgeMatches(nw *api.Network, inv lanpolicy.Inventory) error {
	if nw == nil || nw.Type != "bridge" || !nw.Managed || nw.Status != "Created" {
		return errors.New("selected native network not a live managed bridge")
	}
	p4, e4 := netip.ParsePrefix(nw.Config["ipv4.address"])
	p6, e6 := netip.ParsePrefix(nw.Config["ipv6.address"])
	if e4 != nil || e6 != nil {
		return errors.New("bridge prefix unavailable for topology ACL")
	}
	p4, p6 = p4.Masked(), p6.Masked()
	var own4, own6 netip.Prefix
	for _, p := range inv.Own {
		if p.Addr().Is4() {
			own4 = p
		} else {
			own6 = p
		}
	}
	if own4 != p4 || own6 != p6 {
		return errors.New("topology inventory own prefixes disagree with bridge")
	}
	return nil
}

// nativeEgressPolicyVerifyLegacy keeps the historical verifier authoritative
// for installed legacy ACLs. Topology identity must not pass this check.
func nativeEgressPolicyVerifyLegacy(acl *api.NetworkACL, network *api.Network) bool {
	return nativeACLPrivateEgressSafe(acl, network)
}

// nativeEgressPolicyVerifyCompiled checks an ACL against an explicit contract
// and exact compiled expectation. Mixed identity evidence is refused.
func nativeEgressPolicyVerifyCompiled(acl *api.NetworkACL, expected api.NetworkACLsPost, contract nativeEgressPolicyContract) error {
	if acl == nil {
		return errors.New("missing ACL for egress policy verification")
	}
	if !nativeEgressPolicyIdentitySupported(contract.Identity) {
		return errors.New("unsupported native egress policy identity")
	}
	if contract.CanonicalDigest == "" || contract.CanonicalDigest != nativeEgressPolicyCanonicalDigest(contract) {
		return errors.New("egress policy canonical digest mismatch")
	}
	if acl.Name != expected.Name {
		return errors.New("egress policy ACL name mismatch")
	}
	if !reflect.DeepEqual(acl.Egress, expected.Egress) || !reflect.DeepEqual(acl.Ingress, expected.Ingress) {
		return errors.New("egress policy ACL rules disagree with compiled contract")
	}
	switch contract.Identity {
	case nativeEgressPolicyLegacyBlockedRangesV1:
		if contract.InventoryDigest != "" || contract.ReviewDigest != "" {
			return errors.New("legacy contract carries topology evidence")
		}
	case nativeEgressPolicyTopologyLANV1:
		if contract.InventoryDigest == "" || contract.ReviewDigest == "" {
			return errors.New("topology contract missing inventory or review digest")
		}
	}
	return nil
}
