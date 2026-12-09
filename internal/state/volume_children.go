package state

import (
	"context"
	"database/sql"
	"errors"
	"time"
)

// Snapshot and backup identities share the same verified-original ledger
// mechanics; their action names, event prefixes and public types stay distinct.
func scanVolumeChild[T any](row interface{ Scan(...any) error }, volumeID string, makeChild func(string, string, string) T) (T, error) {
	var zero T
	var id, nativeID, created string
	if err := row.Scan(&id, &nativeID, &created); err != nil {
		if errors.Is(err, sql.ErrNoRows) {
			return zero, ErrNotFound
		}
		return zero, err
	}
	if !validHexID(id) || !validEnvironmentNativeID(nativeID) || !validVolumeSnapshotTime(created) {
		return zero, ErrResourceLocked
	}
	return makeChild(id, volumeID, created), nil
}

func validVolumeSnapshotTime(value string) bool {
	t, err := time.Parse(time.RFC3339Nano, value)
	return err == nil && !t.IsZero() && t.UTC().Format(time.RFC3339Nano) == value
}

func readVolumeChild[T any](ctx context.Context, q credentialRowQuery, query, project, volumeID, id string, makeChild func(string, string, string) T) (T, error) {
	var zero T
	if project == "" || !validHexID(volumeID) || !validHexID(id) {
		return zero, ErrInvalid
	}
	return scanVolumeChild(q.QueryRowContext(ctx, query+" AND o.id=?", project, volumeID, id), volumeID, makeChild)
}

func listVolumeChildren[T any](ctx context.Context, db *sql.DB, query, project, volumeID, after string, limit int, makeChild func(string, string, string) T, childID func(T) string) ([]T, string, error) {
	if project == "" || !validHexID(volumeID) || after != "" && !validHexID(after) || limit < 0 || limit > 50 {
		return nil, "", ErrInvalid
	}
	if limit == 0 {
		limit = 20
	}
	rows, err := db.QueryContext(ctx, query+" AND o.id>? ORDER BY o.id LIMIT ?", project, volumeID, after, limit+1)
	if err != nil {
		return nil, "", err
	}
	defer rows.Close()
	out := make([]T, 0, limit)
	for rows.Next() {
		child, err := scanVolumeChild(rows, volumeID, makeChild)
		if err != nil {
			return nil, "", err
		}
		if len(out) == limit {
			return out, childID(out[len(out)-1]), nil
		}
		out = append(out, child)
	}
	return out, "", rows.Err()
}

func recordVolumeChildIdentity(ctx context.Context, tx *sql.Tx, id, created, prefix string, now int64) error {
	if !validVolumeSnapshotTime(created) {
		return ErrInvalid
	}
	detail := prefix + created
	var existing, matching int
	err := tx.QueryRowContext(ctx, `SELECT COUNT(*), COALESCE(SUM(CASE WHEN state='VERIFYING' AND safe_detail=? THEN 1 ELSE 0 END),0)
 FROM operation_events WHERE operation_id=? AND substr(safe_detail,1,?)=?`, detail, id, len(prefix), prefix).Scan(&existing, &matching)
	if err != nil || existing > 1 || existing != matching {
		return ErrResourceLocked
	}
	if existing == 1 {
		return nil
	}
	_, err = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,'VERIFYING',?)", id, now, detail)
	return err
}

func (s *Store) recordVerifiedVolumeChild(ctx context.Context, id, nativeID, created, action, prefix string) error {
	if !validEnvironmentNativeID(nativeID) {
		return ErrInvalid
	}
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	var n int
	if err = tx.QueryRowContext(ctx, "SELECT COUNT(*) FROM operations WHERE id=? AND native_operation_id=? AND action=? AND state='VERIFYING'", id, nativeID, action).Scan(&n); err != nil || n != 1 {
		return ErrState
	}
	if err = recordVolumeChildIdentity(ctx, tx, id, created, prefix, time.Now().UnixNano()); err != nil {
		return err
	}
	return tx.Commit()
}
