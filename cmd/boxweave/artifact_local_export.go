package main

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/vanishs/boxweave/internal/install"
	"github.com/vanishs/boxweave/internal/state"
)

// Only run() can select this fixed local command, after acquiring its normal
// forward command gate. No network handler invokes this function.
func runLocalArtifactExport(review state.LocalArtifactReview, dir string, approve bool) error {
	if !approve || dir != state.LocalArtifactDeliveryDirectory || review.Project == "" ||
		review.ArtifactID == "" || review.SHA256 == "" || review.Size < 0 {
		return errors.New("LOCAL_ARTIFACT_REVIEW_REQUIRED")
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	ctx, cancel := context.WithTimeout(ctx, 120*time.Second)
	defer cancel()
	check := func() error {
		if err := ctx.Err(); err != nil {
			return err
		}
		return install.VerifyLocalArtifactExportIdentity(review.Project, version, commit)
	}
	if err := check(); err != nil {
		return err
	}
	result, err := state.ExportLocalArtifact(ctx, review, check)
	if errors.Is(err, state.ErrLocalArtifactUnconfirmed) {
		return err
	}
	if err != nil {
		// Never print private database/stage paths, contents or raw SQL.
		return errors.New("LOCAL_ARTIFACT_EXPORT_REFUSED: inspect the reviewed local destination and installed state")
	}
	if err := json.NewEncoder(os.Stdout).Encode(result); err != nil {
		return state.ErrLocalArtifactUnconfirmed
	}
	return nil
}
