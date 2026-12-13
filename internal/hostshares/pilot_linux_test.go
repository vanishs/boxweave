package hostshares

import (
	"context"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
	"testing"
	"time"

	"golang.org/x/sys/unix"
)

// A manual-only integration test, not a recurring CI lane. It requires
// the independent P0/P4 lab with the exact synthetic source image.
// It never modifies the installed controller's per-user Project.
func TestP4NativePilot(t *testing.T) {
	if os.Getenv("BW_HOSTSHARES_DISPOSABLE_P4") != "1" {
		t.Skip("manual independent native lab only")
	}
	if os.Geteuid() != 0 {
		t.Fatal("root lab required")
	}
	run := func(args ...string) string {
		t.Helper()
		ctx, cancel := context.WithTimeout(context.Background(), 120*time.Second)
		defer cancel()
		out, err := exec.CommandContext(ctx, "incus", args...).CombinedOutput()
		if err != nil {
			t.Fatalf("incus %v: %v: %s", args, err, out)
		}
		return strings.TrimSpace(string(out))
	}
	const image = "849b7086c47006ace583dbcaae4b05969662bede62e0964fdbdc1ea0ac204752"
	// Read-only validation of the original known synthetic image.
	if !strings.Contains(run("image", "info", image, "--project", "bw-share-poc-1212"), image) {
		t.Fatal("synthetic source image missing")
	}
	root, err := os.MkdirTemp("/var/lib", "bw-share-p4-pilot-")
	if err != nil {
		t.Fatal(err)
	}
	if err = os.Chmod(root, 0755); err != nil {
		t.Fatal(err)
	}
	if err = os.Mkdir(filepath.Join(root, "views"), 0755); err != nil {
		t.Fatal(err)
	}
	project := "bw-share-p4-" + strings.TrimPrefix(filepath.Base(root), "bw-share-p4-pilot-")
	if strings.Contains(run("project", "list", "--format", "csv", "-c", "n"), project) {
		t.Fatal("project collision")
	}
	t.Log("P4_PILOT_FIXTURE", project, root)
	run("project", "create", project,
		"-c", "features.images=true", "-c", "features.profiles=true",
		"-c", "restricted=true", "-c", "restricted.devices.disk=allow",
		"-c", "restricted.devices.disk.paths="+filepath.Join(root, "views"))
	// Retain an unsuccessful fixture and its evidence, not force cleanup
	// unknown resources. Successful cleanup below verifies original IDs.
	run("profile", "device", "add", "default", "root", "disk", "pool=default", "path=/", "--project", project)
	// Use local export/import without exposing the Incus daemon over TCP.
	imageDir := t.TempDir()
	run("image", "export", image, filepath.Join(imageDir, "pilot"), "--project", "bw-share-poc-1212")
	files, err := os.ReadDir(imageDir)
	if err != nil || len(files) < 1 || len(files) > 2 || files[0].Name() != "pilot" {
		t.Fatalf("unexpected synthetic image archive: %v %v", files, err)
	}
	args := []string{"image", "import", filepath.Join(imageDir, "pilot")}
	if len(files) == 2 {
		if files[1].Name() != "pilot.root" {
			t.Fatal("unexpected split image root archive")
		}
		args = append(args, filepath.Join(imageDir, "pilot.root"))
	}
	run(append(args, "--project", project, "--alias", "pilot-image")...)

	if !strings.Contains(run("image", "info", "pilot-image", "--project", project), image) {
		t.Fatal("imported fixture image identity mismatch")
	}
	native := func(args ...string) string { return run(append(args, "--project", project)...) }
	guest := func(name, script string) string {
		return run("exec", name, "--project", project, "--", "sh", "-eu", "-c", script)
	}
	must := func(err error) {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
	}
	create := func(name string) View {
		t.Helper()
		native("init", "pilot-image", name, "-c", "boot.autostart=false")
		id := native("config", "get", name, "volatile.uuid")
		v, err := newView(root, id)
		must(err)
		must(v.Prepare())
		return v
	}
	attach := func(name string, v View) {
		t.Helper()
		spec, err := v.Device()
		must(err)
		args := []string{"config", "device", "add", name, DeviceName, spec["type"]}
		keys := make([]string, 0, len(spec))
		for key := range spec {
			if key != "type" {
				keys = append(keys, key)
			}
		}
		sort.Strings(keys)
		for _, key := range keys {
			args = append(args, key+"="+spec[key])
		}
		native(args...)
	}
	write := func(path, content string) { t.Helper(); must(os.WriteFile(path, []byte(content), 0644)) }
	read := func(path, want string) {
		t.Helper()
		raw, err := os.ReadFile(path)
		must(err)
		if string(raw) != want {
			t.Fatalf("file %s mismatch", path)
		}
	}
	a := create("pilot-a")
	b := create("pilot-b")
	write(filepath.Join(a.Input(), "data.txt"), "a-first")
	write(filepath.Join(b.Input(), "data.txt"), "b-only")
	before := filepath.Join(a.Input(), "before")
	after := filepath.Join(a.Input(), "after")
	must(os.Mkdir(before, 0755))
	must(os.Mkdir(after, 0755))
	write(filepath.Join(before, "under.txt"), "original-under")
	write(filepath.Join(after, "under.txt"), "original-under")
	must(unix.Mount("tmpfs", before, "tmpfs", unix.MS_NOSUID|unix.MS_NODEV, "size=1m,mode=755"))
	write(filepath.Join(before, "mounted.txt"), "hidden-submount")
	must(a.Publish())
	must(a.Publish())
	must(b.Publish())
	must(a.Verify())
	if err = os.WriteFile(filepath.Join(a.Published(), "forbidden"), []byte("x"), 0644); !errors.Is(err, unix.EROFS) {
		t.Fatalf("expected EROFS on host view, got %v", err)
	}
	if err = a.Retire(); err == nil {
		t.Fatal("retired published view")
	}
	read(filepath.Join(a.Published(), "before", "under.txt"), "original-under")
	if _, err = os.Stat(filepath.Join(a.Published(), "before", "mounted.txt")); !errors.Is(err, os.ErrNotExist) {
		t.Fatal("recursive source mount exposed", err)
	}
	attach("pilot-a", a)
	attach("pilot-b", b)
	native("start", "pilot-a")
	native("start", "pilot-b")
	if got := guest("pilot-a", "cat /mnt/shares/data.txt"); got != "a-first" {
		t.Fatal(got)
	}
	if got := guest("pilot-b", "cat /mnt/shares/data.txt"); got != "b-only" {
		t.Fatal(got)
	}
	guest("pilot-a", "test \"$(cat /mnt/shares/before/under.txt)\" = original-under; test ! -e /mnt/shares/before/mounted.txt; if touch /mnt/shares/forbidden 2>/dev/null; then exit 1; fi")
	write(filepath.Join(a.Input(), "data.txt"), "a-live")
	write(filepath.Join(a.Input(), "added.txt"), "new-file")
	if got := guest("pilot-a", "cat /mnt/shares/data.txt /mnt/shares/added.txt"); got != "a-livenew-file" {
		t.Fatal(got)
	}
	if got := guest("pilot-b", "cat /mnt/shares/data.txt; test ! -e /mnt/shares/added.txt"); got != "b-only" {
		t.Fatal(got)
	}
	must(unix.Mount("tmpfs", after, "tmpfs", unix.MS_NOSUID|unix.MS_NODEV, "size=1m,mode=755"))
	write(filepath.Join(after, "mounted.txt"), "later-submount")
	must(a.Verify())
	guest("pilot-a", "test \"$(cat /mnt/shares/after/under.txt)\" = original-under; test ! -e /mnt/shares/after/mounted.txt")
	native("stop", "pilot-a")
	must(a.Verify())
	native("start", "pilot-a")
	guest("pilot-a", "test \"$(cat /mnt/shares/data.txt)\" = a-live; test ! -e /mnt/shares/after/mounted.txt; if touch /mnt/shares/forbidden 2>/dev/null; then exit 1; fi")
	t.Log("P4_LIVE_UPDATE_RO_RESTART_SUBMOUNT_ISOLATION=PASS")
	native("config", "device", "remove", "pilot-a", DeviceName)
	guest("pilot-a", "test ! -e /mnt/shares/data.txt")
	must(a.Withdraw())
	must(a.Withdraw())
	if _, err = a.Device(); err == nil {
		t.Fatal("missing mount admitted")
	}
	must(a.Retire())
	must(a.Retire())
	must(unix.Unmount(after, 0))
	must(unix.Unmount(before, 0))
	read(filepath.Join(a.Input(), "data.txt"), "a-live")
	native("stop", "pilot-a")
	native("delete", "pilot-a")
	c := create("pilot-a")
	if c.uuid == a.uuid {
		t.Fatal("native generation was reused")
	}
	must(c.Publish())
	if _, err = os.Stat(filepath.Join(c.Published(), "data.txt")); !errors.Is(err, os.ErrNotExist) {
		t.Fatal("old generation data exposed", err)
	}
	attach("pilot-a", c)
	native("start", "pilot-a")
	guest("pilot-a", "test ! -e /mnt/shares/data.txt")
	t.Log("P4_WITHDRAW_GENERATION_RETENTION=PASS", a.uuid, c.uuid)
	for _, item := range []struct {
		name string
		view View
	}{{"pilot-a", c}, {"pilot-b", b}} {
		native("stop", item.name)
		native("config", "device", "remove", item.name, DeviceName)
		must(item.view.Withdraw())
		must(item.view.Retire())
		native("delete", item.name)
	}
	read(filepath.Join(b.Input(), "data.txt"), "b-only")
	if got := native("list", "--format", "csv", "-c", "n"); got != "" {
		t.Fatal("unexpected native fixture remains", got)
	}
	native("image", "delete", image)
	run("project", "delete", project)
	// Source data is intentionally retained. Only view entries retired.
	if raw, err := os.ReadDir(filepath.Join(root, "views")); err != nil || len(raw) != 0 {
		t.Fatal("view cleanup incomplete", err)
	}
	fmt.Println("P4_NATIVE_PILOT_COMPLETE", root)
}
