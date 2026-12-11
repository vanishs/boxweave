package state

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"time"
)

// Project repair is a fixed installed-policy operation, not an arbitrary
// Project update or an original Box recovery. Reuse the normal actor/key
// namespace and receipt ledger without changing the schema.
type ProjectRepairRequest struct {
	Layer, ActorID, TokenID, Key, ReviewSHA256, WorkRef, AgentRef string
}

type projectRepairIntent struct {
	ReviewSHA256 string `json:"project_repair_review_sha256"`
}

func projectRepairResource(project string) string { return "project-repair:" + project }

func projectRepairAdmission(r ProjectRepairRequest) (Admission, error) {
	if !SafeDiagnosticProject(r.Layer) || !validHexID(r.ActorID) || !validHexID(r.TokenID) || !scopedPeerSHA(r.ReviewSHA256) || len(r.Key) < 16 || len(r.Key) > 128 || !validRef(r.WorkRef) || !validRef(r.AgentRef) {
		return Admission{}, ErrInvalid
	}
	raw, _ := json.Marshal(projectRepairIntent{r.ReviewSHA256})
	return Admission{Layer: r.Layer, ActorID: r.ActorID, TokenID: r.TokenID, Key: r.Key, Action: "operation_recover", SafeIntent: raw, WorkRef: r.WorkRef, AgentRef: r.AgentRef}, nil
}

func ValidateProjectRepairRequest(r ProjectRepairRequest) error {
	_, e := projectRepairAdmission(r)
	return e
}

func projectRepairAdmissionBarrier(ctx context.Context, tx *sql.Tx, project string) error {
	return admissionBlock(ctx, tx, `SELECT o.id,o.state FROM operations o WHERE o.layer=? AND o.action='operation_recover' AND o.resource_key=? AND o.state IN ('ADMITTED','DISPATCHING','RUNNING','VERIFYING','UNKNOWN','OBSERVING')`, project, projectRepairResource(project))
}

func readProjectRepairReservation(ctx context.Context, tx *sql.Tx, r ProjectRepairRequest, requireActive bool) (Receipt, error) {
	a, e := projectRepairAdmission(r)
	if e != nil {
		return Receipt{}, e
	}
	if requireActive {
		active, e := activeCredentialForActor(ctx, tx, r.ActorID, r.TokenID)
		if e != nil {
			return Receipt{}, e
		}
		if !active {
			return Receipt{}, ErrRevoked
		}
	}
	rec, e := readReviewedReservation(ctx, tx, a, projectRepairResource(r.Layer))
	if e != nil {
		return Receipt{}, e
	}
	var n int
	if e = tx.QueryRowContext(ctx, `SELECT (SELECT count(*) FROM operation_resource_claims WHERE operation_id=?)+(SELECT count(*) FROM recovery_audit WHERE operation_id=? AND (? IN ('DISPATCHING','UNKNOWN') OR decision!='LOCAL_REVIEWED_SETTLEMENT'))`, rec.ID, rec.ID, rec.State).Scan(&n); e != nil || n != 0 {
		return Receipt{}, ErrConflict
	}
	if rec.NativeOperationID != "" || rec.BoxUUID != "" || rec.Incarnation != "" {
		return Receipt{}, ErrConflict
	}
	return rec, nil
}

// projectRepairClosedPredicate does not grant repair authority. The Root
// observer still checks exact native inventory, current guard, policy and
// review binding before any write. A damaged closure stays a blocker.
func projectRepairClosedPredicate(ctx context.Context, q credentialRowQuery) (string, error) {
	local, err := reviewedLocalClosurePredicate(ctx, q)
	if err != nil {
		return "", err
	}
	return "((" + local + ") OR (" + reviewedContainedUpdateReleasedSQL + "))", nil
}

// ReviewedProjectRepairHistory is a projection of the same two supported
// typed closure branches. Keep the original in the maintenance witness.
func (o MaintenanceOriginal) ReviewedProjectRepairHistory() bool {
	if o.State != "UNKNOWN" || o.ClaimProtection != "REVIEWED_RELEASED" || o.Claims != 1 {
		return false
	}
	return o.ReviewedLocalClosure && localClosureAction(o.Action) ||
		o.ReviewedContainedUpdate && o.Action == "box_update" && o.NativeReceipt
}

