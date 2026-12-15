package state

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"strings"
	"time"

	"github.com/vanishs/boxweave/internal/endpoint"
)

// MaintenanceLedger is a bounded observation of the original schema-6
// ledger, not an approval or live Root handle. All UNKNOWN originals,
// including historically released ones, remain visible.
type MaintenanceLedger struct {
	RepairLocalOriginals      []MaintenanceLocalOriginal `json:"-"`
	LegacyPending             []string                   `json:"legacy_pending_retirements"`
	LegacyCompactions         []string                   `json:"legacy_compactions"`
	HistorySHA256             string                     `json:"history_sha256"`
	RetiredBoxes              []MaintenanceRetiredBox    `json:"retired_boxes"`
	NonterminalRecordedClaims int                        `json:"nonterminal_recorded_claims"`
	PeerCapacity              *DiagnosticPeerCapacity    `json:"peer_capacity,omitempty"`

	Project        string                `json:"project"`
	Boxes          []MaintenanceBox      `json:"boxes"`
	Retired        int                   `json:"retired"`
	Originals      []MaintenanceOriginal `json:"nonterminal_or_unknown_originals"`
	Claims         int                   `json:"recorded_claims"`
	Peers          []MaintenancePeer     `json:"peers"`
	Forwards       []MaintenanceForward  `json:"forwards"`
	ForeignRows    int                   `json:"foreign_scope_rows"`
	OrphanBindings int                   `json:"orphan_bindings"`
	OrphanFences   int                   `json:"orphan_fences"`
	Network        NativeNetworkLedger   `json:"-"`
}
type MaintenanceBox struct {
	UUID           string `json:"uuid"`
	Incarnation    string `json:"incarnation"`
	Name           string `json:"name"`
	CreateOriginal string `json:"create_original,omitempty"`
	CreateProof    bool   `json:"create_proof"`
	BindingState   string `json:"binding_state"`
	ACL            string `json:"acl,omitempty"`
}
type MaintenanceRetiredBox struct {
	UUID           string `json:"uuid"`
	Incarnation    string `json:"incarnation"`
	Name           string `json:"name"`
	DeleteOriginal string `json:"delete_original"`
}
type MaintenanceOriginal struct {
	ReviewedLocalRetirementSHA256  string `json:"reviewed_local_retirement_sha256,omitempty"`
	ReviewedUpdateRetirementSHA256 string `json:"reviewed_update_retirement_sha256,omitempty"`
	ReviewedLocalClosure           bool   `json:"reviewed_local_closure,omitempty"`
	ReviewedContainedUpdate        bool   `json:"reviewed_contained_update,omitempty"`
	RetirementScope                string `json:"retirement_scope,omitempty"`
	BoxUUID                        string `json:"box_uuid,omitempty"`
	Incarnation                    string `json:"incarnation,omitempty"`
	ClaimProtection                string `json:"claim_protection"`

	ID            string `json:"id"`
	Action        string `json:"action"`
	State         string `json:"state"`
	Claims        int    `json:"recorded_claims"`
	NativeReceipt bool   `json:"native_receipt"`
}
type MaintenancePeer struct {
	LastVerifiedOriginal string `json:"last_verified_original,omitempty"`

	Source            string `json:"source"`
	SourceIncarnation string `json:"source_incarnation"`
	Target            string `json:"target"`
	TargetIncarnation string `json:"target_incarnation"`
	State             string `json:"state"`
	Original          string `json:"original,omitempty"`
}
type MaintenanceForward struct {
	SocketEvidence EndpointSocketEvidence `json:"-"`
	Endpoints      endpoint.Pair          `json:"-"`
	Protocol       string                 `json:"-"`
	Bind           string                 `json:"-"`
	HostPort       int                    `json:"-"`
	GuestPort      int                    `json:"-"`

	ID          string `json:"id"`
	Box         string `json:"box"`
	Incarnation string `json:"incarnation"`
	Device      string `json:"device"`
	State       string `json:"state"`
	Original    string `json:"original,omitempty"`
}

