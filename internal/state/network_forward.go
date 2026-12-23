package state

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"strings"
	"time"

	"github.com/vanishs/boxweave/internal/endpoint"
	"github.com/vanishs/boxweave/internal/hostlayout"
)

// ForwardCreateAdmission is an internal typed ledger reservation; a matching
// original Operation and listener are committed in the same transaction.
type ForwardCreateAdmission struct {
	Endpoints            endpoint.Pair
	ExternalAcknowledged bool
}

type ForwardClaim struct {
	SocketEvidence EndpointSocketEvidence `json:"-"`
	// The sole endpoint representation.
	Endpoints    endpoint.Pair `json:"endpoints"`
	ForwardID    string        `json:"forward_id"`
	BoxID        string        `json:"box_id"`
	Incarnation  string        `json:"incarnation"`
	NativeDevice string        `json:"native_device"`
	State        string        `json:"state"`
	OperationID  string        `json:"operation_id"`
}

// reserveEndpointForwardTx reserves the canonical listener and typed target
// in the original admission transaction.
func reserveEndpointForwardTx(ctx context.Context, tx *sql.Tx, operationID, project, box, incarnation string, p endpoint.Pair) error {
	if !validHexID(operationID) || p.Validate(operationID) != nil {
		return ErrInvalid
	}
	var busy int
	var err error
	l, c := p.Listen, p.Connect
	released, err := effectiveClaimReleasedPredicate(ctx, tx)
	if err != nil {
		return err
	}
	if l.Type == endpoint.Unix {
		err = tx.QueryRowContext(ctx, "SELECT COUNT(*) FROM forward_claims WHERE listen_type='unix' AND listen_path=? AND state!='REVOKED' AND NOT ("+unlockedUnknownForwardSQL(released)+")", l.Path).Scan(&busy)
	} else {
		// Wildcards conservatively reserve both IP address families.
		err = tx.QueryRowContext(ctx, "SELECT COUNT(*) FROM forward_claims WHERE listen_type=? AND listen_port=? AND state!='REVOKED' AND (listen_address=? OR listen_address IN ('0.0.0.0','::') OR ? IN ('0.0.0.0','::')) AND NOT ("+unlockedUnknownForwardSQL(released)+")", l.Type, l.Port, l.Address, l.Address).Scan(&busy)
	}
	if err != nil {
		return err
	}
	if busy != 0 {
		return ErrResourceLocked
	}
	// Schema 10 unique indexes still treat leftover PENDING/UNKNOWN as live.
	// After the original is unlocked those leftovers are history: revoke the
	// occupied listener so later ordinary create can insert. Unlock itself
	// still does not rewrite the leftover row.
	if err = revokeReleasedUnknownForwardListeners(ctx, tx, released, l); err != nil {
		return err
	}
	device := "bwpf-" + operationID[:16]
	if err = tx.QueryRowContext(ctx, "SELECT COUNT(*) FROM forward_claims WHERE project=? AND box_uuid=? AND incarnation=? AND native_device=? AND state!='REVOKED' AND NOT ("+unlockedUnknownForwardSQL(released)+")", project, box, incarnation, device).Scan(&busy); err != nil {
		return err
	}
	if busy != 0 {
		return ErrResourceLocked
	}
	_, err = tx.ExecContext(ctx, "INSERT INTO forward_claims(forward_id,project,box_uuid,incarnation,native_device,listen_type,listen_address,listen_port,listen_path,connect_type,connect_address,connect_port,connect_path,state,operation_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
		operationID, project, box, incarnation, device, l.Type, l.Address, l.Port, l.Path, c.Type, c.Address, c.Port, c.Path, "PENDING", operationID)
	if err != nil && strings.Contains(err.Error(), "UNIQUE constraint failed") {
		return ErrResourceLocked
	}
	return err
}

