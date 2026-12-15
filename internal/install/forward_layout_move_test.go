package install

import (
	"context"
	"database/sql"
	"os"
	"path/filepath"
	"testing"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

func TestForwardPublishedLayoutV1(t *testing.T) {
	t.Skip("pre-baseline compatibility fixture; reproduce at the recorded historical checkout")
	v := ForwardUpgradeIdentity{Build: BuildIdentity{Version: "1.6.0", Commit: "7c9efce62d0a153e3ed16b9da7690a15cb56316c", StateSchema: 9, ForwardBaseline: ForwardBaseline, ArtifactHostDelivery: true}}
	for arch, digest := range map[string]string{
		"amd64": "b000e39dd1e06520576c2ab0b78784fdccc4629c09bb4d7b7fa289b9a1e2a8c8",
		"arm64": "0853871dffd0889b96df146f1a5a1432b3df18467b2c543b91ae8ea29a1dc108",
	} {
		v.SHA256 = digest
		if !forwardPublishedLayoutV1(v, arch) {
			t.Fatal(arch)
		}
		for _, change := range []func(*ForwardUpgradeIdentity){
			func(x *ForwardUpgradeIdentity) { x.Build.Version = "1.5.0" },
			func(x *ForwardUpgradeIdentity) { x.Build.FilesystemLayout = hostlayout.LayoutV2 },
			func(x *ForwardUpgradeIdentity) { x.Build.UnknownLabEnabled = true },
			func(x *ForwardUpgradeIdentity) { x.Build.Commit = "different" },
			func(x *ForwardUpgradeIdentity) { x.SHA256 = "different" },
			func(x *ForwardUpgradeIdentity) { x.Build.StateSchema = 8 },
		} {
			x := v
			change(&x)
			if forwardPublishedLayoutV1(x, arch) {
				t.Fatalf("unsupported legacy identity: %+v", x)
			}
		}
		if forwardPublishedLayoutV1(v, "unsupported") {
			t.Fatal("unsupported architecture")
		}
	}
}

func TestForwardLayoutMoveRoundtrip(t *testing.T) {
	dir := t.TempDir()
	legacy, staging, root := filepath.Join(dir, "legacy"), filepath.Join(dir, "stage"), filepath.Join(dir, "v2")
	for _, p := range []string{legacy, root} {
		if err := os.Mkdir(p, 0700); err != nil {
			t.Fatal(err)
		}
	}
	uid, gid := uint32(os.Getuid()), uint32(os.Getgid())
	file := filepath.Join(legacy, "ledger.sqlite")
	db, err := sql.Open("sqlite3", file)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = db.Exec("CREATE TABLE retained (id INTEGER PRIMARY KEY, value TEXT NOT NULL); INSERT INTO retained VALUES (1, 'original')"); err != nil {
		t.Fatal(err)
	}
	if err = db.Close(); err != nil {
		t.Fatal(err)
	}
	if err = os.Chmod(file, 0600); err != nil {
		t.Fatal(err)
	}
	before, err := os.Stat(file)
	if err != nil {
		t.Fatal(err)
	}
	original, err := captureForwardLayoutMove(legacy, uid, uid, gid, 0700)
	if err != nil {
		t.Fatal(err)
	}
	w := forwardFileRoot{path: legacy, witnessPath: legacy, uid: uid, state: true}
	seal, err := forwardFilesAt(context.Background(), []forwardFileRoot{w})
	if err != nil {
		t.Fatal(err)
	}
	target := filepath.Join(root, "state")
	for _, pair := range [][2]string{{legacy, staging}, {staging, target}, {target, staging}, {staging, legacy}} {
		if err := reconcileForwardLayoutMove(pair[0], pair[1], original, uid); err != nil {
			t.Fatal(err)
		}
		// Same intent after an interruption following the effect.
		if err := reconcileForwardLayoutMove(pair[0], pair[1], original, uid); err != nil {
			t.Fatal(err)
		}
		w.path = pair[1]
		db, err := sql.Open("sqlite3", filepath.Join(w.path, "ledger.sqlite"))
		if err != nil {
			t.Fatal(err)
		}
		var integrity, value string
		if err = db.QueryRow("PRAGMA integrity_check").Scan(&integrity); err != nil || integrity != "ok" {
			t.Fatalf("integrity: %s %v", integrity, err)
		}
		if err = db.QueryRow("SELECT value FROM retained WHERE id=1").Scan(&value); err != nil || value != "original" {
			t.Fatalf("row: %s %v", value, err)
		}
		if err = db.Close(); err != nil {
			t.Fatal(err)
		}
		got, err := forwardFilesAt(context.Background(), []forwardFileRoot{w})
		if err != nil || got != seal {
			t.Fatalf("witness changed: %s %v", got, err)
		}
	}
	after, err := os.Stat(file)
	if err != nil || !os.SameFile(before, after) {
		t.Fatalf("database inode changed: %v", err)
	}
}

func TestForwardLayoutMoveRefusesConflicts(t *testing.T) {
	uid, gid := uint32(os.Getuid()), uint32(os.Getgid())
	for _, kind := range []string{"occupied", "changed-source", "missing", "symlink", "untrusted-parent", "changed-target"} {
		t.Run(kind, func(t *testing.T) {
			dir := t.TempDir()
			from, to := filepath.Join(dir, "from"), filepath.Join(dir, "to")
			if err := os.Mkdir(from, 0700); err != nil {
				t.Fatal(err)
			}
			original, err := captureForwardLayoutMove(from, uid, uid, gid, 0700)
			if err != nil {
				t.Fatal(err)
			}
			switch kind {
			case "occupied":
				err = os.Mkdir(to, 0700)
			case "changed-source":
				if err = os.Rename(from, filepath.Join(dir, "retained")); err == nil {
					err = os.Mkdir(from, 0700)
				}
			case "missing":
				err = os.Remove(from)
			case "symlink":
				err = os.Symlink(from, to)
			case "untrusted-parent":
				err = os.Chmod(dir, 0777)
				defer os.Chmod(dir, 0700)
			case "changed-target":
				if err = os.Rename(from, filepath.Join(dir, "retained")); err == nil {
					err = os.Mkdir(to, 0700)
				}
			}
			if err != nil {
				t.Fatal(err)
			}
			if err = reconcileForwardLayoutMove(from, to, original, uid); err == nil {
				t.Fatal("conflict accepted")
			}
		})
	}
}

func TestForwardLayoutObservationFixedScope(t *testing.T) {
	p := Plan{User: "boxweave", StateDir: hostlayout.V1StateDir, BinaryPath: "/usr/local/bin/boxweave", UnitPath: "/etc/systemd/system/boxweave.service", Socket: "/var/lib/incus/unix.socket.user"}
	if dir, err := forwardLayoutObservationDir(p, hostlayout.LayoutV1); err != nil || dir != hostlayout.V1ScopedDir {
		t.Fatalf("legacy observer: %s %v", dir, err)
	}
	if fixedMaintenancePlan(p, hostlayout.V1Ledger) {
		t.Fatal("public maintenance accepted legacy")
	}
	if _, err := forwardLayoutObservationDir(p, hostlayout.LayoutV2); err == nil {
		t.Fatal("mixed layout accepted")
	}
	p.StateDir = hostlayout.V2StateDir
	if dir, err := forwardLayoutObservationDir(p, hostlayout.LayoutV2); err != nil || dir != hostlayout.V2ScopedDir {
		t.Fatalf("v2 observer: %s %v", dir, err)
	}
	p.Socket = "/tmp/other"
	if _, err := forwardLayoutObservationDir(p, hostlayout.LayoutV2); err == nil {
		t.Fatal("nonstandard socket accepted")
	}
}
