package install

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func pr304LANInstalledPolicy(t *testing.T, fence, guard nativeLANRouteGuardPlan) nativeLANInstalledPolicy {
	t.Helper()
	return nativeLANInstalledPolicy{
		Schema:          1,
		Identity:        nativeEgressPolicyTopologyLANV1,
		Project:         "user-1001",
		Bridge:          "incusbr-1001",
		HostSHA256:      strings.Repeat("a", 64),
		InventoryDigest: strings.Repeat("b", 64),
		ReviewDigest:    strings.Repeat("c", 64),
		FenceSHA256:     fence.DigestSHA256,
		GuardSHA256:     guard.DigestSHA256,
		Table:           fence.Table,
	}
}

func TestPR304P23InstalledPolicyStoreLoadAndRefuseTamper(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	dir := filepath.Join(t.TempDir(), "lan-installed")
	uid := uint32(os.Geteuid())
	p := pr304LANInstalledPolicy(t, fence, guard)
	if err := nativeLANInstalledPolicyStoreAt(dir, uid, p); err != nil {
		t.Fatal(err)
	}
	got, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if err != nil || got != p {
		t.Fatalf("installed policy round-trip failed: %+v %v", got, err)
	}
	if err := nativeLANInstalledPolicyStoreAt(dir, uid, p); err == nil {
		t.Fatal("duplicate installed policy accepted")
	}
	bad := p
	bad.Identity = nativeEgressPolicyLegacyBlockedRangesV1
	dir2 := filepath.Join(t.TempDir(), "lan-installed-bad")
	if err := nativeLANInstalledPolicyStoreAt(dir2, uid, bad); err == nil {
		t.Fatal("legacy identity stored as topology installed policy")
	}
	_, err = nativeLANInstalledPolicyLoadAt(filepath.Join(t.TempDir(), "missing"), uid)
	if !errors.Is(err, os.ErrNotExist) {
		t.Fatal("missing installed policy should be ErrNotExist", err)
	}
}

func TestPR304P23BootRestoreFenceFirstAndAbsentLegacy(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	uid := uint32(os.Geteuid())
	absentDir := filepath.Join(t.TempDir(), "lan-absent")
	if err := nativeLANRouteGuardBootRestore(context.Background(), absentDir, uid, fence, guard, nil, nil, nil); err != nil {
		t.Fatal("absent policy must keep legacy boot path", err)
	}

	dir := filepath.Join(t.TempDir(), "lan-boot")
	if err := nativeLANInstalledPolicyStoreAt(dir, uid, pr304LANInstalledPolicy(t, fence, guard)); err != nil {
		t.Fatal(err)
	}
	presence := nativeLANRouteGuardAbsent
	current := ""
	writes := 0
	observe := func(context.Context, string) (nativeLANRouteGuardPresence, string, error) {
		return presence, current, nil
	}
	witness := func(_ context.Context, plan nativeLANRouteGuardPlan) error {
		if current != plan.DigestSHA256 {
			return errors.New("witness mismatch")
		}
		return nil
	}
	write := func(_ context.Context, script string) error {
		writes++
		if strings.HasPrefix(script, "delete table inet ") {
			current = guard.DigestSHA256
			presence = nativeLANRouteGuardPresent
			return nil
		}
		current = fence.DigestSHA256
		presence = nativeLANRouteGuardPresent
		return nil
	}
	if err := nativeLANRouteGuardBootRestore(context.Background(), dir, uid, fence, guard, observe, witness, write); err != nil || writes != 2 {
		t.Fatalf("boot restore failed: %v writes=%d", err, writes)
	}
	wrongFence := fence
	wrongFence.DigestSHA256 = strings.Repeat("0", 64)
	if err := nativeLANRouteGuardBootRestore(context.Background(), dir, uid, wrongFence, guard, observe, witness, write); err == nil {
		t.Fatal("boot restore accepted disagreeing fence digest")
	}
}

func TestPR304P23BootHookAbsentKeepsLegacy(t *testing.T) {
	// Production uses the fixed root journal path. On ordinary developer
	// workspaces it is absent, so the hook must keep legacy peer-only boot.
	if err := scopedLANGuardBootAfterPeer(context.Background()); err != nil {
		t.Fatal("absent topology policy must not change legacy boot", err)
	}
}
