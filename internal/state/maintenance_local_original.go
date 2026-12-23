package state

import (
	"bytes"
	"context"
	"database/sql"
	"encoding/json"
	"io"
	"unicode/utf8"

	"github.com/vanishs/boxweave/internal/usermetadata"
)

type MaintenanceImpact string

const (
	ImpactUnproven MaintenanceImpact = "UNPROVEN"
	ImpactBoxLocal MaintenanceImpact = "BOX_LOCAL"
)

// Classify the effect that was requested, not its historical result.
// Single-Box claims alone are insufficient: the typed original must not
// change shared networking, storage, ownership, privilege or device grants.
// The classification is evidence for maintenance review, not permission
// to dispatch, release a claim or delete an affected instance.
// IsContainedLocalIntent is a preliminary typed intent check, not a grant
// of authority; the writer repeats exact claims and dependency proof.
func IsContainedLocalIntent(t RecoveryTarget) bool {
	return maintenanceLocalIntent(t.Action, []byte(t.SafeIntent), t.UUID) == ImpactBoxLocal
}

func maintenanceLocalIntent(action string, raw []byte, uuid string) MaintenanceImpact {
	if !validActivityBoxID(uuid) || !uniqueLocalIntentJSON(raw) {
		return ImpactUnproven
	}
	switch action {
	case "box_exec":
		var intent struct {
			BoxID              string `json:"box_id"`
			GuestCommandDigest string `json:"guest_command_digest"`
			TimeoutMS          int    `json:"timeout_ms"`
			Mode               string `json:"mode,omitempty"`
		}
		if json.Unmarshal(raw, &intent) != nil || intent.BoxID != uuid || !scopedPeerSHA(intent.GuestCommandDigest) {
			return ImpactUnproven
		}
		if intent.TimeoutMS != 0 && (intent.TimeoutMS < 1000 || intent.TimeoutMS > 900000) {
			return ImpactUnproven
		}
		if intent.Mode != "" && intent.Mode != "attached" {
			return ImpactUnproven
		}
		canonical, err := json.Marshal(intent)
		if err != nil || !bytes.Equal(raw, canonical) {
			return ImpactUnproven
		}
		return ImpactBoxLocal
	case "box_start", "box_stop", "box_restart", "box_pause", "box_resume":
		var intent struct {
			BoxID          string `json:"box_id"`
			TimeoutSeconds *int   `json:"timeout_seconds,omitempty"`
			Force          *bool  `json:"force,omitempty"`
		}
		if json.Unmarshal(raw, &intent) != nil || intent.BoxID != uuid {
			return ImpactUnproven
		}
		if intent.Force != nil && !*intent.Force {
			return ImpactUnproven
		}
		if intent.Force != nil && *intent.Force && (action != "box_stop" || intent.TimeoutSeconds != nil) {
			return ImpactUnproven
		}
		if intent.TimeoutSeconds != nil && (action != "box_stop" || *intent.TimeoutSeconds < 1 || *intent.TimeoutSeconds > 600) {
			return ImpactUnproven
		}
		canonical, err := json.Marshal(intent)
		if err != nil || !bytes.Equal(raw, canonical) {
			return ImpactUnproven
		}
		return ImpactBoxLocal
	case "box_update":
		var top, changes map[string]json.RawMessage
		var id string
		if json.Unmarshal(raw, &top) != nil || len(top) != 2 || json.Unmarshal(top["box_id"], &id) != nil || id != uuid || json.Unmarshal(top["changes"], &changes) != nil {
			return ImpactUnproven
		}
		// Local-only configuration is intentionally narrower than the historical
		// GPU-specific retained Update route. A device grant is a shared resource.
		requested := false
		for k, v := range changes {
			switch k {
			case "CPU", "MemoryMiB", "DiskGiB", "Nesting", "Internet", "GPUDevices":
				if !bytes.Equal(v, []byte("null")) {
					return ImpactUnproven
				}
			case "Description":
				var d string
				if bytes.Equal(v, []byte("null")) {
					continue
				}
				if json.Unmarshal(v, &d) != nil || len(d) > 512 {
					return ImpactUnproven
				}
				requested = true
			case "Options":
				var opts map[string]json.RawMessage
				if json.Unmarshal(v, &opts) != nil {
					return ImpactUnproven
				}
				for name, value := range opts {
					if name != "boot.autostart" || !bytes.Equal(value, []byte("true")) && !bytes.Equal(value, []byte("false")) {
						return ImpactUnproven
					}
					requested = true
				}
			case "UserMetadata":
				var patch usermetadata.Patch
				if json.Unmarshal(v, &patch) != nil || !patch.Valid() {
					return ImpactUnproven
				}
				// Require exact encoding from the typed intent, including no unknown
				// subfields or duplicated keys. Historical nil fields remain omitted.
				canonical, err := json.Marshal(patch)
				if err != nil || !bytes.Equal(v, canonical) {
					return ImpactUnproven
				}
				requested = true
			default:
				return ImpactUnproven
			}
		}
		if requested {
			return ImpactBoxLocal
		}
	}
	return ImpactUnproven
}

