package state

import (
	"errors"
	"testing"
)

func TestRetryBoundedSucceedsAfterTransientFailures(t *testing.T) {
	attempts := 0
	err := retryBounded(func() error {
		attempts++
		if attempts < 3 {
			return errors.New("transient")
		}
		return nil
	})
	if err != nil || attempts != 3 {
		t.Fatalf("retry: attempts=%d err=%v", attempts, err)
	}
}

func TestRetryTerminalJournalLeavesNonterminalOnPersistentFailure(t *testing.T) {
	attempts := 0
	err := retryTerminalJournal("0123456789abcdef0123456789abcdef", "UNKNOWN", func() error {
		attempts++
		return errors.New("ledger unavailable")
	})
	if err == nil || attempts != journalWriteAttempts {
		t.Fatalf("persistent journal failure: attempts=%d err=%v", attempts, err)
	}
}

func TestRetryTerminalJournalDoesNotRetryRevoked(t *testing.T) {
	attempts := 0
	err := retryTerminalJournal("0123456789abcdef0123456789abcdef", "FAILED", func() error {
		attempts++
		return ErrRevoked
	})
	if !errors.Is(err, ErrRevoked) || attempts != 1 {
		t.Fatalf("revoked retry: attempts=%d err=%v", attempts, err)
	}
}
