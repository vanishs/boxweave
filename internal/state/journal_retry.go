package state

import (
	"context"
	"errors"
	"log"
	"time"
)

const (
	journalWriteAttempts = 5
	journalWriteBackoff  = 20 * time.Millisecond
)

func retryBounded(write func() error, stop ...error) error {
	var err error
	for i := 0; i < journalWriteAttempts; i++ {
		err = write()
		if err == nil {
			return nil
		}
		for _, sentinel := range stop {
			if errors.Is(err, sentinel) {
				return err
			}
		}
		if i+1 < journalWriteAttempts {
			time.Sleep(journalWriteBackoff)
		}
	}
	return err
}

// RetryTerminalJournal retries a FAILED/UNKNOWN/SUCCEEDED journal write.
// A persistent failure leaves the original nonterminal; it never invents
// success or replays a native effect. Restart Recover later maps leftover
// ADMITTED/OBSERVING to FAILED and leftover DISPATCHING/VERIFYING/RUNNING
// to UNKNOWN.
func RetryTerminalJournal(id, op string, write func() error) error {
	return retryTerminalJournal(id, op, write)
}

func retryTerminalJournal(id, op string, write func() error) error {
	err := retryBounded(write, ErrRevoked, ErrInvalid, ErrNotFound, ErrState)
	if err != nil && !errors.Is(err, ErrRevoked) && !errors.Is(err, ErrInvalid) && !errors.Is(err, ErrState) && !errors.Is(err, ErrNotFound) {
		log.Printf("terminal journal write %s original %s remained nonterminal: %v", op, id, err)
	}
	return err
}

// SettleUnclaimedAdmission retries the guarded ADMITTED→FAILED settlement
// used when a live worker never claimed a first admission.
func (s *Store) SettleUnclaimedAdmission(id string) error {
	return s.settleUnclaimedAdmissionRetry(id)
}

func (s *Store) settleUnclaimedAdmissionRetry(id string) error {
	g := s.lockClaimGate(id)
	if g != nil {
		defer s.unlockClaimGate(id, g)
		if s.liveClaimHandoffLocked(g) {
			return nil
		}
	}
	err := retryBounded(func() error {
		return s.settleUnclaimedAdmission(context.Background(), id)
	})
	if err != nil {
		log.Printf("unclaimed admission %s settlement failed: %v", id, err)
	}
	return err
}

// SettleAmbiguousClaim re-reads an original after a storage-class claim
// error. A still-queued original is settled FAILED. A claim that may have
// committed DISPATCHING with no native receipt is marked UNKNOWN. Never
// redispatch, and never label a possibly claimed original FAILED.
// Production claim settlement must enter through ClaimAndSettle or a live
// worker handoff, which already hold the per-original gate. This exported
// helper takes that same gate so a direct caller cannot settle beside a
// live claim. Tests may also use it on a quiescent store.
func (s *Store) SettleAmbiguousClaim(id, admittedDetail string) error {
	g := s.lockClaimGate(id)
	if g != nil {
		defer s.unlockClaimGate(id, g)
		if g.claimed || s.liveClaimHandoffLocked(g) {
			return nil
		}
	}
	return s.settleAmbiguousClaimLocked(id, admittedDetail)
}

func (s *Store) settleAmbiguousClaimLocked(id, admittedDetail string) error {
	if admittedDetail == "" {
		admittedDetail = "CLAIM_BEFORE_DISPATCH_UNVERIFIED"
	}
	err := retryBounded(func() error {
		rec, getErr := s.Get(context.Background(), id)
		if getErr != nil {
			return getErr
		}
		switch {
		case rec.State == "ADMITTED":
			return s.transition(context.Background(), id, "ADMITTED", "FAILED", "", admittedDetail)
		case rec.State == "DISPATCHING" && rec.NativeOperationID == "":
			return s.Unknown(context.Background(), id, "DISPATCHING", "CLAIM_COMMIT_UNVERIFIED")
		default:
			return nil
		}
	})
	if err != nil {
		log.Printf("ambiguous claim original %s settlement failed: %v", id, err)
	}
	return err
}

func (s *Store) failAdmittedOriginal(id, detail string) error {
	err := retryBounded(func() error {
		rec, getErr := s.Get(context.Background(), id)
		if getErr != nil {
			return getErr
		}
		if rec.State != "ADMITTED" {
			return nil
		}
		return s.transition(context.Background(), id, "ADMITTED", "FAILED", "", detail)
	})
	if err != nil {
		log.Printf("ADMITTED original %s FAILED settlement failed: %v", id, err)
	}
	return err
}

func (w Worker) settleSubmitLeftover(id string, err error) error {
	if err == nil || w.Store == nil || id == "" {
		return err
	}
	_ = w.Store.settleUnclaimedAdmissionRetry(id)
	return err
}
