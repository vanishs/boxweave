package native

import (
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestGuestTimeoutDispatch(t *testing.T) {
	for _, backend := range []string{"gnu", "busybox", "absent"} {
		t.Run(backend, func(t *testing.T) {
			dir := t.TempDir()
			script := guestTimeoutScript
			if backend != "gnu" {
				script = strings.ReplaceAll(script, "/usr/bin/timeout", filepath.Join(dir, "missing"))
			}
			if backend == "busybox" {
				path, err := exec.LookPath("busybox")
				if err != nil {
					t.Skip("no BusyBox on runner")
				}
				script = strings.ReplaceAll(script, "/bin/busybox", path)
			} else if backend == "absent" {
				script = strings.ReplaceAll(script, "/bin/busybox", filepath.Join(dir, "missing"))
			}
			ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
			defer cancel()
			spec := ExecSpec{TimeoutMS: 1500, Argv: []string{"/bin/sh", "-c", `printf '%s' "$1" >> "$2"; exit 127`, "probe", "$(id); -x", filepath.Join(dir, "out")}}
			argv, err := boundedGuestCommand(spec)
			if err != nil {
				t.Fatal(err)
			}
			argv[2] = script
			cmd := exec.CommandContext(ctx, argv[0], argv[1:]...)
			err = cmd.Run()
			if err == nil || cmd.ProcessState.ExitCode() != 127 {
				t.Fatal(err)
			}
			b, err := os.ReadFile(spec.Argv[5])
			if backend == "absent" {
				if !os.IsNotExist(err) {
					t.Fatal("dispatched without timer")
				}
				return
			}
			if err != nil || string(b) != spec.Argv[4] {
				t.Fatalf("replayed or changed argument: %q %v", b, err)
			}
			cmd = exec.CommandContext(ctx, argv[0], append(argv[1:6:6], "/bin/sleep", "4")...)
			if cmd.Run() == nil || ctx.Err() != nil {
				t.Fatal("timer failed")
			}
		})
	}
}
