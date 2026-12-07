package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/state"
)

func TestP3LedgerInitializationPolicy(t *testing.T) {
	for _, cmd := range []string{"token-list", "token-revoke", "oauth-status", "oauth-list-grants", "oauth-list-clients", "oauth-revoke-grant", "oauth-remove-unused-client", "oauth-disable"} {
		t.Run(cmd, func(t *testing.T) {
			if commandAllowsFreshLedger(cmd, false, false) || commandAllowsFreshLedger(cmd, true, true) {
				t.Fatal("inventory or revocation authorized initialization")
			}
			dir := t.TempDir()
			path := filepath.Join(dir, "missing", "ledger.sqlite")
			_, err := openCommandLedger(cmd, path, "", "")
			if err == nil || !strings.Contains(err.Error(), "CONTROLLER_LEDGER_MISSING") {
				t.Fatalf("missing ledger not explicitly refused: %v", err)
			}
			if _, err := os.Lstat(filepath.Dir(path)); !os.IsNotExist(err) {
				t.Fatalf("missing parent changed: %v", err)
			}
		})
	}
	for _, cmd := range []string{"serve", "token-create", "oauth-setup", "oauth-set-origin", "status"} {
		if commandAllowsFreshLedger(cmd, true, false) {
			t.Fatalf("normal installed %s allowed fresh ledger", cmd)
		}
	}
	if !commandAllowsFreshLedger("status", true, true) || commandAllowsFreshLedger("serve", true, true) ||
		!commandAllowsFreshLedger("status", false, false) || !commandAllowsFreshLedger("token-create", false, false) {
		t.Fatal("first staged or explicit lab initialization compatibility")
	}
}

func TestP3PriorLedgerEvidence(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "ledger.sqlite")
	if !noPriorLedgerEvidence(path) {
		t.Fatal("empty fixture has prior evidence")
	}
	for _, suffix := range []string{".serve.lock", "-wal", "-shm", "-journal", ".exec-archive", ".artifact-stage", ".file-stage"} {
		if err := os.WriteFile(path+suffix, []byte("fixture"), 0600); err != nil {
			t.Fatal(err)
		}
		if noPriorLedgerEvidence(path) {
			t.Fatalf("ignored %s", suffix)
		}
		if err := os.Remove(path + suffix); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	s, err := state.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Close(); err != nil {
		t.Fatal(err)
	}
	s, err = openCommandLedger("token-list", path, "", "")
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestP3InstalledLedgerOpenBoundary(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(dir, "ledger.sqlite")
	pending := func() bool { return true }
	notPending := func() bool { return false }
	refuse := func(command string, manifest func() bool) {
		t.Helper()
		if s, err := openCommandLedgerAt(command, path, true, manifest); err == nil {
			s.Close()
			t.Fatalf("%s initialized missing ledger", command)
		} else if !strings.Contains(err.Error(), "CONTROLLER_LEDGER_MISSING") {
			t.Fatal(err)
		}
		if _, err := os.Lstat(path); !os.IsNotExist(err) {
			t.Fatal("ledger path changed", err)
		}
	}
	refuse("status", notPending)
	refuse("serve", pending)
	refuse("token-create", pending)
	refuse("oauth-setup", pending)
	if err := os.WriteFile(path+".serve.lock", nil, 0600); err != nil {
		t.Fatal(err)
	}
	refuse("status", pending)
	if err := os.Remove(path + ".serve.lock"); err != nil {
		t.Fatal(err)
	}
	s, err := openCommandLedgerAt("status", path, true, pending)
	if err != nil {
		t.Fatal("fresh stage status compatibility", err)
	}
	if err = s.Close(); err != nil {
		t.Fatal(err)
	}
	s, err = openCommandLedgerAt("serve", path, true, notPending)
	if err != nil {
		t.Fatal("existing ledger serve", err)
	}
	if err = s.Close(); err != nil {
		t.Fatal(err)
	}
}
