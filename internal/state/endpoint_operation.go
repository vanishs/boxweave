package state

import (
	"bytes"
	"context"
	"database/sql"
	"encoding/json"
	"net"
	"slices"

	"github.com/vanishs/boxweave/internal/endpoint"
	"github.com/vanishs/boxweave/internal/hostlayout"
)

// The public request uses a type-only Unix listener. The immutable request
// is serialized before the original ID exists; resolution is deterministic.
type EndpointForwardIntent struct {
	BoxID                string        `json:"box_id"`
	Endpoints            endpoint.Pair `json:"endpoints"`
	ExternalAcknowledged bool          `json:"confirm_external_exposure"`
}

func (i EndpointForwardIntent) resolve(id string) (endpoint.Pair, error) {
	p, e := endpoint.ResolveRequest(id, i.Endpoints)
	if e != nil || i.BoxID == "" {
		return endpoint.Pair{}, ErrInvalid
	}
	if p.Listen.Type != endpoint.Unix && !net.ParseIP(p.Listen.Address).IsLoopback() && !i.ExternalAcknowledged {
		return endpoint.Pair{}, ErrInvalid
	}
	return p, nil
}

// EndpointForwardAdmission provides exactly the immutable intent and
// preallocation keys shared by Replay and Admit. The generated Unix key is
// added atomically during admission and never taken from the request.
func EndpointForwardAdmission(i EndpointForwardIntent) (*ForwardCreateAdmission, []byte, []string, error) {
	const placeholder = "00000000000000000000000000000000"
	p, e := i.resolve(placeholder)
	if e != nil {
		return nil, nil, nil, e
	}
	keys := []string{"box:" + i.BoxID}
	if p.Listen.Type != endpoint.Unix {
		key, e := p.ListenerKey(placeholder)
		if e != nil {
			return nil, nil, nil, ErrInvalid
		}
		keys = append(keys, key)
	}
	raw, e := json.Marshal(i)
	if e != nil {
		return nil, nil, nil, e
	}
	return &ForwardCreateAdmission{Endpoints: i.Endpoints, ExternalAcknowledged: i.ExternalAcknowledged}, raw, keys, nil
}

func typedForwardRequest(a Admission, id string) (endpoint.Pair, error) {
	f := a.ForwardCreate
	if f == nil || f.Protocol != "" || f.HostBind != "" || f.HostPort != 0 || f.GuestPort != 0 {
		return endpoint.Pair{}, ErrInvalid
	}
	i := EndpointForwardIntent{a.BoxUUID, f.Endpoints, f.ExternalAcknowledged}
	_, raw, keys, e := EndpointForwardAdmission(i)
	if e != nil || !bytes.Equal(raw, a.SafeIntent) {
		return endpoint.Pair{}, ErrInvalid
	}
	actual := append([]string(nil), a.ResourceKeys...)
	slices.Sort(actual)
	slices.Sort(keys)
	if !slices.Equal(actual, keys) {
		return endpoint.Pair{}, ErrInvalid
	}
	return i.resolve(id)
}

func matchesForwardCreateIntent(raw string, f ForwardClaim) bool {
	var i EndpointForwardIntent
	if json.Unmarshal([]byte(raw), &i) != nil {
		return false
	}
	if i.Endpoints != (endpoint.Pair{}) {
		canonical, e := json.Marshal(i)
		p, err := i.resolve(f.ForwardID)
		return e == nil && err == nil && bytes.Equal(canonical, []byte(raw)) && i.BoxID == f.BoxID && p == f.Endpoints
	}
	// Retained old in-process TCP/UDP adapter, not older-schema support.
	var old struct {
		BoxID     string `json:"box_id"`
		Protocol  string `json:"protocol"`
		HostBind  string `json:"host_bind"`
		HostPort  int    `json:"host_port"`
		GuestPort int    `json:"guest_port"`
		External  bool   `json:"confirm_external_exposure"`
	}
	return json.Unmarshal([]byte(raw), &old) == nil && old.BoxID == f.BoxID &&
		endpoint.NetworkPair(old.Protocol, old.HostBind, old.HostPort, old.GuestPort) == f.Endpoints &&
		(net.ParseIP(old.HostBind).IsLoopback() || old.External)
}

