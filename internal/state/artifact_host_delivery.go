package state

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strconv"
)

type ArtifactDeliveryReceipt struct {
	Status     string `json:"status"`
	Method     string `json:"method"`
	ArtifactID string `json:"artifact_id"`
	Size       int64  `json:"size"`
	SHA256     string `json:"sha256"`
	Path       string `json:"path"`
	ObservedAt string `json:"observed_at"`
}

const artifactHostDeliveryEvidence = "ARTIFACT_HOST_DELIVERY_VERIFIED"

func (w Worker) executeHostArtifactDelivery(ctx context.Context, id, project string, in ArtifactIntent) {
	s := w.Store
	// Only the installed non-root Layer's own ledger may use the
	// production delivery root. Fixtures call the private core directly.
	if s.auditReadOnly || os.Geteuid() == 0 || os.Getuid() != os.Geteuid() ||
		project != "user-"+strconv.Itoa(os.Geteuid()) || s.artifactDirectory() != localArtifactLedger+".artifact-stage" {
		_ = retryTerminalJournal(id, "FAILED", func() error {
			return s.FailPreDispatch(context.Background(), id, "ARTIFACT_DELIVERY_REFUSED")
		})
		return
	}
	for _, p := range []string{"/", "/var", "/var/lib"} {
		st, err := os.Lstat(p)
		if err != nil || !trustedDeliveryParent(st, 0) {
			_ = retryTerminalJournal(id, "FAILED", func() error {
				return s.FailPreDispatch(context.Background(), id, "ARTIFACT_DELIVERY_REFUSED")
			})
			return
		}
	}
	w.deliverArtifact(ctx, id, project, in, LocalArtifactDeliveryDirectory, 0)
}

// Called only after Claim and the exact artifact lock, by the installed
// worker or a private test fixture. No second writable Store or new actor.
func (w Worker) deliverArtifact(ctx context.Context, id, project string, in ArtifactIntent, destination string, parentUID uint32) {
	s := w.Store
	var token string
	var raw []byte
	var original ArtifactIntent
	e := s.db.QueryRowContext(ctx, "SELECT token_id,safe_intent FROM operations WHERE id=? AND layer=? AND action='artifact_export_local' AND state='DISPATCHING' AND native_operation_id='' AND resource_key=?", id, project, artifactClaim(in.ArtifactID)).Scan(&token, &raw)
	if e == nil && (json.Unmarshal(raw, &original) != nil || original != in || !in.valid("artifact_export_local")) {
		e = ErrState
	}
	if e != nil {
		_ = retryTerminalJournal(id, "UNKNOWN", func() error {
			return s.Unknown(context.Background(), id, "DISPATCHING", "ARTIFACT_DELIVERY_PUBLICATION_UNCONFIRMED")
		})
		return
	}
	check := func() error { return s.RequireActiveTokenID(ctx, token) }
	review := LocalArtifactReview{Project: project, ArtifactID: in.ArtifactID, Size: in.Size, SHA256: in.SHA256}
	if e = check(); e == nil {
		_, e = exportReviewedArtifact(ctx, s.artifactDirectory(), filepath.Dir(s.artifactDirectory()), destination, parentUID, review, in.DeliverySubdir, in.DeliveryFilename, destination == LocalArtifactDeliveryDirectory,
			func() (Artifact, error) { return readReviewedArtifact(ctx, s, review) }, check)
	}
	if e == nil {
		if e = retryTerminalJournal(id, "SUCCEEDED", func() error {
			return s.finishArtifact(ctx, id, "artifact_export_local", artifactHostDeliveryEvidence)
		}); e == nil {
			return
		}
		_ = retryTerminalJournal(id, "UNKNOWN", func() error {
			return s.Unknown(context.Background(), id, "DISPATCHING", "ARTIFACT_DELIVERY_PUBLICATION_UNCONFIRMED")
		})
		return
	}
	if errors.Is(e, ErrLocalArtifactUnconfirmed) || errors.Is(e, ErrLocalArtifactResidueUnconfirmed) {
		reason := "ARTIFACT_DELIVERY_PUBLICATION_UNCONFIRMED"
		if errors.Is(e, ErrLocalArtifactResidueUnconfirmed) {
			reason = "ARTIFACT_DELIVERY_RESIDUE_UNCONFIRMED"
		}
		_ = retryTerminalJournal(id, "UNKNOWN", func() error {
			return s.Unknown(context.Background(), id, "DISPATCHING", reason)
		})
		return
	}
	// The shared core has proved no publication and removed its own stage.
	// No Incus effect exists. Do not retain claims for normal refusals.
	reason := "ARTIFACT_DELIVERY_REFUSED"
	switch {
	case errors.Is(e, ErrRevoked):
		reason = "ARTIFACT_DELIVERY_AUTH_REVOKED"
	case errors.Is(e, ErrStageReservationCapacity) || errors.Is(e, ErrStageSpaceLow):
		reason = "ARTIFACT_DELIVERY_CAPACITY"
	case LocalArtifactFailureClass(e) == "LOCAL_ARTIFACT_DESTINATION_EXISTS":
		reason = "ARTIFACT_DELIVERY_DESTINATION_EXISTS"
	}
	_ = retryTerminalJournal(id, "FAILED", func() error {
		return s.FailPreDispatch(context.Background(), id, reason)
	})
}