func revokeReleasedUnknownForwardListeners(ctx context.Context, tx *sql.Tx, released string, l endpoint.Endpoint) error {
	if l.Type == endpoint.Unix {
		_, err := tx.ExecContext(ctx, "UPDATE forward_claims SET state='REVOKED' WHERE listen_type='unix' AND listen_path=? AND ("+unlockedUnknownForwardSQL(released)+")", l.Path)
		return err
	}
	_, err := tx.ExecContext(ctx, "UPDATE forward_claims SET state='REVOKED' WHERE listen_type=? AND listen_port=? AND (listen_address=? OR listen_address IN ('0.0.0.0','::') OR ? IN ('0.0.0.0','::')) AND ("+unlockedUnknownForwardSQL(released)+")", l.Type, l.Port, l.Address, l.Address)
	return err
}

func revokeReleasedUnknownForwardsOnBox(ctx context.Context, tx *sql.Tx, project, uuid, incarnation string) error {
	released, err := effectiveClaimReleasedPredicate(ctx, tx)
	if err != nil {
		return err
	}
	_, err = tx.ExecContext(ctx, "UPDATE forward_claims SET state='REVOKED' WHERE project=? AND box_uuid=? AND incarnation=? AND ("+unlockedUnknownForwardSQL(released)+")", project, uuid, incarnation)
	return err
}

// stageForwardAdmission is invoked only inside Store.Admit's transaction.
func stageForwardAdmission(ctx context.Context, tx *sql.Tx, a Admission, operationID string) error {
	if a.Action != "endpoint_forward_create" && a.Action != "endpoint_forward_delete" {
		if a.ForwardCreate != nil || a.ForwardDeleteID != "" {
			return ErrInvalid
		}
		return nil
	}
	if a.BoxUUID == "" || a.Incarnation == "" {
		return ErrInvalid
	}
	var owned int
	if err := tx.QueryRowContext(ctx, "SELECT COUNT(*) FROM owned_boxes WHERE project=? AND uuid=? AND incarnation=? AND state='OWNED'", a.Layer, a.BoxUUID, a.Incarnation).Scan(&owned); err != nil {
		return err
	}
	if owned != 1 {
		return ErrResourceLocked
	}
	if a.Action == "endpoint_forward_create" {
		if a.ForwardCreate == nil || a.ForwardDeleteID != "" {
			return ErrInvalid
		}
		var name string
		if err := tx.QueryRowContext(ctx, "SELECT name FROM owned_boxes WHERE project=? AND uuid=? AND incarnation=? AND state='OWNED'", a.Layer, a.BoxUUID, a.Incarnation).Scan(&name); err != nil || a.ResourceKey != "box:"+name {
			return ErrResourceLocked
		}
		p, err := typedForwardRequest(a, operationID)
		if err != nil {
			return err
		}
		if err = reserveEndpointForwardTx(ctx, tx, operationID, a.Layer, a.BoxUUID, a.Incarnation, p); err != nil {
			return err
		}
		if p.Listen.Type == endpoint.Unix {
			key, err := p.ListenerKey(operationID)
			if err != nil {
				return ErrInvalid
			}
			// Generated ID is unique and unknown before admission. The
			// stable request digest covers the unallocated request;
			// the exact resolved listener lock is persisted here.
			_, err = tx.ExecContext(ctx, "INSERT INTO operation_resource_claims(operation_id,layer,resource_key) VALUES(?,?,?)", operationID, a.Layer, key)
			return err
		}
		return nil
	}

	if a.ForwardCreate != nil || len(a.ForwardDeleteID) != 32 {
		return ErrInvalid
	}
	f, err := scanForward(tx.QueryRowContext(ctx, "SELECT "+forwardColumns+" FROM forward_claims WHERE forward_id=? AND project=? AND box_uuid=? AND incarnation=?", a.ForwardDeleteID, a.Layer, a.BoxUUID, a.Incarnation))
	if errors.Is(err, sql.ErrNoRows) {
		return ErrResourceLocked
	}
	if err != nil {
		return err
	}
	if f.Endpoints.Listen.Type == endpoint.Unix {
		if !f.SocketEvidence.Created.Present || f.SocketEvidence.DeleteBefore != (hostlayout.EndpointObservation{}) || f.SocketEvidence.Deleted != (hostlayout.EndpointObservation{}) {
			return ErrResourceLocked
		}
		if err = verifyUnixCreateLineage(ctx, tx, a.Layer, f); err != nil {
			return err
		}
	}
	res, err := tx.ExecContext(ctx, "UPDATE forward_claims SET state='PENDING',operation_id=? WHERE forward_id=? AND project=? AND box_uuid=? AND incarnation=? AND state='CONFIRMED'",
		operationID, a.ForwardDeleteID, a.Layer, a.BoxUUID, a.Incarnation)
	if err != nil {
		return err
	}
	changed, err := res.RowsAffected()
	if err != nil {
		return err
	}
	if changed != 1 {
		return ErrResourceLocked
	}
	return nil
}