type EndpointSocketEvidence struct {
	Before, Created, DeleteBefore, Deleted hostlayout.EndpointObservation
}

type EndpointTerminalProof struct {
	NativeID string
	Socket   hostlayout.EndpointObservation
}

func validSocketObservation(o hostlayout.EndpointObservation, present bool) bool {
	if o.Directory.Inode == 0 || o.Present != present {
		return false
	}
	if !present {
		return o.Socket == (hostlayout.EndpointIdentity{})
	}
	return o.Socket.Inode != 0 && o.Socket.Device == o.Directory.Device
}

func sameOriginalSocket(a, b hostlayout.EndpointObservation) bool {
	return validSocketObservation(a, true) && validSocketObservation(b, true) && a.SameDirectory(b) && a.Socket == b.Socket
}

func encodeSocket(o hostlayout.EndpointObservation) string {
	if o == (hostlayout.EndpointObservation{}) {
		return ""
	}
	raw, _ := json.Marshal(o)
	return string(raw)
}
func decodeSocket(raw string, o *hostlayout.EndpointObservation) error {
	if raw == "" {
		return nil
	}
	if len(raw) > 2048 || json.Unmarshal([]byte(raw), o) != nil || encodeSocket(*o) != raw || !validSocketObservation(*o, o.Present) {
		return ErrDiagnosticInvalid
	}
	return nil
}

func decodeEndpointEvidence(f *ForwardClaim, before, created, deleteBefore, deleted string) error {
	v := &f.SocketEvidence
	for _, item := range []struct {
		raw  string
		dest *hostlayout.EndpointObservation
	}{{before, &v.Before}, {created, &v.Created}, {deleteBefore, &v.DeleteBefore}, {deleted, &v.Deleted}} {
		if err := decodeSocket(item.raw, item.dest); err != nil {
			return err
		}
	}
	if f.Endpoints.Listen.Type != endpoint.Unix {
		if *v != (EndpointSocketEvidence{}) {
			return ErrDiagnosticInvalid
		}
		return nil
	}
	if before != "" && !validSocketObservation(v.Before, false) {
		return ErrDiagnosticInvalid
	}
	if created != "" && (!validSocketObservation(v.Created, true) || !v.Before.SameDirectory(v.Created)) {
		return ErrDiagnosticInvalid
	}
	if deleteBefore != "" && !sameOriginalSocket(v.Created, v.DeleteBefore) {
		return ErrDiagnosticInvalid
	}
	if deleted != "" && (!validSocketObservation(v.Deleted, false) || !v.DeleteBefore.SameDirectory(v.Deleted) || !v.DeleteBefore.Present) {
		return ErrDiagnosticInvalid
	}
	if f.State == "CONFIRMED" && (created == "" || deleteBefore != "" || deleted != "") {
		return ErrDiagnosticInvalid
	}
	if f.State == "REVOKED" && created != "" && deleted == "" {
		return ErrDiagnosticInvalid
	}
	return nil
}

// The original create must have settled under the same owned incarnation.
func verifyUnixCreateLineage(ctx context.Context, q credentialRowQuery, layer string, f ForwardClaim) error {
	var raw, nativeID string
	e := q.QueryRowContext(ctx, "SELECT safe_intent,native_operation_id FROM operations WHERE id=? AND layer=? AND box_uuid=? AND incarnation=? AND action='port_forward_create' AND state='SUCCEEDED'", f.ForwardID, layer, f.BoxID, f.Incarnation).Scan(&raw, &nativeID)
	if e != nil || nativeID == "" || !matchesForwardCreateIntent(raw, f) || !f.SocketEvidence.Created.Present {
		return ErrResourceLocked
	}
	return nil
}

