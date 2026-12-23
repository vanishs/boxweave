package state

import (
	"context"
	"strings"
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
	return strings.Contains(string(raw), `"mode":"attached"`)
}

func (s *Store) UnknownAttachedExecIDs(ctx context.Context, project string, limit int) ([]string, error) {
	if !SafeDiagnosticProject(project) || limit < 1 || limit > 32 {
		return nil, ErrInvalid
	}
	rows, err := s.db.QueryContext(ctx, `SELECT id,safe_intent FROM operations WHERE layer=? AND action='box_exec' AND state='UNKNOWN' AND native_operation_id!='' ORDER BY id LIMIT ?`, project, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var ids []string
	for rows.Next() {
		var id, intent string
		if err = rows.Scan(&id, &intent); err != nil {
			return nil, err
		}
		if attachedModeIntent([]byte(intent)) {
			ids = append(ids, id)
		}
	}
	return ids, rows.Err()
}
