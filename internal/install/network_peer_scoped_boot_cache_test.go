package install

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/state"
)

func TestP2BootPolicyCompileCachePreservesProof(t *testing.T) {
	proof, nw, _ := pr178FourRootScopedFixture(t)
	r := nativePeerFreshJournalRecord{Schema: 1, Mode: nativePeerFreshMode, HostSHA256: strings.Repeat("b", 64), Project: proof.Intent.Project, Bridge: proof.Intent.Bridge, IPv4CIDR: nw.Config["ipv4.address"], IPv6CIDR: nw.Config["ipv6.address"]}
	sha := strings.Repeat("a", 64)
	p := scopedPeerBootPolicy{Schema: 2, Sequence: 1, OriginalID: proof.OriginalID, HostSHA256: r.HostSHA256, Project: r.Project, Bridge: r.Bridge, SourceUUID: proof.Intent.SourceUUID, TargetUUID: proof.Intent.TargetUUID, Allow: true, PreviousSHA256: sha, BeforeSHA256: sha, AfterSHA256: sha, ProofSHA256: sha, PlanSHA256: sha, FinalSHA256: sha, Active: proof.After[1:]}
	for _, b := range proof.Inventory.Boxes {
		p.Members = append(p.Members, NativePeerGuardMember{UUID: b.UUID, MAC: b.MAC, IPv4: b.IPv4, IPv6: b.IPv6})
	}
	var cache scopedPeerBootCompileCache
	want, e := scopedPeerBootCompile(r, p)
	if e != nil {
		t.Fatal(e)
	}
	verify := func(p scopedPeerBootPolicy) {
		t.Helper()
		a, e := scopedPeerBootCompile(r, p)
		b, f := cache.compile(r, p)
		if (e == nil) != (f == nil) || a != b {
			t.Fatalf("cache differs from uncached: %v / %v", e, f)
		}
	}
	verify(p)
	again := p
	again.Sequence = 2
	again.OriginalID = strings.Repeat("f", 32)
	verify(again)
	if cache.next != 1 {
		t.Fatal("identical projection not reused")
	}
	denied := p
	denied.Active = nil
	verify(denied)
	verify(p)
	if cache.next != 0 {
		t.Fatal("alternating projections not reused")
	}
	for _, change := range []func(*scopedPeerBootPolicy){
		func(x *scopedPeerBootPolicy) { x.Schema = 1 },
		func(x *scopedPeerBootPolicy) { x.Sequence = 0 },
		func(x *scopedPeerBootPolicy) { x.OriginalID = "bad" },
		func(x *scopedPeerBootPolicy) { x.Project = "foreign" },
		func(x *scopedPeerBootPolicy) { x.ProofSHA256 = "invalid" },
		func(x *scopedPeerBootPolicy) { x.Members[3].MAC = x.Members[0].MAC },
		func(x *scopedPeerBootPolicy) { x.Active[0].TargetIPv4 = "10.55.8.99" },
	} {
		bad := p
		bad.Members = append([]NativePeerGuardMember(nil), p.Members...)
		bad.Active = append([]state.PeerGrantBinding(nil), p.Active...)
		change(&bad)
		if _, e = cache.compile(r, bad); e == nil {
			t.Fatal("invalid policy accepted after cache warmup")
		}
	}
	// Different root record/prefix must not reuse an otherwise identical input.
	other := r
	other.IPv4CIDR = "10.99.0.1/24"
	if _, e = cache.compile(other, p); e == nil {
		t.Fatal("cross-installation projection reused")
	}
	verify(p)
	got, e := cache.compile(r, p)
	if e != nil || got != want {
		t.Fatal("cache drift", e)
	}
	p.AfterSHA256 = want.DigestSHA256
	dir := t.TempDir()
	if e = os.Chmod(dir, 0700); e != nil {
		t.Fatal(e)
	}
	uid := uint32(os.Getuid())
	d, e := nativePeerFreshJournalOpenAt(dir, uid)
	if e != nil {
		t.Fatal(e)
	}
	defer d.Close()
	if e = scopedPeerBootWrite(d, p); e != nil {
		t.Fatal(e)
	}
	read, digest, e := scopedPeerBootReadDigest(d, uid, scopedPeerBootPolicyName(p.Sequence))
	if e != nil || !reflect.DeepEqual(read, p) || digest != nativePrepareStateDigest("scoped-peer-boot-policy-v2", p) {
		t.Fatal("canonical digest differs", e)
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	plan, last, e := scopedPeerBootCurrentContext(ctx, dir, uid, r, want, "")
	if !errors.Is(e, context.Canceled) || plan != (NativePeerGuardPlan{}) || last.Sequence != 0 {
		t.Fatal("canceled scan returned evidence", e)
	}
}

func TestScopedPeerBootVerifiedSnapshotRechecksJournals(t *testing.T) {
	ctx := context.Background()
	proof, nw, obs := pr178FourRootScopedFixture(t)
	proof.Before = nil
	proof.After = proof.After[1:]
	r := nativePeerFreshJournalRecord{Schema: 1, Mode: nativePeerFreshMode, HostSHA256: strings.Repeat("b", 64), Project: proof.Intent.Project, Bridge: proof.Intent.Bridge, IPv4CIDR: nw.Config["ipv4.address"], IPv6CIDR: nw.Config["ipv6.address"]}
	initial, e := nativePeerFreshInitialGuard(pr178GuardTarget(), nw)
	if e != nil {
		t.Fatal(e)
	}
	dir := t.TempDir()
	if e = os.Chmod(dir, 0700); e != nil {
		t.Fatal(e)
	}
	uid := uint32(os.Getuid())
	got, last, e := scopedPeerBootCurrent(dir, uid, r, initial, "")
	if e != nil || got != initial || last.Sequence != 0 {
		t.Fatal(got, last, e)
	}
	got, last, e = scopedPeerBootCurrent(dir, uid, r, initial, "")
	if e != nil || got != initial || last.Sequence != 0 {
		t.Fatal("cached empty history drifted", got, last, e)
	}
	plan, e := NativePeerScopedRootTransitionFromEvidence(proof, nw, obs)
	if e != nil {
		t.Fatal(e)
	}
	scope := scopedPeerEffectJournalScope{HostSHA256: r.HostSHA256, LedgerSHA256: state.ScopedPeerProofSHA256(proof), NativeSHA256: strings.Repeat("c", 64)}
	rec, e := nativeScopedPeerEffectsOnce(ctx, dir, uid, plan, scope, func(_ context.Context, i int) (string, error) {
		return nativePrepareStateDigest("fixture-prefix", i), nil
	}, func(context.Context, nativePeerScopedEffectStep) error { return nil })
	if e != nil {
		t.Fatal(e)
	}
	receipt := state.ScopedPeerRootReceipt{OriginalID: proof.OriginalID, Project: r.Project, Bridge: r.Bridge, Status: rec.Status, ProofSHA256: scope.LedgerSHA256, PlanSHA256: rec.PlanSHA256, FinalSHA256: rec.FinalSHA256, VerifiedSteps: rec.VerifiedSteps}
	if e = scopedPeerBootPublish(ctx, dir, uid, r, initial, proof, receipt, func(_ context.Context, g NativePeerGuardPlan) error {
		if g != plan.GuardAfter {
			t.Fatal("wrong guard afterimage")
		}
		return nil
	}); e != nil {
		t.Fatal(e)
	}
	got, last, e = scopedPeerBootCurrent(dir, uid, r, initial, "")
	if e != nil || got != plan.GuardAfter || last.Sequence != 1 {
		t.Fatal(got, last, e)
	}
	got, last, e = scopedPeerBootCurrent(dir, uid, r, initial, "")
	if e != nil || got != plan.GuardAfter || last.Sequence != 1 {
		t.Fatal("cached published history drifted", got, last, e)
	}
	if e = os.Remove(filepath.Join(dir, "peer-"+proof.OriginalID, "complete.json")); e != nil {
		t.Fatal(e)
	}
	if _, _, e = scopedPeerBootCurrent(dir, uid, r, initial, ""); e == nil {
		t.Fatal("cached walk skipped journal recheck")
	}
}
