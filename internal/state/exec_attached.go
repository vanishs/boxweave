package state

import "strings"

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
