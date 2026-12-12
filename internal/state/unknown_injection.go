package state

import (
	"context"
	"database/sql"
	"encoding/json"
)

const syntheticUnknownClass = "SYNTHETIC_UNKNOWN_NO_DISPATCH"
const syntheticFixtureReviewMarker = "SYNTHETIC_UNKNOWN_FIXTURE_REVIEW_V1:"

// This private capability is deliberately not a request/wire structure.
// Only a trusted local fixture-enrollment adapter may mint it after
// positively identifying a disposable owned fixture and its exact review.
// The separately tagged lab adapter and source fixtures supply this capability.
// A review digest by itself is not authority.
type unknownFixturePermit struct {
	store                                              *Store
	project, uuid, incarnation, resource, reviewSHA256 string
	createID, actorID, tokenID                         string
	labScope                                           *LabFixtureScope
}

type unknownInjection struct {
	permit         *unknownFixturePermit
	source, reason string
}

func (s *Store) injectCLIUnknown(ctx context.Context, a Admission, permit *unknownFixturePermit, reason string) (Receipt, error) {
	return s.admitScoped(ctx, a, &unknownInjection{permit: permit, source: unknownSourceCLI, reason: reason})
}
func (s *Store) injectDeveloperUnknown(ctx context.Context, a Admission, permit *unknownFixturePermit, reason string) (Receipt, error) {
	return s.admitScoped(ctx, a, &unknownInjection{permit: permit, source: unknownSourceDev, reason: reason})
}

func (i *unknownInjection) valid(s *Store, a Admission, claims []string) bool {
	p := i.permit
	return p != nil && p.store == s && SafeDiagnosticProject(p.project) && validActivityBoxID(p.uuid) &&
		p.uuid == p.incarnation && scopedPeerSHA(p.reviewSHA256) &&
		validHexID(p.createID) && validHexID(p.actorID) && validHexID(p.tokenID) &&
		a.ActorID == p.actorID && a.TokenID == p.tokenID &&
		a.Layer == p.project && a.BoxUUID == p.uuid && a.Incarnation == p.incarnation && a.ResourceKey == p.resource &&
		len(claims) == 1 && claims[0] == p.resource && !a.CleanupDependencies && a.Transfer == nil && a.ForwardCreate == nil && a.ForwardDeleteID == "" &&
		(i.source == unknownSourceCLI || i.source == unknownSourceDev) && validUnknownReason(i.reason) &&
		maintenanceLocalIntent(a.Action, a.SafeIntent, a.BoxUUID) == ImpactBoxLocal
}

func (i *unknownInjection) intentDigest(base string) string {
	b, _ := json.Marshal([]string{"boxweave-synthetic-unknown-intent-v1", base, i.source, i.reason, i.permit.reviewSHA256})
	return digest(string(b))
}

func (i *unknownInjection) checkFixtureTx(ctx context.Context, tx *sql.Tx, a Admission) error {
	if err := i.permit.checkLabScope(ctx, tx); err != nil {
		return err
	}
	ok, err := unknownSchemaAvailable(ctx, tx)
	if err != nil {
		return err
	}
	if !ok {
		return ErrInvalid
	}
	var n int
	if err = tx.QueryRowContext(ctx, `SELECT count(*) FROM owned_boxes WHERE project=? AND uuid=? AND incarnation=? AND state='OWNED' AND 'box:'||name=?`, a.Layer, a.BoxUUID, a.Incarnation, a.ResourceKey).Scan(&n); err != nil {
		return err
	}
	if n != 1 {
		return ErrResourceLocked
	}
	// A valid pin alone does not establish a fresh fixture's Create
	// lineage. Bind the original successful Create from the trusted
	// enrollment, including its actor and original atomic effect.
	var exact int
	if err = tx.QueryRowContext(ctx, `SELECT count(*) FROM operations c WHERE c.id=? AND c.layer=? AND c.action='box_create' AND c.state='SUCCEEDED' AND c.box_uuid=? AND c.incarnation=? AND c.resource_key=? AND c.actor_id=? AND c.token_id=? AND EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=c.id AND e.state='SUCCEEDED' AND e.safe_detail='ORIGINAL_CREATE_UUID_ATOMIC') AND `+successfulCreateLineageEvidence, i.permit.createID, a.Layer, a.BoxUUID, a.Incarnation, a.ResourceKey, a.ActorID, a.TokenID).Scan(&exact); err != nil {
		return err
	}
	if exact != 1 {
		return ErrResourceLocked
	}
	_, status, err := readLifecycleRecoveryPin(ctx, tx, RecoveryTarget{Layer: a.Layer, UUID: a.BoxUUID, Incarnation: a.Incarnation, Resource: a.ResourceKey})
	if err != nil {
		return err
	}
	if status != "PINNED" {
		return ErrResourceLocked
	}
	return nil
}

// No Claim or native dispatch event is manufactured. The admitted original,
// its real claims and the synthetic UNKNOWN transition are one transaction;
// ordinary workers never see an ADMITTED synthetic original.
func (i *unknownInjection) finishTx(ctx context.Context, tx *sql.Tx, id string, now int64) error {
	if err := oneTransferRow(tx.ExecContext(ctx, "UPDATE operations SET state='UNKNOWN',error_class=?,updated_at=? WHERE id=? AND state='ADMITTED' AND native_operation_id=''", syntheticUnknownClass, now, id)); err != nil {
		return err
	}
	if err := settleTransferTransitionTx(ctx, tx, id, "UNKNOWN"); err != nil {
		return err
	}
	if err := setUnknownEventTx(ctx, tx, id, i.source, i.reason, syntheticUnknownClass, now); err != nil {
		return err
	}
	// Retain the salt needed to independently verify the synthetic intent
	// after its exact Box is deleted. This digest is not authority.
	_, err := tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,'UNKNOWN',?)", id, now, syntheticFixtureReviewMarker+i.permit.reviewSHA256)
	return err
}
