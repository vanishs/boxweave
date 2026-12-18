package install

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func pr304LANWriterPlans(t *testing.T) (nativeLANRouteGuardPlan, nativeLANRouteGuardPlan) {
	t.Helper()
	target, _, _, _ := nativeLANReconcileFixture(t)
	w, h, top := nativeLANRouteFixture(t)
	fence, err := nativeLANRouteGuardFenceCompile(target, w, h)
	if err != nil {
		t.Fatal(err)
	}
	guard, err := nativeLANRouteGuardCompile(target, w, h, top.Uplinks)
	if err != nil {
		t.Fatal(err)
	}
	if fence.Table != guard.Table || fence.DigestSHA256 == guard.DigestSHA256 {
		t.Fatalf("fence/guard identity invalid: fence=%s guard=%s", fence.DigestSHA256, guard.DigestSHA256)
	}
	if strings.Contains(fence.Ruleset, "ct direction original") {
		t.Fatal("fence authorized uplink accepts")
	}
	return fence, guard
}

func pr304LANWriterScope(t *testing.T, fence, guard nativeLANRouteGuardPlan) nativeLANRouteGuardJournalScope {
	t.Helper()
	return nativeLANRouteGuardJournalScope{
		OriginalID:      strings.Repeat("b", 32),
		Project:         "user-1001",
		Bridge:          "incusbr-1001",
		PolicyIdentity:  nativeEgressPolicyTopologyLANV1,
		InventoryDigest: strings.Repeat("1", 64),
		ReviewDigest:    strings.Repeat("2", 64),
		FenceSHA256:     fence.DigestSHA256,
		GuardSHA256:     guard.DigestSHA256,
	}
}

func TestPR304P22FenceCompileAndOwnedBatches(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	install, err := nativeLANRouteGuardInstallBatch(fence)
	if err != nil || !strings.HasPrefix(install, "table inet "+fence.Table+" {") {
		t.Fatal("fence install batch rejected", err)
	}
	replace, err := nativeLANRouteGuardReplaceBatch(fence, guard)
	if err != nil || !strings.HasPrefix(replace, "delete table inet "+guard.Table+"\n") {
		t.Fatal("guard replace batch rejected", err)
	}
	if strings.Contains(replace, "table inet foreign") ||
		strings.Count(replace, "table inet "+guard.Table) != 2 ||
		strings.Count(replace, "table inet ") != 2 {
		t.Fatal("replace batch touched foreign tables")
	}
	if _, err := nativeLANRouteGuardReplaceBatch(fence, fence); err == nil {
		t.Fatal("identical fence/guard replace accepted")
	}
}

func TestPR304P22InstallFenceFirstThenGuard(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	var wrote []string
	presence := nativeLANRouteGuardAbsent
	current := ""
	observe := func(context.Context, string) (nativeLANRouteGuardPresence, string, error) {
		return presence, current, nil
	}
	witness := func(_ context.Context, plan nativeLANRouteGuardPlan) error {
		if current != plan.DigestSHA256 {
			return errors.New("witness digest mismatch")
		}
		return nil
	}
	write := func(_ context.Context, script string) error {
		wrote = append(wrote, script)
		if strings.HasPrefix(script, "delete table inet ") {
			current = guard.DigestSHA256
			presence = nativeLANRouteGuardPresent
			return nil
		}
		current = fence.DigestSHA256
		presence = nativeLANRouteGuardPresent
		return nil
	}
	out, err := nativeLANRouteGuardInstallOnce(context.Background(), fence, guard, observe, witness, write)
	if err != nil || !out.Attempted || !out.FenceVerified || !out.GuardVerified || len(wrote) != 2 {
		t.Fatalf("fence-first install failed: %+v %v writes=%d", out, err, len(wrote))
	}
	if !strings.HasPrefix(wrote[0], "table inet "+fence.Table) ||
		!strings.HasPrefix(wrote[1], "delete table inet "+guard.Table) {
		t.Fatalf("unexpected write order: %#v", wrote)
	}
}

func TestPR304P22GuardFailureLeavesFence(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	presence := nativeLANRouteGuardAbsent
	current := ""
	fenceLeft := false
	observe := func(context.Context, string) (nativeLANRouteGuardPresence, string, error) {
		return presence, current, nil
	}
	witness := func(_ context.Context, plan nativeLANRouteGuardPlan) error {
		if current != plan.DigestSHA256 {
			return errors.New("witness digest mismatch")
		}
		return nil
	}
	write := func(_ context.Context, script string) error {
		if strings.HasPrefix(script, "delete table inet ") {
			return errors.New("injected replace failure")
		}
		current = fence.DigestSHA256
		presence = nativeLANRouteGuardPresent
		fenceLeft = true
		return nil
	}
	out, err := nativeLANRouteGuardInstallOnce(context.Background(), fence, guard, observe, witness, write)
	if err == nil || !out.Attempted || !out.FenceVerified || out.GuardVerified || !fenceLeft {
		t.Fatalf("failed replace must leave verified fence: %+v %v", out, err)
	}
	if presence != nativeLANRouteGuardPresent || current != fence.DigestSHA256 {
		t.Fatal("fence state not retained after guard failure")
	}
}

