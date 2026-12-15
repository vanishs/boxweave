package state

import (
	"bytes"
	"context"
	"database/sql"
	"encoding/json"
	"regexp"
	"unicode/utf8"
)

var forwardGPUAddress = regexp.MustCompile("^[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\\.[0-7]$")
var forwardGPUID = regexp.MustCompile("^[0-9a-f]{4}$")

// This first retention route covers only exact typed metadata, boot-autostart
// and GPU configuration changes. No network, storage, mapping, privilege or
// other device changes qualify. It is NOT evidence of original success or
// failure; it permits a reviewed controller replacement with the lock intact.
func forwardRetainableUpdateIntent(raw []byte, uuid string) bool {
	var top, changes map[string]json.RawMessage
	var id string
	if !uniqueLocalIntentJSON(raw) || json.Unmarshal(raw, &top) != nil || len(top) != 2 || uuid == "" ||
		json.Unmarshal(top["box_id"], &id) != nil || id != uuid ||
		json.Unmarshal(top["changes"], &changes) != nil {
		return false
	}
	requested := false
	for k, v := range changes {
		switch k {
		case "CPU", "MemoryMiB", "DiskGiB", "Nesting", "Internet":
			if !bytes.Equal(v, []byte("null")) {
				return false
			}
		case "Description":
			var d string
			if len(v) == 0 || v[0] != '"' || json.Unmarshal(v, &d) != nil || !utf8.ValidString(d) || len(d) > 512 {
				return false
			}
			requested = true
		case "GPUDevices":
			var cards []map[string]string
			if len(v) == 0 || v[0] != '[' || json.Unmarshal(v, &cards) != nil || len(cards) > 1 {
				return false
			}
			for _, c := range cards {
				if len(c) != 3 || !forwardGPUAddress.MatchString(c["pci"]) || !forwardGPUID.MatchString(c["vendor_id"]) || !forwardGPUID.MatchString(c["product_id"]) {
					return false
				}
			}
			requested = true
		case "Options":
			var opts map[string]json.RawMessage
			if len(v) == 0 || v[0] != '{' || json.Unmarshal(v, &opts) != nil {
				return false
			}
			for name, value := range opts {
				if name != "boot.autostart" || !bytes.Equal(value, []byte("true")) && !bytes.Equal(value, []byte("false")) {
					return false
				}
				requested = true
			}
		default:
			return false
		}
	}
	return requested
}

func readForwardRetainedUpdateTx(ctx context.Context, tx *sql.Tx, project, id string) (DiagnosticOriginal, error) {
	var zero DiagnosticOriginal
	if !SafeDiagnosticProject(project) || !validHexID(id) {
		return zero, ErrInvalid
	}
	// This is root-reviewed upgrade continuity, not actor authorization.
	// Bind the original actor/token and events, without depending on expiry.
	o, err := readDiagnosticOriginalTxAuthority(ctx, tx, project, id, false)
	if err != nil {
		return zero, err
	}
	t := o.Target
	if t.ID != id || t.Layer != project || t.Action != "box_update" ||
		t.State != "UNKNOWN" || t.ErrorClass != "POSTCONDITION_UNVERIFIED" ||
		t.OwnedState != "OWNED" || !validActivityBoxID(t.UUID) || t.UUID != t.Incarnation ||
		!validActivityBoxID(t.NativeID) || t.Released || t.DependentDelete ||
		t.LifecyclePinStatus != "PINNED" || t.Resource != "box:"+t.Name ||
		len(o.Claims) != 1 || o.Claims[0] != t.Resource ||
		!forwardRetainableUpdateIntent([]byte(t.SafeIntent), t.UUID) {
		return zero, ErrResourceLocked
	}
	parent, err := checkGenericRecoveryScopeTx(ctx, tx, t, "")
	if err != nil || parent != "" {
		return zero, ErrResourceLocked
	}
	var count int
	if err = tx.QueryRowContext(ctx, "SELECT count(*) FROM operations WHERE native_operation_id=?", t.NativeID).Scan(&count); err != nil || count != 1 {
		return zero, ErrResourceLocked
	}
	return o, nil
}

// ReadForwardRetainedUpdate only observes a private snapshot. The coordinator
// must additionally prove exact native containment and quiescence.
func (s *DiagnosticSnapshot) ReadForwardRetainedUpdate(ctx context.Context, project, id string) (DiagnosticOriginal, error) {
	var zero DiagnosticOriginal
	tx, err := s.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return zero, err
	}
	defer tx.Rollback()
	o, err := readForwardRetainedUpdateTx(ctx, tx, project, id)
	if err != nil {
		return zero, err
	}
	return o, tx.Commit()
}