func verifyEndpointOriginal(ctx context.Context, q credentialRowQuery, id, action string, f ForwardClaim) error {
	var layer, box, inc, raw string
	if e := q.QueryRowContext(ctx, "SELECT layer,box_uuid,incarnation,safe_intent FROM operations WHERE id=? AND action=?", id, action).Scan(&layer, &box, &inc, &raw); e != nil {
		return e
	}
	var count int
	if e := q.QueryRowContext(ctx, "SELECT count(*) FROM forward_claims WHERE operation_id=? AND project=? AND box_uuid=? AND incarnation=?", id, layer, box, inc).Scan(&count); e != nil || count != 1 || box != f.BoxID || inc != f.Incarnation || f.NativeDevice != "bwpf-"+f.ForwardID[:16] {
		return ErrResourceLocked
	}
	if action == "port_forward_create" {
		if id != f.ForwardID || !matchesForwardCreateIntent(raw, f) {
			return ErrResourceLocked
		}
	} else {
		var in struct {
			ForwardID string `json:"forward_id"`
		}
		if json.Unmarshal([]byte(raw), &in) != nil || in.ForwardID != f.ForwardID {
			return ErrResourceLocked
		}
		if e := verifyUnixCreateLineage(ctx, q, layer, f); e != nil {
			return e
		}
	}
	if e := q.QueryRowContext(ctx, "SELECT count(*) FROM forward_claims WHERE operation_id=?", id).Scan(&count); e != nil || count != 1 {
		return ErrResourceLocked
	}
	key, e := f.Endpoints.ListenerKey(f.ForwardID)
	if e != nil {
		return ErrResourceLocked
	}
	if e = q.QueryRowContext(ctx, "SELECT count(*) FROM operation_resource_claims WHERE operation_id=? AND layer=? AND resource_key=?", id, layer, key).Scan(&count); e != nil || count != 1 {
		return ErrResourceLocked
	}
	return nil
}

// RecordEndpointDispatchEvidence records the trusted pre-dispatch filesystem
// observation on the original, before the native call. No native retry is
// authorized by recording the same evidence again.
func (s *Store) RecordEndpointDispatchEvidence(ctx context.Context, id string, o hostlayout.EndpointObservation) error {
	tx, e := s.db.BeginTx(ctx, nil)
	if e != nil {
		return e
	}
	defer tx.Rollback()
	var action, st, nativeID string
	if e = tx.QueryRowContext(ctx, "SELECT action,state,native_operation_id FROM operations WHERE id=?", id).Scan(&action, &st, &nativeID); e != nil {
		return e
	}
	if st != "DISPATCHING" || nativeID != "" {
		return ErrState
	}
	f, e := scanForward(tx.QueryRowContext(ctx, "SELECT "+forwardColumns+" FROM forward_claims WHERE operation_id=? AND state='PENDING'", id))
	if e != nil {
		return e
	}
	if f.Endpoints.Listen.Type != endpoint.Unix {
		return ErrInvalid
	}
	if e = verifyEndpointOriginal(ctx, tx, id, action, f); e != nil {
		return e
	}
	col := "socket_before"
	switch action {
	case "port_forward_create":
		if f.ForwardID != id || !validSocketObservation(o, false) || f.SocketEvidence.Before != (hostlayout.EndpointObservation{}) {
			return ErrResourceLocked
		}
	case "port_forward_delete":
		col = "socket_delete_before"
		if !sameOriginalSocket(f.SocketEvidence.Created, o) || f.SocketEvidence.DeleteBefore != (hostlayout.EndpointObservation{}) {
			return ErrResourceLocked
		}
	default:
		return ErrInvalid
	}
	res, e := tx.ExecContext(ctx, "UPDATE forward_claims SET "+col+"=? WHERE operation_id=? AND state='PENDING' AND "+col+"=''", encodeSocket(o), id)
	if e != nil {
		return e
	}
	if n, e := res.RowsAffected(); e != nil || n != 1 {
		return ErrResourceLocked
	}
	return tx.Commit()
}

