package state

import "context"

// successfulCreateLineageEvidence is evaluated only for an exact successful
// Create (alias c). A native ACK alone is not evidence of atomic settlement.
// Scoped recovery requires the original event and its exact linked receipt
// and audit; missing native ACK cannot establish ownership.
const successfulCreateLineageEvidence = `(c.native_operation_id!=''
 AND (SELECT COUNT(*) FROM operation_events e WHERE e.operation_id=c.id AND e.state='SUCCEEDED' AND e.safe_detail IN ('ORIGINAL_CREATE_UUID_ATOMIC','RECOVERY_SCOPED_CREATE_ATOMIC_NO_REPLAY'))=1
 AND (EXISTS (SELECT 1 FROM operation_events e WHERE e.operation_id=c.id AND e.state='SUCCEEDED' AND e.safe_detail='ORIGINAL_CREATE_UUID_ATOMIC')
 OR (SELECT COUNT(*) FROM operations rr JOIN recovery_audit a ON a.operation_id=c.id AND a.at=rr.created_at AND a.reviewer=rr.actor_id
 WHERE rr.id!=c.id AND rr.layer=c.layer AND rr.action='operation_recover' AND rr.state='SUCCEEDED' AND rr.native_operation_id=''
 AND rr.resource_key='recovery:'||c.id AND rr.box_uuid=c.box_uuid AND rr.incarnation=c.incarnation
 AND rr.actor_id!='' AND rr.token_id!='' AND CAST(rr.safe_intent AS TEXT)=json_object('original_operation_id',c.id)
 AND a.decision='RECOVERY_SETTLED' AND length(a.evidence_digest)=64 AND a.evidence_digest NOT GLOB '*[^0-9a-f]*'
 AND EXISTS (SELECT 1 FROM operation_events re WHERE re.operation_id=rr.id AND re.state='SUCCEEDED' AND re.safe_detail='SETTLED:SCOPED_LIFECYCLE_COMPLETED_NO_REPLAY'))=1))`

// A failed compound Create may own a stopped Box only after independent
// completed-Root and stopped-poststate reconciliation. The failure bit,
// UUID or a recovery receipt in isolation never establishes ownership.
// Keep successfulCreateLineageEvidence unchanged for consumers that require
// actual successful Create (pin repair and developer UNKNOWN enrollment).
const failedStartCreateLineageEvidence = `(c.state='FAILED'
 AND c.error_class='SCOPED_CREATE_START_FAILED_OWNED_STOPPED' AND c.native_operation_id!=''
 AND json_valid(c.safe_intent) AND json_extract(c.safe_intent,'$.schema')=2
 AND json_extract(c.safe_intent,'$.start')=1
 AND (SELECT COUNT(*) FROM unknown_incidents i WHERE i.operation_id=c.id
 AND i.source='SYSTEM' AND i.synthetic=0 AND i.reason IN ('VERIFY_CREATE_START_TERMINAL_FAILURE','VERIFY_CREATE_START_APPARMOR_DENIED','VERIFY_CREATE_START_BPF_DENIED','VERIFY_CREATE_START_CONFINEMENT_DENIED'))=1
 AND NOT EXISTS(SELECT 1 FROM operation_events e WHERE e.operation_id=c.id AND e.state='SUCCEEDED')
 AND (SELECT COUNT(*) FROM operation_events e WHERE e.operation_id=c.id AND e.state='FAILED'
 AND e.safe_detail='RECOVERY_SCOPED_CREATE_FAILED_START_ATOMIC')=1
 AND (SELECT COUNT(*) FROM operations rr JOIN recovery_audit a ON a.operation_id=c.id AND a.at=rr.created_at AND a.reviewer=rr.actor_id
 WHERE rr.id!=c.id AND rr.layer=c.layer AND rr.action='operation_recover' AND rr.state='SUCCEEDED' AND rr.native_operation_id=''
 AND rr.resource_key='recovery:'||c.id AND rr.box_uuid=c.box_uuid AND rr.incarnation=c.incarnation
 AND rr.actor_id!='' AND rr.token_id!='' AND CAST(rr.safe_intent AS TEXT)=json_object('original_operation_id',c.id)
 AND a.decision='RECOVERY_SETTLED' AND length(a.evidence_digest)=64 AND a.evidence_digest NOT GLOB '*[^0-9a-f]*'
 AND EXISTS (SELECT 1 FROM operation_events re WHERE re.operation_id=rr.id AND re.state='SUCCEEDED' AND re.safe_detail='SETTLED:SCOPED_CREATE_START_FAILED_NO_REPLAY'))=1)`

// Keep the successful lineage independent of UNKNOWN adjunct tables on
// retained pre-incident-schema readers. The failed-start branch additionally
// revalidates the original provenance marker, not just a matching reason row.
func readOwnedCreateLineage(ctx context.Context, q credentialRowQuery, project, id, phase string) (bool, error) {
	predicate := successfulCreateLineageEvidence
	switch phase {
	case "SUCCEEDED":
	case "FAILED":
		incident, e := readUnknownIncidentTx(ctx, q, id)
		if e != nil || !ConfirmedScopedCreateStartFailure(incident) {
			return false, e
		}
		predicate = failedStartCreateLineageEvidence
	default:
		return false, nil
	}
	var n int
	e := q.QueryRowContext(ctx, "SELECT COUNT(*) FROM operations c WHERE c.id=? AND c.layer=? AND c.action='box_create' AND c.state=? AND "+predicate, id, project, phase).Scan(&n)
	return n == 1 && e == nil, e
}
