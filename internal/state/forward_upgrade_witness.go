package state

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"regexp"
	"strconv"
	"strings"
)

var forwardWitnessTable = regexp.MustCompile(`^[a-z][a-z0-9_]*$`)

// ForwardPersistentBlocker reports bounded, non-sensitive evidence from a
// private diagnostic snapshot. The same predicates fence the final digest.
type ForwardPersistentBlocker struct {
	Domain string `json:"domain"`
	Count  int    `json:"count"`
}

func forwardPersistentBlockers(ctx context.Context, tx *sql.Tx, retainedID string) ([]ForwardPersistentBlocker, error) {
	out := []ForwardPersistentBlocker{}
	for _, c := range []struct {
		domain, query string
		args          []any
	}{
		{"operations", "SELECT count(*) FROM operations o WHERE o.state NOT IN ('SUCCEEDED','FAILED','CANCELLED') AND NOT (o.action='box_wait_ready' AND o.state='TIMED_OUT') AND o.id<>? AND NOT (" + reviewedContainedUpdateReleasedSQL + ")", []any{retainedID}},
		{"claim_lineage", "SELECT count(*) FROM operation_resource_claims c LEFT JOIN operations o ON o.id=c.operation_id WHERE o.id IS NULL OR c.layer!=o.layer", nil},
		{"file_transfers", "SELECT count(*) FROM file_transfers WHERE state IN ('RESERVED','FINALIZING','UNKNOWN')", nil},
		{"file_transfer_ranges", "SELECT count(*) FROM file_transfer_ranges WHERE state='PENDING'", nil},
		{"exec_output_gc", "SELECT count(*) FROM exec_output_gc WHERE state='DELETE_SENT'", nil},
	} {
		var n int
		if err := tx.QueryRowContext(ctx, c.query, c.args...).Scan(&n); err != nil {
			return nil, fmt.Errorf("UPGRADE_PERSISTENT_WORK_UNVERIFIED: %s", c.domain)
		}
		if n != 0 {
			out = append(out, ForwardPersistentBlocker{Domain: c.domain, Count: n})
		}
	}
	return out, nil
}

// ReviewForwardPersistentWork does not exempt any original. A retained Create
// is considered separately by the coordinator only after exact absence proof.
func (s *DiagnosticSnapshot) ReviewForwardPersistentWork(ctx context.Context) ([]ForwardPersistentBlocker, error) {
	tx, err := s.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return nil, err
	}
	defer tx.Rollback()
	out, err := forwardPersistentBlockers(ctx, tx, "")
	if err != nil {
		return nil, err
	}
	if err = tx.Commit(); err != nil {
		return nil, err
	}
	return out, nil
}

// ForwardUpgradeDigest operates only on a private, schema-validated snapshot.
// Hash all logical persistent rows, including credential material, original
// receipts, OAuth, transfer reservations and audit history; never emit values.
// Refuse unsettled local cleanup in addition to business originals. The
// live database is not opened or modified by this method.
func (s *DiagnosticSnapshot) ForwardUpgradeDigest(ctx context.Context) (string, error) {
	return s.forwardUpgradeDigest(ctx, "", "", "", "", false)
}

// ForwardUpgradeDigestRetainingCreate binds the exact protected pre-lifecycle
// UNKNOWN Create into the unchanged full ledger hash. The coordinator must
// independently prove native absence; this method never settles or skips a row.
func (s *DiagnosticSnapshot) ForwardUpgradeDigestRetainingCreate(ctx context.Context, project, bridge, id, originalSHA string) (string, error) {
	if !validHexID(id) || !scopedPeerSHA(originalSHA) {
		return "", ErrInvalid
	}
	return s.forwardUpgradeDigest(ctx, project, bridge, id, originalSHA, false)
}

// ForwardUpgradeDigestRetainingUpdate preserves the exact unresolved Update
// and its claims in the complete logical witness. It does not settle the
// original or authorize any future native effect.
func (s *DiagnosticSnapshot) ForwardUpgradeDigestRetainingUpdate(ctx context.Context, project, id, originalSHA string) (string, error) {
	if !validHexID(id) || !scopedPeerSHA(originalSHA) {
		return "", ErrInvalid
	}
	return s.forwardUpgradeDigest(ctx, project, "", id, originalSHA, true)
}

