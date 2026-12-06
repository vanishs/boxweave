package native

import (
	"fmt"
	"strings"
)

const (
	MaxExecArgs          = 64
	MaxExecArgBytes      = 64 << 10
	MaxExecArgvBytes     = 256 << 10
	MaxExecEnvEntries    = 32
	MaxExecEnvKeyBytes   = 64
	MaxExecEnvValueBytes = 4096
	MaxExecCwdBytes      = 256
	MinExecTimeoutMS     = 1000
	MaxExecTimeoutMS     = 900000
)

// ExecInputIssue validates both public admission and native dispatch. Reasons
// are constants, never the caller's command, environment values or path.
func ExecInputIssue(spec ExecSpec) (string, string) {
	if len(spec.Argv) == 0 || len(spec.Argv) > MaxExecArgs {
		return "argv", fmt.Sprintf("Use 1..%d nonempty arguments.", MaxExecArgs)
	}
	total := 0
	for _, a := range spec.Argv {
		if len(a) == 0 || len(a) > MaxExecArgBytes || strings.ContainsRune(a, 0) {
			return "argv", fmt.Sprintf("Each argument must be nonempty, NUL-free and at most %d UTF-8 bytes.", MaxExecArgBytes)
		}
		total += len(a)
	}
	if total > MaxExecArgvBytes {
		return "argv", fmt.Sprintf("Combined argument bytes must not exceed %d; upload a script with box_file_apply or box_file_transfer for larger inputs.", MaxExecArgvBytes)
	}
	if spec.TimeoutMS != 0 && (spec.TimeoutMS < MinExecTimeoutMS || spec.TimeoutMS > MaxExecTimeoutMS) {
		return "timeout_ms", fmt.Sprintf("Use 0 (default) or %d..%d milliseconds.", MinExecTimeoutMS, MaxExecTimeoutMS)
	}
	if spec.Cwd != "" && (!strings.HasPrefix(spec.Cwd, "/") || len(spec.Cwd) > MaxExecCwdBytes || strings.Contains(spec.Cwd, "..")) {
		return "cwd", fmt.Sprintf("Use a supported absolute guest path of at most %d bytes without '..'.", MaxExecCwdBytes)
	}
	if len(spec.Environment) > MaxExecEnvEntries {
		return "env", fmt.Sprintf("Use at most %d environment entries.", MaxExecEnvEntries)
	}
	for k, v := range spec.Environment {
		if len(k) > MaxExecEnvKeyBytes || len(v) > MaxExecEnvValueBytes || strings.ContainsAny(k, "=\x00\n\r") || strings.ContainsRune(v, 0) {
			return "env", fmt.Sprintf("Environment keys are at most %d bytes and values at most %d bytes; forbidden control characters are not supported.", MaxExecEnvKeyBytes, MaxExecEnvValueBytes)
		}
	}
	return "", ""
}
