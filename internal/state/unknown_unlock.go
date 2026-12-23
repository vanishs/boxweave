package state

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"time"
)

const (
	unknownUnlockDecision     = "UNKNOWN_UNLOCKED"
	unknownUnlockEvent        = "UNKNOWN_UNLOCKED_NO_REPLAY"
	unknownUnlockReason       = "UNKNOWN_PROTECTION_UNLOCKED_NO_REPLAY"
	unknownUnlockAlready      = "ORIGINAL_PROTECTION_ALREADY_RELEASED"
	unknownUnlockAlreadyEvent = "UNKNOWN_UNLOCK_ALREADY_RELEASED"
)

// unknownUnlockSQL is true only for an UNKNOWN original that has a matching
// successful unlock receipt. It uses the conventional operations alias o.
func unknownUnlockSQL() string {
	return `o.state='UNKNOWN' AND EXISTS(
 SELECT 1 FROM recovery_audit a
 JOIN operations r ON r.layer=o.layer AND r.action='operation_recover' AND r.resource_key='unlock:'||o.id AND r.state='SUCCEEDED'
 WHERE a.operation_id=o.id AND a.decision='` + unknownUnlockDecision + `' AND a.reviewer=r.actor_id AND a.at=r.updated_at
 AND EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=o.id AND e.state='UNKNOWN' AND e.at=a.at AND e.safe_detail='` + unknownUnlockEvent + `')
 AND EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=r.id AND e.state='SUCCEEDED' AND e.at=a.at AND e.safe_detail='UNKNOWN_UNLOCKED:` + unknownUnlockReason + `')
)`
}

// unlockedUnknownPeerSQL is true for a leftover peer grant whose original
// already has a valid protection-release witness. Interrupt can leave the
// row PENDING rather than UNKNOWN; unlock still does not rewrite it.
func unlockedUnknownPeerSQL(released string) string {
	return unlockedUnknownPeerAliasSQL(released, "peer_grants")
}

func unlockedUnknownPeerAliasSQL(released, alias string) string {
	return alias + `.status IN ('UNKNOWN','PENDING') AND EXISTS(SELECT 1 FROM operations o WHERE o.id=` + alias + `.operation_id AND (` + released + `))`
}

func unlockedUnknownForwardSQL(released string) string {
	return unlockedUnknownForwardAliasSQL(released, "forward_claims")
}

func unlockedUnknownForwardAliasSQL(released, alias string) string {
	return alias + `.state IN ('UNKNOWN','PENDING') AND EXISTS(SELECT 1 FROM operations o WHERE o.id=` + alias + `.operation_id AND (` + released + `))`
}

func unknownUnlockAdmission(r RecoveryRequest) (Admission, error) {
	if r.Stream != "" || r.Review != nil || r.DiscardReviewSHA256 != "" || r.GCReviewSHA256 != "" {
		return Admission{}, ErrInvalid
	}
	a, err := recoveryAdmission(r)
	if err != nil {
		return Admission{}, err
	}
	intent, _ := json.Marshal(struct {
		Original string `json:"original_operation_id"`
		Mode     string `json:"mode"`
	}{r.OriginalID, "unlock"})
	a.SafeIntent = intent
	return a, nil
}

func readUnknownUnlockReplay(ctx context.Context, q credentialRowQuery, r RecoveryRequest, a Admission) (RecoveryRecord, error) {
	var out RecoveryRecord
	var hash, detail string
	var raw []byte
	v := &out.Receipt
	e := q.QueryRowContext(ctx, `SELECT id,tracking_id,state,native_operation_id,work_ref,agent_ref,action,box_uuid,incarnation,error_class,created_at,updated_at,intent_digest,
 COALESCE((SELECT safe_detail FROM operation_events e WHERE e.operation_id=o.id ORDER BY seq DESC LIMIT 1),''),safe_intent
 FROM operations o WHERE layer=? AND actor_id=? AND key_digest=?`, a.Layer, a.ActorID, digest(a.Key)).
		Scan(&v.ID, &v.TrackingID, &v.State, &v.NativeOperationID, &v.WorkRef, &v.AgentRef, &v.Action, &v.BoxUUID, &v.Incarnation, &v.ErrorClass, &v.CreatedAt, &v.UpdatedAt, &hash, &detail, &raw)
	if errors.Is(e, sql.ErrNoRows) {
		return out, ErrNotFound
	}
	if e != nil {
		return out, e
	}
	if v.Action != a.Action || hash != admissionIntentDigest(a, nil) || (a.WorkRef != "" && a.WorkRef != v.WorkRef) || (a.AgentRef != "" && a.AgentRef != v.AgentRef) {
		return RecoveryRecord{}, ErrConflict
	}
	if v.State != "SUCCEEDED" {
		return RecoveryRecord{}, ErrState
	}
	switch detail {
	case "UNKNOWN_UNLOCKED:" + unknownUnlockReason:
		out.Disposition = "UNKNOWN_UNLOCKED"
		out.Reason = unknownUnlockReason
	case unknownUnlockAlreadyEvent + ":" + unknownUnlockAlready:
		out.Disposition = unknownUnlockAlready
		out.Reason = unknownUnlockAlready
	default:
		return RecoveryRecord{}, ErrState
	}
	v.Duplicate = true
	v.NextAction = nextAction(v.State, v.Action, v.ID)
	decorateOperationResources(v, raw)
	out.OriginalID = r.OriginalID
	return out, nil
}