func (s *DiagnosticSnapshot) forwardUpgradeDigest(ctx context.Context, project, bridge, retainedID, originalSHA string, retainedUpdate bool) (string, error) {
	tx, err := s.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return "", err
	}
	defer tx.Rollback()
	checks, err := tx.QueryContext(ctx, "PRAGMA quick_check")
	if err != nil {
		return "", err
	}
	var check string
	ok := checks.Next() && checks.Scan(&check) == nil && check == "ok" && !checks.Next() && checks.Err() == nil
	checks.Close()
	if !ok {
		return "", ErrDiagnosticInvalid
	}
	checks, err = tx.QueryContext(ctx, "PRAGMA foreign_key_check")
	if err != nil {
		return "", err
	}
	ok = !checks.Next() && checks.Err() == nil
	checks.Close()
	if !ok {
		return "", ErrDiagnosticInvalid
	}
	if retainedID != "" {
		if retainedUpdate {
			proof, e := readForwardRetainedUpdateTx(ctx, tx, project, retainedID)
			if e != nil || proof.Digest != originalSHA {
				return "", fmt.Errorf("UPGRADE_RETAINED_UPDATE_LEDGER_UNVERIFIED")
			}
		} else {
			proof, e := readDiscardCreateTx(ctx, tx, project, bridge, retainedID, "")
			if e != nil || proof.OriginalSHA256 != originalSHA {
				return "", fmt.Errorf("UPGRADE_RETAINED_CREATE_LEDGER_UNVERIFIED")
			}
		}
	}
	blockers, err := forwardPersistentBlockers(ctx, tx, retainedID)
	if err != nil {
		return "", err
	}
	if len(blockers) != 0 {
		reasons := make([]string, 0, len(blockers))
		for _, b := range blockers {
			reasons = append(reasons, b.Domain)
		}
		return "", fmt.Errorf("UPGRADE_UNSETTLED_PERSISTENT_WORK: %s", strings.Join(reasons, ", "))
	}
	var version int
	if err := tx.QueryRowContext(ctx, "SELECT version FROM schema_version").Scan(&version); err != nil {
		return "", err
	}
	digest, err := forwardLogicalRowsTx(ctx, tx, version, false)
	if err != nil {
		return "", err
	}
	if err = tx.Commit(); err != nil {
		return "", err
	}
	return digest, nil
}

// Preserve the original full-row witness byte format. The separate,
// explicitly selected migration projection permits only the empty new
// label table and normalized version row, after exact schema validation.
func forwardLogicalRowsTx(ctx context.Context, tx *sql.Tx, witnessVersion int, migrationProjection bool) (string, error) {
	rows, err := tx.QueryContext(ctx, "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
	if err != nil {
		return "", err
	}
	var tables []string
	for rows.Next() {
		var name string
		if err = rows.Scan(&name); err != nil || !forwardWitnessTable.MatchString(name) {
			rows.Close()
			return "", ErrDiagnosticInvalid
		}
		tables = append(tables, name)
	}
	err = rows.Err()
	rows.Close()
	if err != nil {
		return "", err
	}
	h := sha256.New()
	fmt.Fprintf(h, "boxweave-forward-ledger-v1 schema=%d\n", witnessVersion)
	count, bytes := 0, 0
	for _, name := range tables {
		if migrationProjection && name == "box_labels" {
			// Only the exact empty additive table is excluded; no label data
			// is permitted before the original upgrade completes.
			var count int
			if err := tx.QueryRowContext(ctx, "SELECT count(*) FROM box_labels").Scan(&count); err != nil || count != 0 {
				return "", ErrDiagnosticInvalid
			}
			continue
		}
		r, e := tx.QueryContext(ctx, "SELECT * FROM "+name+" LIMIT 0")
		if e != nil {
			return "", e
		}
		cols, e := r.Columns()
		r.Close()
		if e != nil || len(cols) == 0 {
			return "", ErrDiagnosticInvalid
		}
		ord := make([]string, len(cols))
		for i := range ord {
			ord[i] = strconv.Itoa(i + 1)
		}
		fmt.Fprintln(h, name, strings.Join(cols, ","))
		r, e = tx.QueryContext(ctx, "SELECT * FROM "+name+" ORDER BY "+strings.Join(ord, ","))
		if e != nil {
			return "", e
		}
		for r.Next() {
			values := make([]any, len(cols))
			ptrs := make([]any, len(cols))
			for i := range ptrs {
				ptrs[i] = &values[i]
			}
			if e = r.Scan(ptrs...); e != nil {
				break
			}
			if migrationProjection && name == "schema_version" {
				// The caller has already validated exactly one version row
				// and the complete old or new DDL. Normalize that one value.
				if len(values) != 1 {
					e = ErrDiagnosticInvalid
					break
				}
				values[0] = int64(witnessVersion)
			}
			raw, x := json.Marshal(values)
			if x != nil {
				e = x
				break
			}
			count++
			bytes += len(raw)
			if count > 200000 || bytes > 128<<20 {
				e = ErrDiagnosticBound
				break
			}
			h.Write(raw)
			h.Write([]byte{'\n'})
		}
		if e == nil {
			e = r.Err()
		}
		r.Close()
		if e != nil {
			return "", e
		}
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}