// ObservationDigest and the CLI report materialize the complete witness.
// Budget for slice growth, strings, JSON and downstream report projections.
// This is a conservative admission estimate, not a memory reservation.
const maintenanceRowEstimate int64 = 2048
const maintenanceFallbackBudget int64 = 4 * 8192 * maintenanceRowEstimate

func maintenanceObservationBudget() int64 {
	available, ok := diagnosticAvailableMemory()
	if !ok {
		return maintenanceFallbackBudget
	}
	return available / 16
}

func chargeMaintenanceRow(remaining *int64, fields ...string) error {
	if *remaining < maintenanceRowEstimate {
		return ErrDiagnosticBound
	}
	*remaining -= maintenanceRowEstimate
	for _, field := range fields {
		// Account for worst-case JSON escaping and copies without overflow.
		if int64(len(field)) > *remaining/8 {
			return ErrDiagnosticBound
		}
		*remaining -= int64(len(field)) * 8
	}
	return nil
}

// Bound the time spent hashing complete history, not its lifetime row count.
// This also applies when the witness is checked inside a write transaction.
const diagnosticHistoryBudget = 5 * time.Second

// ReadMaintenanceLedger uses only the private snapshot. No source SQL
// connections, schema upgrade, credential content or arbitrary intent.
func (s *DiagnosticSnapshot) ReadMaintenanceLedger(ctx context.Context, project string) (MaintenanceLedger, error) {
	return s.ReadScopedMaintenanceLedger(ctx, project)
}

// ReadScopedMaintenanceLedger refuses mixed retirement history. It uses the
// same snapshot and never treats absence of legacy data as native authority.
func (s *DiagnosticSnapshot) ReadScopedMaintenanceLedger(ctx context.Context, project string) (MaintenanceLedger, error) {

	var zero MaintenanceLedger
	if !SafeDiagnosticProject(project) {
		return zero, ErrInvalid
	}
	tx, e := s.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return zero, e
	}
	defer tx.Rollback()
	o, e := readMaintenanceLedger(ctx, tx, project)
	if e != nil {
		return zero, e
	}
	if e = tx.Commit(); e != nil {
		return zero, e
	}
	return o, nil
}
func readMaintenanceLedger(ctx context.Context, tx *sql.Tx, project string) (MaintenanceLedger, error) {
	return readMaintenanceLedgerForReview(ctx, tx, project, "")
}

// A nonempty exclusion is private to the exact verified Project repair
// reservation, which has no resource claims, native receipt or audit.
func readMaintenanceLedgerForReview(ctx context.Context, tx *sql.Tx, project, exclusion string) (MaintenanceLedger, error) {
	return readMaintenanceLedgerBudget(ctx, tx, project, exclusion, maintenanceObservationBudget())
}

