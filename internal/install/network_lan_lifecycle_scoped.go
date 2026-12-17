package install

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/netip"
	"os/exec"
	"slices"
	"time"

	"github.com/vanishs/boxweave/internal/lanpolicy"
)

// R2-P2 scoped Ready: when an explicitly sealed inventory is present under the
// durable installed policy, routine admission uses that sealed Foreign/Host
// catalog plus live owned-prefix, uplink-pin and guard witnesses. Unrelated
// Host/foreign NIC churn must not refuse Ready via full-inventory equality.
// Missing or tampered seals are never silently recaptured here.

func nativeLANLifecycleReadyScopedAt(ctx context.Context, dir string, uid uint32, p nativeLANInstalledPolicy) (nativeEgressPolicyIdentity, *nativeLANInstalledPolicy, *lanpolicy.Inventory, error) {
	// Ready-call observe counter is owned by nativeLANLifecycleReadyAt.
	sealed, err := nativeLANInstalledInventoryLoadAt(dir, uid, p.InventoryDigest)
	if err != nil {
		return "", nil, nil, err
	}
	_, guard, err := nativeLANInstalledPlansLoadAt(dir, uid, p)
	if err != nil {
		// Scoped Ready requires durable plans written at activate/migrate.
		// Do not reconstruct a full Host inventory equality path here.
		return "", nil, nil, fmt.Errorf("LAN topology scoped Ready durable plans unavailable: %w", err)
	}
	if err := nativeLANRouteGuardKernelReadback(ctx, guard); err != nil {
		return "", nil, nil, errors.New("LAN topology scoped Ready refused: live guard unverified")
	}
	if err := nativeLANScopedUplinkPinsPresent(ctx, p.Uplinks); err != nil {
		return "", nil, nil, err
	}
	// Retained global-ish query: project/network workload snapshot (Own only).
	// Scoped Ready does not consume Foreign/Host catalogs from this snapshot;
	// measure and keep until an owned-bridge-only Own observer replaces it.
	work, err := nativeLANWorkloadSnapshot(ctx, NativePrepareTarget{Project: p.Project, Network: p.Bridge, ACL: "bw-lan-boot"})
	if err != nil {
		return "", nil, nil, err
	}
	if err := nativeLANScopedOwnedPrefixesMatch(work.Own, sealed.Own); err != nil {
		return "", nil, nil, err
	}
	inv := sealed
	if nativeLANInventoryDigest(inv) != p.InventoryDigest {
		return "", nil, nil, errors.New("LAN topology scoped Ready sealed inventory digest drifted from installed policy")
	}
	id, err := nativeLANLifecycleAdmit(&p, true)
	if err != nil {
		return "", nil, nil, err
	}
	return id, &p, &inv, nil
}

func nativeLANScopedOwnedPrefixesMatch(live, sealed []netip.Prefix) error {
	if len(live) != 2 || len(sealed) != 2 {
		return errors.New("LAN topology scoped Ready owned prefixes incomplete")
	}
	a := append([]netip.Prefix(nil), live...)
	b := append([]netip.Prefix(nil), sealed...)
	sortFn := func(x, y netip.Prefix) int {
		if c := x.Addr().Compare(y.Addr()); c != 0 {
			return c
		}
		return x.Bits() - y.Bits()
	}
	slices.SortFunc(a, sortFn)
	slices.SortFunc(b, sortFn)
	if !slices.Equal(a, b) {
		return errors.New("LAN topology scoped Ready owned prefix drifted")
	}
	return nil
}

// nativeLANScopedUplinkPinsPresent checks reviewed uplink name/group/address
// via targeted link show (not a full Host route/rule catalog).
func nativeLANScopedUplinkPinsPresent(ctx context.Context, want []nativeLANInstalledUplink) error {
	if len(want) == 0 || len(want) > 128 {
		return errors.New("LAN topology scoped Ready uplink review empty or unbounded")
	}
	ctx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	for _, u := range want {
		if !nativeLANNFTIfName.MatchString(u.Name) {
			return fmt.Errorf("LAN topology scoped Ready unsafe uplink name %q", u.Name)
		}
		cmd := exec.CommandContext(ctx, "/usr/sbin/ip", "-j", "-d", "link", "show", "dev", u.Name)
		cmd.Env = []string{"LC_ALL=C"}
		out, err := cmd.Output()
		if err != nil {
			return fmt.Errorf("LAN topology scoped Ready uplink %q missing: %w", u.Name, err)
		}
		var links []nativeLANLink
		if json.Unmarshal(out, &links) != nil || len(links) != 1 {
			return fmt.Errorf("LAN topology scoped Ready uplink %q observation untrusted", u.Name)
		}
		link := links[0]
		if link.Name != u.Name || link.Group != u.Group || link.Address != u.Address {
			return fmt.Errorf("LAN topology scoped Ready uplink %q pin drifted", u.Name)
		}
	}
	return nil
}