// Reject ambiguous JSON before interpreting an original typed intent.
func uniqueLocalIntentJSON(raw []byte) bool {
	if len(raw) == 0 || len(raw) > 65536 || !utf8.Valid(raw) {
		return false
	}
	d := json.NewDecoder(bytes.NewReader(raw))
	d.UseNumber()
	var value func(int) bool
	value = func(depth int) bool {
		if depth > 16 {
			return false
		}
		t, err := d.Token()
		if err != nil {
			return false
		}
		switch t {
		case json.Delim('{'):
			seen := map[string]bool{}
			for d.More() {
				k, e := d.Token()
				key, ok := k.(string)
				if e != nil || !ok || seen[key] {
					return false
				}
				seen[key] = true
				if !value(depth + 1) {
					return false
				}
			}
			end, e := d.Token()
			return e == nil && end == json.Delim('}')
		case json.Delim('['):
			for d.More() {
				if !value(depth + 1) {
					return false
				}
			}
			end, e := d.Token()
			return e == nil && end == json.Delim(']')
		case json.Delim('}'), json.Delim(']'):
			return false
		default:
			return true
		}
	}
	if !value(0) {
		return false
	}
	_, err := d.Token()
	return err == io.EOF
}

// MaintenanceLocalOriginal is private evidence. Its digest covers the
// original, exact claim set, actor/token identity and event/audit history.
// Native quiescence and dependency continuity are independent requirements.
type MaintenanceLocalOriginal struct {
	Original DiagnosticOriginal
	Impact   MaintenanceImpact
}

// Read the exact typed lineage without granting recovery authority. Callers
// must separately establish their own transaction and native conflict scope.
// The strict historical-ACK path remains the maintenance/upgrade contract.
// Pinned sibling Delete has a separate current-scope predicate: its controller
// and Root observers prove a complete idle native inventory independently.
func readLocalOriginalLineageTx(ctx context.Context, tx *sql.Tx, project, id string) (MaintenanceLocalOriginal, error) {
	return readLocalOriginalScopeTx(ctx, tx, project, id, false)
}

