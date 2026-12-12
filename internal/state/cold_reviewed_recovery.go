package state

import (
	"context"
	"database/sql"
	"os"
)

// ColdReviewedRecovery is an observation-only private copy, never a live
// Root audit handle. Only the local stopped-controller repair coordinator
// may open it while holding the existing controller startup lock.
type ColdReviewedRecovery struct{ snapshot *DiagnosticSnapshot }

func OpenColdReviewedRecovery(ctx context.Context, path string) (*ColdReviewedRecovery, error) {
	return openColdReviewedRecoveryVersion(ctx, path, SchemaVersion)
}

// OpenForwardColdReviewedRecovery permits the historical preparation
// observer to read only the exact source version bound to its upgrade.
// It remains a cold private copy and never creates a live writer.
func OpenForwardColdReviewedRecovery(ctx context.Context, path string, version int) (*ColdReviewedRecovery, error) {
	return openColdReviewedRecoveryVersion(ctx, path, version)
}

func openColdReviewedRecoveryVersion(ctx context.Context, path string, version int) (*ColdReviewedRecovery, error) {
	if os.Geteuid() != 0 {
		return nil, ErrInvalid
	}
	s, e := OpenForwardSchemaSnapshot(ctx, path, version)
	if e != nil {
		return nil, e
	}
	if s.Capture != "SQLITE_EXCLUSIVE_COLD_COPY" {
		s.Close()
		return nil, ErrDiagnosticBusy
	}
	return &ColdReviewedRecovery{snapshot: s}, nil
}
func (s *ColdReviewedRecovery) Close() error { return s.snapshot.Close() }
func (s *ColdReviewedRecovery) ReadNativeNetworkLedger(ctx context.Context, project string) (NativeNetworkLedger, error) {
	return s.snapshot.store.ReadNativeNetworkLedger(ctx, project)
}
func (s *ColdReviewedRecovery) ReadScopedTerminalPeerPolicy(ctx context.Context, project, bridge string) (ScopedTerminalPeerPolicy, error) {
	return s.snapshot.store.ReadScopedTerminalPeerPolicy(ctx, project, bridge)
}
func (s *ColdReviewedRecovery) ReadRootProjectRepairLedger(ctx context.Context, project string, r *ProjectRepairRequest) (MaintenanceLedger, error) {
	if r != nil || !SafeDiagnosticProject(project) {
		return MaintenanceLedger{}, ErrInvalid
	}
	tx, e := s.snapshot.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return MaintenanceLedger{}, e
	}
	defer tx.Rollback()
	l, e := readProjectRepairEvidenceLedgerTx(ctx, tx, project, "")
	if e != nil {
		return l, e
	}
	return l, tx.Commit()
}
func (s *ColdReviewedRecovery) ReadRootDiscardCreate(ctx context.Context, project, bridge, id, uuid string) (DiscardCreateOriginal, error) {
	tx, e := s.snapshot.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return DiscardCreateOriginal{}, e
	}
	defer tx.Rollback()
	p, e := readDiscardCreateTx(ctx, tx, project, bridge, id, uuid)
	if e != nil {
		return p, e
	}
	return p, tx.Commit()
}
func (s *ColdReviewedRecovery) ReplayRecovery(ctx context.Context, r RecoveryRequest) (RecoveryRecord, error) {
	if r.LocalReviewer == "" {
		return RecoveryRecord{}, ErrInvalid
	}
	return s.snapshot.store.ReplayRecovery(ctx, r)
}
