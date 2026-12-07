package state

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"testing"
	"time"
)

// A structurally valid historical snapshot cannot prove current authority.
// This test uses only synthetic credentials and receipts in private temp DBs.
func TestP3HistoricalLedgerIsNotRecoveryAuthority(t *testing.T) {
	ctx := context.Background()
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	livePath := filepath.Join(dir, "live.sqlite")
	oldPath := filepath.Join(dir, "historical.sqlite")
	live, err := Open(livePath)
	if err != nil {
		t.Fatal(err)
	}
	defer live.Close()
	raw, token, err := live.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	// Deliberately use a cold checkpointed fixture, never copy a live DB.
	if err = live.Close(); err != nil {
		t.Fatal(err)
	}
	data, err := os.ReadFile(livePath)
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(oldPath, data, 0600); err != nil {
		t.Fatal(err)
	}
	live, err = OpenExistingRecovery(livePath)
	if err != nil {
		t.Fatal(err)
	}
	defer live.Close()
	a := Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "fixture-late-operation-01", Action: "test-no-native-effect", SafeIntent: []byte("{}"), RequestID: "fixture-late-request"}
	receipt, err := live.AdmitScoped(ctx, a)
	if err != nil {
		t.Fatal(err)
	}
	if err = live.RevokeToken(ctx, token.ID); err != nil {
		t.Fatal(err)
	}
	if _, err = live.VerifyToken(ctx, raw); !errors.Is(err, ErrRevoked) {
		t.Fatal("current token revocation not observed")
	}
	old, err := OpenExistingRecovery(oldPath)
	if err != nil {
		t.Fatal(err)
	}
	defer old.Close()
	if _, err = old.VerifyToken(ctx, raw); err != nil {
		t.Fatal("historical snapshot did not reproduce stale authorization", err)
	}
	if _, err = old.Get(ctx, receipt.ID); !errors.Is(err, ErrNotFound) {
		t.Fatalf("late original unexpectedly available: %v", err)
	}
	t.Log("OBSERVED: valid historical Schema 8 opens, old credential still valid, later original missing; snapshot is not recovery authority")
}

func TestP3MissingAndDamagedLedgerRefusal(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(dir, "ledger.sqlite")
	if _, err := OpenExistingRecovery(path); !errors.Is(err, ErrNotFound) {
		t.Fatalf("missing ledger: %v", err)
	}
	if _, err := os.Lstat(path); !os.IsNotExist(err) {
		t.Fatal("missing ledger recreated")
	}
	damaged := []byte("not a sqlite database; preserve original evidence")
	if err := os.WriteFile(path, damaged, 0600); err != nil {
		t.Fatal(err)
	}
	if s, err := OpenExistingRecovery(path); err == nil {
		s.Close()
		t.Fatal("damaged ledger accepted")
	}
	after, err := os.ReadFile(path)
	if err != nil || string(after) != string(damaged) {
		t.Fatal("damaged ledger changed", err)
	}
}
