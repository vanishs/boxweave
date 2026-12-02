package state

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestForwardWitnessLogicalStateAndCredentialContinuity(t *testing.T) {
	ctx := context.Background()
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(dir, "ledger.sqlite")
	read := func() string {
		t.Helper()
		s, err := OpenDiagnosticSnapshot(ctx, path)
		if err != nil {
			t.Fatal(err)
		}
		defer s.Close()
		v, err := s.ForwardUpgradeDigest(ctx)
		if err != nil {
			t.Fatal(err)
		}
		if len(v) != 64 {
			t.Fatal("missing state witness")
		}
		return v
	}
	s, err := Open(path)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Close(); err != nil {
		t.Fatal(err)
	}
	before := read()
	if read() != before {
		t.Fatal("cold read changed witness")
	}
	s, err = Open(path)
	if err != nil {
		t.Fatal(err)
	}
	if _, _, err = s.IssueToken(ctx, time.Hour); err != nil {
		s.Close()
		t.Fatal(err)
	}
	if err = s.Close(); err != nil {
		t.Fatal(err)
	}
	after := read()
	if after == before || read() != after {
		t.Fatal("credential row was not bound or witness unstable")
	}
}

func TestForwardWitnessRetainsExactUnknownCreate(t *testing.T) {
	ctx := context.Background()
	s, orig, in, _ := p1CreateFixture(t, true)
	if err := s.Unknown(ctx, orig.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"); err != nil {
		t.Fatal(err)
	}
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		t.Fatal(err)
	}
	proof, err := readDiscardCreateTx(ctx, tx, in.Project, in.Bridge, orig.ID, "")
	tx.Rollback()
	if err != nil {
		t.Fatal(err)
	}
	// The fixture is isolated; exercise the same logical read transaction
	// directly. The installed coordinator always supplies a private snapshot.
	snap := &DiagnosticSnapshot{store: s}
	if _, err = snap.ForwardUpgradeDigest(ctx); err == nil {
		t.Fatal("ordinary upgrade accepted UNKNOWN")
	}
	read := func() (string, error) {
		return snap.ForwardUpgradeDigestRetainingCreate(ctx, in.Project, in.Bridge, orig.ID, proof.OriginalSHA256)
	}
	first, err := read()
	if err != nil || len(first) != 64 {
		t.Fatal(first, err)
	}
	if _, err = snap.ForwardUpgradeDigestRetainingCreate(ctx, in.Project, in.Bridge, orig.ID, strings.Repeat("a", 64)); err == nil {
		t.Fatal("wrong proof accepted")
	}
	second, err := read()
	if err != nil || second != first {
		t.Fatal("witness changed", second, err)
	}
	p1AssertOriginal(t, s, orig.ID, "UNKNOWN", proof.Original.NativeID)
}