// readProjectRepairCandidatesTx admits either the existing single
// quarantine Create route or a bounded set of independent retained local
// originals. No mixed pending Create/local set, shared effect, live work,
// duplicated Box or unproved lineage is accepted. This is not closure:
// every original and resource claim remains unchanged.
func readProjectRepairCandidatesTx(ctx context.Context, tx *sql.Tx, project, exclusion string) ([]MaintenanceLocalOriginal, string, error) {
	released, err := projectRepairClosedPredicate(ctx, tx)
	if err != nil {
		return nil, "", err
	}
	rows, err := tx.QueryContext(ctx, `SELECT o.id,o.action,o.state FROM operations o
 WHERE o.layer=? AND o.id<>? AND o.state IN ('ADMITTED','DISPATCHING','RUNNING','VERIFYING','UNKNOWN','OBSERVING')
 AND NOT (`+released+`) ORDER BY o.id LIMIT 129`, project, exclusion)
	if err != nil {
		return nil, "", err
	}
	type candidate struct{ id, action, status string }
	var candidates []candidate
	for rows.Next() {
		var v candidate
		if err = rows.Scan(&v.id, &v.action, &v.status); err != nil {
			break
		}
		candidates = append(candidates, v)
	}
	err = errors.Join(err, rows.Err(), rows.Close())
	if err != nil {
		return nil, "", err
	}
	if len(candidates) > 128 {
		return nil, "", ErrResourceLocked
	}
	if len(candidates) == 1 && candidates[0].action == "box_create" && candidates[0].status == "UNKNOWN" {
		id := candidates[0].id
		var bridge string
		if err = tx.QueryRowContext(ctx, `SELECT json_extract(safe_intent,'$.bridge') FROM operations WHERE id=? AND layer=? AND json_valid(safe_intent)`, id, project).Scan(&bridge); err != nil {
			return nil, "", ErrResourceLocked
		}
		if _, err = readDiscardCreateWithReservationTx(ctx, tx, project, bridge, id, "", exclusion); err != nil {
			return nil, "", ErrResourceLocked
		}
		return nil, id, nil
	}
	seen := map[string]bool{}
	var local []MaintenanceLocalOriginal
	for _, v := range candidates {
		if v.status != "UNKNOWN" || !localClosureAction(v.action) {
			return nil, "", ErrResourceLocked
		}
		p, err := readLocalOriginalScopeTx(ctx, tx, project, v.id, true)
		if err != nil {
			return nil, "", ErrResourceLocked
		}
		t := p.Original.Target
		if seen[t.UUID] {
			return nil, "", ErrResourceLocked
		}
		seen[t.UUID] = true
		parent, err := checkGenericRecoveryScopeTx(ctx, tx, t, "")
		if err != nil || parent != "" {
			return nil, "", ErrResourceLocked
		}
		peer, forward, binding, fence, err := countDeleteDependencies(ctx, tx, project, t.UUID)
		if err != nil || peer+forward != 0 || binding != 1 || fence != 2 {
			return nil, "", ErrResourceLocked
		}
		local = append(local, p)
	}
	return local, "", nil
}

// RepairLocalOriginals is private typed evidence for the Root observer,
// not a public diagnostic payload. An incomplete or unsupported set is
// never silently filtered from the full ledger.
func readProjectRepairEvidenceLedgerTx(ctx context.Context, tx *sql.Tx, project, exclusion string) (MaintenanceLedger, error) {
	l, err := readMaintenanceLedgerForReview(ctx, tx, project, exclusion)
	if err != nil {
		return l, err
	}
	local, _, err := readProjectRepairCandidatesTx(ctx, tx, project, exclusion)
	if errors.Is(err, ErrResourceLocked) {
		return l, nil // the original list still contains every blocker
	}
	if err != nil {
		return l, err
	}
	l.RepairLocalOriginals = local
	return l, nil
}

func (s *Store) AdmitReviewedProjectRepair(ctx context.Context, r ProjectRepairRequest) (Receipt, error) {
	var zero Receipt
	a, e := projectRepairAdmission(r)
	if e != nil {
		return zero, e
	}
	tx, e := s.db.BeginTx(ctx, nil)
	if e != nil {
		return zero, e
	}
	defer tx.Rollback()
	if prior, e := readProjectRepairReservation(ctx, tx, r, true); e == nil {
		return prior, tx.Commit()
	} else if !errors.Is(e, ErrNotFound) {
		return zero, e
	}
	if e = projectRepairAdmissionBarrier(ctx, tx, r.Layer); e != nil {
		return zero, e
	}
	// Admission validates the exact ledger scope. Root independently
	// re-observes every retained local target and the full native
	// inventory before dispatching the reviewed policy change.
	if _, _, e = readProjectRepairCandidatesTx(ctx, tx, r.Layer, ""); e != nil {
		return zero, e
	}
	id, e := newID()
	if e != nil {
		return zero, e
	}
	tracking, e := newID()
	if e != nil {
		return zero, e
	}
	now := time.Now().UnixNano()
	if _, e = tx.ExecContext(ctx, `INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,work_ref,agent_ref,resource_key,box_uuid,incarnation,state,error_class,created_at,updated_at)
	VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'','','DISPATCHING','',?,?)`, id, tracking, id, a.Layer, a.ActorID, a.TokenID, digest(a.Key), a.Action, admissionIntentDigest(a, nil), a.SafeIntent, a.WorkRef, a.AgentRef, projectRepairResource(r.Layer), now, now); e != nil {
		return zero, e
	}
	for _, v := range []struct{ state, detail string }{{"ADMITTED", "REVIEWED_PROJECT_REPAIR_ADMITTED"}, {"DISPATCHING", "REVIEWED_PROJECT_REPAIR_ROOT_HANDOFF"}} {
		if _, e = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,?,?)", id, now, v.state, v.detail); e != nil {
			return zero, e
		}
	}
	rec, e := readProjectRepairReservation(ctx, tx, r, true)
	if e != nil {
		return zero, e
	}
	rec.Duplicate = false
	return rec, tx.Commit()
}

