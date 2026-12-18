package install

import (
	"encoding/json"
	"net/netip"
	"os"
	"path/filepath"
	"strings"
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
	// Availability: absent policy + absent residue remains historical
	// unactivated legacy admit (not damaged-state refuse).
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	if _, err := os.Lstat(nativeLANInstalledInventoryPathAt(dir)); !os.IsNotExist(err) {
		t.Fatalf("expected no seal: %v", err)
	}
	id, _, _, err := nativeLANLifecycleReadyAt(t.Context(), dir, uint32(os.Getuid()))
	if err != nil {
		t.Fatal(err)
	}
	if id != nativeEgressPolicyLegacyBlockedRangesV1 {
		t.Fatalf("want legacy unactivated identity, got %q", id)
	}
}

func TestPR304R2P2ReadyRefusesMissingRequiredSeal(t *testing.T) {
	// Damaged-state: InventorySealed transaction evidence without seal file.
	fence, guard := pr304LANWriterPlans(t)
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	uid := uint32(os.Getuid())
	p := pr304LANInstalledPolicy(t, fence, guard)
	p.InventorySealed = true
	if err := nativeLANInstalledPolicyStoreAt(dir, uid, p); err != nil {
		t.Fatal(err)
	}
	_, _, _, err := nativeLANLifecycleReadyAt(t.Context(), dir, uid)
	if err == nil || !strings.Contains(err.Error(), "required inventory seal missing") {
		t.Fatalf("want required-seal refuse, got %v", err)
	}
}

func TestPR304R2P2ReadyHistoricalUnsealedDoesNotUseRequiredSealRefuse(t *testing.T) {
	// Availability: historically unsealed policy (no InventorySealed) with
	// missing seal selects full Ready — not the damaged required-seal refuse.
	fence, guard := pr304LANWriterPlans(t)
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	uid := uint32(os.Getuid())
	p := pr304LANInstalledPolicy(t, fence, guard)
	if p.InventorySealed {
		t.Fatal("fixture must remain historically unsealed")
	}
	if err := nativeLANInstalledPolicyStoreAt(dir, uid, p); err != nil {
		t.Fatal(err)
	}
	_, _, _, err := nativeLANLifecycleReadyAt(t.Context(), dir, uid)
	if err == nil {
		t.Fatal("expected full Ready to fail closed without live topology")
	}
	if strings.Contains(err.Error(), "required inventory seal missing") {
		t.Fatalf("historical unsealed must not use damaged required-seal refuse: %v", err)
	}
}

func TestPR304R2P2ReadyRefusesResidualPlansWithoutPolicy(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	path := nativeLANInstalledGuardPlanPathAt(dir)
	if err := os.WriteFile(path, []byte(`{"table":"bw_lan_deadbeefdeadbeef"}`+"\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	_, _, _, err := nativeLANLifecycleReadyAt(t.Context(), dir, uint32(os.Getuid()))
	if err == nil || !strings.Contains(err.Error(), "residual activation evidence") {
		t.Fatalf("want residual refuse, got %v", err)
	}
}

func TestPR304R2P2ReadyRefusesInterruptedSealWrite(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	dir := t.TempDir()
	if err := os.Chmod(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	uid := uint32(os.Getuid())
	p := pr304LANInstalledPolicy(t, fence, guard)
	p.InventorySealed = true
	if err := nativeLANInstalledPolicyStoreAt(dir, uid, p); err != nil {
		t.Fatal(err)
	}
	// Truncated / non-JSON seal after InventorySealed policy — refuse, never
	// fall back to full Ready or lazy recapture.
	if err := os.WriteFile(nativeLANInstalledInventoryPathAt(dir), []byte("{"), 0o600); err != nil {
		t.Fatal(err)
	}
	_, _, _, err := nativeLANLifecycleReadyAt(t.Context(), dir, uid)
	if err == nil {
		t.Fatal("expected interrupted seal refuse")
	}
	if strings.Contains(err.Error(), "required inventory seal missing") {
		t.Fatalf("truncated seal must refuse via load/tamper path, got %v", err)
	}
}

func TestPR304R2P2UplinkIndexSameNameReplacementVsBootRenumber(t *testing.T) {
	_, _, host, reviewed := nativeLANReconcileFixture(t)
	want, err := nativeLANInstalledUplinksFromLinks(reviewed)
	if err != nil || len(want) != 1 {
		t.Fatalf("uplink fixture: %v %+v", err, want)
	}
	// Legitimate boot renumbering: same name/group/address, new ifindex.
	renumbered := host
	renumbered.Links = append([]nativeLANLink{}, host.Links...)
	for i := range renumbered.Links {
		if renumbered.Links[i].Name == want[0].Name {
			renumbered.Links[i].Index = want[0].Index + 100
		}
	}
	if _, err := nativeLANResolveReviewedUplinks(renumbered, want); err == nil {
		t.Fatal("activation/strict resolve must refuse index-only change")
	}
	if _, err := nativeLANResolveReviewedUplinksAllowIndexDrift(renumbered, want); err != nil {
		t.Fatalf("boot AllowIndexDrift must accept legitimate renumber: %v", err)
	}
	// Same-name replacement: MAC/address changed (and typically index).
	replaced := host
	replaced.Links = append([]nativeLANLink{}, host.Links...)
	for i := range replaced.Links {
		if replaced.Links[i].Name == want[0].Name {
			replaced.Links[i].Index = want[0].Index + 7
			replaced.Links[i].Address = "02:ff:ee:dd:cc:bb"
		}
	}
	if _, err := nativeLANResolveReviewedUplinks(replaced, want); err == nil {
		t.Fatal("strict resolve must refuse same-name replacement")
	}
	if _, err := nativeLANResolveReviewedUplinksAllowIndexDrift(replaced, want); err == nil {
		t.Fatal("AllowIndexDrift must still refuse same-name identity replacement")
	}
}
