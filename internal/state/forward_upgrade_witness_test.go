package state

import (
	"context"
	"path/filepath"
	"testing"
	"time"
)

func TestForwardWitnessLogicalStateAndCredentialContinuity(t *testing.T) {
	ctx := context.Background()
	path := filepath.Join(t.TempDir(), "ledger.sqlite")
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
