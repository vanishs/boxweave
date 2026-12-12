//go:build boxweave_lab

package state

// This adapter is compiled only into explicitly built disposable-lab
// candidates. The ordinary product does not expose either entrypoint.
import (
	"context"
	"database/sql"
	"encoding/json"
	"time"
)

// LabFixtureScope is a description of root-reviewed fixture evidence,
// not a bearer capability. The local command validates the root-owned
// enrollment and independently observed native scope before delegation.
type LabFixtureScope struct {
	Project, ActorID, TokenID string
	EnrolledNS                int64
	EnrollmentSHA256          string
	LedgerSHA256              string
	BoxUUID, CreateID         string
}

type LabUnknownInput struct {
	Scope               LabFixtureScope
	Action, Key, Reason string
}

func labFreshFixtureTx(ctx context.Context, tx *sql.Tx, scope LabFixtureScope, empty bool) error {
	if !SafeDiagnosticProject(scope.Project) || !validHexID(scope.ActorID) ||
		scope.TokenID != scope.ActorID {
		return ErrInvalid // first adapter supports an existing direct lab actor only
	}
	active, e := activeCredentialForActor(ctx, tx, scope.ActorID, scope.TokenID)
	if e != nil {
		return e
	}
	if !active {
		return ErrRevoked
	}
	v9, e := unknownSchemaAvailable(ctx, tx)
	if e != nil {
		return e
	}
	if !v9 {
		return ErrInvalid
	}
	l, e := readMaintenanceLedger(ctx, tx, scope.Project)
	if e != nil {
		return e
	}
	if l.ForeignRows != 0 || l.OrphanBindings != 0 || l.OrphanFences != 0 ||
		l.Retired != 0 || len(l.RetiredBoxes) != 0 || len(l.Peers) != 0 || len(l.Forwards) != 0 ||
		len(l.LegacyPending) != 0 || len(l.LegacyCompactions) != 0 {
		return ErrResourceLocked
	}
	if scope.LedgerSHA256 != l.ObservationDigest() {
		return ErrConflict
	}
	var n int
	if empty {
		if len(l.Boxes) != 0 || len(l.Originals) != 0 {
			return ErrResourceLocked
		}
		if e = tx.QueryRowContext(ctx, "SELECT count(*) FROM operations").Scan(&n); e != nil {
			return e
		}
		if n != 0 {
			return ErrResourceLocked
		}
		return nil
	}
	if scope.EnrolledNS <= 0 || scope.EnrolledNS > time.Now().UnixNano() ||
		time.Now().UnixNano()-scope.EnrolledNS > int64(time.Hour) ||
		!scopedPeerSHA(scope.EnrollmentSHA256) || !validActivityBoxID(scope.BoxUUID) ||
		!validHexID(scope.CreateID) || len(l.Boxes) == 0 || len(l.Boxes) > 3 {
		return ErrInvalid
	}
	// Only fresh successful Creates by the enrolled actor, and already
	// recorded synthetic UNKNOWNs from this fixture experiment, may exist.
	// No arbitrary existing workload or old/recovered Create can qualify.
	if e = tx.QueryRowContext(ctx, `SELECT count(*) FROM operations o WHERE NOT (
	o.layer=? AND o.actor_id=? AND o.token_id=? AND o.created_at>=? AND
	((o.action='box_create' AND o.state='SUCCEEDED' AND EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=o.id AND e.state='SUCCEEDED' AND e.safe_detail='ORIGINAL_CREATE_UUID_ATOMIC'))
	OR (o.state='UNKNOWN' AND o.error_class=? AND o.native_operation_id='' AND EXISTS(SELECT 1 FROM unknown_incidents i WHERE i.operation_id=o.id AND i.synthetic=1 AND i.source IN ('USER_CLI','DEV_TOOLS')))))`,
		scope.Project, scope.ActorID, scope.TokenID, scope.EnrolledNS, syntheticUnknownClass).Scan(&n); e != nil {
		return e
	}
	if n != 0 {
		return ErrResourceLocked
	}
	found := false
	for _, b := range l.Boxes {
		if !b.CreateProof || b.BindingState != "PINNED" || b.UUID != b.Incarnation {
			return ErrResourceLocked
		}
		if b.UUID == scope.BoxUUID && b.CreateOriginal == scope.CreateID {
			found = true
		}
	}
	if !found {
		return ErrResourceLocked
	}
	if len(l.Originals) > 3 {
		return ErrResourceLocked
	}
	for _, o := range l.Originals {
		if o.State != "UNKNOWN" || o.NativeReceipt || o.ClaimProtection != "RETAINED" {
			return ErrResourceLocked
		}
		incident, e := readUnknownIncidentTx(ctx, tx, o.ID)
		if e != nil {
			return e
		}
		if incident.Synthetic == nil || !*incident.Synthetic {
			return ErrResourceLocked
		}
	}
	return nil
}

