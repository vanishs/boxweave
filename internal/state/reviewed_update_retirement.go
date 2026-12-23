package state

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"strings"
)

// ReviewedUpdateRetirementScope describes historical claim containment, not
// the outcome of the Update or authority to perform any retirement effect.
const ReviewedUpdateRetirementScope = "REVIEWED_CONTAINED_UPDATE_HISTORY"

// Reuse the released Update predicate, and strengthen it for retirement:
// exact typed intent, one native ID, one matched local review receipt and
// pair of audit rows, with an exact original/owner identity. The proof is
// stable when the exact Box is subsequently deleted; the ordinary retirement
// readers separately verify the entire current and retired native lineage.
func reviewedUpdateRetirementTx(ctx context.Context, tx *sql.Tx, project, id string) (uuid, inc, name, proof string, err error) {
	var native, resource, originalDigest, originalKey, recoveryID, recoveryDigest, recoveryKey, reviewer, evidence, ownerState, deleteID string
	var raw, reviewRaw []byte
	var originalAt, releaseAt, deletedAt int64
	rows, err := tx.QueryContext(ctx, `SELECT o.box_uuid,o.incarnation,bx.name,o.native_operation_id,o.resource_key,o.safe_intent,o.intent_digest,o.key_digest,o.updated_at,
 r.id,r.safe_intent,r.intent_digest,r.key_digest,a.reviewer,a.evidence_digest,a.at,bx.state,bx.deleted_at,COALESCE(bx.deleted_by_operation_id,'')
 FROM operations o JOIN owned_boxes bx ON bx.project=o.layer AND bx.uuid=o.box_uuid AND bx.incarnation=o.incarnation
 JOIN recovery_audit a ON a.operation_id=o.id AND a.decision='RECOVERY_UPDATE_CLAIM_RELEASED'
 JOIN recovery_audit b ON b.operation_id=a.operation_id AND b.at=a.at AND b.reviewer=a.reviewer AND b.evidence_digest=a.evidence_digest AND b.decision='RELEASED'
 JOIN operations r ON r.layer=o.layer AND r.actor_id=a.reviewer AND r.created_at=a.at AND r.action='operation_recover'
 WHERE o.layer=? AND o.id=? AND (`+reviewedContainedUpdateReleasedSQL+`)
 AND r.id!=o.id AND r.token_id='host-local' AND r.state='SUCCEEDED' AND r.native_operation_id=''
 AND r.box_uuid=o.box_uuid AND r.incarnation=o.incarnation AND r.resource_key='recovery:'||o.id
 AND r.updated_at=r.created_at AND r.error_class=''
 AND (SELECT count(*) FROM operation_resource_claims c WHERE c.operation_id=r.id)=0
 AND (SELECT count(*) FROM operations n WHERE n.native_operation_id=o.native_operation_id)=1
 AND EXISTS (SELECT 1 FROM operation_events e WHERE e.operation_id=r.id AND e.state='SUCCEEDED' AND e.at=a.at AND e.safe_detail='UPDATE_CLAIM_RELEASED:`+ContainedUpdateReleaseReason+`')`, project, id)
	if err != nil {
		return "", "", "", "", err
	}
	if !rows.Next() {
		err = errors.Join(rows.Err(), rows.Close())
		return "", "", "", "", err
	}
	err = rows.Scan(&uuid, &inc, &name, &native, &resource, &raw, &originalDigest, &originalKey, &originalAt, &recoveryID, &reviewRaw, &recoveryDigest, &recoveryKey, &reviewer, &evidence, &releaseAt, &ownerState, &deletedAt, &deleteID)
	more := rows.Next()
	err = errors.Join(err, rows.Err(), rows.Close())
	if err != nil {
		return "", "", "", "", err
	}
	if more || !validHexID(id) || !validHexID(recoveryID) || !validActivityBoxID(uuid) || uuid != inc || !validActivityBoxID(native) ||
		!auditName(name) || resource != "box:"+name || !scopedPeerSHA(originalDigest) || !scopedPeerSHA(originalKey) ||
		!scopedPeerSHA(recoveryKey) || !scopedPeerSHA(evidence) || releaseAt < originalAt ||
		!safeReviewer.MatchString(strings.TrimPrefix(reviewer, "host-local:")) || !strings.HasPrefix(reviewer, "host-local:") ||
		!forwardRetainableUpdateIntent(raw, uuid) {
		return "", "", "", "", nil
	}
	var review struct {
		Original string `json:"original_operation_id"`
		Review   string `json:"review_sha256"`
	}
	if json.Unmarshal(reviewRaw, &review) != nil || review.Original != id || !scopedPeerSHA(review.Review) {
		return "", "", "", "", nil
	}
	canonical, _ := json.Marshal(review)
	if string(canonical) != string(reviewRaw) || recoveryDigest != admissionIntentDigest(Admission{Action: "operation_recover", SafeIntent: reviewRaw}, nil) {
		return "", "", "", "", nil
	}
	// Original single-Box admissions may use the implicit or explicit
	// single resource key digest; both bind the exact original intent.
	admission := Admission{Action: "box_update", SafeIntent: raw, BoxUUID: uuid, Incarnation: inc}
	implicit := admissionIntentDigest(admission, nil)
	admission.ResourceKeys = []string{resource}
	if originalDigest != implicit && originalDigest != admissionIntentDigest(admission, []string{resource}) {
		return "", "", "", "", nil
	}
	switch ownerState {
	case "OWNED":
		if deletedAt != 0 || deleteID != "" {
			return "", "", "", "", nil
		}
	case "DELETED":
		if deletedAt < releaseAt || !validHexID(deleteID) {
			return "", "", "", "", nil
		}
		var n int
		err = tx.QueryRowContext(ctx, `SELECT count(*) FROM operations d WHERE d.id=? AND d.layer=? AND d.box_uuid=? AND d.incarnation=? AND d.action='box_delete' AND d.state='SUCCEEDED' AND d.resource_key=? AND d.native_operation_id!='' AND d.created_at>=?`, deleteID, project, uuid, inc, resource, releaseAt).Scan(&n)
		if err != nil || n != 1 {
			return "", "", "", "", err
		}
	default:
		return "", "", "", "", nil
	}
	encoded, _ := json.Marshal([]any{id, project, uuid, inc, name, native, resource, originalDigest, originalKey, originalAt, recoveryID, recoveryDigest, recoveryKey, reviewer, evidence, releaseAt, review.Review})
	return uuid, inc, name, digest(string(encoded)), nil
}

func (o MaintenanceOriginal) ReviewedUpdateRetirementHistory() bool {
	return o.Action == "box_update" && o.State == "UNKNOWN" && o.ClaimProtection == "REVIEWED_RELEASED" && o.Claims == 1 && o.NativeReceipt && o.ReviewedContainedUpdate && o.RetirementScope == ReviewedUpdateRetirementScope && scopedPeerSHA(o.ReviewedUpdateRetirementSHA256) && o.BoxUUID != "" && o.BoxUUID == o.Incarnation
}

// UnlockedUnknownHistory is a generic unlock witness. The original stays
// UNKNOWN; retirement and drain must not treat that history as a live lock.
func (o MaintenanceOriginal) UnlockedUnknownHistory() bool {
	return o.State == "UNKNOWN" && o.UnknownUnlocked && o.ClaimProtection == "REVIEWED_RELEASED"
}

// The ordinary drain still requires all *other* originals to be settled.
func (l MaintenanceLedger) HasUnsettledRetirementOriginals() bool {
	for _, o := range l.Originals {
		if !o.ReviewedUpdateRetirementHistory() && !o.ReviewedLocalRetirementHistory() && !o.UnlockedUnknownHistory() {
			return true
		}
	}
	return false
}
