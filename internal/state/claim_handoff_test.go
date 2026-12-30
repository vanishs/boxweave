package state

import (
	"context"
	"fmt"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func lookupClaimGate(s *Store, id string) *claimGate {
	s.claimHandoffMu.Lock()
	defer s.claimHandoffMu.Unlock()
	return s.claimGates[id]
}

func TestClaimGateChurnReleasesIdleEntries(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 64; i++ {
		rec, err := s.Admit(ctx, Admission{
			Layer: "L0", ActorID: token.ID, TokenID: token.ID,
			Key: fmt.Sprintf("claim-gate-churn-%04dxxxx", i), Action: "box_create",
			ResourceKey: fmt.Sprintf("box:churn-%d", i), SafeIntent: []byte(`{"name":"churn"}`),
			RequestID: fmt.Sprintf("churn-%d", i),
		})
		if err != nil {
			t.Fatal(err)
		}
		if err = s.ClaimAndSettle(ctx, rec.ID); err != nil {
			t.Fatalf("churn claim %d: %v", i, err)
		}
		if n := s.claimGateCount(); n != 0 {
			t.Fatalf("idle gates after churn claim %d: %d", i, n)
		}
	}
	_ = s.ClaimAndSettle(ctx, "")
	for _, id := range []string{"not-an-id", "ffffffffffffffffffffffffffffffff"} {
		g := s.lockClaimGate(id)
		s.unlockClaimGate(id, g)
	}
	if n := s.claimGateCount(); n != 0 {
		t.Fatalf("idle gates after invalid IDs: %d", n)
	}
}

func TestClaimGateLiveHandoffKeepsClaimedOwnership(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	rec, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "claim-gate-live-handoff-0001", Action: "box_create", ResourceKey: "box:live-handoff", SafeIntent: []byte(`{"name":"live-handoff"}`), RequestID: "live-handoff"})
	if err != nil {
		t.Fatal(err)
	}
	started := make(chan struct{})
	release := make(chan struct{})
	done := make(chan struct{})
	go func() {
		defer close(done)
		(Worker{Store: s, Budget: 5 * time.Second}).Execute(rec.ID, func(context.Context) (string, error) {
			close(started)
			<-release
			return "native-live-handoff", nil
		}, func(context.Context) error { return nil })
	}()
	select {
	case <-started:
	case <-time.After(2 * time.Second):
		t.Fatal("live worker did not reach the native effect")
	}
	if n := s.claimGateCount(); n != 1 {
		t.Fatalf("live handoff dropped the gate: %d", n)
	}
	g := lookupClaimGate(s, rec.ID)
	if g == nil {
		t.Fatal("live handoff lost the original gate")
	}
	g.mu.Lock()
	claimed, workers := g.claimed, g.workers
	g.mu.Unlock()
	if !claimed || workers < 1 {
		t.Fatalf("live handoff ownership claimed=%v workers=%d", claimed, workers)
	}
	if err = s.SettleAmbiguousClaim(rec.ID, "CLAIM_BEFORE_DISPATCH_UNVERIFIED"); err != nil {
		t.Fatal(err)
	}
	got, err := s.Get(ctx, rec.ID)
	if err != nil || got.State != "DISPATCHING" || got.ID != rec.ID {
		t.Fatalf("direct settle rewrote a live claimed original: %+v %v", got, err)
	}
	if lookupClaimGate(s, rec.ID) != g {
		t.Fatal("live settle created a second gate for the same ID")
	}
	close(release)
	<-done
	got, err = s.Get(ctx, rec.ID)
	if err != nil || got.State != "SUCCEEDED" || got.ID != rec.ID {
		t.Fatalf("live handoff outcome: %+v %v", got, err)
	}
	if n := s.claimGateCount(); n != 0 {
		t.Fatalf("finished handoff retained the gate: %d", n)
	}
}

func TestClaimGateWaiterKeepsSingleGate(t *testing.T) {
	s := newStore(t)
	id := "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
	owner := s.lockClaimGate(id)
	if owner == nil {
		t.Fatal("owner gate missing")
	}
	waiting := make(chan struct{})
	s.claimGateLockTestHook = func() {
		select {
		case <-waiting:
		default:
			close(waiting)
		}
	}
	gotWaiter := make(chan *claimGate, 1)
	go func() {
		gotWaiter <- s.lockClaimGate(id)
	}()
	select {
	case <-waiting:
	case <-time.After(2 * time.Second):
		t.Fatal("waiter did not reach the claim gate")
	}
	if n := s.claimGateCount(); n != 1 {
		t.Fatalf("waiter created a second gate: %d", n)
	}
	if lookupClaimGate(s, id) != owner {
		t.Fatal("waiter replaced the owner gate")
	}
	s.unlockClaimGate(id, owner)
	var waiter *claimGate
	select {
	case waiter = <-gotWaiter:
	case <-time.After(2 * time.Second):
		t.Fatal("waiter did not acquire the released gate")
	}
	if waiter != owner {
		t.Fatal("waiter received a different gate for the same ID")
	}
	s.unlockClaimGate(id, waiter)
	s.claimGateLockTestHook = nil
	if n := s.claimGateCount(); n != 0 {
		t.Fatalf("released waiter retained the gate: %d", n)
	}
}

func TestClaimGateConcurrentReleaseReacquire(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	const originals = 8
	ids := make([]string, originals)
	for i := 0; i < originals; i++ {
		rec, err := s.Admit(ctx, Admission{
			Layer: "L0", ActorID: token.ID, TokenID: token.ID,
			Key: fmt.Sprintf("claim-gate-reacquire-%04dxx", i), Action: "box_create",
			ResourceKey: fmt.Sprintf("box:reacquire-%d", i), SafeIntent: []byte(`{"name":"reacquire"}`),
			RequestID: fmt.Sprintf("reacquire-%d", i),
		})
		if err != nil {
			t.Fatal(err)
		}
		ids[i] = rec.ID
	}
	var wg sync.WaitGroup
	var mismatches atomic.Int32
	for i := 0; i < 16; i++ {
		wg.Add(1)
		go func(worker int) {
			defer wg.Done()
			for j := 0; j < 40; j++ {
				id := ids[(worker+j)%originals]
				g := s.lockClaimGate(id)
				if g == nil || lookupClaimGate(s, id) != g {
					mismatches.Add(1)
				}
				s.unlockClaimGate(id, g)
				release := s.holdClaimWorker(id)
				if lookupClaimGate(s, id) == nil {
					mismatches.Add(1)
				}
				release()
			}
		}(i)
	}
	wg.Wait()
	if mismatches.Load() != 0 {
		t.Fatalf("concurrent reacquire identity mismatches: %d", mismatches.Load())
	}
	for i, id := range ids {
		if err := s.ClaimAndSettle(ctx, id); err != nil {
			t.Fatalf("reacquire claim %d: %v", i, err)
		}
	}
	if n := s.claimGateCount(); n != 0 {
		t.Fatalf("concurrent reacquire retained gates: %d", n)
	}
}
