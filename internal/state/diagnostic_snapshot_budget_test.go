package state

import (
	"os"
	"path/filepath"
	"testing"
)

func TestP1DiagnosticCgroupAncestorHeadroom(t *testing.T) {
	root := t.TempDir()
	child := filepath.Join(root, "child")
	if err := os.Mkdir(child, 0700); err != nil {
		t.Fatal(err)
	}
	write := func(dir, name, value string) {
		t.Helper()
		if err := os.WriteFile(filepath.Join(dir, name), []byte(value), 0600); err != nil {
			t.Fatal(err)
		}
	}
	for _, dir := range []string{root, child} {
		write(dir, "memory.current", "100")
		write(dir, "memory.max", "max")
		write(dir, "memory.high", "max")
	}
	write(root, "memory.max", "600")
	write(child, "memory.high", "400")
	if got, ok := diagnosticCgroupHeadroom(root, "/child", 1000); !ok || got != 300 {
		t.Fatal(got, ok)
	}
	write(root, "memory.current", "550")
	if got, ok := diagnosticCgroupHeadroom(root, "/child", 1000); !ok || got != 50 {
		t.Fatal(got, ok)
	}
	write(root, "memory.current", "601")
	if got, ok := diagnosticCgroupHeadroom(root, "/child", 1000); !ok || got != 0 {
		t.Fatal(got, ok)
	}
	write(child, "memory.high", "invalid")
	if _, ok := diagnosticCgroupHeadroom(root, "/child", 1000); ok {
		t.Fatal("invalid accounting trusted")
	}
}
