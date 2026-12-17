package install

import (
	"errors"
	"net/netip"
	"slices"

	"github.com/vanishs/boxweave/internal/lanpolicy"
)

// nativeEgressPolicyIdentity is an explicit stored policy version.
// Never infer identity from an ACL description, UsedBy list or destination
// CIDR shape. Historical receipts remain bound to the legacy verifier.
type nativeEgressPolicyIdentity string

const (
	// nativeEgressPolicyLegacyBlockedRangesV1 is the installed v1.7.x
	// RFC1918/CGNAT/ULA reject contract verified by nativePrepareACL.
	nativeEgressPolicyLegacyBlockedRangesV1 nativeEgressPolicyIdentity = "legacy-blocked-ranges-v1"
	// nativeEgressPolicyTopologyLANV1 is the topology-based candidate.
	// Activation still requires the separate root guard writer (P2.2+).
	nativeEgressPolicyTopologyLANV1 nativeEgressPolicyIdentity = "topology-lan-v1"
)

// nativeEgressPolicyContract is the fail-closed admission record for one
// compiled ACL snapshot. Digests use nativePrepareStateDigest framing so
// historical receipt interpretation stays independent of ACL text.
type nativeEgressPolicyContract struct {
	Identity          nativeEgressPolicyIdentity `json:"identity"`
	InventoryDigest   string                     `json:"inventory_digest"`
	ReviewDigest      string                     `json:"review_digest"`
	CompiledDigest    string                     `json:"compiled_digest"`
	CanonicalDigest   string                     `json:"canonical_digest"`
	Quarantine        bool                       `json:"quarantine"`
	InternetRequested bool                       `json:"internet_requested"`
}

func nativeEgressPolicyIdentitySupported(id nativeEgressPolicyIdentity) bool {
	switch id {
	case nativeEgressPolicyLegacyBlockedRangesV1, nativeEgressPolicyTopologyLANV1:
		return true
	default:
		return false
	}
}

func nativeEgressPolicyAdmitLegacy(inventory *lanpolicy.Inventory, reviewDigest string) error {
	if inventory != nil || reviewDigest != "" {
		return errors.New("legacy egress policy refuses topology inventory or review evidence")
	}
	return nil
}

func nativeEgressPolicyAdmitTopology(inventory *lanpolicy.Inventory, reviewDigest string) error {
	if inventory == nil || reviewDigest == "" {
		return errors.New("topology egress policy requires inventory and review digests")
	}
	if len(reviewDigest) != 64 {
		return errors.New("topology review digest must be sha256 hex")
	}
	for _, c := range reviewDigest {
		if (c < '0' || c > '9') && (c < 'a' || c > 'f') {
			return errors.New("topology review digest must be sha256 hex")
		}
	}
	return nil
}

func nativeLANInventoryDigest(in lanpolicy.Inventory) string {
	type wire struct {
		Own, Foreign []string
		Host, Peer   []string
	}
	w := wire{
		Own:     make([]string, 0, len(in.Own)),
		Foreign: make([]string, 0, len(in.Foreign)),
		Host:    make([]string, 0, len(in.Host)),
		Peer:    make([]string, 0, len(in.PeerEndpoints)),
	}
	own := slices.Clone(in.Own)
	foreign := slices.Clone(in.Foreign)
	host := slices.Clone(in.Host)
	peer := slices.Clone(in.PeerEndpoints)
	slices.SortFunc(own, func(a, b netip.Prefix) int {
		if c := a.Addr().Compare(b.Addr()); c != 0 {
			return c
		}
		return a.Bits() - b.Bits()
	})
	slices.SortFunc(foreign, func(a, b netip.Prefix) int {
		if c := a.Addr().Compare(b.Addr()); c != 0 {
			return c
		}
		return a.Bits() - b.Bits()
	})
	slices.SortFunc(host, func(a, b netip.Addr) int { return a.Compare(b) })
	slices.SortFunc(peer, func(a, b netip.Addr) int { return a.Compare(b) })
	for _, p := range own {
		w.Own = append(w.Own, p.String())
	}
	for _, p := range foreign {
		w.Foreign = append(w.Foreign, p.String())
	}
	for _, a := range host {
		w.Host = append(w.Host, a.String())
	}
	for _, a := range peer {
		w.Peer = append(w.Peer, a.String())
	}
	return nativePrepareStateDigest("native-lan-inventory-v1", w)
}

func nativeEgressPolicyCanonicalDigest(c nativeEgressPolicyContract) string {
	return nativePrepareStateDigest(
		"native-egress-policy-contract-v1",
		c.Identity,
		c.InventoryDigest,
		c.ReviewDigest,
		c.CompiledDigest,
		c.Quarantine,
		c.InternetRequested,
	)
}