// The snapshot is read-only. It never mints a permit.
func (s *DiagnosticSnapshot) ReviewLabFixture(ctx context.Context, scope LabFixtureScope, empty bool) error {
	if s == nil || s.store == nil || s.store.db == nil {
		return ErrInvalid
	}
	tx, e := s.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return e
	}
	defer tx.Rollback()
	if e = labFreshFixtureTx(ctx, tx, scope, empty); e != nil {
		return e
	}
	return tx.Commit()
}

// The command worker is a restricted, root-authenticated lab process.
// This internal build-only entry repeats the reviewed ledger and all
// fixture identity checks. It cannot dispatch a native operation.
func (s *Store) injectLabUnknown(ctx context.Context, in LabUnknownInput, developer bool) (Receipt, error) {
	q := in.Scope
	if !validUnknownReason(in.Reason) || len(in.Key) < 16 || len(in.Key) > 128 {
		return Receipt{}, ErrInvalid
	}
	if in.Action != "box_start" && in.Action != "box_stop" && in.Action != "box_restart" {
		return Receipt{}, ErrInvalid
	}
	tx, e := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return Receipt{}, e
	}
	defer tx.Rollback()
	if e = labFreshFixtureTx(ctx, tx, q, false); e != nil {
		return Receipt{}, e
	}
	var name string
	if e = tx.QueryRowContext(ctx, "SELECT name FROM owned_boxes WHERE project=? AND uuid=? AND incarnation=? AND state='OWNED'", q.Project, q.BoxUUID, q.BoxUUID).Scan(&name); e != nil {
		return Receipt{}, e
	}
	if e = tx.Commit(); e != nil {
		return Receipt{}, e
	}
	// Stable fixture salt allows exact replay after the synthetic original
	// itself changes the observed ledger. Fresh admission revalidates the
	// newly approved exact observation in its own write transaction.
	salt, _ := json.Marshal([]string{"boxweave-lab-enrollment-v1", q.EnrollmentSHA256, q.CreateID, q.BoxUUID, q.ActorID, q.TokenID})
	permit := &unknownFixturePermit{store: s, project: q.Project, uuid: q.BoxUUID, incarnation: q.BoxUUID,
		resource: "box:" + name, reviewSHA256: digest(string(salt)), createID: q.CreateID, actorID: q.ActorID, tokenID: q.TokenID,
		labScope: &q}
	raw, _ := json.Marshal(struct {
		BoxID string `json:"box_id"`
	}{q.BoxUUID})
	a := Admission{Layer: q.Project, ActorID: q.ActorID, TokenID: q.TokenID, Key: in.Key, RequestID: "lab-unknown", Action: in.Action,
		ResourceKey: permit.resource, BoxUUID: q.BoxUUID, Incarnation: q.BoxUUID, SafeIntent: raw}
	if developer {
		return s.injectDeveloperUnknown(ctx, a, permit, in.Reason)
	}
	return s.injectCLIUnknown(ctx, a, permit, in.Reason)
}

func (s *Store) InjectLabCLIUnknown(ctx context.Context, in LabUnknownInput) (Receipt, error) {
	return s.injectLabUnknown(ctx, in, false)
}
func (s *Store) InjectLabDeveloperUnknown(ctx context.Context, in LabUnknownInput) (Receipt, error) {
	return s.injectLabUnknown(ctx, in, true)
}

// Implementation attached to the private capability, never to Admission.
func (p *unknownFixturePermit) checkLabScope(ctx context.Context, tx *sql.Tx) error {
	if p.labScope == nil {
		return nil
	} // existing source-only test factory
	return labFreshFixtureTx(ctx, tx, *p.labScope, false)
}
