package state

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"strings"
)

const ReviewedLocalRetirementScope = "REVIEWED_CONTAINED_LOCAL_HISTORY"

// Use the authoritative typed v9 closure predicate, then independently bind
// the exact owner, original intent and recovery receipt. This historical
// witness is deliberately stable across a subsequent verified Box Delete;
// it never certifies the UNKNOWN's native outcome.
func reviewedLocalRetirementTx(ctx context.Context, tx *sql.Tx, project, id string) (uuid, inc, name, proof string, err error) {
	v9, err := unknownSchemaAvailable(ctx, tx)
	if err != nil || !v9 {
		return "", "", "", "", err
	}
	closed, err := reviewedLocalClosurePredicate(ctx, tx)
	if err != nil {
		return "", "", "", "", err
	}
	var action, resource, native, errorClass, originalDigest, originalKey, recoveryID, recoveryDigest, recoveryKey, reviewer, ownerState, deleteID string
	var originalSHA, ledgerSHA, nativeSHA, reviewSHA, auditSHA string
	var raw, reviewRaw []byte
	var originalAt, closedAt, deletedAt int64
	rows, err := tx.QueryContext(ctx, `SELECT o.box_uuid,o.incarnation,b.name,o.action,o.resource_key,o.native_operation_id,o.safe_intent,o.intent_digest,o.key_digest,o.updated_at,o.error_class,
 w.recovery_id,r.safe_intent,r.intent_digest,r.key_digest,w.reviewer,w.original_sha256,w.ledger_sha256,w.native_sha256,w.review_sha256,w.audit_sha256,w.closed_at,b.state,b.deleted_at,coalesce(b.deleted_by_operation_id,'')
 FROM operations o JOIN owned_boxes b ON b.project=o.layer AND b.uuid=o.box_uuid AND b.incarnation=o.incarnation
 JOIN unknown_closures w ON w.operation_id=o.id JOIN operations r ON r.id=w.recovery_id
 WHERE o.layer=? AND o.id=? AND (`+closed+`)
 AND r.updated_at=r.created_at AND r.error_class='' AND
 (SELECT count(*) FROM operation_resource_claims c WHERE c.operation_id=r.id)=0`, project, id)
	if err != nil {
		return "", "", "", "", err
	}
	if !rows.Next() {
		return "", "", "", "", errors.Join(rows.Err(), rows.Close())
	}
	err = rows.Scan(&uuid, &inc, &name, &action, &resource, &native, &raw, &originalDigest, &originalKey, &originalAt, &errorClass, &recoveryID, &reviewRaw, &recoveryDigest, &recoveryKey, &reviewer, &originalSHA, &ledgerSHA, &nativeSHA, &reviewSHA, &auditSHA, &closedAt, &ownerState, &deletedAt, &deleteID)
	more := rows.Next()
	err = errors.Join(err, rows.Err(), rows.Close())
	if err != nil {
		return "", "", "", "", err
	}
	if more || !validHexID(id) || !validHexID(recoveryID) || !validActivityBoxID(uuid) || uuid != inc || !auditName(name) ||
		resource != "box:"+name || maintenanceLocalIntent(action, raw, uuid) != ImpactBoxLocal ||
		!scopedPeerSHA(originalKey) || !scopedPeerSHA(recoveryKey) || closedAt < originalAt ||
		!strings.HasPrefix(reviewer, "host-local:") || !safeReviewer.MatchString(strings.TrimPrefix(reviewer, "host-local:")) {
		return "", "", "", "", nil
	}
	for _, h := range []string{originalSHA, ledgerSHA, nativeSHA, reviewSHA, auditSHA} {
		if !scopedPeerSHA(h) {
			return "", "", "", "", nil
		}
	}
	if native != "" {
		var n int
		if !validActivityBoxID(native) {
			return "", "", "", "", nil
		}
		err = tx.QueryRowContext(ctx, "SELECT count(*) FROM operations WHERE native_operation_id=?", native).Scan(&n)
		if err != nil || n != 1 {
			return "", "", "", "", err
		}
	}
	review := struct {
		Original string `json:"original_operation_id"`
		Review   string `json:"review_sha256"`
	}{id, reviewSHA}
	canonical, _ := json.Marshal(review)
	if string(canonical) != string(reviewRaw) || recoveryDigest != admissionIntentDigest(Admission{Action: "operation_recover", SafeIntent: reviewRaw}, nil) {
		return "", "", "", "", nil
	}
	a := Admission{Action: action, SafeIntent: raw, BoxUUID: uuid, Incarnation: inc}
	implicit := admissionIntentDigest(a, nil)
	a.ResourceKeys = []string{resource}
	explicit := admissionIntentDigest(a, []string{resource})
	incident, err := readUnknownIncidentTx(ctx, tx, id)
	if err != nil {
		return "", "", "", "", err
	}
	if errorClass == syntheticUnknownClass {
		if native != "" || incident.Synthetic == nil || !*incident.Synthetic {
			return "", "", "", "", nil
		}
		var n, dispatched int
		var marker string
		if err = tx.QueryRowContext(ctx, "SELECT count(*),coalesce(max(safe_detail),'') FROM operation_events WHERE operation_id=? AND state='UNKNOWN' AND substr(safe_detail,1,?)=?", id, len(syntheticFixtureReviewMarker), syntheticFixtureReviewMarker).Scan(&n, &marker); err != nil {
			return "", "", "", "", err
		}
		salt := strings.TrimPrefix(marker, syntheticFixtureReviewMarker)
		if n != 1 || !scopedPeerSHA(salt) {
			return "", "", "", "", nil
		}
		if err = tx.QueryRowContext(ctx, "SELECT count(*) FROM operation_events WHERE operation_id=? AND state IN ('DISPATCHING','RUNNING','VERIFYING')", id).Scan(&dispatched); err != nil || dispatched != 0 {
			return "", "", "", "", err
		}
		injection := unknownInjection{source: incident.Source, reason: incident.Reason, permit: &unknownFixturePermit{reviewSHA256: salt}}
		implicit, explicit = injection.intentDigest(implicit), injection.intentDigest(explicit)
	} else if incident.Synthetic != nil && *incident.Synthetic {
		return "", "", "", "", nil
	}
	if originalDigest != implicit && originalDigest != explicit {
		return "", "", "", "", nil
	}
	switch ownerState {
	case "OWNED":
		if deletedAt != 0 || deleteID != "" {
			return "", "", "", "", nil
		}
	case "DELETED":
		if deletedAt < closedAt || !validHexID(deleteID) {
			return "", "", "", "", nil
		}
		var n int
		err = tx.QueryRowContext(ctx, `SELECT count(*) FROM operations WHERE id=? AND layer=? AND box_uuid=? AND incarnation=? AND action='box_delete' AND state='SUCCEEDED' AND resource_key=? AND native_operation_id!='' AND created_at>=?`, deleteID, project, uuid, inc, resource, closedAt).Scan(&n)
		if err != nil || n != 1 {
			return "", "", "", "", err
		}
	default:
		return "", "", "", "", nil
	}
	encoded, _ := json.Marshal([]any{id, project, uuid, inc, name, action, resource, native, errorClass, incident, originalDigest, originalKey, originalAt, recoveryID, recoveryDigest, recoveryKey, reviewer, originalSHA, ledgerSHA, nativeSHA, reviewSHA, auditSHA, closedAt})
	return uuid, inc, name, digest(string(encoded)), nil
}

func (o MaintenanceOriginal) ReviewedLocalRetirementHistory() bool {
	return o.State == "UNKNOWN" && localClosureAction(o.Action) && o.ClaimProtection == "REVIEWED_RELEASED" && o.Claims == 1 && o.ReviewedLocalClosure && o.RetirementScope == ReviewedLocalRetirementScope && scopedPeerSHA(o.ReviewedLocalRetirementSHA256) && o.BoxUUID != "" && o.BoxUUID == o.Incarnation
}