func scanForward(row interface{ Scan(...any) error }) (ForwardClaim, error) {
	var f ForwardClaim
	l, c := &f.Endpoints.Listen, &f.Endpoints.Connect
	var before, created, deleteBefore, deleted string
	err := row.Scan(&f.ForwardID, &f.BoxID, &f.Incarnation, &f.NativeDevice, &l.Type, &l.Address, &l.Port, &l.Path, &c.Type, &c.Address, &c.Port, &c.Path, &f.State, &f.OperationID, &before, &created, &deleteBefore, &deleted)
	if err != nil {
		return ForwardClaim{}, err
	}
	if f.Endpoints.Validate(f.ForwardID) != nil || decodeEndpointEvidence(&f, before, created, deleteBefore, deleted) != nil {
		return ForwardClaim{}, ErrDiagnosticInvalid
	}

	return f, nil
}

const forwardColumns = "forward_id,box_uuid,incarnation,native_device,listen_type,listen_address,listen_port,listen_path,connect_type,connect_address,connect_port,connect_path,state,operation_id,socket_before,socket_created,socket_delete_before,socket_deleted"

func (s *Store) GetForward(ctx context.Context, layer, forwardID string) (ForwardClaim, error) {
	if layer == "" || len(forwardID) != 32 {
		return ForwardClaim{}, ErrInvalid
	}
	f, err := scanForward(s.db.QueryRowContext(ctx, "SELECT "+forwardColumns+" FROM forward_claims WHERE project=? AND forward_id=?", layer, forwardID))
	if errors.Is(err, sql.ErrNoRows) {
		return ForwardClaim{}, ErrNotFound
	}
	return f, err
}

// ListForwards is a bounded same-layer durable projection; current native
// verification is separately required before claiming kernel reachability.
func (s *Store) ListForwards(ctx context.Context, layer, boxID, cursor string, limit int) ([]ForwardClaim, string, error) {
	if layer == "" || limit < 1 || limit > 50 || (cursor != "" && len(cursor) != 32) {
		return nil, "", ErrInvalid
	}
	q := "SELECT " + forwardColumns + " FROM forward_claims WHERE project=? AND state!='REVOKED' AND forward_id>?"
	args := []any{layer, cursor}
	if boxID != "" {
		q += " AND box_uuid=?"
		args = append(args, boxID)
	}
	q += " ORDER BY forward_id LIMIT ?"
	args = append(args, limit+1)
	rows, err := s.db.QueryContext(ctx, q, args...)
	if err != nil {
		return nil, "", err
	}
	defer rows.Close()
	out := make([]ForwardClaim, 0, limit)
	for rows.Next() {
		f, e := scanForward(rows)
		if e != nil {
			return nil, "", e
		}
		out = append(out, f)
	}
	if err = rows.Err(); err != nil {
		return nil, "", err
	}
	next := ""
	if len(out) > limit {
		out = out[:limit]
		next = out[len(out)-1].ForwardID
	}
	return out, next, nil
}

// FinalizeVerifiedForward is only called after an independently proved Incus
// terminal and exact device postcondition. Ledger, original and event commit
// together or not at all; A4 UNKNOWN settlement uses the same transaction helper.
func (s *Store) FinalizeVerifiedForward(ctx context.Context, operationID string, create bool) error {
	return s.finalizeVerifiedForward(ctx, operationID, create, EndpointTerminalProof{})
}

