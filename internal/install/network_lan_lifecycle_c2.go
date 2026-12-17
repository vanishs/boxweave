package install

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/netip"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"time"

	"github.com/vanishs/boxweave/internal/lanpolicy"
)

// Ka experiment C2 (scoped dependencies): lab-only when
// BOXWEAVE_PR304_LAN_C2=1. Routine Ready uses sealed inventory + owned Own
// check + uplink pin presence + durable guard readback, without requiring
// live Foreign/Host catalog equality. Not a product default.

const nativeLANC2SealedInventoryName = "ka-c2-sealed-inventory-v1.json"

func nativeLANC2Enabled() bool {
	return os.Getenv("BOXWEAVE_PR304_LAN_C2") == "1"
}

func nativeLANC2SealedInventoryPathAt(dir string) string {
	return filepath.Join(dir, nativeLANC2SealedInventoryName)
}

func nativeLANLifecycleReadyC2(ctx context.Context) (nativeEgressPolicyIdentity, *nativeLANInstalledPolicy, *lanpolicy.Inventory, error) {
	return nativeLANLifecycleReadyC2At(ctx, nativeLANRouteGuardRootJournalDir, 0)
}

func nativeLANLifecycleReadyC2At(ctx context.Context, dir string, uid uint32) (nativeEgressPolicyIdentity, *nativeLANInstalledPolicy, *lanpolicy.Inventory, error) {
	if lanObserveCountsEnabled() {
		lanObserveReadyCalls.Add(1)
	}
	p, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if errors.Is(err, os.ErrNotExist) {
		id, e := nativeLANLifecycleAdmit(nil, false)
		return id, nil, nil, e
	}
	if err != nil {
		return "", nil, nil, err
	}
	sealed, err := nativeLANC2SealedInventoryLoadOrCapture(ctx, dir, uid, p)
	if err != nil {
		return "", nil, nil, err
	}
	_, guard, err := nativeLANInstalledPlansLoadAt(dir, uid, p)
	if err != nil {
		// Fall back to single reconstruct for guard plan only (still C2 inventory).
		_, guard, _, err = nativeLANReconstructPlansInventory(ctx, p)
		if err != nil {
			return "", nil, nil, err
		}
	}
	if err := nativeLANRouteGuardKernelReadback(ctx, guard); err != nil {
		return "", nil, nil, errors.New("LAN topology C2 refused: live guard unverified")
	}
	if err := nativeLANC2UplinkPinsPresent(ctx, p.Uplinks); err != nil {
		return "", nil, nil, err
	}
	work, err := nativeLANWorkloadSnapshot(ctx, NativePrepareTarget{Project: p.Project, Network: p.Bridge, ACL: "bw-lan-boot"})
	if err != nil {
		return "", nil, nil, err
	}
	if err := nativeLANC2OwnedPrefixesMatch(work.Own, sealed.Own); err != nil {
		return "", nil, nil, err
	}
	// Compile against sealed Foreign/Host; live Foreign churn must not refuse.
	inv := sealed
	if nativeLANInventoryDigest(inv) != p.InventoryDigest {
		return "", nil, nil, errors.New("LAN topology C2 sealed inventory digest drifted from installed policy")
	}
	id, err := nativeLANLifecycleAdmit(&p, true)
	if err != nil {
		return "", nil, nil, err
	}
	return id, &p, &inv, nil
}

func nativeLANC2SealedInventoryLoadOrCapture(ctx context.Context, dir string, uid uint32, p nativeLANInstalledPolicy) (lanpolicy.Inventory, error) {
	var zero lanpolicy.Inventory
	path := nativeLANC2SealedInventoryPathAt(dir)
	if raw, err := os.ReadFile(path); err == nil {
		var inv lanpolicy.Inventory
		if json.Unmarshal(raw, &inv) == nil && nativeLANInventoryDigest(inv) == p.InventoryDigest {
			return inv, nil
		}
	}
	// First capture: full Ready inventory, then seal for subsequent C2 Ready.
	_, _, inv, err := nativeLANLifecycleReadyAt(ctx, dir, uid)
	if err != nil || inv == nil {
		if err == nil {
			err = errors.New("LAN topology C2 seal requires inventory")
		}
		return zero, err
	}
	if nativeLANInventoryDigest(*inv) != p.InventoryDigest {
		return zero, errors.New("LAN topology C2 capture inventory digest mismatch")
	}
	data, err := json.MarshalIndent(*inv, "", "  ")
	if err != nil {
		return zero, err
	}
	data = append(data, '\n')
	tmp := path + ".new"
	_ = os.Remove(tmp)
	if err := os.WriteFile(tmp, data, 0o600); err != nil {
		return zero, err
	}
	if err := os.Rename(tmp, path); err != nil {
		_ = os.Remove(tmp)
		return zero, err
	}
	return *inv, nil
}

func nativeLANC2OwnedPrefixesMatch(live, sealed []netip.Prefix) error {
	if len(live) != 2 || len(sealed) != 2 {
		return errors.New("LAN topology C2 owned prefixes incomplete")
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
		return errors.New("LAN topology C2 owned prefix drifted")
	}
	return nil
}

// nativeLANC2UplinkPinsPresent checks reviewed uplink name/group/address via
// targeted link show (not a full Host route/rule catalog).
func nativeLANC2UplinkPinsPresent(ctx context.Context, want []nativeLANInstalledUplink) error {
	if len(want) == 0 || len(want) > 128 {
		return errors.New("LAN topology C2 uplink review empty or unbounded")
	}
	ctx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	for _, u := range want {
		if !nativeLANNFTIfName.MatchString(u.Name) {
			return fmt.Errorf("LAN topology C2 unsafe uplink name %q", u.Name)
		}
		cmd := exec.CommandContext(ctx, "/usr/sbin/ip", "-j", "-d", "link", "show", "dev", u.Name)
		cmd.Env = []string{"LC_ALL=C"}
		out, err := cmd.Output()
		if err != nil {
			return fmt.Errorf("LAN topology C2 uplink %q missing: %w", u.Name, err)
		}
		var links []nativeLANLink
		if json.Unmarshal(out, &links) != nil || len(links) != 1 {
			return fmt.Errorf("LAN topology C2 uplink %q observation untrusted", u.Name)
		}
		link := links[0]
		if link.Name != u.Name || link.Group != u.Group || link.Address != u.Address {
			return fmt.Errorf("LAN topology C2 uplink %q pin drifted", u.Name)
		}
	}
	return nil
}
