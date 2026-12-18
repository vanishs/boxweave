package install

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
)

func pr304LANInstalledPolicy(t *testing.T, fence, guard nativeLANRouteGuardPlan) nativeLANInstalledPolicy {
	t.Helper()
	target, _, _, reviewed := nativeLANReconcileFixture(t)
	work, _, top := nativeLANRouteFixture(t)
	uplinks, err := nativeLANInstalledUplinksFromLinks(reviewed)
	if err != nil {
		t.Fatal(err)
	}
	return nativeLANInstalledPolicy{
		Schema:          1,
		Identity:        nativeEgressPolicyTopologyLANV1,
		Project:         target.Project,
		Bridge:          target.Network,
		HostSHA256:      strings.Repeat("a", 64),
		InventoryDigest: nativeLANInventoryDigest(nativeLANInventoryForPolicy(work, top)),
		ReviewDigest:    nativeLANUplinkReviewDigest(uplinks),
		FenceSHA256:     fence.DigestSHA256,
		GuardSHA256:     guard.DigestSHA256,
		Table:           fence.Table,
		Uplinks:         uplinks,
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
	if err != nil || !reflect.DeepEqual(got, p) {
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
	mismatch := p
	mismatch.ReviewDigest = strings.Repeat("d", 64)
	dir3 := filepath.Join(t.TempDir(), "lan-installed-digest")
	if err := nativeLANInstalledPolicyStoreAt(dir3, uid, mismatch); err == nil {
		t.Fatal("uplink review digest mismatch accepted")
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

func TestPR304P23ReconstructPlansMatchInstalled(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	target, _, _, reviewed := nativeLANReconcileFixture(t)
	work, host, top := nativeLANRouteFixture(t)
	uplinks, err := nativeLANInstalledUplinksFromLinks(reviewed)
	if err != nil {
		t.Fatal(err)
	}
	p := nativeLANInstalledPolicy{
		Schema:          1,
		Identity:        nativeEgressPolicyTopologyLANV1,
		Project:         target.Project,
		Bridge:          target.Network,
		HostSHA256:      strings.Repeat("a", 64),
		InventoryDigest: nativeLANInventoryDigest(nativeLANInventoryForPolicy(work, top)),
		ReviewDigest:    nativeLANUplinkReviewDigest(uplinks),
		FenceSHA256:     fence.DigestSHA256,
		GuardSHA256:     guard.DigestSHA256,
		Table:           fence.Table,
		Uplinks:         uplinks,
	}
	gotFence, gotGuard, err := nativeLANReconstructPlansFrom(p, p.HostSHA256, work, host)
	if err != nil {
		t.Fatal(err)
	}
	if gotFence.DigestSHA256 != fence.DigestSHA256 || gotGuard.DigestSHA256 != guard.DigestSHA256 {
		t.Fatalf("reconstruct digests drifted: fence=%s/%s guard=%s/%s",
			gotFence.DigestSHA256, fence.DigestSHA256, gotGuard.DigestSHA256, guard.DigestSHA256)
	}
	drifted := p
	drifted.InventoryDigest = strings.Repeat("e", 64)
	if _, _, err := nativeLANReconstructPlansFrom(drifted, drifted.HostSHA256, work, host); err == nil {
		t.Fatal("inventory drift accepted")
	}
	hostDrift := host
	hostDrift.Links = append([]nativeLANLink{}, host.Links...)
	hostDrift.Links[1].Address = "02:ff:ff:ff:ff:ff"
	if _, _, err := nativeLANReconstructPlansFrom(p, p.HostSHA256, work, hostDrift); err == nil {
		t.Fatal("uplink address drift accepted")
	}
	if _, _, err := nativeLANReconstructPlansFrom(p, strings.Repeat("f", 64), work, host); err == nil {
		t.Fatal("host identity drift accepted")
	}
}

func TestPR304P23PresentPolicyBootFailsClosedWithoutDurablePlans(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	uid := uint32(os.Geteuid())
	dir := filepath.Join(t.TempDir(), "lan-boot-fail-closed")
	policy := pr304LANInstalledPolicy(t, fence, guard)
	if err := nativeLANInstalledPolicyStoreAt(dir, uid, policy); err != nil {
		t.Fatal(err)
	}
	err := scopedLANGuardBootAfterPeerAt(context.Background(), dir, uid)
	if _, bridgeErr := os.Lstat("/sys/class/net/" + policy.Bridge); errors.Is(bridgeErr, os.ErrNotExist) {
		// Guard boot defers LAN restore until the Incus-managed bridge exists.
		if err != nil {
			t.Fatalf("absent bridge must defer LAN boot, not fail: %v", err)
		}
		return
	}
	if err == nil {
		t.Fatal("present topology policy must refuse boot without durable plans when Incus is inactive")
	}
	if !strings.Contains(err.Error(), "LAN boot durable plans absent") &&
		!strings.Contains(err.Error(), "LAN boot reconstruction refused") &&
		!strings.Contains(err.Error(), "LAN boot plan seal refused") {
		t.Fatalf("unexpected fail-closed error: %v", err)
	}
}

func TestPR304P23BootFromDurablePlansWithoutIncus(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	uid := uint32(os.Geteuid())
	dir := filepath.Join(t.TempDir(), "lan-boot-durable")
	policy := pr304LANInstalledPolicy(t, fence, guard)
	if err := nativeLANInstalledPolicyStoreAt(dir, uid, policy); err != nil {
		t.Fatal(err)
	}
	if err := nativeLANInstalledPlansStoreAt(dir, uid, policy, fence, guard); err != nil {
		t.Fatal(err)
	}
	presence := nativeLANRouteGuardAbsent
	current := ""
	writes := 0
	// Override live adapters by calling BootRestore directly: durable load
	// must succeed even when Incus is inactive (no socket dial).
	gotFence, gotGuard, err := nativeLANInstalledPlansLoadAt(dir, uid, policy)
	if err != nil || gotFence.DigestSHA256 != fence.DigestSHA256 || gotGuard.DigestSHA256 != guard.DigestSHA256 {
		t.Fatalf("durable plan load failed: %v", err)
	}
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
	if err := nativeLANRouteGuardBootRestore(context.Background(), dir, uid, gotFence, gotGuard, observe, witness, write); err != nil || writes != 2 {
		t.Fatalf("durable boot restore failed: %v writes=%d", err, writes)
	}
}

func TestPR304P23LANTablePresentInventory(t *testing.T) {
	table := "bw_lan_" + strings.Repeat("a", 16)
	raw := []byte(`{"nftables":[{"metainfo":{"version":"1.0.9","release_name":"", "json_schema_version":1}},{"table":{"family":"inet","name":"` + table + `","handle":1}}]}`)
	found, err := nativeLANRouteGuardTablePresent(raw, table)
	if err != nil || !found {
		t.Fatalf("expected owned LAN table present: found=%v err=%v", found, err)
	}
	absent := []byte(`{"nftables":[{"metainfo":{"version":"1.0.9","release_name":"","json_schema_version":1}},{"table":{"family":"inet","name":"filter","handle":2}}]}`)
	found, err = nativeLANRouteGuardTablePresent(absent, table)
	if err != nil || found {
		t.Fatalf("expected LAN table absent: found=%v err=%v", found, err)
	}
	stale := []byte(`{"nftables":[{"metainfo":{"version":"1.0.9","release_name":"","json_schema_version":1}},{"table":{"family":"inet","name":"bw_lan_` + strings.Repeat("b", 16) + `","handle":3}}]}`)
	if _, err := nativeLANRouteGuardTablePresent(stale, table); err == nil {
		t.Fatal("stale foreign bw_lan table accepted")
	}
	if _, err := nativeLANRouteGuardTablePresent(raw, "bw_pg_"+strings.Repeat("a", 16)); err == nil {
		t.Fatal("peer table name accepted by LAN inventory")
	}
}

func TestPR304R2P4BootForeignTableLeftIntact(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	p := pr304LANInstalledPolicy(t, fence, guard)
	writes := 0
	observe := func(context.Context, string) (nativeLANRouteGuardPresence, string, error) {
		return nativeLANRouteGuardForeign, "", nil
	}
	witness := func(context.Context, nativeLANRouteGuardPlan) error { return nil }
	write := func(context.Context, string) error {
		writes++
		return errors.New("write must not run for unproven occupancy")
	}
	// InstallOnce refuses FOREIGN with typed sentinel and never writes.
	if _, err := nativeLANRouteGuardInstallOnce(context.Background(), fence, guard, observe, witness, write); !errors.Is(err, errLANRouteGuardForeignTable) || writes != 0 {
		t.Fatalf("FOREIGN must be typed refuse with zero writes: writes=%d err=%v", writes, err)
	}
	// Unproven table name (policy table ≠ plan table) must leave occupancy.
	bad := p
	bad.Table = "bw_lan_" + strings.Repeat("f", 16)
	err := nativeLANRouteGuardBootReplaceOwnedStale(context.Background(), bad, fence, guard, observe, witness, write)
	if err == nil || writes != 0 {
		t.Fatalf("unproven table replace must refuse without write: writes=%d err=%v", writes, err)
	}
}

func TestPR304R2P4BootOwnedStaleReplaceFenceFirst(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	p := pr304LANInstalledPolicy(t, fence, guard)
	presence := nativeLANRouteGuardForeign
	current := "stale"
	var wrote []string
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
		wrote = append(wrote, script)
		if strings.HasPrefix(script, "delete table inet ") && strings.Contains(script, "table inet "+fence.Table+" {") {
			if len(wrote) == 1 {
				current = fence.DigestSHA256
				presence = nativeLANRouteGuardPresent
				return nil
			}
			current = guard.DigestSHA256
			presence = nativeLANRouteGuardPresent
			return nil
		}
		return errors.New("unexpected batch")
	}
	if err := nativeLANRouteGuardBootReplaceOwnedStale(context.Background(), p, fence, guard, observe, witness, write); err != nil {
		t.Fatal(err)
	}
	if len(wrote) != 2 || !strings.HasPrefix(wrote[0], "delete table inet "+fence.Table+"\n") ||
		!strings.HasPrefix(wrote[1], "delete table inet "+guard.Table+"\n") {
		t.Fatalf("want reclaim then replace: %#v", wrote)
	}
	if presence != nativeLANRouteGuardPresent || current != guard.DigestSHA256 {
		t.Fatal("owned-stale replace did not leave verified guard")
	}
}

func TestPR304R2P4BootOwnedStaleReplaceFailureLeavesPrior(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	p := pr304LANInstalledPolicy(t, fence, guard)
	presence := nativeLANRouteGuardForeign
	current := "prior-foreign"
	wrote := 0
	observe := func(context.Context, string) (nativeLANRouteGuardPresence, string, error) {
		return presence, current, nil
	}
	witness := func(context.Context, nativeLANRouteGuardPlan) error { return nil }
	write := func(context.Context, string) error {
		wrote++
		return errors.New("injected reclaim failure")
	}
	err := nativeLANRouteGuardBootReplaceOwnedStale(context.Background(), p, fence, guard, observe, witness, write)
	if err == nil || wrote != 1 {
		t.Fatalf("reclaim failure must surface: wrote=%d err=%v", wrote, err)
	}
	if presence != nativeLANRouteGuardForeign || current != "prior-foreign" {
		t.Fatal("failed reclaim must leave prior occupancy untouched")
	}
	if !strings.Contains(err.Error(), "left as observed") {
		t.Fatalf("want leave-as-observed wording: %v", err)
	}
}
