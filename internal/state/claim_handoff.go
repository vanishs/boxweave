package state

import (
	"context"
	"errors"
	"log"
)

func (s *Store) holdClaimCount(counts *map[string]int, id string) func() {
	if s == nil || id == "" {
		return func() {}
	}
	s.claimHandoffMu.Lock()
	if *counts == nil {
		*counts = map[string]int{}
	}
	(*counts)[id]++
	s.claimHandoffMu.Unlock()
	return func() {
		s.claimHandoffMu.Lock()
		defer s.claimHandoffMu.Unlock()
		if *counts == nil {
			return
		}
		(*counts)[id]--
		if (*counts)[id] <= 0 {
			delete(*counts, id)
		}
	}
}

func (s *Store) holdClaimWorker(id string) func() {
	if s == nil {
		return func() {}
	}
	return s.holdClaimCount(&s.claimWorkers, id)
}

func (s *Store) holdClaimSubmit(id string) func() {
	if s == nil {
		return func() {}
	}
	return s.holdClaimCount(&s.claimSubmits, id)
}

func (s *Store) claimCount(counts map[string]int, id string) int {
	if s == nil || id == "" {
		return 0
	}
	s.claimHandoffMu.Lock()
	defer s.claimHandoffMu.Unlock()
	return counts[id]
}

func (s *Store) claimWorkerCount(id string) int {
	if s == nil {
		return 0
	}
	return s.claimCount(s.claimWorkers, id)
}

func (s *Store) claimHandoffActive(id string) bool {
	if s == nil || id == "" {
		return false
	}
	s.claimHandoffMu.Lock()
	defer s.claimHandoffMu.Unlock()
	return s.claimWorkers[id] > 0 || s.claimSubmits[id] > 0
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

// claimOwned is the live-worker claim entry. ClaimAndSettle leaves settlement
// to this owning handoff when a worker is already holding the original.
func (w Worker) claimOwned(ctx context.Context, id string) error {
	if w.Store == nil {
		return ErrInvalid
	}
	err := w.Store.ClaimAndSettle(ctx, id)
	if err == nil || errors.Is(err, ErrRevoked) || errors.Is(err, ErrState) {
		return err
	}
	if w.Store.claimWorkerCount(id) == 1 {
		if settleErr := w.Store.SettleAmbiguousClaim(id, "CLAIM_BEFORE_DISPATCH_UNVERIFIED"); settleErr != nil {
			log.Printf("owned claim original %s claim failed: %v; settlement failed: %v", id, err, settleErr)
		}
	}
	return err
}
