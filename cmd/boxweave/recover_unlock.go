package main

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"time"

	"github.com/vanishs/boxweave/internal/state"
)

// Host-local unlock uses the same ledger transaction as MCP unlock.
// It does not settle, replay or touch Incus.
func recoverUnlockCLI(a recoverArgs) error {
	if !a.Approved || os.Geteuid() != 0 {
		return errors.New("UNKNOWN unlock requires explicit local root authorization")
	}
	if a.Operation == "" || a.RecoveryKey == "" {
		return errors.New("exact UNKNOWN operation and recovery-key required")
	}
	reviewer := a.Reviewer
	if reviewer == "" {
		reviewer = "host-local-unlock"
	}
	store, err := state.OpenExistingRecovery(a.DB)
	if err != nil {
		return err
	}
	defer store.Close()
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	layer := a.Project
	if layer == "" {
		return errors.New("exact installed Project required")
	}
	rec, err := store.UnlockUnknown(ctx, state.RecoveryRequest{
		Layer: layer, LocalReviewer: reviewer, OriginalID: a.Operation, Key: a.RecoveryKey,
	})
	if err != nil {
		return err
	}
	return json.NewEncoder(os.Stdout).Encode(rec)
}