func originalProtectionReleasedQuery(ctx context.Context, q credentialRowQuery, id string) (bool, error) {
	released, err := effectiveClaimReleasedPredicate(ctx, q)
	if err != nil {
		return false, err
	}
	var ok bool
	err = q.QueryRowContext(ctx, "SELECT ("+released+") FROM operations o WHERE o.id=?", id).Scan(&ok)
	return ok, err
}

func releasedUnknownNextAction(id string) NextAction {
	return NextAction{Kind: "READ_EVIDENCE", Tool: "box_activity_get", OperationID: id, View: "evidence"}
}

func receiptNextAction(ctx context.Context, q credentialRowQuery, status, action, id string) NextAction {
	next := nextAction(status, action, id)
	if status != "UNKNOWN" || id == "" || q == nil {
		return next
	}
	released, err := originalProtectionReleasedQuery(ctx, q, id)
	if err != nil || !released {
		return next
	}
	return releasedUnknownNextAction(id)
}

func rewriteReceiptNextActions(ctx context.Context, q credentialRowQuery, recs []Receipt) {
	for i := range recs {
		recs[i].NextAction = receiptNextAction(ctx, q, recs[i].State, recs[i].Action, recs[i].ID)
	}
}

// artifactHasReleasedUnknown is true when this Artifact still has an UNKNOWN
// original whose protection is already released. Unlock does not reopen the
// object for more chunks; it only makes the leftover history, not a live lock.
func artifactHasReleasedUnknown(ctx context.Context, q credentialRowQuery, layer, id string) (bool, error) {
	if layer == "" || !validHexID(id) {
		return false, ErrInvalid
	}
	released, err := effectiveClaimReleasedPredicate(ctx, q)
	if err != nil {
		return false, err
	}
	var ok bool
	err = q.QueryRowContext(ctx, "SELECT EXISTS(SELECT 1 FROM operations o WHERE o.layer=? AND (o.id=? OR o.resource_key=?) AND ("+released+"))", layer, id, artifactClaim(id)).Scan(&ok)
	return ok, err
}

// transferHasReleasedUnknown is true when a leftover UNKNOWN transfer belongs
// to an original whose protection is already released.
func transferHasReleasedUnknown(ctx context.Context, q credentialRowQuery, id string) (bool, error) {
	if !validHexID(id) {
		return false, ErrInvalid
	}
	released, err := effectiveClaimReleasedPredicate(ctx, q)
	if err != nil {
		return false, err
	}
	var ok bool
	err = q.QueryRowContext(ctx, `SELECT EXISTS(
 SELECT 1 FROM operations o
 WHERE (o.id=? OR o.id IN (SELECT operation_id FROM file_transfer_ranges WHERE begin_operation_id=?)
    OR o.id=(SELECT COALESCE(final_operation_id,'') FROM file_transfers WHERE begin_operation_id=?))
 AND (`+released+`))`, id, id, id).Scan(&ok)
	return ok, err
}

func unlockedUnknownTransferSQL(released string) string {
	return `t.state='UNKNOWN' AND EXISTS(
 SELECT 1 FROM operations o
 WHERE (o.id=t.begin_operation_id
    OR o.id IN (SELECT operation_id FROM file_transfer_ranges r WHERE r.begin_operation_id=t.begin_operation_id)
    OR o.id=COALESCE(t.final_operation_id,''))
 AND (` + released + `))`
}

