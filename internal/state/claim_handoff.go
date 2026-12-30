package state

import (
	"context"
	"errors"
	"log"
	"sync"
)

// claimGate is the per-original exclusive claim/settlement lock. The Store
// map mutex only creates, looks up or drops a gate; it is never held across
// DB or native I/O. refs counts holders and waiters so a waiter cannot be
// given a second gate for the same ID. workers/submits keep the gate, and
// claimed ownership, until the live handoff finishes.
type claimGate struct {
	mu      sync.Mutex
	refs    int
	workers int
	submits int
	claimed bool
}

func (s *Store) acquireClaimGate(id string) *claimGate {
	if s == nil || id == "" {
		return nil
	}
	s.claimHandoffMu.Lock()
	defer s.claimHandoffMu.Unlock()
	if s.claimGates == nil {
		s.claimGates = map[string]*claimGate{}
	}
	g := s.claimGates[id]
	if g == nil {
		g = &claimGate{}
		s.claimGates[id] = g
	}
	g.refs++
	return g
}

func (s *Store) releaseClaimGate(id string, g *claimGate) {
	if s == nil || g == nil || id == "" {
		return
	}
	s.claimHandoffMu.Lock()
	defer s.claimHandoffMu.Unlock()
	g.refs--
	if s.claimGates[id] != g {
		return
	}
	// refs counts every holder, waiter and live handoff. Drop only when
	// nobody can still observe this gate, so a waiter cannot be given a
	// second gate for the same ID. workers/submits/claimed stay under g.mu.
	if g.refs == 0 {
		delete(s.claimGates, id)
	}
}

func (s *Store) claimGateCount() int {
	if s == nil {
		return 0
	}
	s.claimHandoffMu.Lock()
	defer s.claimHandoffMu.Unlock()
	return len(s.claimGates)
}

func (s *Store) lockClaimGate(id string) *claimGate {
	g := s.acquireClaimGate(id)
	if g == nil {
		return nil
	}
	if s.claimGateLockTestHook != nil {
		s.claimGateLockTestHook()
	}
	g.mu.Lock()
	return g
}

func (s *Store) unlockClaimGate(id string, g *claimGate) {
	if g == nil {
		return
	}
	if g.workers == 0 && g.submits == 0 {
		g.claimed = false
	}
	g.mu.Unlock()
	s.releaseClaimGate(id, g)
}

func (s *Store) holdClaimRole(id string, submit bool) func() {
	g := s.acquireClaimGate(id)
	if g == nil {
		return func() {}
	}
	if s.claimGateLockTestHook != nil {
		s.claimGateLockTestHook()
	}
	g.mu.Lock()
	if submit {
		g.submits++
	} else {
		g.workers++
	}
	g.mu.Unlock()
	return func() {
		g.mu.Lock()
		if submit {
			g.submits--
		} else {
			g.workers--
		}
		if g.workers == 0 && g.submits == 0 {
			g.claimed = false
		}
		g.mu.Unlock()
		s.releaseClaimGate(id, g)
	}
}

func (s *Store) holdClaimWorker(id string) func() {
	return s.holdClaimRole(id, false)
}

func (s *Store) holdClaimSubmit(id string) func() {
	return s.holdClaimRole(id, true)
}

func (w Worker) holdClaimWorker(id string) func() {
	if w.Store == nil {
		return func() {}
	}
	return w.Store.holdClaimWorker(id)
}

func (w Worker) launchClaimSubmit(id string, run func()) {
	release := func() {}
	if w.Store != nil {
		release = w.Store.holdClaimSubmit(id)
	}
	go func() {
		defer release()
		run()
	}()
}

func (s *Store) liveClaimHandoffLocked(g *claimGate) bool {
	return g != nil && (g.workers > 0 || g.submits > 0)
}

func (s *Store) maySettleAmbiguousLocked(g *claimGate, owner bool, rec Receipt, getErr error) bool {
	if g.claimed {
		return false
	}
	if getErr != nil {
		return owner || !s.liveClaimHandoffLocked(g)
	}
	switch {
	case rec.State == "ADMITTED":
		if owner {
			return g.workers <= 1
		}
		return !s.liveClaimHandoffLocked(g)
	case rec.State == "DISPATCHING" && rec.NativeOperationID == "":
		return owner || !s.liveClaimHandoffLocked(g)
	default:
		return false
	}
}

func (s *Store) claimAndSettleGated(ctx context.Context, id string, owner bool, admittedDetail string) error {
	if s.beforeClaimTestHook != nil {
		s.beforeClaimTestHook()
	}
	g := s.lockClaimGate(id)
	if g != nil {
		defer s.unlockClaimGate(id, g)
	}
	err := s.Claim(ctx, id)
	if err == nil {
		if g != nil {
			g.claimed = true
		}
		return nil
	}
	if errors.Is(err, ErrRevoked) || errors.Is(err, ErrState) {
		return err
	}
	if s.afterClaimStorageErrorTestHook != nil {
		s.afterClaimStorageErrorTestHook()
	}
	rec, getErr := s.Get(context.Background(), id)
	if g != nil && !s.maySettleAmbiguousLocked(g, owner, rec, getErr) {
		return err
	}
	if settleErr := s.settleAmbiguousClaimLocked(id, admittedDetail); settleErr != nil {
		log.Printf("ClaimAndSettle original %s claim failed: %v; settlement failed: %v", id, err, settleErr)
	}
	return err
}

// claimOwned is the live-worker claim entry. Claim and any ambiguous
// settlement run under the per-original gate.
func (w Worker) claimOwned(ctx context.Context, id string) error {
	if w.Store == nil {
		return ErrInvalid
	}
	return w.Store.claimAndSettleGated(ctx, id, true, "CLAIM_BEFORE_DISPATCH_UNVERIFIED")
}

func (w Worker) settleOwnedAmbiguousClaim(id, detail string) {
	if w.Store == nil {
		return
	}
	g := w.Store.lockClaimGate(id)
	if g != nil {
		defer w.Store.unlockClaimGate(id, g)
	}
	rec, getErr := w.Store.Get(context.Background(), id)
	if g != nil && !w.Store.maySettleAmbiguousLocked(g, true, rec, getErr) {
		return
	}
	_ = w.Store.settleAmbiguousClaimLocked(id, detail)
}