func (s *Store) ReadRootProjectRepairAdmission(ctx context.Context, r ProjectRepairRequest) (Receipt, error) {
	if s == nil || !s.IsNetworkAuditReadOnly() {
		return Receipt{}, ErrInvalid
	}
	tx, e := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return Receipt{}, e
	}
	defer tx.Rollback()
	rec, e := readProjectRepairReservation(ctx, tx, r, true)
	if e != nil {
		return Receipt{}, e
	}
	return rec, tx.Commit()
}

func readProjectRepairLedgerTx(ctx context.Context, tx *sql.Tx, project string, r *ProjectRepairRequest) (MaintenanceLedger, error) {
	exclusion := ""
	if r != nil {
		if r.Layer != project {
			return MaintenanceLedger{}, ErrInvalid
		}
		rec, e := readProjectRepairReservation(ctx, tx, *r, true)
		if e != nil {
			return MaintenanceLedger{}, e
		}
		if !reviewedDiscardPending(rec.State) {
			return MaintenanceLedger{}, ErrState
		}
		exclusion = rec.ID
	}
	return readProjectRepairEvidenceLedgerTx(ctx, tx, project, exclusion)
}

// Read the same exact installed ledger as the local review, with only the
// independently verified reservation excluded from its review digest.
func (s *Store) ReadRootProjectRepairLedger(ctx context.Context, project string, r *ProjectRepairRequest) (MaintenanceLedger, error) {
	if s == nil || !s.IsNetworkAuditReadOnly() || !SafeDiagnosticProject(project) {
		return MaintenanceLedger{}, ErrInvalid
	}
	tx, e := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return MaintenanceLedger{}, e
	}
	defer tx.Rollback()
	l, e := readProjectRepairLedgerTx(ctx, tx, project, r)
	if e != nil {
		return MaintenanceLedger{}, e
	}
	return l, tx.Commit()
}

func (s *Store) ReadRootProjectRepairPendingCreate(ctx context.Context, r ProjectRepairRequest, bridge, id, uuid string) (DiscardCreateOriginal, error) {
	if s == nil || !s.IsNetworkAuditReadOnly() {
		return DiscardCreateOriginal{}, ErrInvalid
	}
	tx, e := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return DiscardCreateOriginal{}, e
	}
	defer tx.Rollback()
	rec, e := readProjectRepairReservation(ctx, tx, r, true)
	if e != nil {
		return DiscardCreateOriginal{}, e
	}
	if !reviewedDiscardPending(rec.State) {
		return DiscardCreateOriginal{}, ErrState
	}
	p, e := readDiscardCreateWithReservationTx(ctx, tx, r.Layer, bridge, id, uuid, rec.ID)
	if e != nil {
		return DiscardCreateOriginal{}, e
	}
	return p, tx.Commit()
}

// Consume a Root-attested result; no native ID is invented for the
// synchronous Incus Project update. A verified receipt can be recorded
// even if authorization was revoked after the effect was sent.
func (s *Store) FinishReviewedProjectRepair(ctx context.Context, r ProjectRepairRequest, id, reason, evidence string) (Receipt, error) {
	var zero Receipt
	next := "FAILED"
	switch reason {
	case "PROJECT_POLICY_REPAIRED":
		if !scopedPeerSHA(evidence) {
			return zero, ErrInvalid
		}
		next = "SUCCEEDED"
	case "PROJECT_REPAIR_PREIMAGE_CHANGED_OR_BLOCKED":
		if evidence != "" {
			return zero, ErrInvalid
		}
	default:
		return zero, ErrInvalid
	}
	tx, e := s.db.BeginTx(ctx, nil)
	if e != nil {
		return zero, e
	}
	defer tx.Rollback()
	rec, e := readProjectRepairReservation(ctx, tx, r, false)
	if e != nil {
		return zero, e
	}
	if rec.ID != id {
		return zero, ErrConflict
	}
	if !reviewedDiscardPending(rec.State) {
		return zero, ErrState
	}
	now := time.Now().UnixNano()
	class, detail := reason, reason
	if next == "SUCCEEDED" {
		class = ""
		detail = reason + ":" + evidence
	}
	res, e := tx.ExecContext(ctx, "UPDATE operations SET state=?,error_class=?,updated_at=? WHERE id=? AND state IN ('DISPATCHING','UNKNOWN')", next, class, now, id)
	if e != nil {
		return zero, e
	}
	if n, e := res.RowsAffected(); e != nil || n != 1 {
		return zero, ErrConflict
	}
	if _, e = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,?,?)", id, now, next, detail); e != nil {
		return zero, e
	}
	rec, e = readProjectRepairReservation(ctx, tx, r, false)
	if e != nil {
		return zero, e
	}
	rec.Duplicate = false
	return rec, tx.Commit()
}
