package state

import (
	"context"
	"errors"
	"log"
	"sync"
)

// claimGate is the per-original exclusive claim/settlement lock. The Store
// map mutex only creates or looks up a gate; it is never held across DB or
// native I/O. The gate mutex serializes Claim, ambiguous settlement and
// unclaimed leftover settlement for one original.
type claimGate struct {
	mu      sync.Mutex
	workers int
	submits int
	claimed bool
}

func (s *Store) claimGate(id string) *claimGate {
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
	return g
}

func (g *claimGate) lock() {
	g.mu.Lock()
}

func (g *claimGate) unlock() {
	g.mu.Unlock()
}

func (s *Store) lockClaimGate(id string) *claimGate {
	g := s.claimGate(id)
	if g == nil {
		return nil
	}
	if s.claimGateLockTestHook != nil {
		s.claimGateLockTestHook()
	}
	g.lock()
	return g
}

func (s *Store) holdClaimRole(id string, submit bool) func() {
	g := s.claimGate(id)
	if g == nil {
		return func() {}
	}
	if s.claimGateLockTestHook != nil {
		s.claimGateLockTestHook()
	}
	g.lock()
	if submit {
		g.submits++
	} else {
		g.workers++
	}
	g.unlock()
	return func() {
		g.lock()
		if submit {
			g.submits--
		} else {
			g.workers--
		}
		g.unlock()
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
		defer g.unlock()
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
	if settleErr := s.SettleAmbiguousClaim(id, admittedDetail); settleErr != nil {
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
		defer g.unlock()
	}
	rec, getErr := w.Store.Get(context.Background(), id)
	if g != nil && !w.Store.maySettleAmbiguousLocked(g, true, rec, getErr) {
		return
	}
	_ = w.Store.SettleAmbiguousClaim(id, detail)
}
