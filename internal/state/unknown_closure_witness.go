package state

import (
	"context"
	"database/sql"
)

func recordUnknownClosureTx(ctx context.Context, tx *sql.Tx, r RecoveryRequest, t RecoveryTarget, p RecoveryProof, recoveryID, reviewer, evidence string, now int64) error {
	ok, err := unknownSchemaAvailable(ctx, tx)
	if err != nil || !ok {
		return err
	}
	if r.Review == nil || p.Kind != RecoveryCloseLocal || !validHexID(recoveryID) || !scopedPeerSHA(evidence) {
		return ErrInvalid
	}
	_, err = tx.ExecContext(ctx, `INSERT INTO unknown_closures(operation_id,recovery_id,reviewer,reason,claim_key,original_sha256,ledger_sha256,native_sha256,review_sha256,audit_sha256,closed_at)
 VALUES(?,?,?,?,?,?,?,?,?,?,?)`, t.ID, recoveryID, reviewer, p.Reason, t.Resource, r.Review.OriginalSHA256, r.Review.LedgerSHA256, p.Fingerprint, r.Review.ReviewSHA256, evidence, now)
	if err != nil {
		return err
	}
	// Bind every private witness digest to the original event chain without
	// publishing the private intent, claim, or reviewer.
	_, err = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,'UNKNOWN',?)", t.ID, now, localClosureWitnessMarker+r.Review.OriginalSHA256+":"+r.Review.LedgerSHA256+":"+p.Fingerprint+":"+r.Review.ReviewSHA256+":"+evidence)
	return err
}

const localClosureEvent = "LOCAL_CLAIM_CLOSED_OUTCOME_UNKNOWN_NO_REPLAY"
const localClosureWitnessMarker = "UNKNOWN_CLOSURE_V1:"

// The query uses the conventional operations alias o. Schema 8's exact
// audit/attempt pair remains readable; on product v9 the typed witness is
// mandatory and must bind the exact same original, claim, audit and review.
func reviewedLocalClosurePredicate(ctx context.Context, q credentialRowQuery) (string, error) {
	ok, err := unknownSchemaAvailable(ctx, q)
	if err != nil {
		return "", err
	}
	return localClosureSQLForSchema(ok), nil
}

func localClosureSQLForSchema(v9 bool) string {
	if !v9 {
		return reviewedLocalClosedSQL
	}
	return "(" + reviewedLocalClosedSQL + ") AND " + `EXISTS(
 SELECT 1 FROM unknown_closures w
 JOIN operations r ON r.id=w.recovery_id
 JOIN recovery_audit a ON a.operation_id=w.operation_id AND a.at=w.closed_at AND a.reviewer=w.reviewer AND a.evidence_digest=w.audit_sha256 AND a.decision='RECOVERY_LOCAL_CLAIM_CLOSED'
 WHERE w.operation_id=o.id AND w.claim_key=o.resource_key AND w.reason='` + ContainedLocalClosureReason + `'
 AND r.layer=o.layer AND r.actor_id=w.reviewer AND r.created_at=w.closed_at AND r.state='SUCCEEDED' AND r.action='operation_recover'
 AND r.resource_key='recovery:'||o.id AND r.box_uuid=o.box_uuid AND r.incarnation=o.incarnation AND r.token_id='host-local' AND r.native_operation_id=''
 AND json_valid(r.safe_intent) AND json_extract(r.safe_intent,'$.original_operation_id')=o.id AND json_extract(r.safe_intent,'$.review_sha256')=w.review_sha256
 AND EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=r.id AND e.state='SUCCEEDED' AND e.at=w.closed_at AND e.safe_detail='LOCAL_CLAIM_CLOSED:` + ContainedLocalClosureReason + `')
 AND EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=o.id AND e.state='UNKNOWN' AND e.at=w.closed_at AND e.safe_detail='` + localClosureEvent + `')
 AND EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=o.id AND e.state='UNKNOWN' AND e.at=w.closed_at AND e.safe_detail='` + localClosureWitnessMarker + `'||w.original_sha256||':'||w.ledger_sha256||':'||w.native_sha256||':'||w.review_sha256||':'||w.audit_sha256)
 )`
}

// Shared strict protection-release predicate for admission, observation
// and maintenance. Unlock is action-agnostic. Historical contained close,
// contained Update release and legacy RELEASED remain readable. A malformed
// new closure can never fall through to the historical generic RELEASED
// interpretation. Existing v8 generic records retain compatibility;
// product v9 requires actual legacy lineage.
func effectiveClaimReleasedPredicate(ctx context.Context, q credentialRowQuery) (string, error) {
	v9, err := unknownSchemaAvailable(ctx, q)
	if err != nil {
		return "", err
	}
	local := localClosureSQLForSchema(v9)
	legacy := `o.state='UNKNOWN' AND o.action NOT IN ('box_peer_set','endpoint_forward_create','endpoint_forward_delete')
 AND NOT EXISTS(SELECT 1 FROM operation_resource_claims c WHERE c.operation_id=o.id AND c.resource_key='delete-project:'||o.layer)
 AND EXISTS(SELECT 1 FROM recovery_audit a WHERE a.operation_id=o.id AND a.decision='RELEASED')
 AND NOT EXISTS(SELECT 1 FROM recovery_audit a WHERE a.operation_id=o.id AND a.decision IN ('RECOVERY_LOCAL_CLAIM_CLOSED','RECOVERY_UPDATE_CLAIM_RELEASED'))
 AND NOT EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=o.id AND (e.safe_detail='` + localClosureEvent + `' OR substr(e.safe_detail,1,length('` + localClosureWitnessMarker + `'))='` + localClosureWitnessMarker + `'))
 AND NOT EXISTS(SELECT 1 FROM operations r JOIN operation_events e ON e.operation_id=r.id WHERE r.layer=o.layer AND r.action='operation_recover' AND r.resource_key='recovery:'||o.id AND (e.safe_detail LIKE 'LOCAL_CLAIM_CLOSED:%' OR e.safe_detail LIKE 'UPDATE_CLAIM_RELEASED:%'))`
	if v9 {
		legacy += ` AND NOT EXISTS(SELECT 1 FROM unknown_closures w WHERE w.operation_id=o.id)
 AND EXISTS(SELECT 1 FROM recovery_audit a JOIN recovery_audit b ON b.operation_id=a.operation_id AND b.reviewer=a.reviewer AND b.decision='CHALLENGE_ISSUED' AND b.at<=a.at
 WHERE a.operation_id=o.id AND a.decision='RELEASED' AND EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=o.id AND e.at=a.at AND e.state='UNKNOWN' AND e.safe_detail='CLAIM_RELEASED_LOCAL_REVIEW_NO_REPLAY'))`
	}
	return "((" + unknownUnlockSQL() + ") OR (" + local + ") OR (" + reviewedContainedUpdateReleasedSQL + ") OR (" + legacy + "))", nil
}
