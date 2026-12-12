package state

import (
	"context"
	"database/sql"
)

const ReviewedUpdateReleaseLeaf = "LOCAL_RELEASE_CONTAINED_UPDATE_NO_REPLAY"
const ContainedUpdateReleaseReason = "EXPIRED_CONTAINED_UPDATE_CLAIM_RELEASE_NO_OUTCOME"

// The eligibility predicate is deliberately the same as the existing
// retained-Update upgrade proof. This only authorizes a read-only reviewed
// settlement for a pinned, exactly claimed typed original; native evidence
// is provided by the restricted worker and bound by the D4 review digest.
func checkContainedUpdateReleaseTx(ctx context.Context, tx *sql.Tx, t RecoveryTarget, p RecoveryProof) error {
	if p.Kind != RecoveryReleaseUpdate || p.Reason != ContainedUpdateReleaseReason ||
		p.UUID != t.UUID || p.NativeID != t.NativeID || !scopedPeerSHA(p.Fingerprint) ||
		p.LifecycleBinding != t.LifecycleBinding {
		return ErrResourceLocked
	}
	o, e := readForwardRetainedUpdateTx(ctx, tx, t.Layer, t.ID)
	if e != nil || o.Target != t {
		return ErrResourceLocked
	}
	return nil
}

// Only this new exact reviewed release may be excluded from fresh Create
// and controller-replacement blockers. Every other UNKNOWN, including
// legacy generic releases and active network/volume work, remains fenced.
// All original, receipt, claim and audit rows are retained in the ledger.
const reviewedContainedUpdateReleasedSQL = `o.action='box_update' AND o.state='UNKNOWN' AND o.error_class='POSTCONDITION_UNVERIFIED'
 AND o.box_uuid!='' AND o.incarnation=o.box_uuid AND o.native_operation_id!=''
 AND (SELECT count(*) FROM operation_resource_claims c WHERE c.operation_id=o.id)=1
 AND EXISTS(SELECT 1 FROM operation_resource_claims c WHERE c.operation_id=o.id AND c.layer=o.layer AND c.resource_key=o.resource_key)
 AND (SELECT count(*) FROM recovery_audit z WHERE z.operation_id=o.id AND z.decision IN ('RELEASED','RECOVERY_UPDATE_CLAIM_RELEASED'))=2
 AND EXISTS(
 SELECT 1 FROM recovery_audit a JOIN recovery_audit b
 ON a.operation_id=b.operation_id AND a.at=b.at AND a.reviewer=b.reviewer AND a.evidence_digest=b.evidence_digest
 JOIN operations r ON r.layer=o.layer AND r.actor_id=a.reviewer AND r.created_at=a.at AND r.action='operation_recover'
 WHERE a.operation_id=o.id AND a.decision='RECOVERY_UPDATE_CLAIM_RELEASED' AND b.decision='RELEASED'
 AND a.reviewer LIKE 'host-local:%' AND length(a.evidence_digest)=64 AND a.evidence_digest NOT GLOB '*[^0-9a-f]*' AND a.at>=o.updated_at
 AND r.id!=o.id AND r.token_id='host-local' AND r.state='SUCCEEDED' AND r.native_operation_id=''
 AND r.updated_at=r.created_at AND r.error_class=''
 AND NOT EXISTS(SELECT 1 FROM operation_resource_claims c WHERE c.operation_id=r.id)
 AND r.box_uuid=o.box_uuid AND r.incarnation=o.incarnation AND r.resource_key='recovery:'||o.id
 AND json_valid(r.safe_intent) AND json_extract(r.safe_intent,'$.original_operation_id')=o.id
 AND length(json_extract(r.safe_intent,'$.review_sha256'))=64
 AND json_extract(r.safe_intent,'$.review_sha256') NOT GLOB '*[^0-9a-f]*'
 AND EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=r.id AND e.state='SUCCEEDED'
 AND e.at=a.at AND e.safe_detail='UPDATE_CLAIM_RELEASED:` + ContainedUpdateReleaseReason + `')
 AND EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=o.id AND e.state='UNKNOWN' AND e.at=a.at AND e.safe_detail='CLAIM_RELEASED_LOCAL_REVIEW_NO_REPLAY')
 )`
