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
	ids := []string{}
	if retainedID != "" {
		ids = append(ids, retainedID)
	}
	return forwardPersistentBlockersForRetained(ctx, tx, ids)
}

func forwardPersistentBlockersForRetained(ctx context.Context, tx *sql.Tx, retainedIDs []string) ([]ForwardPersistentBlocker, error) {
	if len(retainedIDs) > 128 {
		return nil, ErrInvalid
	}
	args := make([]any, 0, len(retainedIDs))
	seen := map[string]bool{}
	for _, id := range retainedIDs {
		if !validHexID(id) || seen[id] {
			return nil, ErrInvalid
		}
		seen[id] = true
		args = append(args, id)
	}
	exclude := ""
	if len(args) > 0 {
		exclude = " AND o.id NOT IN (" + strings.TrimSuffix(strings.Repeat("?,", len(args)), ",") + ")"
	}
	released, err := projectRepairClosedPredicate(ctx, tx)
	if err != nil {
		return nil, err
	}
	out := []ForwardPersistentBlocker{}
	for _, c := range []struct {
		domain, query string
		args          []any
	}{
		{"operations", "SELECT count(*) FROM operations o WHERE o.state NOT IN ('SUCCEEDED','FAILED','CANCELLED') AND NOT (o.action='box_wait_ready' AND o.state='TIMED_OUT')" + exclude + " AND NOT (" + released + ")", args},
		{"claim_lineage", "SELECT count(*) FROM operation_resource_claims c LEFT JOIN operations o ON o.id=c.operation_id WHERE o.id IS NULL OR c.layer!=o.layer", nil},
		{"file_transfers", "SELECT count(*) FROM file_transfers t WHERE t.state IN ('RESERVED','FINALIZING') OR (t.state='UNKNOWN' AND NOT (" + unlockedUnknownTransferSQL(released) + "))", nil},
		{"file_transfer_ranges", "SELECT count(*) FROM file_transfer_ranges r JOIN operations o ON o.id=r.operation_id WHERE r.state='PENDING' AND NOT (" + released + ")", nil},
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
	return s.forwardUpgradeDigest(ctx, "", "", "", "", false, nil)
}

// ForwardUpgradeDigestRetainingCreate binds the exact protected pre-lifecycle
// UNKNOWN Create into the unchanged full ledger hash. The coordinator must
// independently prove native absence; this method never settles or skips a row.
func (s *DiagnosticSnapshot) ForwardUpgradeDigestRetainingCreate(ctx context.Context, project, bridge, id, originalSHA string) (string, error) {
	if !validHexID(id) || !scopedPeerSHA(originalSHA) {
		return "", ErrInvalid
	}
	return s.forwardUpgradeDigest(ctx, project, bridge, id, originalSHA, false, nil)
}

// ForwardUpgradeDigestRetainingUpdate preserves the exact unresolved Update
// and its claims in the complete logical witness. It does not settle the
// original or authorize any future native effect.
func (s *DiagnosticSnapshot) ForwardUpgradeDigestRetainingUpdate(ctx context.Context, project, id, originalSHA string) (string, error) {
	if !validHexID(id) || !scopedPeerSHA(originalSHA) {
		return "", ErrInvalid
	}
	return s.forwardUpgradeDigest(ctx, project, "", id, originalSHA, true, nil)
}

// LocalOriginalSeal binds a previously reviewed exact original, not a free
// form bypass list. Each proof is independently rederived from this snapshot.
type LocalOriginalSeal struct {
	ID     string `json:"id"`
	SHA256 string `json:"sha256"`
}

func (s *DiagnosticSnapshot) ForwardUpgradeDigestRetainingLocal(ctx context.Context, project string, originals []LocalOriginalSeal) (string, error) {
	if !SafeDiagnosticProject(project) || len(originals) == 0 || len(originals) > 128 {
		return "", ErrInvalid
	}
	return s.forwardUpgradeDigest(ctx, project, "", "", "", false, originals)
}

func (s *DiagnosticSnapshot) forwardUpgradeDigest(ctx context.Context, project, bridge, retainedID, originalSHA string, retainedUpdate bool, local []LocalOriginalSeal) (string, error) {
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
	ids := []string{}
	if retainedID != "" {
		ids = append(ids, retainedID)
	}
	seen := map[string]bool{}
	for _, seal := range local {
		if !validHexID(seal.ID) || !scopedPeerSHA(seal.SHA256) {
			return "", ErrInvalid
		}
		proof, e := readForwardLocalOriginalTx(ctx, tx, project, seal.ID)
		if e != nil || proof.Original.Digest != seal.SHA256 || seen[proof.Original.Target.UUID] {
			return "", ErrResourceLocked
		}
		seen[proof.Original.Target.UUID] = true
		ids = append(ids, seal.ID)
	}
	blockers, err := forwardPersistentBlockersForRetained(ctx, tx, ids)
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
	digest, err := forwardLogicalRowsTx(ctx, tx, version)
	if err != nil {
		return "", err
	}
	if err = tx.Commit(); err != nil {
		return "", err
	}
	return digest, nil
}

// Preserve the original same-schema full-row witness byte format.
// Schema-changing edges use their own typed preservation projection.
func forwardLogicalRowsTx(ctx context.Context, tx *sql.Tx, witnessVersion int) (string, error) {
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
