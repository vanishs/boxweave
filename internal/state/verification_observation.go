package state

import (
	"context"
	"errors"
)

// VerificationObservation records a bounded observation at verification time.
// It never proves absence of effects, grants recovery authority, or changes the
// original compatibility error class. Cause is not persisted or serialized.
type VerificationObservation struct {
	Reason string
	Cause  error
}

func (e VerificationObservation) Error() string {
	if verificationCause(e.Reason) != "" {
		return e.Reason
	}
	return "POSTCONDITION_UNVERIFIED"
}

func (e VerificationObservation) Unwrap() error { return e.Cause }

func verificationCause(reason string) string {
	switch reason {
	case "VERIFY_NATIVE_TERMINAL_FAILURE",
		"VERIFY_NATIVE_START_APPARMOR_DENIED",
		"VERIFY_NATIVE_START_BPF_DENIED",
		"VERIFY_NATIVE_START_CONFINEMENT_DENIED":
		return "NATIVE_TERMINAL_FAILURE"
	case "VERIFY_NATIVE_TERMINAL_NON_SUCCESS":
		return "NATIVE_TERMINAL_NON_SUCCESS"
	case "VERIFY_NATIVE_RECEIPT_UNAVAILABLE", "VERIFY_NATIVE_READ_UNVERIFIED", "VERIFY_NATIVE_OBSERVATION_INTERRUPTED":
		return "NATIVE_OBSERVATION"
	case "VERIFY_NATIVE_IDENTITY_UNVERIFIED":
		return "NATIVE_IDENTITY"
	case "VERIFY_LIFECYCLE_LEDGER_UNVERIFIED":
		return "LIFECYCLE_LEDGER"
	case "VERIFY_LIFECYCLE_NATIVE_UNVERIFIED":
		return "LIFECYCLE_NATIVE"
	case "VERIFY_REQUESTED_POSTSTATE_MISMATCH", "VERIFY_RESOURCE_POSTREAD_UNVERIFIED", "VERIFY_RESTART_PROOF_UNVERIFIED", "VERIFY_FORWARD_POSTSTATE_UNVERIFIED":
		return "POSTCONDITION"
	case "VERIFY_CREATE_ROOT_CALL_UNVERIFIED", "VERIFY_CREATE_ROOT_RECEIPT_UNVERIFIED":
		return "ROOT_OUTCOME_UNVERIFIED"
	case "VERIFY_CREATE_START_DISPATCH_UNVERIFIED", "VERIFY_CREATE_ORIGINAL_INACTIVE_UNVERIFIED", "VERIFY_CREATE_START_RECEIPT_UNAVAILABLE", "VERIFY_CREATE_START_OBSERVATION_UNVERIFIED":
		return "NATIVE_OBSERVATION"
	case "VERIFY_CREATE_START_TERMINAL_FAILURE",
		"VERIFY_CREATE_START_APPARMOR_DENIED",
		"VERIFY_CREATE_START_BPF_DENIED",
		"VERIFY_CREATE_START_CONFINEMENT_DENIED":
		return "NATIVE_TERMINAL_FAILURE"
	case "VERIFY_CREATE_START_TERMINAL_NON_SUCCESS":
		return "NATIVE_TERMINAL_NON_SUCCESS"
	case "VERIFY_CREATE_IMAGE_UNVERIFIED", "VERIFY_CREATE_START_BINDING_UNVERIFIED":
		return "POSTCONDITION"
	case "VERIFY_FORWARD_FINAL_DURABILITY_UNVERIFIED", "VERIFY_CREATE_FINAL_DURABILITY_UNVERIFIED":
		return "SQLITE_DURABILITY"
	}
	return ""
}

func (s *Store) unknownWithVerification(ctx context.Context, id, from, class string, err error) error {
	var observation VerificationObservation
	if errors.As(err, &observation) && verificationCause(observation.Reason) != "" {
		return s.transitionWithDetail(ctx, id, from, "UNKNOWN", "", class, observation.Reason)
	}
	return s.Unknown(ctx, id, from, class)
}

// ReadVerificationCause projects only an allowlisted original event on the
// same authorized Project and exact UNKNOWN receipt snapshot. A missing,
// changed, historical or unreadable event yields no more specific cause.
func (s *Store) ReadVerificationCause(ctx context.Context, layer string, r Receipt) string {
	if layer == "" || r.ID == "" || r.State != "UNKNOWN" {
		return ""
	}
	var detail string
	err := s.db.QueryRowContext(ctx, `SELECT e.safe_detail FROM operation_events e
 JOIN operations o ON o.id=e.operation_id
 WHERE o.id=? AND o.layer=? AND o.state='UNKNOWN' AND o.updated_at=?
 AND e.state='UNKNOWN' ORDER BY e.seq DESC LIMIT 1`, r.ID, layer, r.UpdatedAt).Scan(&detail)
	if err != nil {
		return ""
	}
	return verificationCause(detail)
}

// ReadVerificationDetail returns the allowlisted original UNKNOWN observation
// for the exact receipt. FAILED start-failure reconciliation keeps that event.
func (s *Store) ReadVerificationDetail(ctx context.Context, layer string, r Receipt) string {
	if layer == "" || r.ID == "" || (r.State != "UNKNOWN" && r.State != "FAILED") {
		return ""
	}
	var detail string
	err := s.db.QueryRowContext(ctx, `SELECT e.safe_detail FROM operation_events e
 JOIN operations o ON o.id=e.operation_id
 WHERE o.id=? AND o.layer=? AND e.state='UNKNOWN' ORDER BY e.seq DESC LIMIT 1`, r.ID, layer).Scan(&detail)
	if err != nil || verificationCause(detail) == "" {
		return ""
	}
	if r.State == "UNKNOWN" && r.UpdatedAt != 0 {
		var updated int64
		if s.db.QueryRowContext(ctx, `SELECT updated_at FROM operations WHERE id=? AND layer=? AND state='UNKNOWN'`, r.ID, layer).Scan(&updated) != nil || updated != r.UpdatedAt {
			return ""
		}
	}
	return detail
}