// FinalizeVerifiedEndpointForward accepts only the independently observed
// original native terminal and filesystem postcondition. It never dispatches.
func (s *Store) FinalizeVerifiedEndpointForward(ctx context.Context, operationID string, create bool, proof EndpointTerminalProof) error {
	return s.finalizeVerifiedForward(ctx, operationID, create, proof)
}

func (s *Store) finalizeVerifiedForward(ctx context.Context, operationID string, create bool, proof EndpointTerminalProof) error {
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if err = finishVerifiedForwardTx(ctx, tx, operationID, create, "VERIFYING", "", proof); err != nil {
		return err
	}
	return tx.Commit()
}

func finishVerifiedForwardTx(ctx context.Context, tx *sql.Tx, operationID string, create bool, expected, detail string, proof EndpointTerminalProof) error {
	if expected != "VERIFYING" && expected != "UNKNOWN" {
		return ErrInvalid
	}
	var err error
	action := "endpoint_forward_delete"
	state := "REVOKED"
	if create {
		action = "endpoint_forward_create"
		state = "CONFIRMED"
	}
	var gotAction, gotState string
	err = tx.QueryRowContext(ctx, "SELECT action,state FROM operations WHERE id=?", operationID).Scan(&gotAction, &gotState)
	if err != nil {
		return err
	}
	if gotAction != action || gotState != expected {
		return ErrState
	}
	if err = finishEndpointSocketTx(ctx, tx, operationID, create, proof); err != nil {
		return err
	}
	res, err := tx.ExecContext(ctx, "UPDATE forward_claims SET state=? WHERE operation_id=? AND state='PENDING'", state, operationID)
	if err != nil {
		return err
	}
	affected, err := res.RowsAffected()
	if err != nil {
		return err
	}
	if affected != 1 {
		return ErrState
	}
	now := time.Now().UnixNano()
	res, err = tx.ExecContext(ctx, "UPDATE operations SET state='SUCCEEDED',error_class='',updated_at=? WHERE id=? AND state=?", now, operationID, expected)
	if err != nil {
		return err
	}
	affected, err = res.RowsAffected()
	if err != nil {
		return err
	}
	if affected != 1 {
		return ErrState
	}
	if _, err = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES (?,?,?,?)", operationID, now, "SUCCEEDED", detail); err != nil {
		return err
	}
	return nil
}

// ForwardReplayBox is used only to reconstruct authenticated original
// receipts. A subsequent new admission still requires a live OWNED row.
func (s *Store) ForwardReplayBox(ctx context.Context, layer, uuid string) (OwnedBox, error) {
	var b OwnedBox
	err := s.db.QueryRowContext(ctx, "SELECT uuid,project,name,incarnation,state FROM owned_boxes WHERE project=? AND uuid=?", layer, uuid).Scan(&b.UUID, &b.Project, &b.Name, &b.Incarnation, &b.State)
	if errors.Is(err, sql.ErrNoRows) {
		return b, ErrNotFound
	}
	return b, err
}

// Atomically settle the reservation only on a proved no-effect transition.
// Never run this for an uncertain/dispatched original.
func settleForwardNoEffectTx(ctx context.Context, tx *sql.Tx, operationID string) error {
	var action, st string
	if err := tx.QueryRowContext(ctx, "SELECT action,state FROM operations WHERE id=?", operationID).Scan(&action, &st); err != nil {
		return err
	}
	if st != "FAILED" && st != "CANCELLED" {
		return ErrState
	}
	var res sql.Result
	var err error
	switch action {
	case "endpoint_forward_create":
		res, err = tx.ExecContext(ctx, "UPDATE forward_claims SET state='REVOKED' WHERE operation_id=? AND state='PENDING'", operationID)
	case "endpoint_forward_delete":
		res, err = tx.ExecContext(ctx, "UPDATE forward_claims SET state='CONFIRMED',socket_delete_before='' WHERE operation_id=? AND state='PENDING'", operationID)
	default:
		return nil
	}
	if err != nil {
		return err
	}
	n, err := res.RowsAffected()
	if err != nil {
		return err
	}
	if n != 1 {
		return fmt.Errorf("forward original %s not staged: %w", operationID, ErrState)
	}
	return nil
}
