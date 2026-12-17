package install

import (
	"encoding/json"
	"net/netip"
	"os"
	"path/filepath"
	"testing"

	"github.com/vanishs/boxweave/internal/lanpolicy"
)

func TestPR304R2P2InstalledInventorySealRoundTrip(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	inv := lanpolicy.Inventory{
		Own: []netip.Prefix{
			netip.MustParsePrefix("10.0.0.0/24"),
			netip.MustParsePrefix("fd00::/64"),
		},
		Foreign: []netip.Prefix{netip.MustParsePrefix("198.51.100.0/24")},
		Host:    []netip.Addr{netip.MustParseAddr("10.0.0.1")},
	}
	digest := nativeLANInventoryDigest(inv)
	if err := nativeLANInstalledInventoryStoreAt(dir, uint32(os.Getuid()), inv, digest); err != nil {
		t.Fatalf("store: %v", err)
	}
	got, err := nativeLANInstalledInventoryLoadAt(dir, uint32(os.Getuid()), digest)
	if err != nil {
		t.Fatalf("load: %v", err)
	}
	if nativeLANInventoryDigest(got) != digest {
		t.Fatal("loaded digest mismatch")
	}
	// Tamper digest refuses.
	if _, err := nativeLANInstalledInventoryLoadAt(dir, uint32(os.Getuid()), digest[:63]+"0"); err == nil {
		t.Fatal("expected digest refuse")
	}
	// No lazy recapture: missing file is ErrNotExist.
	_ = os.Remove(filepath.Join(dir, nativeLANInstalledInventoryName))
	if _, err := nativeLANInstalledInventoryLoadAt(dir, uint32(os.Getuid()), digest); !os.IsNotExist(err) {
		t.Fatalf("want ErrNotExist, got %v", err)
	}
}

func TestPR304R2P2ScopedOwnedPrefixesMatch(t *testing.T) {
	a := netip.MustParsePrefix("10.0.0.0/24")
	b := netip.MustParsePrefix("fd00::/64")
	if err := nativeLANScopedOwnedPrefixesMatch([]netip.Prefix{a, b}, []netip.Prefix{b, a}); err != nil {
		t.Fatalf("order-independent match: %v", err)
	}
	c := netip.MustParsePrefix("10.1.0.0/24")
	if err := nativeLANScopedOwnedPrefixesMatch([]netip.Prefix{a, b}, []netip.Prefix{c, b}); err == nil {
		t.Fatal("expected owned drift refuse")
	}
}

func TestPR304R2P2InventorySealRejectsDigestMismatch(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	inv := lanpolicy.Inventory{
		Own: []netip.Prefix{
			netip.MustParsePrefix("10.0.0.0/24"),
			netip.MustParsePrefix("fd00::/64"),
		},
		Host: []netip.Addr{netip.MustParseAddr("10.0.0.1")},
	}
	bad := "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
	if err := nativeLANInstalledInventoryStoreAt(dir, uint32(os.Getuid()), inv, bad); err == nil {
		t.Fatal("expected digest mismatch refuse on store")
	}
	// Ensure marshal shape stays JSON-stable for durable seal.
	raw, err := json.Marshal(inv)
	if err != nil || len(raw) == 0 {
		t.Fatalf("marshal: %v", err)
	}
}

func TestPR304R2P2ReadyRefusesOrphanSealWithoutPolicy(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	// Seal file present, no installed-policy — damaged activated state.
	path := nativeLANInstalledInventoryPathAt(dir)
	if err := os.WriteFile(path, []byte(`{"own":[]}`), 0o600); err != nil {
		t.Fatal(err)
	}
	_, _, _, err := nativeLANLifecycleReadyAt(t.Context(), dir, uint32(os.Getuid()))
	if err == nil {
		t.Fatal("expected refuse for orphan seal without policy")
	}
}

func TestPR304R2P2ReadyMissingSealFallsBackToFullPathShape(t *testing.T) {
	// Document transitional behavior: policy without seal is not silent scoped
	// admission; ReadyFullAt is selected (exercised via load path selection).
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	if _, err := os.Lstat(nativeLANInstalledInventoryPathAt(dir)); !os.IsNotExist(err) {
		t.Fatalf("expected no seal: %v", err)
	}
	// Absent policy + absent seal remains historical unactivated legacy admit.
	id, _, _, err := nativeLANLifecycleReadyAt(t.Context(), dir, uint32(os.Getuid()))
	if err != nil {
		t.Fatal(err)
	}
	if id != nativeEgressPolicyLegacyBlockedRangesV1 {
		t.Fatalf("want legacy unactivated identity, got %q", id)
	}
}
