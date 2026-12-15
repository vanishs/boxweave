package state

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

// Opt-in exact released-binary fixture; no network in Go tests, no existing
// installation, no live controller, no native effects, no credential output.
// The pinned binary must itself create the old database, not schemaV8().
func TestPublishedUnknownSchema8Migration(t *testing.T) {
	t.Skip("pre-baseline released pair reference; reproduce at historical checkout")
	assets := os.Getenv("BOXWEAVE_TEST_PUBLISHED_BINARIES")
	if assets == "" {
		t.Skip("provide independently verified published amd64 binaries")
	}
	if runtime.GOOS != "linux" || runtime.GOARCH != "amd64" {
		t.Fatal("published fixture requires Linux amd64")
	}
	for _, release := range []struct{ version, commit, digest string }{
		{"1.0.0", "4b27f01994064d664286e88d16a94deba7b0f838", "4ec495db0c1ca450b6eb633b470cd0b4b14c74102b5e9cb95cc84d5a9c1ed9f5"},
		{"1.1.0", "d49f77ab64daf456a687d48465626c3daaebe9c3", "46d75225b5cf336f77db8c7e75a0f379433a152963676cf5397fa51d90d3dd64"},
		{"1.2.0", "b03327fe8e699ea3ef221b6d797b4ae695ff1ac2", "7721f6ae5a7e9e5e2160beaad1c351b923a8018b63af207839ab7c34eb453cb4"},
		{"1.3.2", "3d3ed29bc293202a3a01800d247aea7f8b900c48", "87893aea49038124a6b053b5cdcd3cdaa9d148cf98a862c1df65e310a5d2b396"},
	} {
		t.Run(release.version, func(t *testing.T) {
			ctx, cancel := context.WithTimeout(context.Background(), 60*time.Second)
			defer cancel()
			binary := filepath.Join(assets, "boxweave-v"+release.version+"-linux-amd64")
			f, err := os.Open(binary)
			if err != nil {
				t.Fatal(err)
			}
			h := sha256.New()
			_, err = io.Copy(h, f)
			closeErr := f.Close()
			if err != nil || closeErr != nil || hex.EncodeToString(h.Sum(nil)) != release.digest {
				t.Fatal("released binary digest mismatch")
			}
			output, err := exec.CommandContext(ctx, binary, "build-info").Output()
			var identity struct {
				Version  string `json:"version"`
				Commit   string `json:"commit"`
				Baseline string `json:"forward_baseline"`
				Schema   int    `json:"state_schema"`
			}
			if err != nil || json.Unmarshal(output, &identity) != nil || identity.Version != release.version || identity.Commit != release.commit || identity.Baseline != "scoped-v2-schema8-forward-v2" || identity.Schema != 8 {
				t.Fatal("released build identity mismatch")
			}
			dir := t.TempDir()
			if err := os.Chmod(dir, 0700); err != nil {
				t.Fatal(err)
			}
			path := filepath.Join(dir, "ledger.sqlite")
			oldStatus := func() ([]byte, error) {
				return exec.CommandContext(ctx, binary, "status", "-db", path, "-project", "no-project", "-incus-socket", filepath.Join(dir, "absent.sock")).CombinedOutput()
			}
			out, err := oldStatus()
			if err != nil {
				t.Fatalf("released binary could not initialize private fixture: %s", out)
			}
			before, err := os.ReadFile(path)
			if err != nil {
				t.Fatal(err)
			}
			if db, err := Open(path); err == nil {
				db.Close()
				t.Fatal("ordinary v9 opener accepted v8")
			}
			after, err := os.ReadFile(path)
			if err != nil || string(before) != string(after) {
				t.Fatal("ordinary refusal changed old database")
			}
			// Populate a few synthetic rows through existing state APIs after the
			// actual released binary has initialized the complete historical layout.
			// The all-table fixture covers the rest; this does not assert native data.
			s, err := historicalSchema8Fixture(t, path, false)
			if err != nil {
				t.Fatal("released database layout mismatch", err)
			}
			raw, actor, err := s.IssueToken(ctx, time.Hour)
			if err != nil {
				t.Fatal(err)
			}
			owner := labelFixtureBox(t, s, "user-1001", 101)
			a := Admission{Layer: owner.Project, ActorID: actor.ID, TokenID: actor.ID, Key: "published-schema8-replay-fixture", Action: "test", SafeIntent: []byte("{}"), RequestID: "original", BoxUUID: owner.UUID, Incarnation: owner.Incarnation}
			original, err := s.AdmitScoped(ctx, a)
			if err != nil {
				t.Fatal(err)
			}
			if err := s.CancelQueued(ctx, a.Layer, original.ID); err != nil {
				t.Fatal(err)
			}
			if err := s.Close(); err != nil {
				t.Fatal(err)
			}
			route, err := historicalSchemaCatalog().route(8, 9)
			if err != nil || len(route) != 1 {
				t.Fatal("route unavailable", err)
			}
			snap, err := historicalSchemaCatalog().openSnapshot(ctx, path, 8)
			if err != nil {
				t.Fatal(err)
			}
			sealed, err := historicalSchemaCatalog().snapshotDigest(ctx, snap, route[0], 8)
			closeErr = snap.Close()
			if err != nil || closeErr != nil {
				t.Fatal("source witness unavailable", err, closeErr)
			}
			inode, err := os.Stat(path)
			if err != nil {
				t.Fatal(err)
			}
			for i := 0; i < 2; i++ {
				if err := historicalSchemaCatalog().applyExisting(ctx, path, os.Geteuid(), route[0], sealed); err != nil {
					t.Fatal("existing-file migration/resume", i, err)
				}
				snap, err := historicalSchemaCatalog().openSnapshot(ctx, path, 9)
				if err != nil {
					t.Fatal(err)
				}
				digest, e := historicalSchemaCatalog().snapshotDigest(ctx, snap, route[0], 9)
				ce := snap.Close()
				if e != nil || ce != nil || digest != sealed {
					t.Fatal("target witness changed", e, ce)
				}
			}
			current, err := os.Stat(path)
			if err != nil || !os.SameFile(inode, current) {
				t.Fatal("ledger inode changed", err)
			}
			before, err = os.ReadFile(path)
			if err != nil {
				t.Fatal(err)
			}
			out, err = oldStatus()
			if err == nil || !strings.Contains(string(out), "unsupported schema 9 (expected 8)") {
				t.Fatal("old released binary did not specifically refuse target")
			}
			after, err = os.ReadFile(path)
			if err != nil || string(before) != string(after) {
				t.Fatal("old binary refusal changed target")
			}
			s, err = Open(path)
			if err != nil {
				t.Fatal(err)
			}
			defer s.Close()
			token, err := s.VerifyToken(ctx, raw)
			if err != nil || token.ID != actor.ID {
				t.Fatal("fixture actor not preserved", err)
			}
			replay, err := s.Replay(ctx, a)
			if err != nil || !replay.Duplicate || replay.ID != original.ID || replay.State != "CANCELLED" {
				t.Fatal("fixture original not preserved", err)
			}
			a.SafeIntent = []byte("{\"different\":true}")
			if _, err := s.Replay(ctx, a); !errors.Is(err, ErrConflict) {
				t.Fatal("changed original accepted", err)
			}
			var count int
			if err := s.db.QueryRow("SELECT (SELECT count(*) FROM unknown_incidents)+(SELECT count(*) FROM unknown_closures)").Scan(&count); err != nil || count != 0 {
				t.Fatal("unexpected inherited UNKNOWN adjuncts", err)
			}
			t.Log("published binary initialized exact v8; v9 migration and repeat recognized; original actor/replay and ledger inode preserved; old binary refused v9 without effect")
		})
	}
}
