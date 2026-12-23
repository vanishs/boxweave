package state

import (
	"context"
	"database/sql"
)

const ReviewedLocalClosureLeaf = "LOCAL_CLOSE_CONTAINED_ORIGINAL_NO_REPLAY"
const ContainedLocalClosureReason = "CONTAINED_LOCAL_CLAIM_CLOSED_OUTCOME_UNKNOWN"

func localClosureAction(action string) bool {
	switch action {
	case "box_start", "box_stop", "box_restart", "box_pause", "box_resume", "box_update":
		return true
	default:
		return false
	}
}

// This is the private writer/plan predicate for a local reviewed closure.
// It does not grant local review authority or prove a native result.
// The trusted observer must prove the exact current stopped/idle instance
// and seal its witness. A missing ACK cannot be used as that witness.
func checkContainedLocalClosureTx(ctx context.Context, tx *sql.Tx, t RecoveryTarget, p RecoveryProof) error {
	if p.Kind != RecoveryCloseLocal || p.Reason != ContainedLocalClosureReason ||
		!localClosureAction(t.Action) || p.UUID != t.UUID || p.NativeID != t.NativeID ||
		!scopedPeerSHA(p.Fingerprint) || p.LifecycleBinding != t.LifecycleBinding {
		return ErrResourceLocked
	}
	o, err := readLocalOriginalScopeTx(ctx, tx, t.Layer, t.ID, true)
	if err != nil || o.Original.Target != t {
		return ErrResourceLocked
	}
	if err := automaticRecoveryBarrier(ctx, tx, t.Layer); err != nil {
		return err
	}
	parent, err := checkGenericRecoveryScopeTx(ctx, tx, t, "")
	if err != nil || parent != "" {
		return ErrResourceLocked
	}
	peer, forward, binding, fence, err := countDeleteDependencies(ctx, tx, t.Layer, t.UUID)
	if err != nil || peer+forward != 0 || binding != 1 || fence != 2 {
		return ErrResourceLocked
	}
	return nil
}

// A typed closure is recognized by strict fresh Create and automatic
// recovery consumers only when the original, exact one-claim lineage,
// linked reviewed attempt and paired durable audit all still agree.
// Keep the legacy Update predicate separate; neither proves native outcome.
const reviewedLocalClosedSQL = `o.action IN ('box_start','box_stop','box_restart','box_pause','box_resume','box_update') AND o.state='UNKNOWN'
 AND o.box_uuid!='' AND o.incarnation=o.box_uuid AND o.resource_key LIKE 'box:%'
 AND (SELECT count(*) FROM operation_resource_claims c WHERE c.operation_id=o.id)=1
 AND EXISTS(SELECT 1 FROM operation_resource_claims c WHERE c.operation_id=o.id AND c.layer=o.layer AND c.resource_key=o.resource_key)
 AND (SELECT count(*) FROM recovery_audit c WHERE c.operation_id=o.id AND c.decision IN ('RECOVERY_LOCAL_CLAIM_CLOSED','RELEASED'))=2
 AND EXISTS(
 SELECT 1 FROM recovery_audit a JOIN recovery_audit b
 ON a.operation_id=b.operation_id AND a.at=b.at AND a.reviewer=b.reviewer AND a.evidence_digest=b.evidence_digest
 JOIN operations r ON r.layer=o.layer AND r.actor_id=a.reviewer AND r.created_at=a.at AND r.action='operation_recover'
 WHERE a.operation_id=o.id AND a.decision='RECOVERY_LOCAL_CLAIM_CLOSED' AND b.decision='RELEASED'
 AND a.reviewer LIKE 'host-local:%' AND length(a.evidence_digest)=64 AND a.evidence_digest NOT GLOB '*[^0-9a-f]*' AND a.at>=o.updated_at
 AND r.id!=o.id AND r.token_id='host-local' AND r.state='SUCCEEDED' AND r.native_operation_id=''
 AND r.updated_at=r.created_at AND r.error_class=''
 AND NOT EXISTS(SELECT 1 FROM operation_resource_claims c WHERE c.operation_id=r.id)
 AND r.box_uuid=o.box_uuid AND r.incarnation=o.incarnation AND r.resource_key='recovery:'||o.id
 AND json_valid(r.safe_intent) AND json_extract(r.safe_intent,'$.original_operation_id')=o.id
 AND length(json_extract(r.safe_intent,'$.review_sha256'))=64
 AND json_extract(r.safe_intent,'$.review_sha256') NOT GLOB '*[^0-9a-f]*'
 AND EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=r.id AND e.state='SUCCEEDED' AND e.at=a.at
 AND e.safe_detail='LOCAL_CLAIM_CLOSED:` + ContainedLocalClosureReason + `')
 AND EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=o.id AND e.state='UNKNOWN' AND e.at=a.at
 AND e.safe_detail IN ('CLAIM_RELEASED_LOCAL_REVIEW_NO_REPLAY','` + localClosureEvent + `'))
 )`
