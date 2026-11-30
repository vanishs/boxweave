package state

import (
	"context"
	"os"
	"path/filepath"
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
