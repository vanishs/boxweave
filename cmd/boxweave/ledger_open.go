package main

import (
	"errors"
	"fmt"
	"os"

	"github.com/vanishs/boxweave/internal/hostlayout"
	"github.com/vanishs/boxweave/internal/install"
	"github.com/vanishs/boxweave/internal/state"
)

const installedLedgerPath = hostlayout.V2Ledger

// Keep historical explicit disposable -db initialization, but never
// initialize state from inventory/revocation or a normal installed serve.
// The installer still uses status to initialize its first staged ledger.
func commandAllowsFreshLedger(command string, installed, staged bool) bool {
	switch command {
	case "artifact-export-local", "token-list", "token-revoke", "oauth-status", "oauth-list-grants",
		"oauth-list-clients", "oauth-revoke-grant", "oauth-remove-unused-client", "oauth-disable":
		return false
	}
	if installed {
		return command == "status" && staged
	}
	return true
}

// A retained serve lock or SQLite sidecar is evidence this is not an
// ordinary first initialization. This test is used only when a ledger
// is missing; it does not remove or repair any of the evidence.
func noPriorLedgerEvidence(path string) bool {
	for _, suffix := range []string{".serve.lock", "-wal", "-shm", "-journal", ".exec-archive", ".artifact-stage", ".file-stage"} {
		if _, err := os.Lstat(path + suffix); !errors.Is(err, os.ErrNotExist) {
			return false
		}
	}
	return true
}

func requireInstalledServeLedger(path string) error {
	if path != installedLedgerPath {
		return nil
	}
	if _, err := os.Lstat(path); err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return missingLedgerError(err)
		}
		return err
	}
	return nil
}

func missingLedgerError(err error) error {
	return fmt.Errorf("CONTROLLER_LEDGER_MISSING: preserve original state; use doctor and reviewed recovery: %w", err)
}

func openCommandLedger(command, path, project, socket string) (*state.Store, error) {
	if path == hostlayout.V1Ledger {
		return nil, errors.New("UPGRADE_FILESYSTEM_LAYOUT_ROUTE_REQUIRED")
	}
	if path == installedLedgerPath {
		if err := hostlayout.RequireV2Root(); err != nil {
			return nil, err
		}
	}
	return openCommandLedgerAt(command, path, path == installedLedgerPath, func() bool {
		m, err := install.ReadManifest(install.Plan{User: "boxweave", StateDir: hostlayout.V2StateDir, BinaryPath: "/usr/local/bin/boxweave", Project: project, Socket: socket})
		return err == nil && m.PendingFreshActivation()
	})
}

func openCommandLedgerAt(command, path string, installed bool, pendingFreshActivation func() bool) (*state.Store, error) {
	staged := false
	if installed && command == "status" {
		// Status is the original root-approved Activate preflight. Preserve
		// first-stage compatibility only with the pending fresh manifest
		// and no retained ledger witness.
		if _, err := os.Lstat(path); errors.Is(err, os.ErrNotExist) && noPriorLedgerEvidence(path) {
			staged = pendingFreshActivation()
		}
	}
	if commandAllowsFreshLedger(command, installed, staged) {
		return state.Open(path)
	}
	s, err := state.OpenExistingRecovery(path)
	if errors.Is(err, state.ErrNotFound) || errors.Is(err, os.ErrNotExist) {
		return nil, missingLedgerError(err)
	}
	return s, err
}