func readLocalOriginalScopeTx(ctx context.Context, tx *sql.Tx, project, id string, allowMissingACK bool) (MaintenanceLocalOriginal, error) {
	var zero MaintenanceLocalOriginal
	if !SafeDiagnosticProject(project) || !validHexID(id) {
		return zero, ErrInvalid
	}
	o, err := readDiagnosticOriginalTxAuthority(ctx, tx, project, id, false)
	if err != nil {
		return zero, err
	}
	t := o.Target
	if t.ID != id || t.Layer != project || t.State != "UNKNOWN" ||
		t.OwnedState != "OWNED" || !validActivityBoxID(t.UUID) || t.UUID != t.Incarnation ||
		t.Released || t.DependentDelete || t.LifecyclePinStatus != "PINNED" ||
		t.Name == "" || !RecoveryBoxResourceMatches(t) || (t.Action != "box_rename" && (len(o.Claims) != 1 || o.Claims[0] != t.Resource)) || (t.Action == "box_rename" && len(o.Claims) != 2) {
		return zero, ErrResourceLocked
	}
	impact := maintenanceLocalIntent(t.Action, []byte(t.SafeIntent), t.UUID)
	if impact != ImpactBoxLocal {
		return zero, ErrResourceLocked
	}
	// A missing ACK is not evidence of no dispatch. Only the real missing
	// receipt/restart classes qualify for this narrower proof; a corrupt
	// acknowledged original with its ID removed must still be rejected.
	if t.NativeID == "" {
		if !allowMissingACK {
			return zero, ErrResourceLocked
		}
		if t.ErrorClass == syntheticUnknownClass {
			if o.Incident.Synthetic == nil || !*o.Incident.Synthetic {
				return zero, ErrResourceLocked
			}
			var admitted, dispatched int
			if err = tx.QueryRowContext(ctx, "SELECT coalesce(sum(state='ADMITTED'),0),coalesce(sum(state IN ('DISPATCHING','RUNNING','VERIFYING')),0) FROM operation_events WHERE operation_id=?", id).Scan(&admitted, &dispatched); err != nil || admitted != 1 || dispatched != 0 {
				return zero, ErrResourceLocked
			}
			return MaintenanceLocalOriginal{Original: o, Impact: impact}, nil
		}
		switch t.ErrorClass {
		case "NATIVE_OUTCOME_AMBIGUOUS", "NO_NATIVE_OPERATION_RECEIPT", "PROCESS_RESTART_OR_LOST_ACK",
			"NATIVE_RECEIPT_RECORDING_UNVERIFIED", "NATIVE_ACK_DURABILITY_UNVERIFIED", "NOOP_POSTCONDITION_UNVERIFIED":
		default:
			return zero, ErrResourceLocked
		}
		// Require the durable dispatch event; a fixture row or unclaimed
		// admission must not masquerade as a missing receipt.
		var dispatched, acked int
		if err = tx.QueryRowContext(ctx, "SELECT coalesce(sum(state='DISPATCHING'),0),coalesce(sum(state='VERIFYING'),0) FROM operation_events WHERE operation_id=?", id).Scan(&dispatched, &acked); err != nil || dispatched != 1 || acked != 0 {
			return zero, ErrResourceLocked
		}
	} else {
		if !validActivityBoxID(t.NativeID) {
			return zero, ErrResourceLocked
		}
		switch t.ErrorClass {
		case "POSTCONDITION_UNVERIFIED", "PROCESS_RESTART_OR_LOST_ACK":
		default:
			return zero, ErrResourceLocked
		}
		var n int
		if err = tx.QueryRowContext(ctx, "SELECT count(*) FROM operations WHERE native_operation_id=?", t.NativeID).Scan(&n); err != nil || n != 1 {
			return zero, ErrResourceLocked
		}
	}
	return MaintenanceLocalOriginal{Original: o, Impact: impact}, nil
}

func readMaintenanceLocalOriginalTx(ctx context.Context, tx *sql.Tx, project, id string) (MaintenanceLocalOriginal, error) {
	p, err := readLocalOriginalLineageTx(ctx, tx, project, id)
	if err != nil {
		return MaintenanceLocalOriginal{}, err
	}
	parent, err := checkGenericRecoveryScopeTx(ctx, tx, p.Original.Target, "")
	if err != nil || parent != "" {
		return MaintenanceLocalOriginal{}, ErrResourceLocked
	}
	return p, nil
}

func readForwardLocalOriginalTx(ctx context.Context, tx *sql.Tx, project, id string) (MaintenanceLocalOriginal, error) {
	p, err := readLocalOriginalScopeTx(ctx, tx, project, id, true)
	if err != nil {
		return MaintenanceLocalOriginal{}, err
	}
	// Shared dependencies are not made independent by a missing ACK.
	t := p.Original.Target
	peer, forward, binding, fence, err := countDeleteDependencies(ctx, tx, project, t.UUID)
	if err != nil || peer+forward != 0 || binding != 1 || fence != 2 {
		return MaintenanceLocalOriginal{}, ErrResourceLocked
	}
	parent, err := checkGenericRecoveryScopeTx(ctx, tx, p.Original.Target, "")
	if err != nil || parent != "" {
		return MaintenanceLocalOriginal{}, ErrResourceLocked
	}
	return p, nil
}

func (s *DiagnosticSnapshot) ReadMaintenanceLocalOriginal(ctx context.Context, project, id string) (MaintenanceLocalOriginal, error) {
	var zero MaintenanceLocalOriginal
	tx, err := s.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return zero, err
	}
	defer tx.Rollback()
	p, err := readMaintenanceLocalOriginalTx(ctx, tx, project, id)
	if err != nil {
		return zero, err
	}
	return p, tx.Commit()
}

// ReadForwardLocalOriginal uses the upgrade-specific proof for missing ACK.
// Offline retirement separately proves its own eligible missing-ACK scope.
func (s *DiagnosticSnapshot) ReadForwardLocalOriginal(ctx context.Context, project, id string) (MaintenanceLocalOriginal, error) {
	var zero MaintenanceLocalOriginal
	tx, err := s.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return zero, err
	}
	defer tx.Rollback()
	p, err := readForwardLocalOriginalTx(ctx, tx, project, id)
	if err != nil {
		return zero, err
	}
	return p, tx.Commit()
}
