package state

import (
	"bytes"
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/binary"
	"encoding/hex"
	"fmt"
	"hash"
	"math"
	"sort"
	"strings"
)

const migrationWitnessMaxRows = 200000
const migrationWitnessMaxBytes = 128 << 20

type migrationWitnessBudget struct {
	rows, bytes int
}

func (b *migrationWitnessBudget) addBytes(n int) error {
	if n < 0 || n > migrationWitnessMaxBytes-b.bytes {
		return ErrDiagnosticBound
	}
	b.bytes += n
	return nil
}

func migrationIdentifier(name string) (string, error) {
	if !forwardWitnessTable.MatchString(name) {
		return "", ErrDiagnosticInvalid
	}
	return "\"" + name + "\"", nil
}

// Bind actual SQLite storage class separately from raw bytes. Text is read
// as BLOB to preserve its bytes, including invalid UTF-8, without JSON's
// replacement-character or base64 transformations. Numeric values use
// exact fixed-width bits. NULL and empty values remain distinct.
func migrationHashCell(h hash.Hash, typ string, v any, budget *migrationWitnessBudget) error {
	var raw []byte
	var number [8]byte
	switch typ {
	case "null":
		if v != nil {
			return ErrDiagnosticInvalid
		}
	case "integer":
		n, ok := v.(int64)
		if !ok {
			return ErrDiagnosticInvalid
		}
		binary.BigEndian.PutUint64(number[:], uint64(n))
		raw = number[:]
	case "real":
		n, ok := v.(float64)
		if !ok {
			return ErrDiagnosticInvalid
		}
		binary.BigEndian.PutUint64(number[:], math.Float64bits(n))
		raw = number[:]
	case "text", "blob":
		n, ok := v.([]byte)
		if !ok {
			return ErrDiagnosticInvalid
		}
		raw = n
	default:
		return ErrDiagnosticInvalid
	}
	if err := budget.addBytes(len(typ) + len(raw) + 16); err != nil {
		return err
	}
	schemaFrame(h, []byte(typ))
	schemaFrame(h, raw)
	return nil
}

// An additive/subtractive edge can use a common projection if the excluded
// tables are demonstrably empty at the relevant endpoint. Only compiled
// migration code supplies the projection; exact schema validation precedes it.
func migrationProjectedWitnessTx(ctx context.Context, tx *sql.Tx, domain string, version, normalizeVersion int, emptyTables []string) (string, error) {
	if domain == "" || version <= 0 || normalizeVersion <= 0 {
		return "", ErrInvalid
	}
	var actual int
	if err := tx.QueryRowContext(ctx, "SELECT version FROM schema_version").Scan(&actual); err != nil || actual != version {
		return "", ErrDiagnosticInvalid
	}
	excluded := make(map[string]bool, len(emptyTables))
	for _, name := range emptyTables {
		ident, err := migrationIdentifier(name)
		if err != nil || excluded[name] || name == "schema_version" || name == "sqlite_sequence" {
			return "", ErrInvalid
		}
		var n int
		if err := tx.QueryRowContext(ctx, "SELECT count(*) FROM "+ident).Scan(&n); err != nil {
			return "", err
		}
		if n != 0 {
			return "", ErrDiagnosticInvalid
		}
		excluded[name] = true
	}
	rows, err := tx.QueryContext(ctx, "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
	if err != nil {
		return "", err
	}
	var tables []string
	for rows.Next() {
		var name string
		if err = rows.Scan(&name); err != nil {
			rows.Close()
			return "", err
		}
		if _, err = migrationIdentifier(name); err != nil {
			rows.Close()
			return "", err
		}
		if excluded[name] {
			continue
		}
		tables = append(tables, name)
	}
	if err = rows.Err(); err != nil {
		rows.Close()
		return "", err
	}
	rows.Close()
	h := sha256.New()
	schemaFrame(h, []byte("boxweave-migration-witness-v1:"+domain))
	schemaFrame(h, []byte(fmt.Sprint(len(tables))))
	budget := new(migrationWitnessBudget)
	for _, table := range tables {
		normalized := 0
		if table == "schema_version" {
			normalized = normalizeVersion
		}
		if err := migrationHashTable(ctx, tx, h, table, budget, normalized); err != nil {
			return "", err
		}
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

// Sort fixed-size row digests, not SQLite's collation order or unbounded
// raw rows. This preserves multiplicity and distinguishes equal numeric
// values of different storage classes even in unordered tables.
func migrationHashTable(ctx context.Context, tx *sql.Tx, h hash.Hash, table string, budget *migrationWitnessBudget, normalizeVersion int) error {
	ident, err := migrationIdentifier(table)
	if err != nil {
		return err
	}
	colsRows, err := tx.QueryContext(ctx, "SELECT * FROM "+ident+" LIMIT 0")
	if err != nil {
		return err
	}
	cols, err := colsRows.Columns()
	colsRows.Close()
	if err != nil || len(cols) == 0 {
		return ErrDiagnosticInvalid
	}
	if normalizeVersion != 0 && (table != "schema_version" || len(cols) != 1 || cols[0] != "version") {
		return ErrDiagnosticInvalid
	}
	schemaFrame(h, []byte(table))
	schemaFrame(h, []byte(fmt.Sprint(len(cols))))
	var expressions []string
	for _, col := range cols {
		q, err := migrationIdentifier(col)
		if err != nil {
			return err
		}
		if err := budget.addBytes(len(col) + 8); err != nil {
			return err
		}
		schemaFrame(h, []byte(col))
		expressions = append(expressions, "typeof("+q+")", "CASE WHEN typeof("+q+") IN ('text','blob') THEN CAST("+q+" AS BLOB) ELSE "+q+" END")
	}
	rows, err := tx.QueryContext(ctx, "SELECT "+strings.Join(expressions, ",")+" FROM "+ident)
	if err != nil {
		return err
	}
	defer rows.Close()
	var digests [][sha256.Size]byte
	for rows.Next() {
		budget.rows++
		if budget.rows > migrationWitnessMaxRows {
			return ErrDiagnosticBound
		}
		values := make([]any, len(expressions))
		dest := make([]any, len(values))
		for i := range dest {
			dest[i] = &values[i]
		}
		if err := rows.Scan(dest...); err != nil {
			return err
		}
		rh := sha256.New()
		for i := 0; i < len(values); i += 2 {
			typ, ok := values[i].(string)
			if !ok {
				return ErrDiagnosticInvalid
			}
			value := values[i+1]
			if normalizeVersion != 0 {
				if typ != "integer" {
					return ErrDiagnosticInvalid
				}
				n, ok := value.(int64)
				if !ok || (n <= 0) {
					return ErrDiagnosticInvalid
				}
				value = int64(normalizeVersion)
			}
			if err := migrationHashCell(rh, typ, value, budget); err != nil {
				return err
			}
		}
		var d [sha256.Size]byte
		copy(d[:], rh.Sum(nil))
		digests = append(digests, d)
	}
	if err := rows.Err(); err != nil {
		return err
	}
	sort.Slice(digests, func(i, j int) bool { return bytes.Compare(digests[i][:], digests[j][:]) < 0 })
	schemaFrame(h, []byte(fmt.Sprint(len(digests))))
	for _, d := range digests {
		schemaFrame(h, d[:])
	}
	return nil
}
