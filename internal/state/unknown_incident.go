package state

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"time"
)

const (
	unknownSourceSystem     = "SYSTEM"
	unknownSourceCLI        = "USER_CLI"
	unknownSourceDev        = "DEV_TOOLS"
	unknownSourceLegacy     = "LEGACY_UNSPECIFIED"
	unknownProvenanceMarker = "UNKNOWN_PROVENANCE_V1:"
)

// UnknownIncident is safe bounded provenance, not a recovery authority.
// Synthetic is omitted for legacy history whose source cannot be inferred.
type UnknownIncident struct {
	Source     string `json:"unknown_source"`
	Reason     string `json:"unknown_reason,omitempty"`
	Synthetic  *bool  `json:"synthetic,omitempty"`
	RecordedAt int64  `json:"-"`
}

func validUnknownReason(reason string) bool {
	if len(reason) < 1 || len(reason) > 64 {
		return false
	}
	for _, c := range reason {
		if !(c >= 'A' && c <= 'Z' || c >= 'a' && c <= 'z' || c >= '0' && c <= '9' || c == '_' || c == '.' || c == '-') {
			return false
		}
	}
	return true
}

func systemUnknownReason(class, detail string) string {
	// Only the established verification observation vocabulary may replace
	// the compatibility error class. Never copy arbitrary detail or output.
	if verificationCause(detail) != "" && validUnknownReason(detail) {
		return detail
	}
	if validUnknownReason(class) {
		return class
	}
	return "SYSTEM_UNCLASSIFIED"
}

func unknownSchemaAvailable(ctx context.Context, q credentialRowQuery) (bool, error) {
	var version int
	if err := q.QueryRowContext(ctx, "SELECT version FROM schema_version").Scan(&version); err != nil {
		return false, err
	}
	var contract unknownSchemaContract
	if endpoint, ok := ctx.Value(migrationSchemaEndpointKey{}).(migrationSchemaEndpoint); ok {
		tx, ok := q.(*sql.Tx)
		if !ok || tx != endpoint.tx || version != endpoint.version {
			return false, ErrDiagnosticInvalid
		}
		contract = endpoint.unknownContract
	} else {
		d, err := schemaDefinitionFor(version)
		if err != nil {
			return false, ErrDiagnosticInvalid
		}
		contract = d.unknownContract
	}
	switch contract {
	case unknownContractLegacy:
		return false, nil
	case unknownContractTypedV1:
		return true, nil
	default:
		return false, ErrDiagnosticInvalid
	}
}

func unknownProvenanceDigest(id string, p UnknownIncident) string {
	b, _ := json.Marshal([]any{"boxweave-unknown-provenance-v1", id, p.Source, p.Reason, p.Synthetic, p.RecordedAt})
	return digest(string(b))
}

// Bind the typed row and the existing original event chain. A missing
// historical adjunct is legacy, while a missing or altered expected row
// with a provenance marker is an integrity failure. This marker precedes
// the normal UNKNOWN event and does not replace its compatibility detail.
func writeUnknownIncidentTx(ctx context.Context, tx *sql.Tx, id, source, reason string, now int64) error {
	ok, err := unknownSchemaAvailable(ctx, tx)
	if err != nil {
		return err
	}
	if !ok {
		if source != unknownSourceSystem {
			return ErrInvalid
		}
		return nil
	}
	if !validHexID(id) || !validUnknownReason(reason) || now <= 0 {
		return ErrInvalid
	}
	synthetic := source == unknownSourceCLI || source == unknownSourceDev
	if !synthetic && source != unknownSourceSystem {
		return ErrInvalid
	}
	p := UnknownIncident{Source: source, Reason: reason, Synthetic: &synthetic, RecordedAt: now}
	if _, err = tx.ExecContext(ctx, "INSERT INTO unknown_incidents(operation_id,source,reason,synthetic,recorded_at) VALUES(?,?,?,?,?)", id, source, reason, synthetic, now); err != nil {
		return err
	}
	_, err = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,'UNKNOWN',?)", id, now, unknownProvenanceMarker+unknownProvenanceDigest(id, p))
	return err
}

func readUnknownIncidentTx(ctx context.Context, tx credentialRowQuery, id string) (UnknownIncident, error) {
	legacy := UnknownIncident{Source: unknownSourceLegacy}
	ok, err := unknownSchemaAvailable(ctx, tx)
	if err != nil || !ok {
		return legacy, err
	}
	var count int
	var marker string
	if err = tx.QueryRowContext(ctx, "SELECT count(*),coalesce(max(safe_detail),'') FROM operation_events WHERE operation_id=? AND state='UNKNOWN' AND substr(safe_detail,1,?)=?", id, len(unknownProvenanceMarker), unknownProvenanceMarker).Scan(&count, &marker); err != nil {
		return UnknownIncident{}, err
	}
	var p UnknownIncident
	var synthetic bool
	err = tx.QueryRowContext(ctx, "SELECT source,reason,synthetic,recorded_at FROM unknown_incidents WHERE operation_id=?", id).Scan(&p.Source, &p.Reason, &synthetic, &p.RecordedAt)
	if errors.Is(err, sql.ErrNoRows) && count == 0 {
		return legacy, nil
	}
	if err != nil {
		return UnknownIncident{}, ErrDiagnosticInvalid
	}
	p.Synthetic = &synthetic
	if !validUnknownReason(p.Reason) || p.RecordedAt <= 0 || !(p.Source == unknownSourceSystem && !synthetic || (p.Source == unknownSourceCLI || p.Source == unknownSourceDev) && synthetic) || count != 1 || marker != unknownProvenanceMarker+unknownProvenanceDigest(id, p) {
		return UnknownIncident{}, ErrDiagnosticInvalid
	}
	return p, nil
}

// ReadUnknownIncident is an exact private-ledger read. Callers apply their
// existing credential and Project authority before exposing the projection.
func (s *Store) ReadUnknownIncident(ctx context.Context, project, id string) (UnknownIncident, error) {
	if !SafeDiagnosticProject(project) || !validHexID(id) {
		return UnknownIncident{}, ErrInvalid
	}
	tx, err := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return UnknownIncident{}, err
	}
	defer tx.Rollback()
	var state string
	if err = tx.QueryRowContext(ctx, "SELECT state FROM operations WHERE id=? AND layer=?", id, project).Scan(&state); err != nil {
		return UnknownIncident{}, err
	}
	p, err := readUnknownIncidentTx(ctx, tx, id)
	if err != nil {
		return p, err
	}
	if state != "UNKNOWN" && p.Source == unknownSourceLegacy {
		return UnknownIncident{}, ErrNotFound
	}
	return p, tx.Commit()
}

// setUnknownEventTx is shared by the real and deliberately synthetic
// paths after the state change. All ancillary state and evidence commit
// in the same transaction, or none of them does.
func setUnknownEventTx(ctx context.Context, tx *sql.Tx, id, source, reason, detail string, now int64) error {
	if now == 0 {
		now = time.Now().UnixNano()
	}
	if err := writeUnknownIncidentTx(ctx, tx, id, source, reason, now); err != nil {
		return err
	}
	_, err := tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,'UNKNOWN',?)", id, now, detail)
	return err
}