func readMaintenanceLedgerBudget(ctx context.Context, tx *sql.Tx, project, exclusion string, remaining int64) (MaintenanceLedger, error) {
	var zero MaintenanceLedger
	ctx, cancel := context.WithTimeout(ctx, 8*time.Second)
	defer cancel()
	o := MaintenanceLedger{Project: project, LegacyPending: []string{}, LegacyCompactions: []string{}, RetiredBoxes: []MaintenanceRetiredBox{}, Boxes: []MaintenanceBox{}, Originals: []MaintenanceOriginal{}, Peers: []MaintenancePeer{}, Forwards: []MaintenanceForward{}}
	l, e := readNativeNetworkLedgerTx(ctx, tx, project)
	if e != nil {
		return zero, e
	}
	if exclusion != "" {
		if l.Unsettled < 1 {
			return zero, ErrConflict
		}
		l.Unsettled--
	}
	o.Network = l
	o.OrphanBindings, o.OrphanFences = l.OrphanBindings, l.OrphanFences
	for _, b := range l.Boxes {
		if !validActivityBoxID(b.UUID) || !validActivityBoxID(b.Incarnation) || !auditName(b.Name) || b.OriginalID != "" && !validHexID(b.OriginalID) || b.ACL != "" && !auditName(b.ACL) {
			return zero, ErrDiagnosticInvalid
		}
		if e = chargeMaintenanceRow(&remaining, b.UUID, b.Incarnation, b.Name, b.OriginalID, b.BindingState, b.ACL); e != nil {
			return zero, e
		}
		o.Boxes = append(o.Boxes, MaintenanceBox{b.UUID, b.Incarnation, b.Name, b.OriginalID, b.OriginalProof, b.BindingState, b.ACL})
	}
	for _, q := range []struct {
		sql string
		dst *int
	}{
		{"SELECT count(*) FROM owned_boxes WHERE project=? AND state='DELETED'", &o.Retired},
		{"SELECT count(*) FROM operation_resource_claims WHERE layer=?", &o.Claims},
	} {
		if e = tx.QueryRowContext(ctx, q.sql, project).Scan(q.dst); e != nil {
			return zero, e
		}
	}
	rows, e := tx.QueryContext(ctx, `SELECT uuid,incarnation,name,deleted_by_operation_id FROM owned_boxes WHERE project=? AND state='DELETED' ORDER BY uuid`, project)
	if e != nil {
		return zero, e
	}
	for rows.Next() {
		var r MaintenanceRetiredBox
		if e = rows.Scan(&r.UUID, &r.Incarnation, &r.Name, &r.DeleteOriginal); e != nil {
			break
		}
		if !validActivityBoxID(r.UUID) || !validActivityBoxID(r.Incarnation) || !auditName(r.Name) || r.DeleteOriginal != "" && !validHexID(r.DeleteOriginal) {
			e = ErrDiagnosticInvalid
			break
		}
		if e = chargeMaintenanceRow(&remaining, r.UUID, r.Incarnation, r.Name, r.DeleteOriginal); e != nil {
			break
		}
		o.RetiredBoxes = append(o.RetiredBoxes, r)
	}
	if e == nil {
		e = rows.Err()
	}
	if ce := rows.Close(); e == nil {
		e = ce
	}
	if e != nil || len(o.RetiredBoxes) != o.Retired {
		if e == nil {
			e = ErrDiagnosticInvalid
		}
		return zero, e
	}
	o.ForeignRows, e = readDiagnosticForeignRows(ctx, tx, project)
	if e != nil {
		return zero, e
	}
	// Share the effective protection predicate with admission and navigation.
	// Keep separate, narrower proof for Project repair: a legacy generic
	// RELEASED flag is not sufficient for a shared maintenance operation.
	released, e := effectiveClaimReleasedPredicate(ctx, tx)
	if e != nil {
		return zero, e
	}
	localClosed, e := reviewedLocalClosurePredicate(ctx, tx)
	if e != nil {
		return zero, e
	}
	rows, e = tx.QueryContext(ctx, `SELECT o.id,o.action,o.state,o.box_uuid,o.incarnation,o.native_operation_id!='',(SELECT count(*) FROM operation_resource_claims c WHERE c.layer=o.layer AND c.operation_id=o.id),
 CASE
 WHEN o.action='box_exec' AND (SELECT stream FROM exec_output_gc WHERE operation_id=o.id AND project=o.layer AND state='REVIEW_REQUIRED' ORDER BY stream LIMIT 1) IN ('stdout','stderr') THEN 'GC_REVIEW_RETAINED'
 WHEN o.state!='UNKNOWN' THEN 'NOT_UNKNOWN'
 WHEN (`+released+`) THEN 'REVIEWED_RELEASED'
 ELSE 'RETAINED' END, CASE WHEN `+reviewedContainedUpdateReleasedSQL+` THEN 1 ELSE 0 END,
 CASE WHEN `+localClosed+` THEN 1 ELSE 0 END
 FROM operations o WHERE o.layer=? AND o.id<>? AND (o.state IN ('ADMITTED','DISPATCHING','RUNNING','VERIFYING','UNKNOWN','OBSERVING') ) ORDER BY o.id`, project, exclusion)
	if e != nil {
		return zero, e
	}
	for rows.Next() {
		var v MaintenanceOriginal
		if e = rows.Scan(&v.ID, &v.Action, &v.State, &v.BoxUUID, &v.Incarnation, &v.NativeReceipt, &v.Claims, &v.ClaimProtection, &v.ReviewedContainedUpdate, &v.ReviewedLocalClosure); e != nil {
			break
		}
		if !validHexID(v.ID) {
			e = ErrDiagnosticBound
			break
		}
		v.Action = diagnosticAction(v.Action)
		// Report Box identity only when it belongs to this exact owned scope.
		// Unknown or incomplete Create targets are not adopted by observation.
		owned := false
		for _, b := range o.Boxes {
			if b.UUID == v.BoxUUID && b.Incarnation == v.Incarnation {
				owned = true
				break
			}
		}
		if !owned {
			v.BoxUUID, v.Incarnation = "", ""
		}
		if e = chargeMaintenanceRow(&remaining, v.ID, v.Action, v.State, v.BoxUUID, v.Incarnation, v.ClaimProtection); e != nil {
			break
		}
		o.Originals = append(o.Originals, v)
	}
	if e == nil {
		e = rows.Err()
	}
	if ce := rows.Close(); e == nil {
		e = ce
	}
	if e != nil {
		return zero, e
	}
	for n := range o.Originals {
		v := &o.Originals[n]
		if e = maintenanceRetirementScope(ctx, tx, project, o.Boxes, v); e != nil {
			return zero, e
		}
		if v.ReviewedContainedUpdate && v.ClaimProtection == "REVIEWED_RELEASED" {
			uuid, inc, name, proof, err := reviewedUpdateRetirementTx(ctx, tx, project, v.ID)
			if err != nil {
				return zero, err
			}
			// Current ownership is independently pinned; retired ownership
			// is subsequently checked by the complete network/Root readers.
			exact := false
			for _, b := range o.Boxes {
				if b.UUID == uuid && b.Incarnation == inc && b.Name == name && b.CreateProof && b.BindingState == "PINNED" {
					exact = true
				}
			}
			for _, b := range o.RetiredBoxes {
				if b.UUID == uuid && b.Incarnation == inc && b.Name == name && validHexID(b.DeleteOriginal) {
					exact = true
				}
			}
			if exact && proof != "" {
				v.BoxUUID, v.Incarnation = uuid, inc
				v.RetirementScope = ReviewedUpdateRetirementScope
				v.ReviewedUpdateRetirementSHA256 = proof
			}
		}
		if v.ReviewedLocalClosure && v.ClaimProtection == "REVIEWED_RELEASED" {
			uuid, inc, name, proof, err := reviewedLocalRetirementTx(ctx, tx, project, v.ID)
			if err != nil {
				return zero, err
			}
			exact := false
			for _, b := range o.Boxes {
				if b.UUID == uuid && b.Incarnation == inc && b.Name == name && b.CreateProof && b.BindingState == "PINNED" {
					exact = true
				}
			}
			for _, b := range o.RetiredBoxes {
				if b.UUID == uuid && b.Incarnation == inc && b.Name == name && validHexID(b.DeleteOriginal) {
					exact = true
				}
			}
			if exact && proof != "" {
				v.BoxUUID, v.Incarnation = uuid, inc
				v.RetirementScope = ReviewedLocalRetirementScope
				v.ReviewedLocalRetirementSHA256 = proof
			}
		}
		o.NonterminalRecordedClaims += v.Claims
	}
	cap, err := readDiagnosticPeerCapacity(ctx, tx, project)
	if err != nil {
		return zero, err
	}
	o.PeerCapacity = &cap
	rows, e = tx.QueryContext(ctx, `SELECT source_uuid,source_incarnation,target_uuid,target_incarnation,status,operation_id,coalesce(last_verified_operation_id,'') FROM peer_grants WHERE project=? ORDER BY source_uuid,source_incarnation,target_uuid,target_incarnation`, project)
	if e != nil {
		return zero, e
	}
	for rows.Next() {
		var v MaintenancePeer
		if e = rows.Scan(&v.Source, &v.SourceIncarnation, &v.Target, &v.TargetIncarnation, &v.State, &v.Original, &v.LastVerifiedOriginal); e != nil {
			break
		}
		if !validActivityBoxID(v.Source) || !validActivityBoxID(v.SourceIncarnation) || !validActivityBoxID(v.Target) || !validActivityBoxID(v.TargetIncarnation) || v.Original != "" && !validHexID(v.Original) || v.LastVerifiedOriginal != "" && !validHexID(v.LastVerifiedOriginal) {
			e = ErrDiagnosticInvalid
			break
		}
		if e = chargeMaintenanceRow(&remaining, v.Source, v.SourceIncarnation, v.Target, v.TargetIncarnation, v.State, v.Original, v.LastVerifiedOriginal); e != nil {
			break
		}
		o.Peers = append(o.Peers, v)
	}
	if e == nil {
		e = rows.Err()
	}
	if ce := rows.Close(); e == nil {
		e = ce
	}
	if e != nil {
		return zero, e
	}
	rows, e = tx.QueryContext(ctx, "SELECT "+forwardColumns+" FROM forward_claims WHERE project=? ORDER BY forward_id", project)
	if e != nil {
		return zero, e
	}
	for rows.Next() {
		claim, err := scanForward(rows)
		if err != nil {
			e = err
			break
		}
		v := MaintenanceForward{ID: claim.ForwardID, Box: claim.BoxID, Incarnation: claim.Incarnation, Device: claim.NativeDevice, State: claim.State, Original: claim.OperationID,
			SocketEvidence: claim.SocketEvidence, Endpoints: claim.Endpoints, Protocol: claim.Protocol, Bind: claim.HostBind, HostPort: claim.HostPort, GuestPort: claim.GuestPort}
		if !validHexID(v.ID) || !validActivityBoxID(v.Box) || !validActivityBoxID(v.Incarnation) || !auditName(v.Device) || v.Original != "" && !validHexID(v.Original) {
			e = ErrDiagnosticInvalid
			break
		}
		if e = chargeMaintenanceRow(&remaining, v.ID, v.Box, v.Incarnation, v.Device, v.State, v.Original, string(v.Endpoints.Listen.Type), v.Endpoints.Listen.Address, v.Endpoints.Listen.Path, string(v.Endpoints.Connect.Type), v.Endpoints.Connect.Address, v.Endpoints.Connect.Path); e != nil {
			break
		}
		o.Forwards = append(o.Forwards, v)
	}
	if e == nil {
		e = rows.Err()
	}
	if ce := rows.Close(); e == nil {
		e = ce
	}
	if e != nil {
		return zero, e
	}
	o.HistorySHA256, e = maintenanceHistoryWitnessForReview(ctx, tx, project, exclusion)
	if e != nil {
		return zero, e
	}
	return o, nil
}

