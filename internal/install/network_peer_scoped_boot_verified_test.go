package install

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/state"
)

func TestScopedPeerBootVerifiedHitRejectsChangedIdentity(t *testing.T) {
	scopedPeerBootVerified.mu.Lock()
	scopedPeerBootVerified.snap = &scopedPeerBootVerifiedSnapshot{
		dir: "/tmp/boot-a", uid: 0, initialDigest: "init-a", lastDigest: "last-a",
		files: []string{"policy-00000001.json"},
		root:  nativePeerFreshJournalRecord{Project: "user-1001", Bridge: "incusbr-1001"},
		plan:  NativePeerGuardPlan{DigestSHA256: "plan-a"},
	}
	scopedPeerBootVerified.mu.Unlock()
	t.Cleanup(func() {
		scopedPeerBootVerified.mu.Lock()
		scopedPeerBootVerified.snap = nil
		scopedPeerBootVerified.mu.Unlock()
	})

	d, err := os.Open(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	defer d.Close()
	pending := map[string]bool{"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa": true}
	initial := NativePeerGuardPlan{DigestSHA256: "init-b"}
	_, _, ok, err := scopedPeerBootVerifiedHit(context.Background(), d, "/tmp/boot-a", 0, nativePeerFreshJournalRecord{Project: "user-1001", Bridge: "incusbr-1001"}, initial, []string{"policy-00000001.json"}, pending)
	if err != nil || ok {
		t.Fatalf("changed initial identity hit cache: ok=%v err=%v", ok, err)
	}
	_, _, ok, err = scopedPeerBootVerifiedHit(context.Background(), d, "/tmp/boot-b", 0, nativePeerFreshJournalRecord{Project: "user-1001", Bridge: "incusbr-1001"}, NativePeerGuardPlan{DigestSHA256: "init-a"}, []string{"policy-00000001.json"}, pending)
	if err != nil || ok {
		t.Fatalf("changed directory hit cache: ok=%v err=%v", ok, err)
	}
	_, _, ok, err = scopedPeerBootVerifiedHit(context.Background(), d, "/tmp/boot-a", 0, nativePeerFreshJournalRecord{Project: "user-1002", Bridge: "incusbr-1001"}, NativePeerGuardPlan{DigestSHA256: "init-a"}, []string{"policy-00000001.json"}, pending)
	if err != nil || ok {
		t.Fatalf("changed root identity hit cache: ok=%v err=%v", ok, err)
	}
	_, _, ok, err = scopedPeerBootVerifiedHit(context.Background(), d, "/tmp/boot-a", 0, nativePeerFreshJournalRecord{Project: "user-1001", Bridge: "incusbr-1001"}, NativePeerGuardPlan{DigestSHA256: "init-a"}, []string{"policy-00000001.json", "policy-00000002.json"}, pending)
	if err != nil || ok {
		t.Fatalf("changed policy file list hit cache: ok=%v err=%v", ok, err)
	}
}

func TestScopedPeerBootVerifiedHitRejectsChangedPolicyAndJournals(t *testing.T) {
	ctx := context.Background()
	proof, nw, obs := pr178FourRootScopedFixture(t)
	proof.Before = nil
	proof.After = proof.After[1:]
	r := nativePeerFreshJournalRecord{Schema: 1, Mode: nativePeerFreshMode, HostSHA256: strings.Repeat("b", 64), Project: proof.Intent.Project, Bridge: proof.Intent.Bridge, IPv4CIDR: nw.Config["ipv4.address"], IPv6CIDR: nw.Config["ipv6.address"]}
	initial, err := nativePeerFreshInitialGuard(pr178GuardTarget(), nw)
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	if err = os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	uid := uint32(os.Getuid())
	if _, _, err = scopedPeerBootCurrent(dir, uid, r, initial, ""); err != nil {
		t.Fatal(err)
	}
	plan, err := NativePeerScopedRootTransitionFromEvidence(proof, nw, obs)
	if err != nil {
		t.Fatal(err)
	}
	scope := scopedPeerEffectJournalScope{HostSHA256: r.HostSHA256, LedgerSHA256: state.ScopedPeerProofSHA256(proof), NativeSHA256: strings.Repeat("c", 64)}
	rec, err := nativeScopedPeerEffectsOnce(ctx, dir, uid, plan, scope, func(_ context.Context, i int) (string, error) {
		return nativePrepareStateDigest("fixture-prefix", i), nil
	}, func(context.Context, nativePeerScopedEffectStep) error { return nil })
	if err != nil {
		t.Fatal(err)
	}
	receipt := state.ScopedPeerRootReceipt{OriginalID: proof.OriginalID, Project: r.Project, Bridge: r.Bridge, Status: rec.Status, ProofSHA256: scope.LedgerSHA256, PlanSHA256: rec.PlanSHA256, FinalSHA256: rec.FinalSHA256, VerifiedSteps: rec.VerifiedSteps}
	if err = scopedPeerBootPublish(ctx, dir, uid, r, initial, proof, receipt, func(_ context.Context, g NativePeerGuardPlan) error {
		if g != plan.GuardAfter {
			t.Fatal("wrong guard afterimage")
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	got, last, err := scopedPeerBootCurrent(dir, uid, r, initial, "")
	if err != nil || got != plan.GuardAfter || last.Sequence != 1 {
		t.Fatal(got, last, err)
	}
	got, last, err = scopedPeerBootCurrent(dir, uid, r, initial, "")
	if err != nil || got != plan.GuardAfter || last.Sequence != 1 {
		t.Fatal("cached published history drifted", got, last, err)
	}

	policyPath := filepath.Join(dir, scopedPeerBootPolicyName(1))
	raw, err := os.ReadFile(policyPath)
	if err != nil {
		t.Fatal(err)
	}
	tampered := strings.Replace(string(raw), `"Allow":true`, `"Allow":false`, 1)
	if tampered == string(raw) {
		t.Fatal("policy fixture did not contain Allow:true")
	}
	if err = os.WriteFile(policyPath, []byte(tampered), 0600); err != nil {
		t.Fatal(err)
	}
	if _, _, err = scopedPeerBootCurrent(dir, uid, r, initial, ""); err == nil {
		t.Fatal("cached walk accepted changed intermediate policy contents")
	}
	if err = os.WriteFile(policyPath, raw, 0600); err != nil {
		t.Fatal(err)
	}
	got, last, err = scopedPeerBootCurrent(dir, uid, r, initial, "")
	if err != nil || got != plan.GuardAfter || last.Sequence != 1 {
		t.Fatal("restored policy was not accepted", got, last, err)
	}

	journal := filepath.Join(dir, "peer-"+proof.OriginalID, "complete.json")
	journalRaw, err := os.ReadFile(journal)
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(journal, append(journalRaw, '\n'), 0600); err != nil {
		t.Fatal(err)
	}
	if _, _, err = scopedPeerBootCurrent(dir, uid, r, initial, ""); err == nil {
		t.Fatal("cached walk accepted a changed journal")
	}
	if err = os.WriteFile(journal, journalRaw, 0600); err != nil {
		t.Fatal(err)
	}

	if err = os.Mkdir(filepath.Join(dir, "peer-"+strings.Repeat("e", 32)), 0700); err != nil {
		t.Fatal(err)
	}
	if _, _, err = scopedPeerBootCurrent(dir, uid, r, initial, ""); err == nil {
		t.Fatal("cached walk accepted a concurrent unpublished original")
	}
}
