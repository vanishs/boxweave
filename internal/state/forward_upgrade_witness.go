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

// ForwardUpgradeDigest operates only on a private, schema-validated snapshot.
// Hash all logical persistent rows, including credential material, original
// receipts, OAuth, transfer reservations and audit history; never emit values.
// Refuse unsettled local cleanup in addition to business originals. The
// live database is not opened or modified by this method.
func (s *DiagnosticSnapshot) ForwardUpgradeDigest(ctx context.Context) (string, error) {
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
	for _, query := range []string{
		"SELECT count(*) FROM operations WHERE state NOT IN ('SUCCEEDED','FAILED','CANCELLED')",
		"SELECT count(*) FROM operation_resource_claims c LEFT JOIN operations o ON o.id=c.operation_id WHERE o.id IS NULL OR c.layer!=o.layer",
		"SELECT count(*) FROM file_transfers WHERE state IN ('RESERVED','FINALIZING','UNKNOWN')",
		"SELECT count(*) FROM file_transfer_ranges WHERE state='PENDING'",
		"SELECT count(*) FROM exec_output_gc WHERE state='DELETE_SENT'",
	} {
		var n int
		if err = tx.QueryRowContext(ctx, query).Scan(&n); err != nil || n != 0 {
			return "", fmt.Errorf("UPGRADE_UNSETTLED_PERSISTENT_WORK: %s", query)
		}
	}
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
	fmt.Fprintf(h, "boxweave-forward-ledger-v1 schema=%d\n", SchemaVersion)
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
	if err = tx.Commit(); err != nil {
		return "", err
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}
