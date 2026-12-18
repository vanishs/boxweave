package install

import (
	"context"
	"errors"
	"os"
	"testing"
)

// TestPR304R2P2ResealSealedInventory is an explicit lab helper: when topology
// policy is already installed without installed-inventory-v1.json, capture once
// via full Ready and seal. Never called from product Ready; env-gated only.
func TestPR304R2P2ResealSealedInventory(t *testing.T) {
	if os.Getenv("BOXWEAVE_PR304_LAN_RESEAL") != "1" {
		t.Skip("BOXWEAVE_PR304_LAN_RESEAL not set")
	}
	if os.Geteuid() != 0 {
		t.Fatal("root required")
	}
	dir := nativeLANRouteGuardRootJournalDir
	p, err := nativeLANInstalledPolicyLoadAt(dir, 0)
	if err != nil {
		t.Fatalf("installed policy required: %v", err)
	}
	if _, err := nativeLANInstalledInventoryLoadAt(dir, 0, p.InventoryDigest); err == nil {
		t.Log("KA_R2P2_RESEAL_ALREADY_PRESENT")
		return
	} else if !errors.Is(err, os.ErrNotExist) {
		t.Fatalf("seal load: %v", err)
	}
	// Explicit full Ready once for reseal only (not product admission path).
	id, policy, inv, err := nativeLANLifecycleReadyFullAt(context.Background(), dir, 0)
	if err != nil {
		t.Fatalf("full Ready for reseal refused: %v", err)
	}
	if policy == nil || inv == nil || id != nativeEgressPolicyTopologyLANV1 {
		t.Fatalf("unexpected Ready triple id=%s policy=%v inv=%v", id, policy != nil, inv != nil)
	}
	if err := nativeLANInstalledInventoryStoreAt(dir, 0, *inv, policy.InventoryDigest); err != nil {
		t.Fatalf("seal store: %v", err)
	}
	if _, err := nativeLANInstalledInventoryLoadAt(dir, 0, policy.InventoryDigest); err != nil {
		t.Fatalf("seal readback: %v", err)
	}
	t.Logf("KA_R2P2_RESEAL_PASS digest=%s", policy.InventoryDigest[:16])
}