func unlockedUnknownArtifactSQL(released string) string {
	return `EXISTS(SELECT 1 FROM operations o WHERE o.layer=b.layer AND (o.id=b.id OR o.resource_key='artifact:'||b.id) AND (` + released + `))`
}

// OriginalProtectionReleased reports whether an UNKNOWN original already
// has a valid protection-release witness. Unlock, local close and legacy
// reviewed release all count. The original result may still be UNKNOWN.
func (s *Store) OriginalProtectionReleased(ctx context.Context, id string) (bool, error) {
	if s == nil || s.db == nil || !validHexID(id) {
		return false, ErrInvalid
	}
	return originalProtectionReleasedQuery(ctx, s.db, id)
}

func originalProtectionReleasedTx(ctx context.Context, tx *sql.Tx, id string) (bool, error) {
	return originalProtectionReleasedQuery(ctx, tx, id)
}

// UnlockUnknown retires protection for one UNKNOWN original. The original
// state, key and native tracking stay unchanged. No Incus call is made.
func (s *Store) UnlockUnknown(ctx context.Context, r RecoveryRequest) (RecoveryRecord, error) {
	var zero RecoveryRecord
	a, err := unknownUnlockAdmission(r)
	if err != nil {
		return zero, err
	}
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return zero, err
	}
	defer tx.Rollback()
	if err = recoveryAuthorized(ctx, tx, r, a); err != nil {
		return zero, err
	}
	if prior, e := readUnknownUnlockReplay(ctx, tx, r, a); e == nil {
		return prior, tx.Commit()
	} else if !errors.Is(e, ErrNotFound) {
		return zero, e
	}
	t, err := readRecoveryTarget(ctx, tx, r.Layer, r.OriginalID)
	if err != nil {
		return zero, err
	}
	if t.State != "UNKNOWN" {
		return zero, ErrState
	}
	already, err := originalProtectionReleasedTx(ctx, tx, t.ID)
	if err != nil {
		return zero, err
	}
	id, err := newID()
	if err != nil {
		return zero, err
	}
	tracking, err := newID()
	if err != nil {
		return zero, err
	}
	now := time.Now().UnixNano()
	disposition, reason, successDetail := "UNKNOWN_UNLOCKED", unknownUnlockReason, "UNKNOWN_UNLOCKED:"+unknownUnlockReason
	if already {
		disposition, reason, successDetail = unknownUnlockAlready, unknownUnlockAlready, unknownUnlockAlreadyEvent+":"+unknownUnlockAlready
	}
	_, err = tx.ExecContext(ctx, `INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,work_ref,agent_ref,resource_key,box_uuid,incarnation,state,error_class,created_at,updated_at)
 VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED','',?,?)`, id, tracking, id, a.Layer, a.ActorID, a.TokenID, digest(a.Key), a.Action, admissionIntentDigest(a, nil), a.SafeIntent, a.WorkRef, a.AgentRef, "unlock:"+t.ID, t.UUID, t.Incarnation, now, now)
	if err != nil {
		return zero, err
	}
	if _, err = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,'ADMITTED','UNKNOWN_UNLOCK_LEDGER_ONLY')", id, now); err != nil {
		return zero, err
	}
	if _, err = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,'SUCCEEDED',?)", id, now, successDetail); err != nil {
		return zero, err
	}
	if !already {
		evidence, _ := json.Marshal([]any{id, t.ID, t.UpdatedAt, t.Action, t.ErrorClass, unknownUnlockReason})
		if _, err = tx.ExecContext(ctx, "INSERT INTO recovery_audit(operation_id,at,reviewer,decision,evidence_digest) VALUES(?,?,?,?,?)", t.ID, now, a.ActorID, unknownUnlockDecision, digest(string(evidence))); err != nil {
			return zero, err
		}
		if _, err = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,'UNKNOWN',?)", t.ID, now, unknownUnlockEvent); err != nil {
			return zero, err
		}
	}
	if err = tx.Commit(); err != nil {
		return zero, err
	}
	record := RecoveryRecord{Receipt: Receipt{ID: id, TrackingID: tracking, State: "SUCCEEDED", Action: a.Action, BoxUUID: t.UUID, Incarnation: t.Incarnation, WorkRef: a.WorkRef, AgentRef: a.AgentRef, CreatedAt: now, UpdatedAt: now, NextAction: nextAction("SUCCEEDED", a.Action, id)}, OriginalID: t.ID, Disposition: disposition, Reason: reason}
	decorateOperationResources(&record.Receipt, a.SafeIntent)
	return record, nil
}