func TestPR304P22RefuseForeignDriftAndStaleIdentity(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	observeForeign := func(context.Context, string) (nativeLANRouteGuardPresence, string, error) {
		return nativeLANRouteGuardForeign, "", nil
	}
	noopWitness := func(context.Context, nativeLANRouteGuardPlan) error { return nil }
	noopWrite := func(context.Context, string) error { return nil }
	if _, err := nativeLANRouteGuardInstallOnce(context.Background(), fence, guard, observeForeign, noopWitness, noopWrite); !errors.Is(err, errLANRouteGuardForeignTable) {
		t.Fatalf("foreign table occupancy must be typed refuse: %v", err)
	}
	observeDrift := func(context.Context, string) (nativeLANRouteGuardPresence, string, error) {
		return nativeLANRouteGuardPresent, strings.Repeat("9", 64), nil
	}
	if _, err := nativeLANRouteGuardInstallOnce(context.Background(), fence, guard, observeDrift, noopWitness, noopWrite); err == nil {
		t.Fatal("drifted installed digest accepted")
	}
	scope := pr304LANWriterScope(t, fence, guard)
	scope.PolicyIdentity = nativeEgressPolicyLegacyBlockedRangesV1
	dir := filepath.Join(t.TempDir(), "lan-guard-journal")
	if _, err := nativeLANRouteGuardJournaledInstallOnce(context.Background(), dir, uint32(os.Geteuid()),
		scope, fence, guard, observeForeign, noopWitness, noopWrite, nil); err == nil {
		t.Fatal("legacy identity admitted to topology guard writer")
	}
}

func TestPR304P22JournalNeverReplaysAndPreservesUNKNOWN(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	scope := pr304LANWriterScope(t, fence, guard)
	dir := filepath.Join(t.TempDir(), "lan-guard-journal")
	uid := uint32(os.Geteuid())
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
	receipt, err := nativeLANRouteGuardJournaledInstallOnce(context.Background(), dir, uid,
		scope, fence, guard, observe, witness, write, nil)
	if err != nil || !receipt.GuardStepVerified || writes != 2 {
		t.Fatalf("journaled install failed: %+v %v", receipt, err)
	}
	receipt, err = nativeLANRouteGuardJournaledInstallOnce(context.Background(), dir, uid,
		scope, fence, guard, observe, witness, write, nil)
	if err == nil || receipt.GuardStepVerified || writes != 2 {
		t.Fatalf("completed original was replayed: %+v %v writes=%d", receipt, err, writes)
	}

	// Lost ACK after fence write keeps UNKNOWN and refuses replay.
	scope.OriginalID = strings.Repeat("c", 32)
	dir2 := filepath.Join(t.TempDir(), "lan-guard-journal-unknown")
	writes = 0
	presence = nativeLANRouteGuardAbsent
	current = ""
	writeFail := func(_ context.Context, script string) error {
		writes++
		if strings.HasPrefix(script, "delete table inet ") {
			return errors.New("ACK lost after replace")
		}
		current = fence.DigestSHA256
		presence = nativeLANRouteGuardPresent
		return nil
	}
	receipt, err = nativeLANRouteGuardJournaledInstallOnce(context.Background(), dir2, uid,
		scope, fence, guard, observe, witness, writeFail, nil)
	if err == nil || receipt.Status != "DISPATCH_UNKNOWN" || receipt.GuardStepVerified {
		t.Fatalf("uncertain replace claimed complete: %+v %v", receipt, err)
	}
	recorded, e := nativeLANRouteGuardJournalLoadAt(dir2, uid, scope.OriginalID)
	if e != nil || recorded.Status != "DISPATCH_UNKNOWN" || recorded.Outcome.Attempted {
		t.Fatalf("UNKNOWN original not retained: %+v %v", recorded, e)
	}
	_, retryErr := nativeLANRouteGuardJournaledInstallOnce(context.Background(), dir2, uid,
		scope, fence, guard, observe, witness, write, nil)
	if retryErr == nil || writes != 2 {
		t.Fatal("UNKNOWN original was replayed", retryErr)
	}
}
