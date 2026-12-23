package state

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
)

func AttachedExecPath(operationID, stream string) string {
	return "attached:" + operationID + "/" + stream
}

func IsAttachedExecPath(operationID, stream, path string) bool {
	return validHexID(operationID) && (stream == "stdout" || stream == "stderr") && path == AttachedExecPath(operationID, stream)
}

func attachedExecPathAny(operationID, path string) bool {
	return IsAttachedExecPath(operationID, "stdout", path) || IsAttachedExecPath(operationID, "stderr", path)
}

func validExecOutputPaths(operationID, boxName, nativeID, stdoutPath, stderrPath string) bool {
	if stdoutPath == "" && stderrPath == "" {
		return false
	}
	nativePrefix := "/1.0/instances/" + boxName + "/logs/exec-output/exec_" + nativeID
	nativeOK := (stdoutPath == "" || stdoutPath == nativePrefix+".stdout") &&
		(stderrPath == "" || stderrPath == nativePrefix+".stderr")
	attachedOK := (stdoutPath == "" || IsAttachedExecPath(operationID, "stdout", stdoutPath)) &&
		(stderrPath == "" || IsAttachedExecPath(operationID, "stderr", stderrPath))
	return nativeOK || attachedOK
}

func attachedModeIntent(raw []byte) bool {
	var saved struct {
		Mode string `json:"mode"`
	}
	return json.Unmarshal(raw, &saved) == nil && saved.Mode == "attached"
}

const attachedUnknownFilter = `o.layer=? AND o.action='box_exec' AND o.state='UNKNOWN' AND o.native_operation_id!=''
 AND json_valid(o.safe_intent) AND json_extract(o.safe_intent,'$.mode')='attached'`

// ScanUnknownAttachedExecIDs returns the next bounded page of attached
// UNKNOWN originals after `after`. Attached intents are filtered in SQL
// before LIMIT so recorded UNKNOWN backlog cannot hide them. Callers
// must advance `after` and wrap to "" so later IDs cannot starve.
func (s *Store) ScanUnknownAttachedExecIDs(ctx context.Context, project, after string, limit int, uncapturedOnly bool) ([]string, error) {
	if !SafeDiagnosticProject(project) || (after != "" && !validHexID(after)) || limit < 1 || limit > 32 {
		return nil, ErrInvalid
	}
	query := `SELECT o.id FROM operations o`
	if uncapturedOnly {
		query += ` LEFT JOIN exec_outputs e ON e.operation_id=o.id`
	}
	query += ` WHERE ` + attachedUnknownFilter + ` AND o.id>?`
	if uncapturedOnly {
		query += ` AND (e.operation_id IS NULL OR e.exit_code IS NULL)`
	}
	query += ` ORDER BY o.id LIMIT ?`
	rows, err := s.db.QueryContext(ctx, query, project, after, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var ids []string
	for rows.Next() {
		var id string
		if err = rows.Scan(&id); err != nil {
			return nil, err
		}
		ids = append(ids, id)
	}
	return ids, rows.Err()
}

func (s *Store) CountUnknownAttachedExec(ctx context.Context, project string, uncapturedOnly bool) (int, error) {
	if !SafeDiagnosticProject(project) {
		return 0, ErrInvalid
	}
	query := `SELECT COUNT(*) FROM operations o`
	if uncapturedOnly {
		query += ` LEFT JOIN exec_outputs e ON e.operation_id=o.id`
	}
	query += ` WHERE ` + attachedUnknownFilter
	if uncapturedOnly {
		query += ` AND (e.operation_id IS NULL OR e.exit_code IS NULL)`
	}
	var n int
	err := s.db.QueryRowContext(ctx, query, project).Scan(&n)
	return n, err
}

// UnknownAttachedExecIDs returns the first bounded page of uncaptured
// attached UNKNOWN originals. Prefer ScanUnknownAttachedExecIDs for a
// complete pass.
func (s *Store) UnknownAttachedExecIDs(ctx context.Context, project string, limit int) ([]string, error) {
	return s.ScanUnknownAttachedExecIDs(ctx, project, "", limit, true)
}

// SaveAttachedExecTerminal records a verified attached guest exit for the
// exact original. Identity mismatch cannot write recovery authority.
func (s *Store) SaveAttachedExecTerminal(ctx context.Context, project, id, nativeID, uuid, incarnation string, exit int) error {
	if project == "" || !validHexID(id) || nativeID == "" || uuid == "" || incarnation == "" {
		return ErrInvalid
	}
	if int64(exit) < -2147483648 || int64(exit) > 2147483647 {
		return ErrInvalid
	}
	var layer, action, stateName, native, gotUUID, gotInc string
	err := s.db.QueryRowContext(ctx, `SELECT layer,action,state,native_operation_id,box_uuid,incarnation FROM operations WHERE id=?`, id).
		Scan(&layer, &action, &stateName, &native, &gotUUID, &gotInc)
	if errors.Is(err, sql.ErrNoRows) {
		return ErrNotFound
	}
	if err != nil {
		return err
	}
	if layer != project || action != "box_exec" || stateName != "UNKNOWN" || native != nativeID || gotUUID != uuid || gotInc != incarnation {
		return ErrConflict
	}
	return s.SaveExecOutput(ctx, id, AttachedExecPath(id, "stdout"), AttachedExecPath(id, "stderr"), &exit)
}