// ValidEndpointTerminalProof is used by live verification and read-only
// recovery. Missing pre-dispatch identity or a remaining socket is UNKNOWN.
func ValidEndpointTerminalProof(f ForwardClaim, create bool, p EndpointTerminalProof) bool {
	if f.Endpoints.Listen.Type != endpoint.Unix {
		return p == (EndpointTerminalProof{})
	}
	if p.NativeID == "" {
		return false
	}
	v := f.SocketEvidence
	if create {
		return validSocketObservation(v.Before, false) && validSocketObservation(p.Socket, true) && v.Before.SameDirectory(p.Socket) && v.Created == (hostlayout.EndpointObservation{})
	}
	return sameOriginalSocket(v.Created, v.DeleteBefore) && validSocketObservation(p.Socket, false) && v.DeleteBefore.SameDirectory(p.Socket) && v.Deleted == (hostlayout.EndpointObservation{})
}

func finishEndpointSocketTx(ctx context.Context, tx *sql.Tx, id string, create bool, p EndpointTerminalProof) error {
	f, e := scanForward(tx.QueryRowContext(ctx, "SELECT "+forwardColumns+" FROM forward_claims WHERE operation_id=? AND state='PENDING'", id))
	if e != nil {
		return e
	}
	if !ValidEndpointTerminalProof(f, create, p) {
		return ErrResourceLocked
	}
	if f.Endpoints.Listen.Type != endpoint.Unix {
		return nil
	}
	action := "port_forward_delete"
	if create {
		action = "port_forward_create"
	}
	if e = verifyEndpointOriginal(ctx, tx, id, action, f); e != nil {
		return e
	}
	var nativeID string
	if e = tx.QueryRowContext(ctx, "SELECT native_operation_id FROM operations WHERE id=?", id).Scan(&nativeID); e != nil {
		return e
	}
	if nativeID != p.NativeID {
		return ErrResourceLocked
	}
	col := "socket_deleted"
	if create {
		col = "socket_created"
	}
	res, e := tx.ExecContext(ctx, "UPDATE forward_claims SET "+col+"=? WHERE operation_id=? AND state='PENDING' AND "+col+"=''", encodeSocket(p.Socket), id)
	if e != nil {
		return e
	}
	if n, e := res.RowsAffected(); e != nil || n != 1 {
		return ErrResourceLocked
	}
	return nil
}

// EndpointDeleteCleanupEvidence authorizes only the original live worker's
// remaining local cleanup after its recorded native delete has succeeded.
// Recovery observation remains read-only and never calls this function.
func (s *Store) EndpointDeleteCleanupEvidence(ctx context.Context, layer, id, nativeID string) (ForwardClaim, error) {
	tx, e := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return ForwardClaim{}, e
	}
	defer tx.Rollback()
	var st, ack, action string
	if e = tx.QueryRowContext(ctx, "SELECT state,native_operation_id,action FROM operations WHERE id=? AND layer=?", id, layer).Scan(&st, &ack, &action); e != nil {
		return ForwardClaim{}, e
	}
	if st != "VERIFYING" || ack == "" || ack != nativeID || action != "port_forward_delete" {
		return ForwardClaim{}, ErrResourceLocked
	}
	f, e := scanForward(tx.QueryRowContext(ctx, "SELECT "+forwardColumns+" FROM forward_claims WHERE project=? AND operation_id=? AND state='PENDING'", layer, id))
	if e != nil {
		return ForwardClaim{}, e
	}
	if f.Endpoints.Listen.Type != endpoint.Unix || !sameOriginalSocket(f.SocketEvidence.Created, f.SocketEvidence.DeleteBefore) || f.SocketEvidence.Deleted.Present {
		return ForwardClaim{}, ErrResourceLocked
	}
	if e = verifyEndpointOriginal(ctx, tx, id, action, f); e != nil {
		return ForwardClaim{}, e
	}
	if e = tx.Commit(); e != nil {
		return ForwardClaim{}, e
	}
	return f, nil
}