// Time-bounded complete digest of exact identity and historical effect records. No raw
// actor, credential, arbitrary intent, or log content is emitted.
func maintenanceHistoryWitness(ctx context.Context, tx *sql.Tx, project string) (string, error) {
	return maintenanceHistoryWitnessForReview(ctx, tx, project, "")
}

func maintenanceHistoryWitnessForReview(ctx context.Context, tx *sql.Tx, project, exclusion string) (string, error) {
	queries := []string{
		`SELECT id,action,state,updated_at,resource_key,box_uuid,incarnation,native_operation_id,intent_digest,error_class FROM operations WHERE layer=? ORDER BY id`,
		`SELECT operation_id,resource_key FROM operation_resource_claims WHERE layer=? ORDER BY operation_id,resource_key`,
		`SELECT * FROM owned_boxes WHERE project=? ORDER BY uuid`,
		`SELECT * FROM network_bindings WHERE project=? ORDER BY box_uuid,incarnation,nic`,
		`SELECT * FROM network_address_fences WHERE project=? ORDER BY bridge,family,address`,
		`SELECT * FROM peer_grants WHERE project=? ORDER BY source_uuid,source_incarnation,target_uuid,target_incarnation`,
		`SELECT * FROM forward_claims WHERE project=? ORDER BY forward_id`,
		`SELECT e.seq,e.operation_id,e.at,e.state FROM operation_events e JOIN operations o ON o.id=e.operation_id WHERE o.layer=? ORDER BY e.seq`,
		`SELECT a.seq,a.operation_id,a.at,a.decision,a.evidence_digest FROM recovery_audit a JOIN operations o ON o.id=a.operation_id WHERE o.layer=? ORDER BY a.seq`,
	}
	h := sha256.New()
	h.Write([]byte("boxweave/maintenance-history/v7\n"))
	historyCtx, cancel := context.WithTimeout(ctx, diagnosticHistoryBudget)
	defer cancel()
	for _, q := range queries {
		h.Write([]byte(q + "\n"))
		sqlText, args := q, []any{project}
		if exclusion != "" {
			switch {
			case strings.Contains(q, " FROM operations WHERE layer=?"):
				sqlText = strings.Replace(q, "WHERE layer=?", "WHERE layer=? AND id<>?", 1)
				args = append(args, exclusion)
			case strings.Contains(q, " FROM operation_events e JOIN operations o"):
				sqlText = strings.Replace(q, "WHERE o.layer=?", "WHERE o.layer=? AND o.id<>?", 1)
				args = append(args, exclusion)
			}
		}
		rows, e := tx.QueryContext(historyCtx, sqlText, args...)
		if e != nil {
			return "", e
		}
		cols, e := rows.Columns()
		if e != nil {
			rows.Close()
			return "", e
		}
		for rows.Next() {
			values := make([]any, len(cols))
			ptrs := make([]any, len(cols))
			for i := range values {
				ptrs[i] = &values[i]
			}
			if e = rows.Scan(ptrs...); e != nil {
				break
			}
			raw, err := json.Marshal(values)
			if err != nil {
				e = err
				break
			}
			h.Write(raw)
			h.Write([]byte{'\n'})
		}
		if e == nil {
			e = rows.Err()
		}
		if ce := rows.Close(); e == nil {
			e = ce
		}
		if e != nil {
			return "", e
		}
	}
	if e := historyCtx.Err(); e != nil {
		return "", e
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

// ObservationDigest compares bounded inputs across independent captures.
// Never use this as a maintenance approval or replay key.
func (o MaintenanceLedger) ObservationDigest() string {
	endpointInputs := make([][]any, 0, len(o.Forwards))
	for _, f := range o.Forwards {
		endpointInputs = append(endpointInputs, []any{f.ID, f.Endpoints, f.SocketEvidence})
	}
	raw, _ := json.Marshal(struct {
		Ledger    MaintenanceLedger
		Network   NativeNetworkLedger
		Endpoints [][]any
	}{o, o.Network, endpointInputs})
	h := sha256.Sum256(raw)
	return hex.EncodeToString(h[:])
}

func readDiagnosticForeignRows(ctx context.Context, tx *sql.Tx, project string) (int, error) {
	total := 0
	// Count only: never reveal another Project's identities or intent.
	foreignQueries := []string{
		"SELECT count(*) FROM owned_boxes WHERE project!=?",
		"SELECT count(*) FROM operations WHERE layer!=?",
		"SELECT count(*) FROM operation_resource_claims WHERE layer!=?",
		"SELECT count(*) FROM network_bindings WHERE project!=?",
		"SELECT count(*) FROM network_address_fences WHERE project!=?",
		"SELECT count(*) FROM peer_grants WHERE project!=?",
		"SELECT count(*) FROM forward_claims WHERE project!=?",
	}
	for _, q := range foreignQueries {
		var n int
		if e := tx.QueryRowContext(ctx, q, project).Scan(&n); e != nil {
			return 0, e
		}
		total += n
	}
	return total, nil
}
